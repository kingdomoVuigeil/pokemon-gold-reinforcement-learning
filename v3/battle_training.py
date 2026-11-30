import json,time
from pathlib import Path
import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.vec_env import SubprocVecEnv
from v2.common import ROOT,Video,notes,write_json,sha256,archive_source,stop_requested
from v2.model import Demonstrations,RehearsalPPO,policy_observation
from v2.train import Callback
from v3.combat import CombatGoldEnv,CombatOnly,combat_observation,battle_info,teacher_action

def save_state(env,folder,name):
    relative=f'v3_combat/{folder.name}_{name}.state';p=ROOT/'assets'/relative;p.parent.mkdir(exist_ok=True)
    if p.exists():raise FileExistsError(p)
    with p.open('wb') as f:env.pyboy.save_state(f)
    return dict(state=relative,sha256=sha256(p))

def prepare(folder,train_count=24,test_count=12):
    """Fresh wild encounters from ordinary play. Train/test seeds kept separate."""
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if (folder/'manifest.json').exists():return json.loads((folder/'manifest.json').read_text())
    archive_source(folder);notes(folder,'TRAINING/TEST START PREPARATION ONLY. Ordinary battles and walking from the preserved Route29 battle save. No HP/position/progress edits. New encounters are captured after the initial battle; separate seed ranges for training and combat checks. This video is a teacher recording, not learned success.')
    from v2.teacher import nav
    grid=nav.grid('ROUTE_29');edges=nav.edges('ROUTE_29')
    env=CombatGoldEnv({'start_states':['route29_battle.state'],'target':'capture','episode_steps':6000,'stuck_reset_steps':6000})
    video=Video(folder,'PREPARATION - TEACHER, NOT MODEL');cases={'train':[],'test':[]}
    try:
        for split,count,seed_base in [('train',train_count,11500),('test',test_count,61500)]:
            for index in range(count):
                if stop_requested(folder):raise RuntimeError('Stopped during battle preparation')
                seed=seed_base+index;rng=np.random.default_rng(seed);env.reset(seed=seed);captured=False
                for step in range(4500):
                    before=env.state['battle']
                    if before:a=teacher_action(env,allow_emergency_escape=False)
                    elif env.read('wScriptMode'):a=4
                    else:
                        point=(env.state['x'],env.state['y'])
                        options=[p for p in edges.get(point,[]) if 38<=p[0]<=50 and 7<=p[1]<=14]
                        if not options:a=5
                        else:
                            weights=np.asarray([7 if grid[p[1]][p[0]] in (0x10,0x14,0x18,0x1c) else 1 for p in options],float)
                            target=options[int(rng.choice(len(options),p=weights/weights.sum()))]
                            dx,dy=target[0]-point[0],target[1]-point[1];a=2 if dx>0 else 1 if dx<0 else 0 if dy>0 else 3
                    env.step(a);video.add(env,f'{split} case {index+1} action {step+1}')
                    if not before and env.state['battle']==1:
                        case=dict(id=f'{split}_{index:02d}',seed=seed,**save_state(env,folder,f'{split}_{index:02d}'),
                                  source='fresh wild encounter after ordinary-button play',initial_hp=env.state['hp'],
                                  initial_level=env.state['levels'][0],enemy_species=env.state['enemy_species'])
                        cases[split].append(case);captured=True;break
                if not captured:raise RuntimeError(f'No fresh battle captured for {split} {index}')
                write_json(folder/'status.json',dict(phase='preparing_combat',split=split,completed=index+1,total=count))
    finally:meta=video.close();env.close()
    manifest=dict(**cases,video=meta,warning='Prepared battle starts; not full-game or neural-policy success')
    write_json(folder/'manifest.json',manifest);return manifest

def collect(folder,cases,passes=3,learner=None):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if (folder/'dataset.npz').exists():return folder/'dataset.npz'
    notes(folder,'TRAINING CORRECTIONS ONLY. Fight when healthy; emergency escape only at <=18% HP or no usable moves in wild encounters. Never flee trainer battles. Perturbed menu positions and optional learner-visited states. Evaluation never calls this teacher. Old flee demonstrations are excluded from combat training.')
    archive_source(folder);rows=[];labels=[];groups=[];results=[]
    env=CombatGoldEnv({'target':'battle_win','start_states':[c['state'] for c in cases],'episode_steps':1200,'stuck_reset_steps':1200})
    model=PPO.load(learner,device='cpu') if learner else None
    video=Video(folder,'TRAINING CORRECTIONS - NOT POLICY TEST')
    try:
        for repeat in range(passes):
            for i,case in enumerate(cases):
                if stop_requested(folder):raise RuntimeError('Stopped during combat corrections')
                env.config['start_states']=[case['state']];obs,_=env.reset(seed=case['seed']+repeat*1000)
                rng=np.random.default_rng(case['seed']+repeat*1000)
                for step in range(1200):
                    b=battle_info(env);label=teacher_action(env)
                    rows.append(obs['combat'].copy());labels.append(label);groups.append(1 if b['main'] else 2 if b['moves'] else 0)
                    action=int(model.predict({'combat':obs['combat']},deterministic=True)[0]) if model and rng.random()<.45 else label
                    if repeat>0 and (b['main'] or b['moves']) and rng.random()<.25:action=int(rng.integers(6))
                    obs,_,done,truncated,_=env.step(action);video.add(env,f'Pass {repeat+1} case {i+1} label {label}')
                    if done or truncated:break
                video.add(env,f'Outcome: {env.metrics()["battles_won"]} wins',force=True)
                results.append(env.metrics());write_json(folder/'status.json',dict(phase='combat_corrections',examples=len(labels),completed=len(results),total=passes*len(cases)))
    finally:meta=video.close();env.close()
    np.savez_compressed(folder/'dataset.npz',combat=np.asarray(rows,np.float32),actions=np.asarray(labels,np.int64),groups=np.asarray(groups))
    write_json(folder/'result.json',dict(examples=len(labels),games=results,video=meta,dataset_sha256=sha256(folder/'dataset.npz')))
    notes(folder,f'{len(labels)} labels; {sum(r["battles_won"] for r in results)}/{len(results)} teacher/mixed wins. Not neural success.')
    return folder/'dataset.npz'

class BattleDemonstrations(Demonstrations):
    def __init__(self,paths,device,seed,resource_context=False):
        chunks=[dict(np.load(p)) for p in paths]
        for chunk in chunks:
            x=chunk['combat']
            if x.shape[1]==50:
                flags=((x[:,29:33]>0)&(x[:,33:37]>0)&(x[:,37:41]>0)).astype(np.float32)
                chunk['combat']=np.concatenate((x,flags),axis=1)
            if resource_context:
                from v3.combat import resource_policy_input
                chunk['combat']=resource_policy_input(chunk['combat'],resource_context)
        self.data={k:np.concatenate([d[k] for d in chunks]) for k in ('combat','actions','groups')}
        keys=self.data['actions']+7*self.data['groups'];counts=np.bincount(keys,minlength=21)
        weights=1/np.maximum(1,counts[keys]);self.prob=weights/weights.sum()
        self.rng=np.random.default_rng(seed);self.device=device

def battle_factory(config,rank):
    def create():
        torch.set_num_threads(1);return Monitor(CombatOnly(CombatGoldEnv(config)))
    return create

def train(folder,cases,datasets,seconds=120,parent=None):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if (folder/'model.zip').exists():raise FileExistsError('Completed battle checkpoint is immutable')
    config=dict(target='battle_win',start_states=[c['state'] for c in cases],episode_steps=1200,stuck_reset_steps=1200,
                exploration_reward=0,map_reward=0,story_reward=0,target_reward=0,xp_reward=.03,xp_reward_cap=150,
                battle_damage_reward=.03,battle_damage_reward_cap=100,healthy_flee_penalty=3,idle_penalty=.002,
                duration_seconds=seconds,datasets=[str(p) for p in datasets],seed=12600,parent_model=str(parent) if parent else None,resource_context='resource-v3',
                imitation_updates=900 if parent is None else 500,dashboard_telemetry=True,
                rationale='A separate learned battle policy. Corrective imitation plus PPO and rehearsal. No evaluation action masks or scripted battle buttons.')
    write_json(folder/'config.json',config);notes(folder,json.dumps(config,indent=2));archive_source(folder)
    torch.set_num_threads(2);env=SubprocVecEnv([battle_factory(config,i) for i in range(8)],start_method='spawn');env.seed(config['seed'])
    started=time.monotonic()
    try:
        model=RehearsalPPO('MultiInputPolicy',env,policy_kwargs={'net_arch':dict(pi=[96,96],vf=[96,96])},
                      learning_rate=.00005,n_steps=128,batch_size=256,n_epochs=4,gamma=.99,ent_coef=.003,device='cpu',seed=config['seed'],verbose=0)
        if parent:
            old=PPO.load(parent,device='cpu');source=old.policy.state_dict();target=model.policy.state_dict()
            for k,v in source.items():
                if k in target and target[k].shape==v.shape:target[k]=v.clone()
                elif k in ('mlp_extractor.policy_net.0.weight','mlp_extractor.value_net.0.weight') and target[k].shape[0]==v.shape[0] and target[k].shape[1]>=v.shape[1]:
                    target[k].zero_();target[k][:,:v.shape[1]]=v
                else:raise RuntimeError('Unsupported combat checkpoint migration: '+k)
            model.policy.load_state_dict(target)
        model.combat_schema=config['resource_context']
        data=BattleDemonstrations(datasets,model.device,config['seed'],resource_context=config['resource_context'])
        write_json(folder/'training_status.json',dict(phase='imitation',pid=__import__('os').getpid()))
        fitted=data.update(model,config['imitation_updates'],.0005);write_json(folder/'imitation_result.json',fitted)
        model.save(folder/'warm_start');model.rehearsal=data;model.rehearsal_updates=12
        callback=Callback(folder,seconds,config);model.learn(100000000,callback=callback,reset_num_timesteps=True)
        model.save(folder/'model');result=dict(model=str(folder/'model.zip'),sha256=sha256(folder/'model.zip'),
                    new_steps=model.num_timesteps,seconds=time.monotonic()-started,ppo_elapsed_seconds=time.monotonic()-callback.started,
                    stopped=stop_requested(folder),device='cpu',imitation=fitted)
        write_json(folder/'training_result.json',result);notes(folder,'Training complete; evaluate actual battles separately.\n'+json.dumps(result,indent=2));return folder/'model.zip'
    finally:env.close()

def evaluate(folder,model_path,cases,*,baseline=False,label='combat_test'):
    folder=Path(folder)
    if (folder/'evaluation.json').exists():raise FileExistsError('Completed battle evaluation is immutable')
    folder.mkdir(parents=True,exist_ok=True);archive_source(folder)
    notes(folder,f'NEURAL COMBAT CHECK: {label}. Model {model_path}; sha256 {sha256(model_path)}. Both action modes. All buttons from the policy, with no teacher, action mask or recovery script. Starts are prepared wild encounters, not complete games.')
    torch.set_num_threads(2);model=PPO.load(model_path,device='cpu');games=[]
    for mode in ('deterministic','sampled'):
        for case in cases:
            if stop_requested(folder):raise RuntimeError('Stopped during combat check')
            assert sha256(ROOT/'assets'/case['state'])==case['sha256']
            env=CombatGoldEnv({'start_states':[case['state']],'target':'battle_win','episode_steps':1200,'stuck_reset_steps':1200},evaluation=True)
            f=folder/f'{mode}_{case["id"]}';video=Video(f,'NEURAL BATTLE POLICY');notes(f,f'{label}; {mode}; case {case["id"]}. Same changes as parent notes. Prepared battle start, no teacher actions.')
            try:
                obs,_=env.reset(seed=case['seed']);torch.manual_seed(case['seed']+(90000 if mode=='sampled' else 0))
                for step in range(1200):
                    a=int(model.predict(policy_observation(model,obs),deterministic=mode=='deterministic')[0])
                    obs,_,done,truncated,_=env.step(a);video.add(env,f'{mode} {case["id"]} action {step+1}')
                    if done or truncated:break
                video.add(env,f'Wins {env.metrics()["battles_won"]} flees {env.metrics()["battles_fled"]}',force=True)
                result=dict(**env.metrics(),mode=mode,case=case,success=env.target_seen)
            finally:meta=video.close();env.close()
            result['video']=meta['path'];result['video_frames']=meta['frames'];games.append(result);write_json(f/'evaluation.json',result);notes(f,json.dumps(result,indent=2))
            write_json(folder/'status.json',dict(phase='combat_evaluation',completed_games=len(games),total_games=2*len(cases)))
    from v2.evaluate import quality
    data=dict(target='battle_win',label=label,model=str(model_path),sha256=sha256(model_path),games=games,quality=quality(games,minimum=len(cases),threshold=.8))
    write_json(folder/'evaluation.json',data);notes(folder,'RESULT\n'+json.dumps(data['quality'],indent=2));return data
