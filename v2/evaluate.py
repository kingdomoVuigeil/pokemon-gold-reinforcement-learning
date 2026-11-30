"""Frozen-manifest evaluation. No teacher/planner/actions from demonstrations."""
import argparse,json,time,math,hashlib
from pathlib import Path
import numpy as np
import torch
from PIL import Image,ImageDraw
import imageio_ffmpeg
from stable_baselines3 import PPO
from stable_baselines3.common.vec_env import SubprocVecEnv,VecTransposeImage
from v2.environment import ContextGoldEnv
from v2.model import policy_observation
from v2.common import CAMPAIGN,notes,write_json,sha256,archive_source,stop_requested
from gold_env import ROOT,MAPS

def factory(case,horizon,target,combat=False):
    def make():
        torch.set_num_threads(1)
        if combat:
            from v3.combat import CombatGoldEnv
            cls=CombatGoldEnv
        else:cls=ContextGoldEnv
        return cls({'start_states':[case['state']],'episode_steps':horizon+100,'target':target},evaluation=True)
    return make

def wilson(successes,n):
    z=1.96;p=successes/n;den=1+z*z/n
    mid=(p+z*z/(2*n))/den;half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [max(0,mid-half),min(1,mid+half)]

def quality(games,minimum=20,threshold=.9):
    groups={}
    for mode in ('deterministic','sampled'):
        selected=[g for g in games if g['mode']==mode];successes=sum(g['success'] for g in selected);n=len(selected)
        groups[mode]=dict(successes=successes,n=n,rate=successes/max(1,n),
                          wilson95=wilson(successes,n) if n else [0,1],
                          passed=n>=minimum and successes/n>=threshold)
    return dict(groups=groups,passed=all(g['passed'] for g in groups.values()),minimum_per_mode=minimum,threshold=threshold)

def evaluate(folder,early_model,return_model,*,batch=0,cases=None,horizon=8192,target='egg_delivery',label='heldout',after_delivery_model=None,manifest_name='test',battle_model=None,manifest_file=None):
    folder=Path(folder)
    if (folder/'evaluation.json').exists():raise FileExistsError('Evaluation results are immutable')
    if (folder/'frozen_inputs.json').exists():raise FileExistsError('Partial evaluation is preserved; choose a fresh output directory')
    state_namespace=hashlib.sha256(str(folder.resolve()).encode()).hexdigest()[:12]
    manifest_path=Path(manifest_file) if manifest_file else CAMPAIGN/f'{manifest_name}_manifest.json'
    manifest=json.loads(manifest_path.read_text())
    cases=cases if cases is not None else manifest['batches'][batch]
    for case in cases:assert sha256(ROOT/'assets'/case['state'])==case['sha256']
    archive_source(folder)
    provenance=dict(early_model=str(early_model),early_sha256=sha256(early_model),return_model=str(return_model),
                    return_sha256=sha256(return_model) if return_model else None,manifest_sha256=sha256(manifest_path),
                    after_delivery_model=str(after_delivery_model) if after_delivery_model else None,
                    after_delivery_sha256=sha256(after_delivery_model) if after_delivery_model else None,
                    battle_model=str(battle_model) if battle_model else None,battle_sha256=sha256(battle_model) if battle_model else None,
                    cases=cases,batch=batch,horizon=horizon,target=target,label=label)
    write_json(folder/'frozen_inputs.json',provenance)
    notes(folder,f'NEURAL POLICY EVALUATION ({label}). Models and start manifest fixed before rollout. Every case is tested separately in deterministic and sampled modes. Videos end at the target milestone or the full horizon. No teacher, path planner, action mask, scripted recovery, resets, health or progress edits. Return handoff uses the preserved specialist and resets only its observation memory. Prepared starts contain zero Pokemon/badges.\n'+json.dumps(provenance,indent=2))
    torch.set_num_threads(2);early=PPO.load(early_model,device='cuda' if torch.cuda.is_available() else 'cpu')
    returning=PPO.load(return_model,device=early.device) if return_model else None
    later=PPO.load(after_delivery_model,device=early.device) if after_delivery_model else None
    combat=PPO.load(battle_model,device=early.device) if battle_model else None
    games=[];started=time.monotonic()
    for mode in ('deterministic','sampled'):
        for offset in range(0,len(cases),4):
            if stop_requested(folder):raise RuntimeError('Stopped by marker; incomplete evaluation cannot pass')
            group=cases[offset:offset+4];count=len(group)
            env=VecTransposeImage(SubprocVecEnv([factory(c,horizon,target,bool(combat)) for c in group],start_method='spawn'))
            writers=[];frame_counts=[0]*count;active=np.zeros(count,bool);finished=np.zeros(count,bool)
            later_active=np.zeros(count,bool)
            longest=np.zeros(count,int);action_counts=np.zeros((count,7),int);handoffs=[None]*count;lastframes=[None]*count
            folders=[];final=[None]*count;checkpoints=[[] for _ in group]
            try:
                # Explicit per-case seed reset, then stack observations exactly as
                # VecTransposeImage does. Batch action sampling has a recorded seed.
                observations=[]
                for i,c in enumerate(group):observations.append(env.env_method('reset',seed=c['seed'],indices=[i])[0][0])
                obs={k:np.stack([o[k] for o in observations]) for k in observations[0]}
                for k in ('screens','map'):obs[k]=obs[k].transpose(0,3,1,2)
                torch.manual_seed(group[0]['seed']+(100000 if mode=='sampled' else 0))
                for i,c in enumerate(group):
                    f=folder/f'{mode}_{c["id"]}';f.mkdir(parents=True,exist_ok=True);folders.append(f)
                    notes(f,f'{label}; {mode}; case {c["id"]}; seed {c["seed"]}. Same changes/configuration as parent notes.txt. Policy-only video; ends at {target} or {horizon} actions.')
                    writer=imageio_ffmpeg.write_frames(str(f/'rollout.mp4'),(320,336),fps=15,codec='libx264',pix_fmt_out='yuv420p',
                              output_params=['-preset','veryfast','-movflags','+faststart'])
                    writer.send(None);writers.append(writer)
                for step in range(horizon):
                    if returning:
                        house=next(k for k,v in MAPS.items() if v=='MR_POKEMONS_HOUSE')
                        in_house=(np.rint(obs['stats'][:,3]*32)==house[0])&(np.rint(obs['stats'][:,4]*100)==house[1])
                        new=(obs['stats'][:,41]>.5)&~in_house&~active
                        for index in np.flatnonzero(new):
                            refreshed=env.env_method('begin_return_observations',indices=[int(index)])[0]
                            for k,v in refreshed.items():obs[k][index]=v.transpose(2,0,1) if k in ('screens','map') else v
                            handoffs[index]=step
                        active |= new
                    if later:
                        new_later=(obs['stats'][:,42]>.5)&~later_active
                        for index in np.flatnonzero(new_later):
                            refreshed=env.env_method('begin_next_observations',indices=[int(index)])[0]
                            for k,v in refreshed.items():obs[k][index]=v.transpose(2,0,1) if k in ('screens','map') else v
                        later_active |= new_later
                    actions=np.empty(count,np.int64)
                    fighting=(obs['stats'][:,2]>.1) if combat else np.zeros(count,bool)
                    for model,mask in ((early,~active & ~later_active & ~fighting),(returning,active & ~later_active & ~fighting),(later,later_active & ~fighting),(combat,fighting)):
                        if model is not None and mask.any():
                            actions[mask]=model.predict(policy_observation(model,{k:v[mask] for k,v in obs.items()}),deterministic=mode=='deterministic')[0]
                    for i in range(count):
                        if not finished[i]:action_counts[i,actions[i]]+=1
                    obs,_,dones,_=env.step(actions)
                    assert not dones.any(),'Evaluation must never silently reset'
                    # Story bits are already in the observation; no IPC per
                    # action is necessary merely to detect delivery/starter.
                    if target in ('starter','egg_delivery','first_badge'):
                        idx={'starter':40,'egg_delivery':42,'first_badge':46}[target]
                        success_mask=obs['stats'][:,idx]>.5
                    else:
                        success_mask=np.asarray([m['target_success'] for m in env.env_method('metrics')])
                    endings=[i for i in range(count) if not finished[i] and (success_mask[i] or step==horizon-1)]
                    if step%4==0 or endings:
                        snapshots=env.env_method('snapshot')
                        metrics=[s['metrics'] for s in snapshots]
                        for i,snap in enumerate(snapshots):
                            if finished[i] or (step%4 and i not in endings):continue
                            frame=Image.new('RGB',(320,336),'#101b2b');d=ImageDraw.Draw(frame)
                            frame.paste(Image.fromarray(snap['screen']).resize((320,288),Image.Resampling.NEAREST),(0,48))
                            d.text((4,2),f'{mode} | {group[i]["id"]} | action {step+1}',fill='white')
                            d.text((4,17),f'Starter {int(metrics[i]["starter"])} | badges {metrics[i]["badges"]} | goal {int(metrics[i]["target_success"])}',fill='white')
                            d.text((4,32),'NEURAL POLICY | 24x speed | no audio',fill='#b6c7db')
                            writers[i].send(np.asarray(frame));frame_counts[i]+=1;lastframes[i]=frame
                            if step%1024==0 or i in endings:
                                path=folders[i]/f'frame_{step+1:05d}.png';frame.save(path);checkpoints[i].append(str(path))
                    for i in endings:
                        final[i]=dict(**metrics[i],success=metrics[i]['target_success'],mode=mode,case=group[i],
                                      action_counts=action_counts[i].tolist(),handoff_action=handoffs[i],video=str(folders[i]/'rollout.mp4'))
                        if metrics[i]['target_success']:
                            case_key=hashlib.sha256(group[i]['id'].encode()).hexdigest()[:12]
                            rel=f'v2_progress/{state_namespace}_{mode}_{case_key}.state'
                            saved=env.env_method('save_progress',rel,indices=[i])[0]
                            final[i]['reached_state']=rel;final[i]['reached_state_sha256']=sha256(saved)
                        finished[i]=True
                    if step%256==0:
                        write_json(folder/'status.json',dict(phase='evaluation',mode=mode,group=offset//4+1,action=step+1,
                                   completed_games=len(games)+int(finished.sum()),total_games=2*len(cases),seconds=time.monotonic()-started))
                        if stop_requested(folder):raise RuntimeError('Stopped by marker; partial assessment rejected')
                    if finished.all():break
            finally:
                for w in writers:w.close()
                try:env.close()
                except (OSError,EOFError):
                    # A failed child can break the close pipe. Clean up only
                    # this vector environment's children without hiding the
                    # original worker exception behind a second pipe error.
                    for process in env.venv.processes:
                        if process.is_alive():process.terminate()
                        process.join(timeout=2)
            for i,f in enumerate(folders):
                reader=imageio_ffmpeg.read_frames(str(f/'rollout.mp4'));metadata=next(reader);decoded=sum(1 for _ in reader)
                assert decoded==frame_counts[i] and decoded>0
                lastframes[i].save(f/'last_frame.png')
                final[i].update(video_frames=decoded,video_seconds=metadata['duration'],representative_frames=checkpoints[i])
                write_json(f/'evaluation.json',final[i]);notes(f,json.dumps(final[i],indent=2));games.append(final[i])
                write_json(folder/'partial_results.json',games)
    result=dict(**provenance,games=games,quality=quality(games),elapsed_seconds=time.monotonic()-started,
                warning='One assessment batch is not enough to authorize a long run. Both modes must pass a second disjoint batch.',
                max_badges=max(g['badges'] for g in games))
    write_json(folder/'evaluation.json',result);notes(folder,'RESULT\n'+json.dumps(result['quality'],indent=2))
    return result

if __name__=='__main__':
    import multiprocessing;multiprocessing.freeze_support()
    p=argparse.ArgumentParser();p.add_argument('--folder',required=True);p.add_argument('--early',required=True);p.add_argument('--return-model');
    p.add_argument('--batch',type=int,default=0);p.add_argument('--horizon',type=int,default=8192)
    p.add_argument('--target',default='egg_delivery');p.add_argument('--after-delivery-model');p.add_argument('--manifest-name',default='test')
    p.add_argument('--battle-model');p.add_argument('--manifest-file');a=p.parse_args()
    from v2.locking import ExperimentLock
    with ExperimentLock():evaluate(a.folder,a.early,a.return_model,batch=a.batch,horizon=a.horizon,target=a.target,after_delivery_model=a.after_delivery_model,manifest_name=a.manifest_name,battle_model=a.battle_model,manifest_file=a.manifest_file)
