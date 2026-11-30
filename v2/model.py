import numpy as np
import torch
from torch import nn
from stable_baselines3 import PPO
from experiment import GoldFeatures

class ContextFeatures(GoldFeatures):
    """Legacy visual/RAM features plus a trainable interaction-context residual."""
    def __init__(self,observation_space):
        super().__init__(observation_space)
        self.context_net=nn.Sequential(nn.Linear(observation_space['context'].shape[0],128),nn.ReLU(),nn.Linear(128,256))
        nn.init.zeros_(self.context_net[-1].weight);nn.init.zeros_(self.context_net[-1].bias)
    def forward(self,obs):return super().forward(obs)+self.context_net(obs['context'])

def policy_observation(model,obs):
    result={k:obs[k] for k in model.observation_space.spaces}
    if 'context' in result:result['context']=result['context'][...,:model.observation_space['context'].shape[0]]
    if 'combat' in result:result['combat']=result['combat'][...,:model.observation_space['combat'].shape[0]]
    if 'combat' in result and getattr(model,'combat_schema',None) in ('resource-v2','resource-v3'):
        from v3.combat import resource_policy_input
        result['combat']=resource_policy_input(result['combat'],model.combat_schema)
    return result

def transfer_weights(model,parent):
    old=PPO.load(parent,device=model.device)
    source=old.policy.state_dict();target=model.policy.state_dict();copied=[]
    for k,v in source.items():
        if k in target and target[k].shape==v.shape:target[k]=v.clone();copied.append(k)
        elif k.endswith('context_net.0.weight') and k in target and target[k].shape[0]==v.shape[0] and target[k].shape[1]>=v.shape[1]:
            target[k].zero_();target[k][:,:v.shape[1]]=v;copied.append(k)
    # SB3 applies orthogonal initialization after constructing the extractor,
    # which overwrites its constructor's zeros. Restore the zero residual ONLY
    # for migration from a legacy model; preserve learned context on v2 resumes.
    for k in target:
        if k not in source and (k.endswith('context_net.2.weight') or k.endswith('context_net.2.bias')):
            target[k].zero_()
    model.policy.load_state_dict(target)
    return dict(parent=str(parent),copied_tensors=len(copied),new_tensors=[k for k in target if k not in copied])

class Demonstrations:
    def __init__(self,paths,device,seed,exclude_battles=False,focus_map=None,focus_fraction=.4):
        datasets=[]
        for path in paths:
            with np.load(path) as d:
                item={k:d[k] for k in d.files}
                if exclude_battles:
                    keep=item['stats'][:,2]==0
                    item={k:v[keep] for k,v in item.items()}
                if item['context'].shape[1]<209:
                    item['context']=np.pad(item['context'],((0,0),(0,209-item['context'].shape[1])))
                if item['context'].shape[1]<211:
                    previous=np.rint(item['stats'][:,25]*6)
                    item['context']=np.concatenate((item['context'],np.stack((previous==6,previous==4),axis=1).astype(np.float32)),axis=1)
                datasets.append(item)
        self.data={k:np.concatenate([d[k] for d in datasets]) for k in datasets[0]}
        self.rng=np.random.default_rng(seed);self.device=device
        naming=self.data['context'][:,208]>.5
        keys=self.data['actions']+7*naming.astype(np.int64)
        counts=np.bincount(keys,minlength=14)
        weights=1/np.sqrt(np.maximum(counts,1)[keys])
        weights[naming]=1/np.maximum(counts,1)[keys[naming]]
        self.prob=weights/weights.sum()
        # Global action balancing overweights rare START but leaves naming-A
        # buried among thousands of dialogue-A labels. Balance within UI mode,
        # then reserve a quarter of rehearsal for this measured bottleneck.
        if naming.any() and (~naming).any():
            self.prob[naming]*=.25/self.prob[naming].sum()
            self.prob[~naming]*=.75/self.prob[~naming].sum()
        if focus_map:
            from v2.environment import CONTEXT_MAPS
            focused=self.data['context'][:,CONTEXT_MAPS.index(focus_map)]>.5
            if focused.any() and (~focused).any():
                # Reserve rehearsal for a measured failure location while
                # retaining all previous skills. This changes training only.
                self.prob[focused]*=focus_fraction/self.prob[focused].sum()
                self.prob[~focused]*=(1-focus_fraction)/self.prob[~focused].sum()
    def update(self,model,steps,lr=0.0001):
        policy=model.policy;policy.set_training_mode(True)
        # Use the same Adam optimizer, preserving optimizer state across PPO and
        # rehearsal; auxiliary updates happen AFTER each PPO update, not between
        # collection and PPO (which would invalidate collected likelihoods).
        previous=[g['lr'] for g in policy.optimizer.param_groups]
        for group in policy.optimizer.param_groups:group['lr']=lr
        losses=[];accuracies=[]
        for _ in range(steps):
            idx=self.rng.choice(len(self.prob),128,p=self.prob)
            obs={k:self.data[k][idx] for k in policy.observation_space.spaces}
            tensors,_=policy.obs_to_tensor(obs)
            labels=torch.as_tensor(self.data['actions'][idx],device=model.device)
            distribution=policy.get_distribution(tensors)
            loss=-distribution.log_prob(labels).mean()
            policy.optimizer.zero_grad();loss.backward()
            torch.nn.utils.clip_grad_norm_(policy.parameters(),0.5);policy.optimizer.step()
            losses.append(loss.item());accuracies.append((distribution.distribution.logits.argmax(-1)==labels).float().mean().item())
        for group,lr_before in zip(policy.optimizer.param_groups,previous):group['lr']=lr_before
        return dict(loss=float(np.mean(losses)),batch_label_accuracy=float(np.mean(accuracies)),updates=steps,
                    warning='Training label fit, not a gameplay success metric')

class RehearsalPPO(PPO):
    rehearsal=None
    rehearsal_updates=16
    def train(self):
        super().train()
        if self.rehearsal is not None:
            stats=self.rehearsal.update(self,self.rehearsal_updates)
            self.logger.record('rehearsal/loss',stats['loss'])
            self.logger.record('rehearsal/label_accuracy',stats['batch_label_accuracy'])
    def _excluded_save_params(self):return super()._excluded_save_params()+['rehearsal']
