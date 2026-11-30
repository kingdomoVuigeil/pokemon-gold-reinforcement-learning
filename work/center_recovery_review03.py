from pathlib import Path
import json,time
from policy_lab.common import HOME,write_json
from policy_lab.worker import TrialVideo
from policy_lab.policies import SearchPolicy,BASE_PARAMS
from policy_lab.navigation import live_path
from v2.locking import ExperimentLock
from v3.combat import CombatGoldEnv

root=HOME/'diagnostics'/('center_recovery_'+time.strftime('%Y%m%d_%H%M%S'));root.mkdir(parents=True)
state=HOME/'sessions/20261105_015853_076b6d/lanes/hybrid/generation_0001/run_01/attempt_01/end.state'
note=f'Earned Goldenrod save: {state}. Intentionally walk to upstairs using ordinary buttons only, then hand control to the labelled search policy to verify real upstairs recovery. Not a fresh-start or League evaluation. No memory writes. Cap512actions.\n'
(root/'notes.txt').write_text(note,encoding='utf-8')
with ExperimentLock():
 env=CombatGoldEnv(dict(start_states=[str(state)],episode_steps=513,target='hall_of_fame'),evaluation=True);video=TrialVideo(root,'CENTER RECOVERY | ordinary setup + policy')
 try:
  obs,_=env.reset(seed=97901);policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,97901);upstairs=None;returned=None;video.add(env,force=True)
  for _ in range(512):
   if env.state['map_name']=='POKECENTER_2F' and upstairs is None:upstairs=env.steps;video.add(env,force=True)
   if upstairs is None:action=5 if env.read('wScriptMode') else live_path(env,((0,7),),1)
   else:action=policy.action(env,obs)
   obs,_,done,truncated,_=env.step(5 if action is None else action);video.add(env)
   if upstairs is not None and env.state['map_name']=='GOLDENROD_POKECENTER_1F':returned=env.steps;break
  video.add(env,force=True);media=video.close()
  with (root/'end.state').open('wb') as f:env.pyboy.save_state(f)
  result=dict(**env.metrics(),**media,upstairs_at=upstairs,returned_at=returned,full_game_success=False)
  write_json(root/'evaluation.json',result)
  with (root/'notes.txt').open('a',encoding='utf-8') as f:f.write(json.dumps(result,indent=2))
  print(json.dumps(dict(folder=str(root),upstairs=upstairs,returned=returned,map=env.state['map_name'])))
 finally:env.close()
