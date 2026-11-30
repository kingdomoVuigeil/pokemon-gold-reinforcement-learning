from pathlib import Path
import json,time,sys
from policy_lab.common import HOME,write_json,append_event
from policy_lab.worker import TrialVideo
from policy_lab.policies import SearchPolicy,BASE_PARAMS
from policy_lab.surf_acquisition import party_surf,ball_inventory,screen_lines
from policy_lab.objectives import ObjectiveTracker
from v2.locking import ExperimentLock
from v3.combat import CombatGoldEnv

source=Path(sys.argv[1]).resolve();seed=int(sys.argv[2]) if len(sys.argv)>2 else 98201
root=HOME/'diagnostics'/('surf_bootstrap_'+time.strftime('%Y%m%d_%H%M%S'));root.mkdir(parents=True)
note=f'''Earned GoodRod/HM03/FogBadge continuation from {source}. Not canonical fresh-start or full-game success. Ordinary buttons/read-onlyRAM. Candidate route exits rod house, reaches Olivine shore, uses Good Rod, captures supported fish with actual balls, teaches HM03 through visible menus, then attempts real water travel. Stop on helper failure or two distinct water coordinates; cap4096actions. HM possession is not learned Surf.\n'''
(root/'notes.txt').write_text(note,encoding='utf-8')
with ExperimentLock():
 env=CombatGoldEnv(dict(start_states=[str(source)],episode_steps=4097,target='hall_of_fame'),evaluation=True);video=TrialVideo(root,'SURF BOOTSTRAP | earned rod state | hybrid')
 try:
  obs,_=env.reset(seed=seed);initial=env.metrics();tracker=ObjectiveTracker(env,strict_start=False)
  policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,seed);video.add(env,force=True)
  initial_inventory=ball_inventory(env);milestones=[];trace=[];last=None;water=[]
  print('INITIAL',json.dumps(dict(balls=initial_inventory,species=env.read('wPartySpecies',6),money=env.read('wMoney',3))),flush=True)
  for i in range(4096):
   action=policy.action(env,obs)
   if i<50:trace.append(dict(step=i,action=action,phase=policy.surf_acquisition.phase,text=screen_lines(env),curitem=env.read('wCurItem'),pocket=env.read('wCurPocket')))
   obs,_,done,truncated,_=env.step(action);objective=tracker.update(env);video.add(env)
   s=env.state;learned,candidate=party_surf(env);acq=policy.surf_acquisition
   key=(s['map_name'],s['party'],learned,acq.phase,s['battle'])
   if key!=last:
    last=key;record=dict(action=env.steps,map=s['map_name'],pos=[s['x'],s['y']],party=s['party'],species=env.read('wPartySpecies',6),surf_slot=learned,phase=acq.phase,balls=ball_inventory(env),helper_failure=acq.failure);milestones.append(record)
    if learned or s['party']>initial['party']:video.add(env,force=True)
    if len(milestones)<30:print(json.dumps(record),flush=True)
   if learned and s['map_name']=='OLIVINE_CITY' and s['y']>=24 and not s['battle'] and objective.get('surf_status',{}).get('water_tile') and env.read('wPlayerState') in (4,8):
    p=[s['map_name'],s['x'],s['y']]
    if not water or p!=water[-1]['position']:water.append(dict(action=env.steps,position=p,player_state=env.read('wPlayerState'),collision=env.read('wPlayerTileCollision'),surf_slot=learned));video.add(env,force=True)
   if len(water)>=2 or (acq.failure and not acq.needs_balls) or policy.ball_supply.failure or done or truncated:break
  video.add(env,force=True);media=video.close()
  with (root/'end.state').open('wb') as f:env.pyboy.save_state(f)
  result=dict(initial=initial,**env.metrics(),**media,initial_balls=initial_inventory,final_balls=ball_inventory(env),milestones=milestones,trace=trace,surf_slot=party_surf(env)[0],party_species=env.read('wPartySpecies',6),party_moves=[env.read(f'wPartyMon{n+1}Moves',4) for n in range(env.read('wPartyCount'))],water_observations=water,advanced_state_surf_traversal=len(water)>=2,canonical_objective=objective,phase=acq.phase,failure=acq.failure,casts=acq.casts,balls_used=acq.total_ball_uses,ball_supply=dict(phase=policy.ball_supply.phase,bought=policy.ball_supply.bought,failure=policy.ball_supply.failure,before_money=policy.ball_supply.before_money,final_money=int.from_bytes(bytes(env.read('wMoney',3)),'big')),full_game_success=False)
  write_json(root/'evaluation.json',result)
  with (root/'notes.txt').open('a',encoding='utf-8') as f:f.write(json.dumps(result,indent=2))
  append_event(HOME/'sessions/20261105_025136_65019f','surf_bootstrap_diagnostic',dict(folder=str(root),surf_slot=result['surf_slot'],water_proof=water,failure=acq.failure,limitation='Advanced saved-state demonstration, not canonical objective success.'))
  print('DIAGNOSTIC',root,json.dumps(dict(steps=env.steps,surf_slot=result['surf_slot'],water=water,failure=acq.failure,phase=acq.phase)),flush=True)
 finally:env.close()
