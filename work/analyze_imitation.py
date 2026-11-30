import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from collections import defaultdict
import numpy as np
import torch
from stable_baselines3 import PPO
from gold_env import MAPS,ROOT,ACTIONS

torch.set_num_threads(2)
with np.load(ROOT/'assets/return_demonstrations_expanded.npz') as packed: data={k:packed[k] for k in packed.files}
model=PPO.load(ROOT/'runs/011_trial/warm_start.zip',device='cuda')
groups=defaultdict(lambda:dict(count=0,errors=0,confusions=defaultdict(int)))
for start in range(0,len(data['actions']),256):
    obs={k:data[k][start:start+256] for k in ('screens','map','stats')}
    predictions,_=model.predict(obs,deterministic=True)
    for j,pred in enumerate(predictions):
        row=start+j; stats=data['stats'][row]; key=(round(float(stats[3])*32),round(float(stats[4])*100))
        group=groups[MAPS.get(key,str(key))]; group['count']+=1
        target=int(data['actions'][row])
        if pred!=target:
            group['errors']+=1; group['confusions'][f'{ACTIONS[target]} -> {ACTIONS[int(pred)]}']+=1
result=dict(model='runs/011_trial/warm_start.zip',warning='Training-label fit, not gameplay evaluation',groups=dict(groups))
(ROOT/'reports/imitation_011_by_map.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result,indent=2))
