"""Collect early-game policy observations for an imitation retention penalty."""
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
folder=ROOT/'reports/imitation_anchors'
folder.mkdir(exist_ok=True)
(folder/'notes.txt').write_text('EARLY-GAME OBSERVATION COLLECTION\n\nModel 003 sampled play from canonical New Bark, seed 1202. Save observations every fourth action until the Mystery Egg is obtained. These observations will constrain imitation updates to preserve the parent policy on early-game states. This is data preparation, not a new model result. No scripted actions or progress edits.\n')
model=PPO.load(ROOT/'runs/003_trial/model.zip',device='cuda')
torch.manual_seed(1202)
env=GoldEnv({'episode_steps':9001},evaluation=True)
obs,_=env.reset(seed=1202)
rows={k:[] for k in obs}
writer=imageio_ffmpeg.write_frames(str(folder/'preparation.mp4'),(320,288),fps=15,codec='libx264',pix_fmt_out='yuv420p',output_params=['-preset','veryfast','-movflags','+faststart'])
writer.send(None)
frames=0
try:
    for step in range(9000):
        if step%4==0:
            for k in rows: rows[k].append(obs[k].copy())
        action,_=model.predict(obs,deterministic=False)
        obs,_,_,_,_=env.step(int(action))
        if step%4==0:
            frame=env.pyboy.screen.image.resize((320,288),Image.Resampling.NEAREST)
            writer.send(np.asarray(frame.convert('RGB'))); frames+=1
        if env.state['story'][1]: break
    metrics=env.metrics()
    frame.save(folder/'last_frame.png')
finally:
    writer.close(); env.close()
reader=imageio_ffmpeg.read_frames(str(folder/'preparation.mp4')); next(reader)
assert sum(1 for _ in reader)==frames
np.savez_compressed(ROOT/'assets/imitation_anchors.npz',**{k:np.stack(v) for k,v in rows.items()})
result=dict(actions=step+1,examples=len(rows['stats']),metrics=metrics,video_frames=frames)
(folder/'result.json').write_text(json.dumps(result,indent=2))
with (folder/'notes.txt').open('a') as f: f.write('\nRESULT\n'+json.dumps(result,indent=2)+'\nAll video frames decoded successfully.\n')
print(json.dumps(result))
