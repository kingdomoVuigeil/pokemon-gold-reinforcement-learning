import argparse,json,os,time
from pathlib import Path
os.environ.setdefault('OMP_NUM_THREADS','1');os.environ.setdefault('MKL_NUM_THREADS','1')
import numpy as np
import torch
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.vec_env import SubprocVecEnv,VecTransposeImage
from experiment import TrainingCallback
from gold_env import ROOT,verify_assets
from v2.environment import ContextGoldEnv
from v2.model import ContextFeatures,RehearsalPPO,Demonstrations,transfer_weights
from v2.common import notes,write_json,archive_source,stop_requested,sha256

def factory(config,rank):
    def create():
        torch.set_num_threads(1)
        local=dict(config)
        # Fixed per-worker subtask roles; balanced replay of canonical and
        # prepared states. All observations have the same game-driven context.
        tasks=config.get('curriculum',[])
        if tasks:
            item=tasks[rank%len(tasks)];local.update(target=item['target'],start_states=item['states'])
        return Monitor(ContextGoldEnv(local))
    return create

class Callback(TrainingCallback):
    def __init__(self,run,seconds,config=None):
        super().__init__(run,seconds)
        self.dashboard=bool((config or {}).get('dashboard_telemetry'))
        self.last_preview=-6
    def _on_step(self):
        if not self.dashboard:return super()._on_step() and not stop_requested(self.run)
        elapsed=time.monotonic()-self.started
        if self.first_steps is None:self.first_steps=self.num_timesteps-self.training_env.num_envs
        for info in self.locals.get('infos',[]):
            if 'game' in info:self.episodes.append(info['game'])
        self.episodes=self.episodes[-100:]
        if elapsed-self.last_status>=3 or self.last_status==0:
            from dashboard.runtime import write
            games=self.training_env.env_method('metrics')
            losses={k:float(v) for k,v in self.model.logger.name_to_value.items()
                    if k.startswith('train/') and isinstance(v,(float,int,np.number)) and np.isfinite(v)}
            steps=self.num_timesteps-self.first_steps
            data=dict(phase='training',pid=os.getpid(),elapsed_seconds=elapsed,budget_seconds=self.seconds,
                      new_steps=steps,actions_per_second=steps/max(elapsed,1),updates=int(self.model._n_updates),
                      current_games=games,recent_episodes=self.episodes,losses=losses)
            write(self.run/'training_status.json',data)
            with (self.run/'training_samples.jsonl').open('a') as handle:
                handle.write(json.dumps(dict(t=round(elapsed,2),steps=steps,fps=data['actions_per_second'],
                    episodes=len(self.episodes),successes=sum(bool(e.get('target_success')) for e in self.episodes)))+'\n')
            self.last_status=elapsed
        if elapsed-self.last_preview>=6:
            from PIL import Image
            snap=self.training_env.env_method('snapshot',indices=[0])[0]
            temp=self.run/'live_frame.tmp.png';Image.fromarray(snap['screen']).save(temp)
            try:os.replace(temp,self.run/'live_frame.png')
            except PermissionError:pass
            self.last_preview=elapsed
        if elapsed-self.last_save>=180:
            self.model.save(self.run/'checkpoint');self.last_save=elapsed
        return elapsed<self.seconds and not stop_requested(self.run) and not (self.run/'END_TRAINING.flag').exists()

def train(folder):
    folder=Path(folder);config=json.loads((folder/'config.json').read_text())
    if (folder/'model.zip').exists():raise FileExistsError('Completed run is immutable')
    archive_source(folder);verify_assets();torch.set_num_threads(2)
    write_json(folder/'training_inputs.json',dict(parent_model=config.get('parent_model'),
               parent_sha256=sha256(config['parent_model']) if config.get('parent_model') else None,
               datasets=[dict(path=p,sha256=sha256(p)) for p in config['datasets']]))
    notes(folder,'V2 TARGETED TRAINING. Varied curriculum starts and read-only interaction context; full actor/visual/context learning from corrective labels; prior demonstrations rehearsed after each PPO update. Original checkpoints are preserved. Curriculum success is not full-game reliability. No teacher runs during evaluation.\n'+json.dumps(config,indent=2))
    env=VecTransposeImage(SubprocVecEnv([factory(config,i) for i in range(config.get('n_envs',8))],start_method='spawn'))
    env.seed(config['seed']);started=time.monotonic()
    try:
        model=RehearsalPPO('MultiInputPolicy',env,policy_kwargs=dict(features_extractor_class=ContextFeatures,net_arch=dict(pi=[128],vf=[128])),
          learning_rate=config.get('learning_rate',0.00005),n_steps=512,batch_size=256,n_epochs=4,gamma=0.9995,gae_lambda=0.98,
          ent_coef=config.get('ent_coef',0.005),target_kl=0.025,device='cuda' if torch.cuda.is_available() else 'cpu',seed=config['seed'],verbose=1)
        provenance=transfer_weights(model,config['parent_model']) if config.get('parent_model') else {}
        data=Demonstrations(config['datasets'],model.device,config['seed'],exclude_battles=config.get('exclude_battle_demonstrations',False),
                            focus_map=config.get('rehearsal_focus_map'),focus_fraction=config.get('rehearsal_focus_fraction',.4))
        write_json(folder/'training_status.json',dict(phase='imitation',pid=os.getpid(),examples=len(data.prob)))
        initial=(data.update(model,config.get('imitation_updates',1200),config.get('imitation_lr',0.00015))
                 if config.get('imitation_updates',1200)>0 else dict(skipped=True,reason='Continue saved policy weights; retain rehearsal during PPO.'))
        model.save(folder/'warm_start');write_json(folder/'imitation_result.json',initial)
        model.rehearsal=data;model.rehearsal_updates=config.get('rehearsal_updates',16)
        callback=Callback(folder,config['duration_seconds'],config)
        model.learn(total_timesteps=1000000000,callback=callback,progress_bar=False)
        model.save(folder/'model')
        result=dict(seconds=time.monotonic()-started,new_steps=model.num_timesteps,device=str(model.device),
                    model=str(folder/'model.zip'),sha256=sha256(folder/'model.zip'),transfer=provenance,imitation=initial,
                    stopped=stop_requested(folder) or (folder/'END_TRAINING.flag').exists(),
                    ppo_elapsed_seconds=time.monotonic()-callback.started)
        write_json(folder/'training_result.json',result);notes(folder,'Training budget ended; gameplay quality must be measured separately.\n'+json.dumps(result,indent=2))
        return result
    finally:env.close()

if __name__=='__main__':
    import multiprocessing;multiprocessing.freeze_support()
    p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args()
    from v2.locking import ExperimentLock
    with ExperimentLock():train(a.run)
