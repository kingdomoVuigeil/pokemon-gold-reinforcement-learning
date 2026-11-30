from pathlib import Path
import json,time,sys
from collections import Counter
from policy_lab.common import HOME,write_json,append_event
from policy_lab.worker import TrialVideo
from policy_lab.policies import SearchPolicy,BASE_PARAMS,search_battle_info
from policy_lab.navigation import event_set,occupied_tiles
from v2.locking import ExperimentLock
from v3.combat import CombatGoldEnv

if len(sys.argv)>4 and sys.argv[4]=='old':
 import importlib.util
 old=Path('campaigns/20261104_policy_search/hourly_reviews/20261105_073654_review08/source_before/policy_lab/waterfall_carrier.py')
 spec=importlib.util.spec_from_file_location('policy_lab.waterfall_carrier',old);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);sys.modules['policy_lab.waterfall_carrier']=mod
state=Path(sys.argv[1]).resolve();seed=int(sys.argv[2]) if len(sys.argv)>2 else 97701
budget=int(sys.argv[3]) if len(sys.argv)>3 else 8192
folder=HOME/'diagnostics'/('carrier_review08_'+time.strftime('%Y%m%d_%H%M%S'));folder.mkdir(parents=True)
flags_names=['EVENT_BEAT_ROCKET_EXECUTIVEM_3','EVENT_USED_BASEMENT_KEY','EVENT_RIVAL_GOLDENROD_UNDERGROUND','EVENT_SWITCH_3','EVENT_SWITCH_2','EVENT_SWITCH_1','EVENT_RECEIVED_CARD_KEY','EVENT_USED_THE_CARD_KEY_IN_THE_RADIO_TOWER','EVENT_BEAT_ROCKET_EXECUTIVEM_1','EVENT_CLEARED_RADIO_TOWER','EVENT_TEAM_ROCKET_DISBANDED']
note=f"""CARRIER MATCHED DIAGNOSTIC: variant {sys.argv[4] if len(sys.argv)>4 else "new"}; old uses exact frozen review07 carrier, new uses bounded Krabby weakening. Identical earned seven-badge source and fixed seed; finite original budgets and five-ball shop unchanged. EARNED SEVEN-BADGE continuation diagnostic from {state}. Not a fresh game or League completion. Source-derived ordinary-button Goldenrod return, RadioTower fake director/BasementKey, underground selfwarp/rival/switches, real Director/CardKey, final rescue. Actual key inventory and flags logged; rival flag alone is not victory. No RAM writes. All obtained items/events/moves/badge masks recorded separately. Every variant preserves MP4+notes+evaluation+endstate. Budget{budget}; stop at requested target or actual RadioTower rescue and final dialogue.
"""
(folder/'notes.txt').write_text(note,encoding='utf-8')
with ExperimentLock():
 env=CombatGoldEnv(dict(start_states=[str(state)],episode_steps=budget+1,target='hall_of_fame'),evaluation=True);video=TrialVideo(folder,'CARRIER A/B | earned seven badges | hybrid')
 try:
  obs,_=env.reset(seed=seed);initial=env.metrics();initial['party_pp']=[env.read(f'wPartyMon{i+1}PP',4) for i in range(env.state['party'])];policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,seed)
  video.add(env,force=True);milestones=[];last=None;actions=Counter()
  for _ in range(budget):
   action=policy.action(env,obs);actions[action]+=1;obs,_,done,truncated,_=env.step(action);video.add(env)
   s=env.state;flags={n:event_set(env,n) for n in flags_names};key=(s['map_name'],s['badges'],tuple(flags.values()),tuple(env.read('wPartyMon3Moves',4)))
   if key!=last:
    last=key;record=dict(party_pp=[env.read(f'wPartyMon{i+1}PP',4) for i in range(s['party'])],keys=env.read('wKeyItems',26)[:env.read('wNumKeyItems')],action=env.steps,map=s['map_name'],x=s['x'],y=s['y'],badges=s['badges'],hp=s['hp'],levels=s['levels'],flags=flags,mask=env.read('wJohtoBadges'),moves=[env.read(f'wPartyMon{n+1}Moves',4) for n in range(s['party'])]);milestones.append(record);video.add(env,force=True)
    with (folder/f'milestone_{env.steps}.state').open('wb') as f:env.pyboy.save_state(f)
    print(json.dumps(record),flush=True)
   if env.read('wPutativeTMHMMove')==129 and any(m in env.read('wPartyMon1Moves',4) for m in (52,172,53)) and 'SWIFT' in ' '.join(policy.teacher.screen_lines(env)) and not (folder/'pre_swift.state').exists():
    with (folder/'pre_swift.state').open('wb') as f:env.pyboy.save_state(f)
    print('PRE_SWIFT',env.steps,flush=True)
   if env.steps%1024==0:print(json.dumps(dict(step=env.steps,map=s['map_name'],pos=[s['x'],s['y']],hp=s['hp'],level=s['levels'],battle=s['battle'],subgoal=policy.teacher.subgoal,heal=policy.healing,occupied=sorted(occupied_tiles(env)))),flush=True)
   if policy.waterfall_carrier.enabled and not s['battle'] and ((policy.waterfall_carrier.complete and s['map_name']=='ECRUTEAK_CITY') or (policy.waterfall_carrier.failure and (policy.carrier_resupplied or policy.ecruteak_supply.failure) and not policy.ecruteak_supply.active)):break
  video.add(env,force=True);media=video.close()
  with (folder/'end.state').open('wb') as f:env.pyboy.save_state(f)
  result=dict(initial=initial,**env.metrics(),**media,flags=flags,milestones=milestones,badge_gained=s['badges']>initial['badges'],policy_actions=dict(policy.counts),actions=dict(actions),full_game_success=False,badge_mask=env.read('wJohtoBadges'),party_moves=[env.read(f'wPartyMon{n+1}Moves',4) for n in range(s['party'])],subgoal=policy.teacher.subgoal,policy_diagnostics=policy.telemetry(),occupied=sorted(occupied_tiles(env)))
  write_json(folder/'evaluation.json',result)
  with (folder/'notes.txt').open('a',encoding='utf-8') as f:f.write(json.dumps(result,indent=2))
  append_event(HOME/'sessions/20261105_070737_b752e6','carrier_review08_diagnostic',dict(folder=str(folder),steps=result['steps'],badges=s['badges'],wins=result['battles_won'],losses=result['battles_lost'],flags=flags,limitation='Saved-state continuation only.'))
  print('DIAGNOSTIC',folder,flush=True)
 finally:env.close()
