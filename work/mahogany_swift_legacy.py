from pathlib import Path
import json,time,sys
from collections import Counter
from policy_lab.common import HOME,write_json,append_event
from policy_lab.worker import TrialVideo
from policy_lab.policies import SearchPolicy,BASE_PARAMS,search_battle_info
from policy_lab.navigation import event_set,occupied_tiles
from v2.locking import ExperimentLock
from v3.combat import CombatGoldEnv

import policy_lab.levelup_guard as guard
guard.preserve_fire_action=lambda env:None
state=Path(sys.argv[1]).resolve();seed=int(sys.argv[2]) if len(sys.argv)>2 else 97701
budget=int(sys.argv[3]) if len(sys.argv)>3 else 8192
folder=HOME/'diagnostics'/('swift_legacy_'+time.strftime('%Y%m%d_%H%M%S'));folder.mkdir(parents=True)
flags_names=['EVENT_LAKE_OF_RAGE_RED_GYARADOS','EVENT_DECIDED_TO_HELP_LANCE','EVENT_UNCOVERED_STAIRCASE_IN_MAHOGANY_MART','EVENT_TURNED_OFF_SECURITY_CAMERAS','EVENT_LEARNED_SLOWPOKETAIL','EVENT_LEARNED_RATICATE_TAIL','EVENT_OPENED_DOOR_TO_GIOVANNIS_OFFICE','EVENT_LEARNED_HAIL_GIOVANNI','EVENT_OPENED_DOOR_TO_ROCKET_HIDEOUT_TRANSMITTER','EVENT_BEAT_ROCKET_EXECUTIVEF_2','EVENT_TEAM_ROCKET_BASE_B2F_ELECTRODE_1','EVENT_TEAM_ROCKET_BASE_B2F_ELECTRODE_2','EVENT_TEAM_ROCKET_BASE_B2F_ELECTRODE_3','EVENT_CLEARED_ROCKET_HIDEOUT','EVENT_GOT_HM06_WHIRLPOOL','EVENT_BEAT_PRYCE']
note=f"""EARNED SIX-BADGE continuation diagnostic from {state}. Not a fresh game or League completion. Source-derived ordinary-button Lake/Lance/Hideout passwords, Electrode battles and Pryce sliding puzzle. Optional bounded Gyarados capture when helper integrated; no mandatory-battle fleeing. No RAM writes. Matched old comparator: Swift preservation guard disabled; all other controls identical. All obtained items/events/moves/badge masks recorded separately. Every variant preserves MP4+notes+evaluation+endstate. Budget{budget}; stop at requested target or Glacier badge.
"""
(folder/'notes.txt').write_text(note,encoding='utf-8')
with ExperimentLock():
 env=CombatGoldEnv(dict(start_states=[str(state)],episode_steps=budget+1,target='hall_of_fame'),evaluation=True);video=TrialVideo(folder,'MAHOGANY ROUTE | earned six badges | hybrid')
 try:
  obs,_=env.reset(seed=seed);initial=env.metrics();policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,seed)
  video.add(env,force=True);milestones=[];last=None;actions=Counter()
  for _ in range(budget):
   action=policy.action(env,obs);actions[action]+=1;obs,_,done,truncated,_=env.step(action);video.add(env)
   s=env.state;flags={n:event_set(env,n) for n in flags_names};key=(s['map_name'],s['badges'],tuple(flags.values()),tuple(env.read('wPartyMon3Moves',4)))
   if key!=last:
    last=key;record=dict(action=env.steps,map=s['map_name'],x=s['x'],y=s['y'],badges=s['badges'],hp=s['hp'],levels=s['levels'],flags=flags,mask=env.read('wJohtoBadges'),moves=[env.read(f'wPartyMon{n+1}Moves',4) for n in range(s['party'])]);milestones.append(record);video.add(env,force=True)
    with (folder/f'milestone_{env.steps}.state').open('wb') as f:env.pyboy.save_state(f)
    print(json.dumps(record),flush=True)
   if env.read('wPutativeTMHMMove')==129 and any(m in env.read('wPartyMon1Moves',4) for m in (52,172,53)) and 'SWIFT' in ' '.join(policy.teacher.screen_lines(env)) and not (folder/'pre_swift.state').exists():
    with (folder/'pre_swift.state').open('wb') as f:env.pyboy.save_state(f)
    print('PRE_SWIFT',env.steps,flush=True)
   if env.steps%1024==0:print(json.dumps(dict(step=env.steps,map=s['map_name'],pos=[s['x'],s['y']],hp=s['hp'],level=s['levels'],battle=s['battle'],subgoal=policy.teacher.subgoal,heal=policy.healing,occupied=sorted(occupied_tiles(env)))),flush=True)
   if (len(sys.argv)>4 and flags.get(sys.argv[4])) or (env.read('wJohtoBadges')&0x40) or done or truncated:break
  video.add(env,force=True);media=video.close()
  with (folder/'end.state').open('wb') as f:env.pyboy.save_state(f)
  result=dict(initial=initial,**env.metrics(),**media,flags=flags,milestones=milestones,badge_gained=s['badges']>initial['badges'],policy_actions=dict(policy.counts),actions=dict(actions),full_game_success=False,badge_mask=env.read('wJohtoBadges'),party_moves=[env.read(f'wPartyMon{n+1}Moves',4) for n in range(s['party'])],subgoal=policy.teacher.subgoal,occupied=sorted(occupied_tiles(env)))
  write_json(folder/'evaluation.json',result)
  with (folder/'notes.txt').open('a',encoding='utf-8') as f:f.write(json.dumps(result,indent=2))
  append_event(HOME/'sessions/20261105_050805_c7c490','mahogany_diagnostic',dict(folder=str(folder),steps=result['steps'],badges=s['badges'],wins=result['battles_won'],losses=result['battles_lost'],flags=flags,limitation='Saved-state continuation only.'))
  print('DIAGNOSTIC',folder,flush=True)
 finally:env.close()
