"""Read archived Gold observations, a frozen PPO checkpoint, and TensorBoard.

The sole emulator call restores the documented reset so the native RGB image
can be matched byte-for-byte to the first archived grayscale observation.
No policy action or optimizer update runs. The emulator closes without saving.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import torch
from PIL import Image
from stable_baselines3 import PPO
from stable_baselines3.common.preprocessing import preprocess_obs
from tensorboard.backend.event_processing.event_accumulator import EventAccumulator

HERE = Path(__file__).resolve().parent


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(root):
    sys.path.insert(0, str(root))
    from gold_env import ACTIONS, MAPS, GoldEnv

    torch.set_num_threads(1)
    checkpoint = root/'runs/009_trial/model.zip'
    dataset = root/'assets/imitation_anchors.npz'
    clist = [*range(0,41), *range(87,141), 250, 510, 811, 1000, 1200, 1500]
    clist = np.asarray(sorted(set(clist)))
    with np.load(dataset) as f:
        saved = {k:f[k][clist].copy() for k in ('screens','map','stats')}
    policy = PPO.load(checkpoint,device='cpu').policy
    env = GoldEnv({},evaluation=True)
    try:
        obs,_=env.reset(seed=1202)
        assert all(np.array_equal(obs[k],saved[k][0]) for k in obs)
        frame = env.render()
    finally:
        env.close()
    Image.fromarray(frame).save(HERE/'reset_frame.png')
    with torch.no_grad():
        o,_ = policy.obs_to_tensor(saved)
        x = preprocess_obs(o,policy.observation_space,normalize_images=policy.normalize_images)
        f = policy.extract_features(o)
        a,v = policy.mlp_extractor(f)
        logits = policy.action_net(a)
        first = policy.features_extractor.image[:2](x['screens'])
        later = policy.features_extractor.image[:6](x['screens'])
        mp = policy.features_extractor.map_net[:2](x['map'])
        vals = policy.value_net(v)[:,0]
        assert first.shape[1:]==(16,34,38) and later.shape[1:]==(32,7,8)
        assert mp.shape[1:]==(8,22,22)
    # Compact, directly measured arrays used in the diagrams.
    np.savez_compressed(HERE/'recorded_arrays.npz',indices=clist,
        screens=saved['screens'],map=saved['map'],stats=saved['stats'],
        conv1=first[:,[0,7,13]].numpy().astype(np.float16),
        conv3=later[:,[1,12,27]].numpy().astype(np.float16),
        filters=policy.features_extractor.image[0].weight.detach().numpy(),
        representation=f.numpy().astype(np.float16),
        logits=logits.numpy(),probs=logits.softmax(-1).numpy(),value=vals.numpy())
    logdir=root/'tensorboard/009_trial_0'
    logs=EventAccumulator(str(logdir))
    logs.Reload()
    tags=('rollout/ep_rew_mean','train/approx_kl','train/clip_fraction','train/entropy_loss','train/value_loss')
    records={tag:[dict(step=int(z.step),value=z.value) for z in logs.Scalars(tag)] for tag in tags}
    decoded=[]
    for idx,s in zip(clist,saved['stats']):
        group,number=round(float(s[3]*32)),round(float(s[4]*100))
        decoded.append(dict(index=int(idx),map=MAPS[(group,number)].replace('_',' ').title(),
            x=round(float(s[5]*128)),y=round(float(s[6]*128)),party=round(float(s[0]*6)),
            badges=round(float(s[1]*16)),lead_level=round(float(s[13]*100)),lead_hp=float(s[7])))
    report=dict(
        model='runs/009_trial/model.zip',model_sha256=digest(checkpoint),parameters=sum(p.numel() for p in policy.parameters()),
        input_file='assets/imitation_anchors.npz',input_sha256=digest(dataset),
        input_provenance='Preserved trial 003 sampled play, seed 1202; archive row i stores the observation before action 4*i. Checkpoint 009 was evaluated offline on these recorded inputs.',
        reset_rgb='Seed 1202 reset; native RGB matched all three archived row-0 arrays after standard preprocessing. No actions taken.',
        action_order=ACTIONS,locations=decoded,tb_dir='tensorboard/009_trial_0',logs=records,
        experiments=dict(rollout=8192,environments=8,steps=1024,minibatch=512,epochs=6,
            gamma=.9995,gae_lambda=.98,clip_range=.2,target_kl=.025,learning_rate=.0001),
        initial_rewards=dict(new_tile=.02,new_story_flag=12,new_badge=50),initial_reward_reference='runs/001_trial/config.json; gold_env.py',
        source_files=['experiment.py','gold_env.py','runs/009_trial/config.json','work/prepare_anchors.py'])
    (HERE/'measurements.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
    print('Read-only extraction verified',report['parameters'],len(records['train/approx_kl']),len(clist))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('experiment_root',type=Path)
    extract(p.parse_args().experiment_root)
