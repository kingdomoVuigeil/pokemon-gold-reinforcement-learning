import sys,time,json
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
import numpy as np,torch
from stable_baselines3 import PPO
from dashboard.runtime import ROOT,JOBS,read,write
from v2.model import policy_observation
from v3.combat import CombatGoldEnv,battle_info
from v2.common import Video,notes,sha256
from v2.locking import ExperimentLock

def main():
    with ExperimentLock():
        folder=ROOT/'campaigns/20261102_combat_recovery/resource_trace_dialogue';folder.mkdir(exist_ok=True)
        prior=read(JOBS/'20261102_210711_aede76/resource_regression/evaluation.json')
        case=prior['games'][0]['case'];frozen=read(JOBS/'20261102_203450_9f7d10/selection_frozen.json')
        combat_path=JOBS/'20261102_211844_66008e/combat_training/model.zip'
        torch.set_num_threads(2);early=PPO.load(frozen['model'],device='cuda');combat=PPO.load(combat_path,device='cuda')
        env=CombatGoldEnv({'start_states':[case['state']],'episode_steps':9000,'target':'egg_delivery'},evaluation=True)
        notes(folder,'POLICY-ONLY DIAGNOSTIC of the previously inspected empty-PP regression. Replay neural actions from the same opening save, stopping after an empty-PP menu loop. No teacher/intervention and no game RAM edits. The saved failure state and observations are diagnostic-only and must not enter training. This is not a full quest assessment.')
        video=Video(folder,'NEURAL POLICY DIAGNOSTIC');history=[];empty=0
        try:
            obs,_=env.reset(seed=case['seed'])
            for step in range(8192):
                model=combat if env.state['battle'] else early
                action=int(model.predict(policy_observation(model,obs),deterministic=True)[0])
                b=battle_info(env);x=obs['combat'].copy()
                history.append(dict(step=step,action=action,combat=x.tolist(),info=b));history=history[-15:]
                empty=empty+1 if env.state['battle']==1 and not b['main'] and not b['moves'] and not x[50:54].any() and action!=4 else 0
                if empty>=12:
                    with torch.no_grad():probs=combat.policy.get_distribution(combat.policy.obs_to_tensor({'combat':x})[0]).distribution.probs.cpu().numpy().tolist()
                    write(folder/'diagnosis.json',dict(case=case,model=str(combat_path),model_sha256=sha256(combat_path),history=history,probabilities=probs,metrics=env.metrics()))
                    with (folder/'failure_diagnostic_only.state').open('wb') as f:env.pyboy.save_state(f)
                    video.add(env,'Stopped for read-only diagnosis',force=True);print(json.dumps(dict(step=step,info=b,probs=probs,combat=x.tolist())));break
                obs,*_=env.step(action);video.add(env,f'Action {step+1}: {action}')
            else:raise RuntimeError('No resource loop reproduced')
        finally:
            write(folder/'video.json',video.close());env.close()

if __name__=='__main__':main()
