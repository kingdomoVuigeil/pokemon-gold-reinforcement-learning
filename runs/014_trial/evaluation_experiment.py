"""Train/evaluate a Gold policy. Every evaluation produces an actual MP4 rollout."""
from __future__ import annotations
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import time

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
import numpy as np
import torch
from torch import nn
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor
from stable_baselines3.common.vec_env import SubprocVecEnv, VecTransposeImage
from stable_baselines3.common.monitor import Monitor
from gold_env import GoldEnv, ROOT, verify_assets, ACTIONS, MAPS, STORY_NAMES


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")
    for attempt in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp, path)


class GoldFeatures(BaseFeaturesExtractor):
    def __init__(self, observation_space):
        super().__init__(observation_space, features_dim=256)
        self.image = nn.Sequential(nn.Conv2d(3, 16, 5, stride=2), nn.ReLU(),
                                   nn.Conv2d(16, 32, 3, stride=2), nn.ReLU(),
                                   nn.Conv2d(32, 32, 3, stride=2), nn.ReLU(),
                                   nn.AdaptiveAvgPool2d((4, 4)), nn.Flatten())
        self.map_net = nn.Sequential(nn.Conv2d(1, 8, 5, stride=2), nn.ReLU(),
                                     nn.Conv2d(8, 16, 3, stride=2), nn.ReLU(),
                                     nn.AdaptiveAvgPool2d((3, 3)), nn.Flatten())
        self.combine = nn.Sequential(nn.Linear(512 + 144 + observation_space["stats"].shape[0], 256), nn.ReLU())

    def forward(self, observations):
        return self.combine(torch.cat((self.image(observations["screens"]),
                                        self.map_net(observations["map"]),
                                        observations["stats"]), dim=1))


def env_factory(config, rank, evaluation=False):
    def create():
        torch.set_num_threads(1)
        return Monitor(GoldEnv(config, evaluation=evaluation))
    return create


def make_vec(config, count, seed, evaluation=False):
    env = SubprocVecEnv([env_factory(config, i, evaluation) for i in range(count)], start_method="spawn")
    env.seed(seed)
    return VecTransposeImage(env)


class TrainingCallback(BaseCallback):
    def __init__(self, run, seconds):
        super().__init__()
        self.run, self.seconds = Path(run), seconds
        self.started = time.monotonic()
        self.last_status = self.last_save = 0
        self.episodes = []
        self.first_steps = None

    def _on_step(self):
        elapsed = time.monotonic() - self.started
        if self.first_steps is None:
            self.first_steps = self.num_timesteps - self.training_env.num_envs
        for info in self.locals.get("infos", []):
            if "game" in info:
                self.episodes.append(info["game"])
                self.episodes = self.episodes[-100:]
        if elapsed - self.last_status >= 20:
            games = self.training_env.env_method("metrics")
            write_json(self.run / "training_status.json", dict(
                phase="training", pid=os.getpid(), elapsed_seconds=elapsed, budget_seconds=self.seconds,
                total_steps=self.num_timesteps, new_steps=self.num_timesteps-self.first_steps,
                actions_per_second=(self.num_timesteps-self.first_steps)/max(elapsed,1),
                updates=int(self.model._n_updates), current_games=games, recent_episodes=self.episodes,
                updated=datetime.now().astimezone().isoformat()))
            self.last_status = elapsed
        if elapsed - self.last_save >= 180:
            self.model.save(self.run / "checkpoint")
            self.last_save = elapsed
        return (elapsed < self.seconds and not (ROOT / "STOP.flag").exists()
                and not (self.run / "END_TRAINING.flag").exists())


def train(run):
    run = Path(run)
    config = json.loads((run / "config.json").read_text())
    if (ROOT / "navigation.py").exists():
        shutil.copy2(ROOT / "navigation.py", run / "navigation.py")
    verify_assets()
    torch.set_num_threads(2)
    env = make_vec(config, config.get("n_envs", 8), config.get("seed", 42))
    callback = TrainingCallback(run, config["duration_seconds"])
    started = time.monotonic()
    try:
        policy_kwargs = dict(features_extractor_class=GoldFeatures, net_arch=dict(pi=[128], vf=[128]))
        kwargs = dict(n_steps=config.get("n_steps", 1024), batch_size=512,
                      n_epochs=config.get("n_epochs", 4), learning_rate=config.get("learning_rate", 0.0003),
                      gamma=0.9995, gae_lambda=0.98, ent_coef=config.get("ent_coef", 0.008),
                      target_kl=0.025, device="cuda" if torch.cuda.is_available() else "cpu",
                      tensorboard_log=str(ROOT / "tensorboard"), verbose=1, seed=config.get("seed", 42))
        parent = config.get("parent_model")
        if parent:
            model = PPO.load(parent, env=env, **kwargs)
        else:
            model = PPO("MultiInputPolicy", env, policy_kwargs=policy_kwargs, **kwargs)
        if config.get("imitation_run") == run.name:
            from imitation import warm_start
            warm_start(model, config, run, ROOT)
        model.learn(total_timesteps=1_000_000_000, callback=callback, reset_num_timesteps=not bool(parent),
                    tb_log_name=run.name, progress_bar=False)
        model.save(run / "model")
        result = dict(elapsed_seconds=time.monotonic()-started, total_steps=model.num_timesteps,
                      new_steps=model.num_timesteps-(callback.first_steps or 0),
                      updates=model._n_updates, model=str(run / "model.zip"),
                      device=str(model.device), finished=datetime.now().astimezone().isoformat())
        write_json(run / "training_result.json", result)
        print(json.dumps(result), flush=True)
    finally:
        env.close()


def draw_grid(snapshots, actions, step, horizon, label, random_baseline=False):
    canvas = Image.new("RGB", (640, 704), "#101b2b")
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 13)
    except OSError:
        font = ImageFont.load_default()
    for i, item in enumerate(snapshots):
        x, y = (i % 2)*320, (i // 2)*320
        canvas.paste(Image.fromarray(item["screen"]).resize((320, 288), Image.Resampling.NEAREST), (x, y+32))
        m = item["metrics"]
        mode = "random buttons" if random_baseline else ("deterministic" if i<2 else "sampled policy")
        draw.text((x+5,y+2), f"Game {i+1} | {mode}", fill="white", font=font)
        draw.text((x+5,y+17), f"Starter {int(m['starter'])}  Lv {m['max_level']}  Badges {m['badges']}", fill="#9ae5bb", font=font)
    draw.text((8,646), f"{label[:72]} | actions {step}/{horizon}", fill="white", font=font)
    draw.text((8,664), "Actual emulator rollout | 24x game speed | no audio", fill="#b6c7db", font=font)
    draw.text((8,682), "All four trials reset outside the player's house in New Bark Town.", fill="#b6c7db", font=font)
    return np.asarray(canvas)


def return_phase_mask(obs, after_house_exit):
    ready=obs['stats'][:,-17]>=0.5
    if after_house_exit:
        group,number=next(key for key,name in MAPS.items() if name=='MR_POKEMONS_HOUSE')
        in_house=(np.rint(obs['stats'][:,3]*32)==group) & (np.rint(obs['stats'][:,4]*100)==number)
        ready &= ~in_house
    return ready


def policy_actions(model, obs, deterministic, early_model=None, after_house_exit=False, return_active=None):
    """Optional two-network policy: the egg flag routes to the return specialist.

    Both branches choose buttons with neural policies. No path planner or teacher
    runs here. The milestone flag is already part of the fixed observation.
    """
    if early_model is None:
        return model.predict(obs, deterministic=deterministic)[0]
    before_egg = ~return_phase_mask(obs,after_house_exit) if return_active is None else ~return_active
    actions = np.empty(len(before_egg), dtype=np.int64)
    for selected, mask in ((early_model, before_egg), (model, ~before_egg)):
        if mask.any():
            actions[mask] = selected.predict({k:v[mask] for k,v in obs.items()}, deterministic=deterministic)[0]
    return actions


def evaluate(run, model_path=None, horizon=8192, seed=1200):
    run = Path(run)
    run.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(2)
    # Fixed environment/reward/horizon for comparisons; training curriculum is excluded.
    config = dict(episode_steps=horizon+100, action_frames=24, start_states=["new_bark.state"])
    env = make_vec(config, 4, seed, evaluation=True)
    model = PPO.load(model_path, device="cuda" if torch.cuda.is_available() else "cpu") if model_path else None
    run_config = json.loads((run / 'config.json').read_text()) if (run / 'config.json').exists() else {}
    shutil.copy2(Path(__file__), run / 'evaluation_experiment.py')
    shutil.copy2(ROOT / 'gold_env.py', run / 'evaluation_gold_env.py')
    write_json(run / 'evaluation_config.json', run_config)
    early_path = run_config.get('evaluation_early_model')
    after_house_exit = run_config.get('evaluation_switch_after_house_exit',False)
    local_return_memory = run_config.get('evaluation_local_return_memory',False)
    return_active=np.zeros(4,dtype=bool)
    handoff_actions=[None]*4
    early_model = PPO.load(early_path, device=model.device) if early_path and model else None
    obs = env.reset()
    seen_story=obs['stats'][:,-len(STORY_NAMES):]>0.5
    milestone_actions=[{} for _ in range(4)]
    rngs = [np.random.default_rng(seed+i) for i in range(4)]
    if model:
        torch.manual_seed(seed)
    video = run / "evaluation.mp4"
    writer = imageio_ffmpeg.write_frames(str(video), (640,704), fps=15, codec="libx264",
                                        pix_fmt_in="rgb24", pix_fmt_out="yuv420p", quality=7,
                                        output_params=["-preset","veryfast","-movflags","+faststart"])
    writer.send(None)
    start = time.monotonic()
    frames = 0
    action_counts = np.zeros((4, len(ACTIONS)), dtype=np.int64)
    try:
        for step in range(horizon):
            if model:
                if early_model and local_return_memory:
                    new_stage=return_phase_mask(obs,after_house_exit) & ~return_active
                    for index in np.flatnonzero(new_stage):
                        refreshed=env.env_method('begin_return_observations',indices=[int(index)])[0]
                        for key,value in refreshed.items():
                            obs[key][index]=np.transpose(value,(2,0,1)) if key in ('screens','map') else value
                        handoff_actions[index]=step
                    return_active |= new_stage
                active=return_active if early_model and local_return_memory else None
                deterministic = policy_actions(model, {k:v[:2] for k,v in obs.items()}, True, early_model, after_house_exit,active[:2] if active is not None else None)
                sampled = policy_actions(model, {k:v[2:] for k,v in obs.items()}, False, early_model, after_house_exit,active[2:] if active is not None else None)
                actions = np.concatenate((deterministic, sampled))
            else:
                actions = np.asarray([rng.integers(7) for rng in rngs])
            action_counts[np.arange(4), actions] += 1
            obs, rewards, dones, infos = env.step(actions)
            assert not dones.any(), "Evaluation must not silently reset"
            current_story=obs['stats'][:,-len(STORY_NAMES):]>0.5
            for game_index,event_index in np.argwhere(current_story & ~seen_story):
                milestone_actions[int(game_index)][STORY_NAMES[int(event_index)]]=step+1
            seen_story |= current_story
            if step % 4 == 0 or step == horizon-1:
                snapshots = env.env_method("snapshot")
                frame = draw_grid(snapshots, actions, step+1, horizon, run.name if model else "Random-action baseline (all games random)", model is None)
                writer.send(frame)
                frames += 1
                if step % 1024 == 0 or step == horizon-1:
                    Image.fromarray(frame).save(run / f"frame_{step+1:05d}.png")
            if step % 256 == 0:
                write_json(run / "evaluation_status.json", dict(phase="evaluation", actions=step+1,
                    horizon=horizon, elapsed_seconds=time.monotonic()-start, model=str(model_path), updated=datetime.now().astimezone().isoformat()))
        games = env.env_method("metrics")
        for i, game in enumerate(games):
            game["action_counts"] = dict(zip(ACTIONS, action_counts[i].tolist()))
            game['milestone_actions']=milestone_actions[i]
    finally:
        writer.close()
        env.close()
    # Verify the produced MP4 can actually be decoded, including its last frame.
    reader = imageio_ffmpeg.read_frames(str(video), pix_fmt="rgb24")
    metadata = next(reader)
    decoded = 0
    for frame in reader:
        decoded += 1
        if decoded == 1:
            Image.frombytes("RGB", (640,704), frame).save(run / "video_first_frame.png")
    if decoded:
        Image.frombytes("RGB", (640,704), frame).save(run / "video_last_frame.png")
    if decoded != frames or not decoded:
        raise ValueError(f"Video verification failed: wrote {frames}, decoded {decoded}")
    result = dict(model=str(model_path) if model else None, early_model=early_path, switch_after_house_exit=after_house_exit,
                  local_return_memory=local_return_memory,handoff_actions=handoff_actions,
                  policy_architecture='two neural policies, egg-flag stage routing' if early_model else 'single neural policy', games=games,
                  mean_objective=float(np.mean([g["objective"] for g in games])),
                  starter_rate=float(np.mean([g["starter"] for g in games])),
                  mean_story=float(np.mean([g["story_count"] for g in games])),
                  max_badges=max(g["badges"] for g in games),
                  max_level=max(g["max_level"] for g in games),
                  mean_maps=float(np.mean([g["unique_maps"] for g in games])),
                  horizon=horizon, seeds=list(range(seed,seed+4)),
                  policy_modes=["deterministic","deterministic","sampled","sampled"] if model else ["random"]*4,
                  video=str(video), video_frames=decoded, video_duration=metadata["duration"],
                  elapsed_seconds=time.monotonic()-start, finished=datetime.now().astimezone().isoformat())
    write_json(run / "evaluation.json", result)
    print(json.dumps(result), flush=True)
    return result


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    p = argparse.ArgumentParser()
    p.add_argument("mode", choices=["train", "evaluate"])
    p.add_argument("--run", required=True)
    p.add_argument("--model")
    p.add_argument("--horizon", type=int, default=8192)
    args = p.parse_args()
    if args.mode == "train":
        train(args.run)
    else:
        evaluate(args.run, args.model, args.horizon)
