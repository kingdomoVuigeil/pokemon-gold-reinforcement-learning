"""Disjoint assessment manifests and recorded teacher/learner corrections."""
import argparse,json,time,io,hashlib
from pathlib import Path
import numpy as np
import torch
from stable_baselines3 import PPO
from gold_env import ROOT
from v2.environment import ContextGoldEnv,achieved
from v2.teacher import EarlyTeacher
from v2.common import CAMPAIGN,Video,notes,write_json,sha256,stop_requested

def prepare_manifest(name='test',seed_base=30000,campaign=None,excluded_hashes=None):
    campaign=Path(campaign or CAMPAIGN)
    target=campaign/f'{name}_manifest.json'
    if target.exists(): return json.loads(target.read_text())
    folder=campaign/f'{name}_preparation';folder.mkdir(parents=True,exist_ok=True)
    notes(folder,'TEST START PREPARATION, not policy evaluation. Each save is reached from canonical New Bark with ordinary movement buttons, zero Pokemon/badges. Seeds 30000+ and 40000+ are reserved for assessments, excluded from all teacher/DAgger training. Each batch has 20 starts, evaluated once per action-selection mode. The complete MP4 records preparation, not learned success.')
    env=ContextGoldEnv({'episode_steps':500,'stuck_reset_steps':500},evaluation=True)
    video=Video(folder,'TEST START PREPARATION - NOT AGENT')
    manifest={'version':3,'horizon':8192,'batches':[],'modes':['deterministic','sampled'],
              'required_success_rate_per_mode':0.9,'required_batches':2,'count_per_mode':20}
    seen=set(excluded_hashes or []);manifest['excluded_prior_save_hashes']=len(seen)
    try:
        for batch in range(2):
            cases=[]
            for i in range(20):
                seed=seed_base+10000*batch+i;obs,_=env.reset(seed=seed)
                rng=np.random.default_rng(seed);buttons=[]
                # Both batches include canonical and near-lab starts, plus
                # independently randomized positions before any story milestone.
                teacher=EarlyTeacher()
                n=0 if i==0 else 2+i%10 if i<10 else 8+i
                for j in range(n):
                    if env.state['map_name']!='NEW_BARK_TOWN':break
                    a=teacher.action(env) if i<10 else int(rng.integers(4))
                    obs,*_=env.step(a);buttons.append(a)
                    video.add(env,f'Batch {batch+1} case {i+1} preparation')
                assert not env.state['party'] and not env.state['badges'] and not env.state['story'].any()
                # Different preparation seeds can still produce byte-identical
                # emulator saves. Advance ordinary idle frames until distinct;
                # never edit or replace an already-frozen assessment manifest.
                idle_frames=0
                while True:
                    buffer=io.BytesIO();env.pyboy.save_state(buffer);payload=buffer.getvalue()
                    fingerprint=hashlib.sha256(payload).hexdigest()
                    if fingerprint not in seen:break
                    env.pyboy.tick(1,True);idle_frames+=1
                    if idle_frames>256:raise RuntimeError('Unable to prepare distinct assessment saves')
                seen.add(fingerprint);env.state=env.game_state()
                case_id=('' if name=='test' else name+'_')+f'b{batch+1}_{i:02d}'
                rel=f'v2_test/{case_id}.state';path=ROOT/'assets'/rel
                path.parent.mkdir(parents=True,exist_ok=True)
                if path.exists():raise FileExistsError(path)
                path.write_bytes(payload)
                cases.append(dict(id=case_id,state=rel,seed=seed,sha256=sha256(path),
                                  map=env.state['map_name'],x=env.state['x'],y=env.state['y'],preparation_buttons=buttons,
                                  uniqueness_idle_frames=idle_frames))
                video.add(env,f'Batch {batch+1} case {i+1} saved',force=True)
            manifest['batches'].append(cases)
    finally:
        meta=video.close();env.close()
    write_json(folder/'video.json',meta);write_json(target,manifest)
    return manifest

def collect(folder, *, seeds, learner=None,beta=1.0,horizon=6000,perturb=0.0,start_states=None,target='egg_exit',menu_perturb=0.):
    folder=Path(folder)
    if (folder/'dataset.npz').exists():raise FileExistsError(folder)
    notes(folder,f'TRAINING DATA ONLY. Corrective labels from a static-map teacher on states actually visited by the learner. Learner={learner}; teacher execution probability={beta}; movement perturbation={perturb}; seeds={seeds}. The teacher never acts in policy evaluation. Includes failed trajectories with per-episode outcomes; labels can be imperfect. No RAM progress/health/position edits. Prior datasets remain in rehearsal.')
    torch.set_num_threads(2)
    model=PPO.load(learner,device='cuda') if learner else None
    rows={};actions=[];episodes=[];curriculum=[]
    env=ContextGoldEnv({'episode_steps':horizon,'stuck_reset_steps':horizon,'target':target,'start_states':start_states or ['new_bark.state']})
    video=Video(folder,'TRAINING TEACHER / LEARNER MIX')
    try:
        for seed in seeds:
            if stop_requested(folder):break
            rng=np.random.default_rng(seed);torch.manual_seed(seed)
            obs,_=env.reset(seed=seed);teacher=EarlyTeacher(target);captured=set();counts={'teacher':0,'learner':0,'perturbed':0}
            for step in range(horizon):
                label=teacher.action(env)
                for k,v in obs.items():rows.setdefault(k,[]).append(v.copy())
                actions.append(label)
                execute_teacher=model is None or rng.random()<beta
                if execute_teacher: action=label;counts['teacher']+=1
                else:
                    from v2.model import policy_observation
                    action=int(model.predict(policy_observation(model,obs),deterministic=seed%2==0)[0]);counts['learner']+=1
                if not env.state['battle'] and not env.read('wScriptMode') and rng.random()<perturb:
                    action=int(rng.integers(4));counts['perturbed']+=1
                if not env.state['battle'] and not env.read('wScriptMode') and rng.random()<menu_perturb:
                    action=6;counts['perturbed']+=1
                obs,_,done,truncated,_=env.step(action)
                name=env.state['map_name']
                marker=(name,bool(env.state['story'][0]),bool(env.state['story'][1]),bool(env.read('wScriptMode')))
                if marker not in captured and not env.state['battle'] and step>0:
                    captured.add(marker)
                    rel=f'v2_train/{folder.name}_{seed}_{step}.state';path=ROOT/'assets'/rel
                    path.parent.mkdir(parents=True,exist_ok=True)
                    with path.open('wb') as f:env.pyboy.save_state(f)
                    goal=target if target!='egg_exit' else 'starter' if not env.state['story'][0] else 'lab_exit' if name=='ELMS_LAB' else 'egg_exit'
                    if not achieved(env.state,goal):
                        curriculum.append(dict(state=rel,sha256=sha256(path),seed=seed,action=step+1,target=goal,map=name,
                                               source='ordinary-button training rollout',initial_story=env.state['story'].tolist()))
                video.add(env,f'Seed {seed} action {step+1} teacher label {label}')
                if step%256==0:write_json(folder/'status.json',dict(seed=seed,step=step+1,examples=len(actions),beta=beta))
                if done or truncated or stop_requested(folder):break
            video.add(env,f'Seed {seed} completed: {env.target_seen}',force=True)
            episodes.append(dict(seed=seed,counts=counts,metrics=env.metrics()))
    finally:
        meta=video.close();env.close()
    if not actions:raise RuntimeError('No examples collected')
    np.savez_compressed(folder/'dataset.npz',**{k:np.stack(v) for k,v in rows.items()},actions=np.asarray(actions,np.int64))
    result=dict(dataset=str(folder/'dataset.npz'),sha256=sha256(folder/'dataset.npz'),examples=len(actions),
                learner=str(learner),beta=beta,seeds=seeds,episodes=episodes,curriculum=curriculum,video=meta)
    write_json(folder/'result.json',result)
    notes(folder,f'Collected {len(actions)} corrective labels; {sum(e["metrics"]["target_success"] for e in episodes)}/{len(episodes)} mixed/teacher trajectories reached egg exit. These are NOT neural-policy evaluation results.')
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['manifest','collect']);p.add_argument('--folder');
    p.add_argument('--learner');p.add_argument('--beta',type=float,default=1);p.add_argument('--seeds',type=int,nargs='+',default=list(range(7000,7008)))
    p.add_argument('--perturb',type=float,default=0.05);a=p.parse_args()
    from v2.locking import ExperimentLock
    with ExperimentLock():
        prepare_manifest() if a.mode=='manifest' else collect(a.folder,seeds=a.seeds,learner=a.learner,beta=a.beta,perturb=a.perturb)
