"""Neural-only diagnostic from the later curriculum state, not canonical play."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import argparse,json
import numpy as np
import torch
from PIL import Image,ImageDraw
import imageio_ffmpeg
from stable_baselines3 import PPO
from gold_env import GoldEnv,ROOT

p=argparse.ArgumentParser(); p.add_argument('--model',required=True); p.add_argument('--folder',required=True)
args=p.parse_args(); folder=ROOT/args.folder; folder.mkdir(parents=True,exist_ok=True)
(folder/'notes.txt').write_text('NEURAL RETURN-CURRICULUM DIAGNOSTIC\n\nStarts from post_egg.state, not from the beginning of the game. Two neural-only runs: deterministic and sampled, seeds 778 and 779, up to 4096 actions. No teacher actions are used. This check diagnoses imitation generalization on its subtask; it must not be counted as a canonical full-game success. The canonical evaluation is recorded separately.\nModel: '+args.model+'\n')
torch.set_num_threads(2); model=PPO.load(args.model,device='cuda'); results=[]
for i in range(2):
    torch.manual_seed(778+i)
    env=GoldEnv({'start_states':['post_egg.state'],'episode_steps':4097,'stuck_reset_steps':4097})
    obs,_=env.reset(seed=778+i); mode='deterministic' if i==0 else 'sampled'
    writer=imageio_ffmpeg.write_frames(str(folder/f'{mode}.mp4'),(320,320),fps=15,codec='libx264',pix_fmt_out='yuv420p',output_params=['-preset','veryfast','-movflags','+faststart']); writer.send(None)
    frames=0; counts=np.zeros(7,dtype=int)
    try:
        for step in range(4096):
            action,_=model.predict(obs,deterministic=i==0); counts[int(action)]+=1
            obs,_,_,_,_=env.step(int(action)); success=bool(env.state['story'][2])
            if step%4==0 or success or step==4095:
                frame=Image.new('RGB',(320,320),'#101b2b'); frame.paste(env.pyboy.screen.image.resize((320,288),Image.Resampling.NEAREST),(0,32))
                draw=ImageDraw.Draw(frame); draw.text((4,2),'NEURAL POLICY - POST-EGG START',fill='white'); draw.text((4,17),f'{mode} | action {step+1}',fill='white')
                writer.send(np.asarray(frame)); frames+=1
                if step%1024==0 or success or step==4095: frame.save(folder/f'{mode}_{step+1:05d}.png')
            if success: break
        metrics=env.metrics()
    finally:
        writer.close(); env.close()
    reader=imageio_ffmpeg.read_frames(str(folder/f'{mode}.mp4')); next(reader); assert sum(1 for _ in reader)==frames
    results.append(dict(mode=mode,seed=778+i,success=success,metrics=metrics,actions=step+1,action_counts=counts.tolist(),video_frames=frames))
(folder/'evaluation.json').write_text(json.dumps(results,indent=2))
with (folder/'notes.txt').open('a') as f: f.write('\nRESULTS\n'+json.dumps(results,indent=2)+'\nAll MP4 frames decoded successfully.\n')
print(json.dumps(results))
