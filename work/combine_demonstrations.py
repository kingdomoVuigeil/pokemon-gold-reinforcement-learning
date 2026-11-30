import sys,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
from gold_env import ROOT

names=['return_demonstration']+[f'return_demo_{i}' for i in list(range(801,807))+list(range(811,817))]
sources=[]; arrays=[]
for name in names:
    result=json.loads((ROOT/f'reports/{name}/result.json').read_text())
    if not result['success']: continue
    path=ROOT/f'assets/{name}.npz'; data=np.load(path)
    sources.append(dict(name=name,examples=len(data['actions']),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    arrays.append({k:data[k] for k in data.files})
assert len(sources)>=7, 'Insufficient successful demonstrations'
combined={k:np.concatenate([a[k] for a in arrays]) for k in arrays[0]}
np.savez_compressed(ROOT/'assets/return_demonstrations_expanded.npz',**combined)
report=dict(sources=sources,examples=len(combined['actions']),actions=np.bincount(combined['actions'],minlength=7).tolist(),
            note='All sources are scripted training data, six with exploratory perturbations. They are not neural-policy successes.')
(ROOT/'reports/expanded_demonstrations.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report))
