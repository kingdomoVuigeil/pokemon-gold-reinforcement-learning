"""Capture a real policy-reached battle for optional training resets; record provenance."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import json
import numpy as np
import torch
from PIL import Image
import imageio_ffmpeg
from stable_baselines3 import PPO
from gold_env import GoldEnv, ROOT

torch.set_num_threads(2)
folder = ROOT / 'reports/battle_curriculum'
folder.mkdir(exist_ok=True)
model = PPO.load(ROOT / 'runs/003_trial/model.zip', device='cuda')
env = GoldEnv(evaluation=True)
obs, _ = env.reset(seed=1200)
writer = imageio_ffmpeg.write_frames(str(folder/'preparation.mp4'), (320,288), fps=15,
    codec='libx264', pix_fmt_out='yuv420p', output_params=['-preset','veryfast','-movflags','+faststart'])
writer.send(None)
try:
    for step in range(2048):
        action, _ = model.predict(obs, deterministic=True)
        obs, _, _, _, _ = env.step(int(action))
        frame = env.pyboy.screen.image.resize((320,288),Image.Resampling.NEAREST)
        writer.send(np.asarray(frame.convert('RGB')))
        if env.state['battle'] == 1 and env.state['enemy_max_hp'] > 0 and env.state['enemy_hp'] > 0:
            with (ROOT/'assets/route29_battle.state').open('wb') as f:
                env.pyboy.save_state(f)
            frame.save(folder/'captured_state.png')
            metrics = env.metrics()
            (folder/'provenance.json').write_text(json.dumps(dict(
                source_model='runs/003_trial/model.zip', seed=1200,
                actions=step+1, metrics=metrics, enemy_hp=env.state['enemy_hp'],
                enemy_max_hp=env.state['enemy_max_hp'], state='assets/route29_battle.state'),indent=2))
            break
    else:
        raise RuntimeError('No living wild opponent reached; no curriculum state created.')
finally:
    writer.close()
    env.close()
reader=imageio_ffmpeg.read_frames(str(folder/'preparation.mp4'))
metadata=next(reader)
count=sum(1 for _ in reader)
assert count == step+1
(folder/'notes.txt').write_text(
    'BATTLE CURRICULUM PREPARATION\n\n'
    'The existing trial 003 policy played from the normal New Bark reset with seed 1200.\n'
    f'After {step+1} actual actions it reached a living wild opponent on Route 29.\n'
    'The emulator state was saved for optional training resets, without changing health,\n'
    'experience, levels, story flags or position. This is curriculum preparation, not\n'
    'a new policy-quality evaluation. The 15-fps video records every action at 6x game\n'
    f'speed and all {count} frames decoded successfully. Canonical evaluations still\n'
    'begin in New Bark with no Pokemon. The prepared state bypasses early navigation\n'
    'only during a documented minority of training episodes, to practice the observed\n'
    'battle-menu failure. It must not be reported as independently learned progress.\n',encoding='utf-8')
print(json.dumps(metrics))
