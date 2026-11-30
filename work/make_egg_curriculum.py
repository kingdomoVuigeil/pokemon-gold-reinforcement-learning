"""Record policy-reached post-egg state for a documented return-task curriculum."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import json
import numpy as np
import torch
from PIL import Image
import imageio_ffmpeg
from stable_baselines3 import PPO
from gold_env import GoldEnv, ROOT

torch.set_num_threads(2)
torch.manual_seed(1202)
folder=ROOT/'reports/egg_curriculum'
folder.mkdir(exist_ok=True)
(folder/'notes.txt').write_text('POST-EGG CURRICULUM PREPARATION\n\nAttempting to capture an ordinary policy-reached state after receiving the Mystery Egg and leaving Mr. Pokemon\'s house. This is training-state preparation, not a new trained-model result. The complete actual preparation rollout is recorded. No game memory is edited.\n')
model=PPO.load(ROOT/'runs/003_trial/model.zip',device='cuda')
torch.manual_seed(1202)
env=GoldEnv({'episode_steps':20001},evaluation=True)
obs,_=env.reset(seed=1202)
writer=imageio_ffmpeg.write_frames(str(folder/'preparation.mp4'),(320,288),fps=15,codec='libx264',pix_fmt_out='yuv420p',output_params=['-preset','veryfast','-movflags','+faststart'])
writer.send(None)
found=False
frames=0
try:
    for step in range(20000):
        action,_=model.predict(obs,deterministic=False)
        obs,_,_,_,_=env.step(int(action))
        found=bool(env.state['story'][1] and env.state['map_name']=='ROUTE_30' and env.state['battle']==0 and env.render().mean()>25)
        if step%4==0 or found:
            frame=env.pyboy.screen.image.resize((320,288),Image.Resampling.NEAREST)
            writer.send(np.asarray(frame.convert('RGB')))
            frames+=1
        if found:
            with (ROOT/'assets/post_egg.state').open('wb') as f: env.pyboy.save_state(f)
            frame.save(folder/'captured_state.png')
            break
    metrics=env.metrics()
finally:
    writer.close()
    env.close()
reader=imageio_ffmpeg.read_frames(str(folder/'preparation.mp4'))
metadata=next(reader)
decoded=sum(1 for _ in reader)
assert decoded==frames
result=dict(found=found,source_model='runs/003_trial/model.zip',seed=1202,actions=step+1,
            frames=frames,metrics=metrics,state='assets/post_egg.state' if found else None)
(folder/'provenance.json').write_text(json.dumps(result,indent=2))
with (folder/'notes.txt').open('a') as f:
    f.write('\nRESULT\n'+json.dumps(result,indent=2)+'\n\nVideo records every fourth action at 15 fps (24x game speed), with every encoded frame decoded successfully. Canonical evaluation resets remain in New Bark with no Pokemon; any use of this later state is confined to documented training curriculum resets.\n')
print(json.dumps(result))
if not found: raise SystemExit('Post-egg state was not reached; no curriculum state may be used.')
