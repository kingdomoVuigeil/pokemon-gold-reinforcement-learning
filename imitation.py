"""Optional actor warm-start from labeled, explicitly scripted training data.

Only used during training. Policy evaluation never imports a teacher/controller.
Features and critic stay fixed during this phase. A parent-policy KL penalty on
early-game observations limits forgetting. Dataset fit is not gameplay success.
"""
import hashlib
import json
import shutil
import time
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F


def warm_start(model, config, run, root):
    if config.get('imitation_run') != run.name:
        return
    started=time.monotonic()
    demo_path=root/config['demonstration_path']
    anchor_path=root/config['anchor_path']
    with np.load(demo_path) as packed:
        demo={k:packed[k] for k in packed.files}
    with np.load(anchor_path) as packed:
        anchor={k:packed[k] for k in packed.files}
    policy=model.policy
    policy.set_training_mode(False)

    def extract(data):
        result=[]
        with torch.no_grad():
            for start in range(0,len(data['stats']),128):
                obs={k:data[k][start:start+128] for k in ('screens','map','stats')}
                tensor,_=policy.obs_to_tensor(obs)
                result.append(policy.extract_features(tensor).detach())
        return torch.cat(result)

    expert_features=extract(demo)
    augment_copies=int(config.get('imitation_augment_copies',0))
    if augment_copies:
        rng=np.random.default_rng(config.get('seed',42))
        copies=[expert_features]
        for _ in range(augment_copies):
            augmented={k:demo[k].copy() for k in ('screens','map','stats')}
            # Return decisions should survive different outbound visit history.
            cells=rng.choice(np.array([0,96,160,224],dtype=np.uint8),size=(len(demo['stats']),24,24,1))
            augmented['map']=np.repeat(np.repeat(cells,2,axis=1),2,axis=2)
            augmented['stats'][:,25:28]=rng.integers(0,7,size=(len(cells),3))/6
            augmented['stats'][:,36:39]=rng.random((len(cells),3))
            copies.append(extract(augmented))
        expert_features=torch.cat(copies)
    anchor_features=extract(anchor)
    actions=torch.as_tensor(demo['actions'],dtype=torch.long,device=model.device).repeat(1+augment_copies)
    assert len(actions)==len(expert_features) and actions.min()>=0 and actions.max()<7

    def logits(features):
        return policy.action_net(policy.mlp_extractor.forward_actor(features))

    with torch.no_grad():
        anchor_prob=logits(anchor_features).softmax(-1).detach()
        initial_accuracy=(logits(expert_features).argmax(-1)==actions).float().mean().item()
    counts=torch.bincount(actions,minlength=7).float()
    sample_weights=1/counts.clamp_min(1)[actions].sqrt()
    parameters=list(policy.mlp_extractor.policy_net.parameters())+list(policy.action_net.parameters())
    optimizer=torch.optim.Adam(parameters,lr=config.get('imitation_learning_rate',0.001))
    steps=int(config.get('imitation_updates',1000))
    for step in range(steps):
        indices=torch.multinomial(sample_weights,128,replacement=True)
        ai=torch.randint(len(anchor_features),(128,),device=model.device)
        ce=F.cross_entropy(logits(expert_features[indices]),actions[indices])
        kl=F.kl_div(F.log_softmax(logits(anchor_features[ai]),dim=-1),anchor_prob[ai],reduction='batchmean')
        loss=ce+config.get('imitation_anchor_weight',1.0)*kl
        optimizer.zero_grad(); loss.backward()
        torch.nn.utils.clip_grad_norm_(parameters,1.0)
        optimizer.step()
    with torch.no_grad():
        prediction=logits(expert_features).argmax(-1)
        final_accuracy=(prediction==actions).float().mean().item()
        final_kl=F.kl_div(F.log_softmax(logits(anchor_features),dim=-1),anchor_prob,reduction='batchmean').item()
    # Old PPO Adam momentum should not immediately undo the new actor.
    policy.optimizer=policy.optimizer_class(policy.parameters(),lr=config.get('learning_rate',0.00008),**policy.optimizer_kwargs)
    model.save(run/'warm_start')
    result=dict(examples=len(actions),original_examples=len(demo['actions']),augmentation_copies=augment_copies,anchors=len(anchor_features),updates=steps,
                initial_training_accuracy=initial_accuracy,final_training_accuracy=final_accuracy,
                anchor_kl=final_kl,action_counts=counts.cpu().tolist(),
                seconds=time.monotonic()-started,
                demonstration_sha256=hashlib.sha256(demo_path.read_bytes()).hexdigest(),
                anchor_sha256=hashlib.sha256(anchor_path.read_bytes()).hexdigest(),
                warning='Training-data fit only; no gameplay success established by these numbers.')
    (run/'imitation_result.json').write_text(json.dumps(result,indent=2))
    shutil.copy2(root/'imitation.py',run/'imitation.py')
    with (run/'notes.txt').open('a',encoding='utf-8') as f:
        f.write('\nIMITATION WARM-START\n'+json.dumps(result,indent=2)+'\nThe teacher uses scripted ordinary buttons; only the trained network acts in evaluation. Both warm_start.zip and the PPO model are preserved.\n')
    print('IMITATION '+json.dumps(result),flush=True)
