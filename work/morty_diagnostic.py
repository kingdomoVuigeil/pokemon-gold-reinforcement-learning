from pathlib import Path
import json,time,sys
from collections import Counter
from policy_lab.common import HOME,write_json,append_event
from policy_lab.worker import TrialVideo
from policy_lab.policies import SearchPolicy,BASE_PARAMS,search_battle_info
from policy_lab.navigation import event_set,occupied_tiles
from v2.locking import ExperimentLock
from v3.combat import CombatGoldEnv

state=Path(sys.argv[1]).resolve();seed=int(sys.argv[2]) if len(sys.argv)>2 else 97701
budget=int(sys.argv[3]) if len(sys.argv)>3 else 8192
folder=HOME/'diagnostics'/('morty_'+time.strftime('%Y%m%d_%H%M%S'));folder.mkdir(parents=True)
flags_names=['EVENT_BEAT_KIMONO_GIRL_'+n for n in ('NAOKO','SAYO','ZUKI','KUNI','MIKI')]+['EVENT_GOT_HM03_SURF','EVENT_BEAT_MORTY','EVENT_GOT_TM30_SHADOW_BALL','EVENT_GOT_GOOD_ROD']
note=f'''EARNED ECRUTEAK continuation diagnostic. Source: {state}
Not fresh-start, neural-only or full-game completion. Scripted ordinary-button route through five Kimono wins/HM03, Morty with invisible self-warp floors avoided, then Olivine/free Good Rod. HM possession is not Surf ability; no compatible creature or water movement claim. Includes ordinary Center healing/read-only resources, no RAM writes. Preserve previous routes, GymRecovery/Disable guards and baseline. Budget{budget}; stop at actual Good Rod receipt. Retain all intervening real story/badge states. Every variant retains video, objective metrics and end state.
'''
(folder/'notes.txt').write_text(note,encoding='utf-8')
with ExperimentLock():
 env=CombatGoldEnv(dict(start_states=[str(state)],episode_steps=budget+1,target='hall_of_fame'),evaluation=True);video=TrialVideo(folder,'MORTY ROUTE | earned Ecruteak | scripted')
 try:
  obs,_=env.reset(seed=seed);initial=env.metrics();policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,seed)
  video.add(env,force=True);milestones=[];last=None;actions=Counter()
  for _ in range(budget):
   action=policy.action(env,obs);actions[action]+=1;obs,_,done,truncated,_=env.step(action);video.add(env)
   s=env.state;flags={n:event_set(env,n) for n in flags_names};key=(s['map_name'],s['badges'],tuple(flags.values()))
   if key!=last:
    last=key;record=dict(action=env.steps,map=s['map_name'],x=s['x'],y=s['y'],badges=s['badges'],hp=s['hp'],levels=s['levels'],flags=flags);milestones.append(record);video.add(env,force=True)
    with (folder/f'milestone_{env.steps}.state').open('wb') as f:env.pyboy.save_state(f)
    print(json.dumps(record),flush=True)
   if env.steps%1024==0:print(json.dumps(dict(step=env.steps,map=s['map_name'],pos=[s['x'],s['y']],hp=s['hp'],level=s['levels'],battle=s['battle'],subgoal=policy.teacher.subgoal,heal=policy.healing,occupied=sorted(occupied_tiles(env)))),flush=True)
   if flags['EVENT_GOT_GOOD_ROD'] or done or truncated:break
  video.add(env,force=True);media=video.close()
  with (folder/'end.state').open('wb') as f:env.pyboy.save_state(f)
  result=dict(initial=initial,**env.metrics(),**media,flags=flags,milestones=milestones,badge_gained=s['badges']>initial['badges'],policy_actions=dict(policy.counts),actions=dict(actions),full_game_success=False,subgoal=policy.teacher.subgoal,occupied=sorted(occupied_tiles(env)))
  write_json(folder/'evaluation.json',result)
  with (folder/'notes.txt').open('a',encoding='utf-8') as f:f.write(json.dumps(result,indent=2))
  append_event(HOME/'sessions/20261105_015853_076b6d','morty_olivine_diagnostic',dict(folder=str(folder),steps=result['steps'],badges=s['badges'],wins=result['battles_won'],losses=result['battles_lost'],flags=flags,limitation='Saved-state continuation only.'))
  print('DIAGNOSTIC',folder,flush=True)
 finally:env.close()
