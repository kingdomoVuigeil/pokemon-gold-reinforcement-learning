from pathlib import Path
import sys,json,time
from collections import Counter
from policy_lab.common import HOME,write_json
from policy_lab.worker import TrialVideo
from policy_lab.policies import SearchPolicy,BASE_PARAMS
from policy_lab.navigation import event_set
from policy_lab.objectives import _read_state,LEAGUE
from v2.locking import ExperimentLock
from v3.combat import CombatGoldEnv
state=Path(sys.argv[1]).resolve();seed=int(sys.argv[2]);budget=int(sys.argv[3]);stopmap=sys.argv[4] if len(sys.argv)>4 else None
folder=HOME/'diagnostics'/('carrier12_'+time.strftime('%Y%m%d_%H%M%S'));folder.mkdir(parents=True)
flags_names=[row[1] for row in LEAGUE]+['EVENT_BEAT_ELITE_FOUR','EVENT_ROUTE_26_MAX_ELIXER','EVENT_ROUTE_45_ELIXER','EVENT_ROUTE_45_MAX_POTION','EVENT_VICTORY_ROAD_FULL_RESTORE']
(folder/'notes.txt').write_text(f"THUNDERPUNCH CANDIDATE ADVANCED-START DIAGNOSTIC, not canonical fresh start. Source {state}. Ordinary route to NewBark, actual Tohjo Waterfall, Route26 MaxElixer and heal, VictoryRoad rival, Indigo preparation and ordered League. Existing-item recovery and bounded ordinary shop; no RAM writes. Budget{budget}; strict Hall completion is never inferred from entry or reward. Prepared diagnostics record actual Hall counter/status separately; canonical full_game_success remains false.\n",encoding='utf-8')
with ExperimentLock():
 env=CombatGoldEnv(dict(start_states=[str(state)],episode_steps=budget+1,target='hall_of_fame'),evaluation=True);video=TrialVideo(folder,'LEAGUE | earned eight badges | HYBRID')
 try:
  obs,_=env.reset(seed=seed);initial=env.metrics();initial_raw=_read_state(env);policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid'],thunderpunch_candidate=False),None,seed);video.add(env,force=True);milestones=[];trace=[];ui_trace=[];last_ui=None;battles=[];last_battle=None;last=None;actions=Counter();observed=[];before_flags={n:event_set(env,n) for n in flags_names}
  for step in range(budget):
   action=policy.action(env,obs);actions[action]+=1;obs,_,done,truncated,_=env.step(action);video.add(env);s=env.state;raw=_read_state(env)
   battle_key=(s['battle'],s['map_name'],env.read('wOtherTrainerClass'),env.read('wOtherTrainerID'))
   if battle_key!=last_battle:
    last_battle=battle_key;battles.append(dict(action=env.steps,map=s['map_name'],battle=s['battle'],trainer_class=env.read('wOtherTrainerClass'),trainer_id=env.read('wOtherTrainerID'),result=env.read('wBattleResult'),enemy_hp=int.from_bytes(bytes(env.read('wEnemyMonHP',2)),'big')))
   flags={n:event_set(env,n) for n in flags_names};key=(s['map_name'],tuple(flags.values()),raw['hall_count'])
   if s['map_name']=='TOHJO_FALLS':trace.append(dict(action=env.steps,position=raw['position'],player_state=raw['player_state'],source_collision=raw.get('source_tile_collision'),collision=raw.get('tile_collision'),battle=raw['battle'],waterfall_slots=raw.get('waterfall_party_slots')))
   for boss,event,room in LEAGUE:
    if flags[event] and not before_flags[event]:observed.append(dict(boss=boss,room=s['map_name'],action=env.steps,battle_records=list(env.battle_records[-1:])))
   before_flags=flags
   if key!=last:
    last=key;record=dict(action=env.steps,map=s['map_name'],x=s['x'],y=s['y'],badges=s['badges'],hp=s['hp'],levels=s['levels'],flags=flags,hall_count=raw['hall_count'],hall_status=raw['hall_status'],moves=[env.read(f'wPartyMon{i+1}Moves',4) for i in range(s['party'])],party_pp=[env.read(f'wPartyMon{i+1}PP',4) for i in range(s['party'])],money=int.from_bytes(bytes(env.read('wMoney',3)),'big'),items=env.read('wItems',env.read('wNumItems')*2));milestones.append(record);video.add(env,force=True)
    with (folder/f'milestone_{env.steps}.state').open('wb') as f:env.pyboy.save_state(f)
    print(json.dumps(record),flush=True)
   from policy_lab.surf_acquisition import screen_lines
   ui_key=(policy.thunderpunch_supply.phase,policy.thunderpunch_upgrade.phase,tuple(screen_lines(env)))
   if ui_key!=last_ui and (policy.thunderpunch_supply.active or policy.thunderpunch_upgrade.enabled):
    last_ui=ui_key;ui_trace.append(dict(action=env.steps,map=s['map_name'],position=[s['x'],s['y']],tm=env.read('wTMsHMs',57)[40],moves=env.read('wPartyMon1Moves',4),cursor=env.read('wMenuCursorY'),curitem=env.read('wCurItem'),script=env.read('wScriptMode'),helper=policy.telemetry(),screen=screen_lines(env)))
   if env.steps%256==0:print(json.dumps(dict(step=env.steps,map=s['map_name'],pos=[s['x'],s['y']],subgoal=policy.teacher.subgoal,telemetry=policy.telemetry())),flush=True)
   if (policy.waterfall_carrier.complete and policy.waterfall_carrier.compatible_slot) or (policy.teacher.subgoal=='waterfall_carrier_prerequisite_staging') or (stopmap=='one_attempt' and (s['map_name']=='LANCES_ROOM' or env.metrics()['battles_lost']>0)) or (stopmap=='supply_done' and (policy.thunderpunch_supply.completed or policy.thunderpunch_supply.failure)) or (stopmap=='upgrade_done' and (policy.thunderpunch_upgrade.complete or policy.thunderpunch_upgrade.failure)) or (stopmap and s['map_name']==stopmap) or (raw['hall_count']>initial_raw['hall_count'] and raw['hall_status'] and s['map_name']=='HALL_OF_FAME') or done or truncated:break
  video.add(env,force=True);media=video.close()
  with (folder/'end.state').open('wb') as f:env.pyboy.save_state(f)
  result=dict(initial=initial,**env.metrics(),**media,flags=flags,milestones=milestones,actions=dict(actions),policy_actions=dict(policy.counts),policy_diagnostics=policy.telemetry(),hall_count_initial=initial_raw['hall_count'],hall_count=raw['hall_count'],hall_status=raw['hall_status'],observed_league_events=observed,advanced_hall_induction=bool(raw['hall_count']>initial_raw['hall_count'] and raw['hall_status'] and s['map_name']=='HALL_OF_FAME'),canonical=False,full_game_success=False)
  write_json(folder/'evaluation.json',result);write_json(folder/'waterfall_trace.json',trace);write_json(folder/'battle_identity_trace.json',battles);write_json(folder/'ui_trace.json',ui_trace)
  with (folder/'notes.txt').open('a',encoding='utf-8') as f:f.write(json.dumps(result,indent=2))
  print('DIAGNOSTIC',folder,flush=True)
 finally:env.close()
