from pathlib import Path
import json,time,sys
from collections import Counter
from policy_lab.common import HOME,write_json,append_event
from policy_lab.worker import TrialVideo
from policy_lab.policies import SearchPolicy,BASE_PARAMS,search_battle_info
from policy_lab.navigation import event_set,occupied_tiles
from v2.locking import ExperimentLock
from v3.combat import CombatGoldEnv
from policy_lab.objectives import _read_state

state=Path(sys.argv[1]).resolve();seed=int(sys.argv[2]) if len(sys.argv)>2 else 97701
budget=int(sys.argv[3]) if len(sys.argv)>3 else 8192
folder=HOME/'diagnostics'/('rising_'+time.strftime('%Y%m%d_%H%M%S'));folder.mkdir(parents=True)
flags_names=['EVENT_GOT_HM07_WATERFALL','EVENT_BEAT_CLAIR','EVENT_DRAGONS_DEN_B1F_DRAGON_FANG']+[f'EVENT_BOULDER_IN_ICE_PATH_{i}' for i in range(1,5)]+[f'EVENT_BOULDER_IN_BLACKTHORN_GYM_{i}' for i in range(1,4)]
note=f"""FIELD-PROOF TRACE from actual earned Dragon Den entry; advanced-state observation only. Raw per-action source/runtime collision, loaded whirlpool block and field-move possession logged in field_trace.json; no canonical proof override. EARNED SEVEN-BADGE continuation diagnostic from {state}. Not a fresh game or League completion. Source-derived ordinary-button return to Mahogany, Route44, Ice Path slides and actual Strength boulders, actual HM07, Blackthorn gym, Clair and Gold Dragon Fang sequence. These puzzles are newly implemented and require validation. Actual key inventory and flags logged; rival flag alone is not victory. No RAM writes. All obtained items/events/moves/badge masks recorded separately. Every variant preserves MP4+notes+evaluation+endstate. Budget{budget}; stop at requested target or actual Rising Badge.
"""
(folder/'notes.txt').write_text(note,encoding='utf-8')
with ExperimentLock():
 env=CombatGoldEnv(dict(start_states=[str(state)],episode_steps=budget+1,target='hall_of_fame'),evaluation=True);video=TrialVideo(folder,'ICE / CLAIR | earned Radio rescue | hybrid')
 try:
  obs,_=env.reset(seed=seed);initial=env.metrics();initial['party_pp']=[env.read(f'wPartyMon{i+1}PP',4) for i in range(env.state['party'])];policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,seed)
  video.add(env,force=True);milestones=[];last=None;actions=Counter();field_trace=[]
  for _ in range(budget):
   if env.state['map_name']=='DRAGONS_DEN_B1F':
    sample=_read_state(env)
    field_trace.append(dict(action=env.steps,action_frames=env.action_frames,held_frames=8,**{k:sample[k] for k in ('map','battle','position','player_state','tile_collision','source_tile_collision','nearby_whirlpools','whirlpool_party_slots','waterfall_party_slots','hm07_quantity','dragon_fang_quantity','items_layout_valid','johto_mask')}))
   action=policy.action(env,obs);actions[action]+=1;obs,_,done,truncated,_=env.step(action);video.add(env)
   s=env.state;flags={n:event_set(env,n) for n in flags_names};key=(s['map_name'],s['badges'],tuple(flags.values()),tuple(env.read('wPartyMon3Moves',4)))
   if key!=last:
    last=key;record=dict(party_pp=[env.read(f'wPartyMon{i+1}PP',4) for i in range(s['party'])],keys=env.read('wKeyItems',26)[:env.read('wNumKeyItems')],action=env.steps,map=s['map_name'],x=s['x'],y=s['y'],badges=s['badges'],hp=s['hp'],levels=s['levels'],flags=flags,mask=env.read('wJohtoBadges'),moves=[env.read(f'wPartyMon{n+1}Moves',4) for n in range(s['party'])]);milestones.append(record);video.add(env,force=True)
    with (folder/f'milestone_{env.steps}.state').open('wb') as f:env.pyboy.save_state(f)
    print(json.dumps(record),flush=True) if len(milestones)<70 else None
   if env.read('wPutativeTMHMMove')==129 and any(m in env.read('wPartyMon1Moves',4) for m in (52,172,53)) and 'SWIFT' in ' '.join(policy.teacher.screen_lines(env)) and not (folder/'pre_swift.state').exists():
    with (folder/'pre_swift.state').open('wb') as f:env.pyboy.save_state(f)
    print('PRE_SWIFT',env.steps,flush=True)
   if env.steps%1024==0:print(json.dumps(dict(step=env.steps,map=s['map_name'],pos=[s['x'],s['y']],hp=s['hp'],level=s['levels'],battle=s['battle'],subgoal=policy.teacher.subgoal,heal=policy.healing,telemetry=policy.telemetry(),occupied=sorted(occupied_tiles(env)))),flush=True)
   if (len(sys.argv)>4 and flags.get(sys.argv[4])) or (bool(env.read('wJohtoBadges')&128)) or done or truncated:break
  video.add(env,force=True);media=video.close()
  with (folder/'end.state').open('wb') as f:env.pyboy.save_state(f)
  result=dict(initial=initial,**env.metrics(),**media,flags=flags,milestones=milestones,badge_gained=s['badges']>initial['badges'],policy_actions=dict(policy.counts),actions=dict(actions),full_game_success=False,badge_mask=env.read('wJohtoBadges'),party_moves=[env.read(f'wPartyMon{n+1}Moves',4) for n in range(s['party'])],subgoal=policy.teacher.subgoal,policy_diagnostics=policy.telemetry(),occupied=sorted(occupied_tiles(env)))
  write_json(folder/'evaluation.json',result)
  write_json(folder/'field_trace.json',field_trace)
  with (folder/'notes.txt').open('a',encoding='utf-8') as f:f.write(json.dumps(result,indent=2))
  append_event(HOME/'sessions/20261105_070737_b752e6','rising_diagnostic',dict(folder=str(folder),steps=result['steps'],badges=s['badges'],wins=result['battles_won'],losses=result['battles_lost'],flags=flags,limitation='Saved-state continuation only.'))
  print('DIAGNOSTIC',folder,flush=True)
 finally:env.close()
