"""Gold-specific, memory-grounded Gymnasium environment (no Red imports)."""
from __future__ import annotations
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import gymnasium as gym
from gymnasium import spaces
import numpy as np
from pyboy import PyBoy

ROOT = Path(__file__).resolve().parent
ROM = ROOT / "assets/PokemonGold.gbc"
ROM_SHA1 = "d8b8a3600a465308c9953dfa04f0081c05bdcb94"
ACTIONS = ["down", "left", "right", "up", "a", "b", "start"]


def read_symbols():
    symbols = {}
    for line in (ROOT / "assets/pokegold.sym").read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"([0-9A-Fa-f]+):([0-9A-Fa-f]+) (\S+)", line)
        if match:
            symbols[match[3]] = (int(match[1], 16), int(match[2], 16))
    return symbols


def read_events():
    result = {}
    value = 0
    for line in (ROOT / "vendor/pokegold/constants/event_flags.asm").read_text().splitlines():
        fields = line.split(";")[0].strip().split()
        if not fields:
            continue
        if fields[0] in ("const_def", "const_next"):
            value = int(fields[1], 0) if len(fields) > 1 else 0
        elif fields[0] == "const_skip":
            value += int(fields[1], 0) if len(fields) > 1 else 1
        elif fields[0] == "const":
            result[fields[1]] = value
            value += 1
    return result


def read_maps():
    result = {}
    group, number = 0, 0
    source = ROOT / "vendor/pokegold/constants/map_constants.asm"
    for line in source.read_text().splitlines():
        s = line.split(";")[0].strip()
        if s.startswith("newgroup "):
            group += 1
            number = 0
        elif s.startswith("map_const "):
            number += 1
            result[(group, number)] = s.split()[1].rstrip(",")
    return result


SYMBOLS = read_symbols()
EVENTS = read_events()
MAPS = read_maps()
STORY_NAMES = [
    "EVENT_GOT_A_POKEMON_FROM_ELM", "EVENT_GOT_MYSTERY_EGG_FROM_MR_POKEMON",
    "EVENT_GAVE_MYSTERY_EGG_TO_ELM", "EVENT_LEARNED_TO_CATCH_POKEMON",
    "EVENT_GOT_TOGEPI_EGG_FROM_ELMS_AIDE", "EVENT_GOT_BICYCLE",
    "EVENT_BEAT_FALKNER", "EVENT_BEAT_BUGSY", "EVENT_BEAT_WHITNEY",
    "EVENT_BEAT_MORTY", "EVENT_BEAT_CHUCK", "EVENT_BEAT_JASMINE",
    "EVENT_BEAT_PRYCE", "EVENT_BEAT_CLAIR", "EVENT_CLEARED_SLOWPOKE_WELL",
    "EVENT_GOT_HM01_CUT", "EVENT_GOT_HM03_SURF", "EVENT_BEAT_ELITE_FOUR",
]
STORY_IDS = [EVENTS[n] for n in STORY_NAMES]
TRAINER_IDS = [v for k, v in EVENTS.items() if k.startswith("EVENT_BEAT_")]


def verify_assets():
    if hashlib.sha1(ROM.read_bytes()).hexdigest() != ROM_SHA1:
        raise ValueError("Gold ROM does not match the reference version")
    for name, expected in {"wPartyCount": 0xDA22, "wMapGroup": 0xDA00,
                           "wJohtoBadges": 0xD57C, "wEventFlags": 0xD7B7}.items():
        assert SYMBOLS[name][1] == expected, (name, SYMBOLS[name])


def return_progress_potential(state, version=1):
    """Optional training guide after receiving the egg; no emulator mutations."""
    if version == 2:
        from navigation import potential
        return potential(state)
    if not state["story"][1] or state["story"][2]:
        return 0.0
    name, x, y = state["map_name"], state["x"], state["y"]
    if name == "ROUTE_30":
        return 1.0 + min(y, 53)/53
    if name == "CHERRYGROVE_CITY":
        return 2.0 + min(x, 39)/39
    if name == "ROUTE_29":
        return 3.0 + min(x, 59)/59
    if name == "NEW_BARK_TOWN":
        return 4.0 + max(0, 1-(abs(x-6)+abs(y-3))/32)
    if name == "ELMS_LAB":
        return 5.0 + max(0, 1-(abs(x-4)+abs(y-2))/16)
    return 0.0


class GoldEnv(gym.Env):
    metadata = {"render_modes": ["rgb_array", "human"], "render_fps": 15}

    def __init__(self, config=None, *, visible=False, evaluation=False):
        self.config = dict(config or {})
        self.evaluation = evaluation
        self.max_steps = self.config.get("episode_steps", 32768)
        self.action_frames = self.config.get("action_frames", 24)
        self.pyboy = PyBoy(str(ROM), window="SDL2" if visible else "null",
                           sound_emulated=False, cgb=True)
        self.pyboy.set_emulation_speed(0)
        self.pyboy.rtc_lock_experimental(True)
        if self.pyboy.cartridge_title != "POKEMON_GLDAAU":
            raise ValueError("Expected Pokemon Gold")
        self.action_space = spaces.Discrete(len(ACTIONS))
        self.observation_space = spaces.Dict({
            "screens": spaces.Box(0, 255, (72, 80, 3), np.uint8),
            "map": spaces.Box(0, 255, (48, 48, 1), np.uint8),
            "stats": spaces.Box(0.0, 1.0, (40 + len(STORY_NAMES),), np.float32),
        })
        self.closed = False

    def read(self, name, count=1):
        bank, addr = SYMBOLS[name]
        if count == 1:
            return int(self.pyboy.memory[bank, addr] if 0xD000 <= addr < 0xE000 else self.pyboy.memory[addr])
        return list(self.pyboy.memory[bank, addr:addr+count] if 0xD000 <= addr < 0xE000 else self.pyboy.memory[addr:addr+count])

    def game_state(self):
        party = min(6, self.read("wPartyCount"))
        levels, hp, max_hp, xp = [], [], [], []
        for i in range(1, 7):
            if i <= party:
                levels.append(min(self.read(f"wPartyMon{i}Level"), 100))
                hp.append(int.from_bytes(bytes(self.read(f"wPartyMon{i}HP", 2)), "big"))
                max_hp.append(int.from_bytes(bytes(self.read(f"wPartyMon{i}MaxHP", 2)), "big"))
                xp.append(int.from_bytes(bytes(self.read(f"wPartyMon{i}Exp", 3)), "big"))
            else:
                levels.append(0); hp.append(0); max_hp.append(0); xp.append(0)
        event_bits = np.unpackbits(np.asarray(self.read("wEventFlags", 256), dtype=np.uint8), bitorder="little")
        story = event_bits[STORY_IDS].astype(np.float32)
        badges = self.read("wJohtoBadges").bit_count() + self.read("wKantoBadges").bit_count()
        group, number = self.read("wMapGroup"), self.read("wMapNumber")
        return dict(group=group, number=number, x=self.read("wXCoord"), y=self.read("wYCoord"),
                    map_name=MAPS.get((group, number), f"{group}:{number}"), party=party,
                    levels=levels, hp=hp, max_hp=max_hp, xp=xp, story=story,
                    enemy_hp=int.from_bytes(bytes(self.read("wEnemyMonHP", 2)), "big"),
                    enemy_max_hp=int.from_bytes(bytes(self.read("wEnemyMonMaxHP", 2)), "big"),
                    enemy_species=self.read("wEnemyMonSpecies"),
                    cherrygrove_scene=self.read("wCherrygroveCitySceneID"),
                    badges=badges, battle=self.read("wBattleMode"), trainers=int(event_bits[TRAINER_IDS].sum()))

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        states = self.config.get("start_states", ["new_bark.state"])
        state_name = "new_bark.state" if self.evaluation else states[int(self.np_random.integers(len(states)))]
        with (ROOT / "assets" / state_name).open("rb") as f:
            self.pyboy.load_state(f)
        # Standard in-game fast text option; no progress/health values are changed.
        self.pyboy.memory[1, SYMBOLS["wOptions"][1]] = (self.read("wOptions") & ~7) | 1
        self.pyboy.tick(int(self.np_random.integers(1, 65)), True)
        self.steps = 0
        self.last_progress_step = 0
        self.state = self.game_state()
        self.initial = self.state
        self.story_max = self.state["story"].copy()
        self.badges_max = self.state["badges"]
        self.level_max = sum(self.state["levels"])
        self.xp_max = sum(self.state["xp"])
        self.trainers_max = self.state["trainers"]
        self.return_progress_max = return_progress_potential(self.state, self.config.get("return_guide_version", 1))
        self.enemy_damage_total = 0
        self.trainer_damage_total = 0
        self.visits = Counter()
        self.heatmaps = {}
        self.seen_maps = set()
        self.stage_memory = False
        self.history = np.zeros((72, 80, 3), np.uint8)
        self.actions = np.zeros(3, np.float32)
        self.deaths = 0
        self.return_sum = 0.0
        self.start_state = state_name
        self._observe_position()
        return self._observation(), {}

    def begin_return_observations(self):
        """Start specialist-local agent memory without resetting the game or score.

        The trained specialist normally starts with empty visit/action/frame
        history. Keep the canonical evaluation ledger intact, but give that
        specialist its own new memory at handoff. No emulator call or RAM write.
        """
        if self.stage_memory:
            raise RuntimeError('Return observation memory already initialized')
        self.stage_memory = True
        self.stage_visits = Counter()
        self.stage_heatmaps = {}
        self.stage_seen_maps = set()
        self.stage_last_progress_step = self.steps
        self.history.fill(0)
        self.actions.fill(0)
        self._track_stage_position()
        return self._observation()

    def _track_stage_position(self):
        s=self.state
        if s['battle']!=0 or (s['group'],s['number']) not in MAPS:
            return
        key=(s['group'],s['number'],s['x'],s['y'])
        if key not in self.stage_visits:
            self.stage_last_progress_step=self.steps
        self.stage_visits[key]+=1
        heat=self.stage_heatmaps.setdefault(key[:2],np.zeros((280,280),np.uint8))
        heat[s['y']+12,s['x']+12]=min(255,64+int(np.log1p(self.stage_visits[key])*32))
        self.stage_seen_maps.add(key[:2])

    def _observe_position(self):
        s = self.state
        if s["battle"] != 0 or (s["group"], s["number"]) not in MAPS:
            return False, False
        key = (s["group"], s["number"], s["x"], s["y"])
        new_tile = key not in self.visits
        new_map = key[:2] not in self.seen_maps
        self.visits[key] += 1
        heat = self.heatmaps.setdefault(key[:2], np.zeros((280, 280), np.uint8))
        heat[s["y"]+12, s["x"]+12] = min(255, 64 + int(np.log1p(self.visits[key])*32))
        self.seen_maps.add(key[:2])
        if self.stage_memory:
            self._track_stage_position()
        return new_tile, new_map

    def _observation(self):
        pixels = self.pyboy.screen.ndarray[:, :, :3]
        small = pixels.reshape(72, 2, 80, 2, 3).mean(axis=(1, 3, 4)).astype(np.uint8)
        self.history = np.roll(self.history, 1, axis=2)
        self.history[:, :, 0] = small
        s = self.state
        heatmaps=self.stage_heatmaps if self.stage_memory else self.heatmaps
        visits=self.stage_visits if self.stage_memory else self.visits
        seen_maps=self.stage_seen_maps if self.stage_memory else self.seen_maps
        last_progress=self.stage_last_progress_step if self.stage_memory else self.last_progress_step
        heat = heatmaps.get((s["group"], s["number"]))
        local = np.zeros((24, 24), np.uint8) if heat is None else heat[s["y"]:s["y"]+24, s["x"]:s["x"]+24]
        local = np.repeat(np.repeat(local, 2, axis=0), 2, axis=1)[:, :, None]
        hp = [min(1, a/max(1,b)) for a,b in zip(s["hp"], s["max_hp"])]
        features = np.asarray([
            s["party"]/6, s["badges"]/16, min(s["battle"],2)/2,
            s["group"]/32, min(s["number"],100)/100,
            min(s["x"],128)/128, min(s["y"],128)/128,
            *hp, *[l/100 for l in s["levels"]],
            *[min(np.log1p(v)/np.log(2000001),1) for v in s["xp"]],
            *self.actions,
            *[float(bool(self.read("wJohtoBadges") & (1 << i))) for i in range(8)],
            min((self.steps-last_progress)/2048,1),
            min(len(visits)/2000,1), min(len(seen_maps)/20,1),
            float(s["party"] > 0 and sum(s["hp"]) == 0),
            *s["story"],
        ], dtype=np.float32)
        # Keep layout fixed across all reward/settings experiments.
        assert features.shape == self.observation_space["stats"].shape, features.shape
        return {"screens":self.history.copy(), "map":local, "stats":features}

    def step(self, action):
        previous = self.state
        self.pyboy.button(ACTIONS[int(action)], 8)
        self.pyboy.tick(self.action_frames-1, False)
        if not self.pyboy.tick(1, True):
            raise EOFError("Game window closed")
        self.steps += 1
        self.actions = np.roll(self.actions, 1)
        self.actions[0] = int(action)/6
        self.state = s = self.game_state()
        new_tile, new_map = self._observe_position()
        new_story = np.maximum(s["story"] - self.story_max, 0)
        new_badges = max(0, s["badges"]-self.badges_max)
        new_levels = max(0, sum(s["levels"])-self.level_max)
        new_xp = max(0, sum(s["xp"])-self.xp_max)
        new_trainers = max(0, s["trainers"]-self.trainers_max)
        potential = return_progress_potential(s, self.config.get("return_guide_version", 1))
        new_return_progress = max(0.0, potential-self.return_progress_max)
        self.return_progress_max = max(self.return_progress_max, potential)
        enemy_damage = 0
        if (previous["battle"] > 0 and s["battle"] == previous["battle"]
                and s["enemy_max_hp"] == previous["enemy_max_hp"]
                and s["enemy_species"] == previous["enemy_species"]):
            enemy_damage = min(s["enemy_max_hp"], max(0, previous["enemy_hp"]-s["enemy_hp"]))
        rewarded_enemy_damage = min(enemy_damage, max(0, self.config.get("battle_damage_reward_cap", float("inf"))-self.enemy_damage_total))
        trainer_damage = enemy_damage if s["battle"] == 2 else 0
        rewarded_trainer_damage = min(trainer_damage, max(0, self.config.get("trainer_damage_reward_cap", 200)-self.trainer_damage_total))
        rewarded_xp = min(new_xp, 300, max(0, self.config.get("xp_reward_cap", float("inf"))-(self.xp_max-sum(self.initial["xp"]))))
        self.enemy_damage_total += enemy_damage
        self.trainer_damage_total += trainer_damage
        self.story_max = np.maximum(self.story_max, s["story"])
        self.badges_max = max(self.badges_max, s["badges"])
        self.level_max = max(self.level_max, sum(s["levels"]))
        self.xp_max = max(self.xp_max, sum(s["xp"]))
        self.trainers_max = max(self.trainers_max, s["trainers"])
        reward = (new_tile * self.config.get("exploration_reward", 0.02)
                  + new_map * self.config.get("map_reward", 0.5)
                  + float(new_story.sum()) * self.config.get("story_reward", 12.0)
                  + new_badges * 50.0 + new_levels * 0.5
                  + rewarded_xp * self.config.get("xp_reward", 0.002)
                  + new_trainers * 2.0
                  + new_return_progress * self.config.get("return_home_reward", 0.0)
                  + rewarded_enemy_damage * self.config.get("battle_damage_reward", 0.0)
                  + rewarded_trainer_damage * self.config.get("trainer_damage_reward", 0.0))
        progress = new_tile or new_map or new_story.any() or new_badges or new_levels or new_xp or new_trainers
        progress = progress or (new_return_progress > 0 and self.config.get("return_home_reward", 0) > 0)
        progress = progress or (enemy_damage > 0 and self.config.get("battle_damage_reward", 0) > 0)
        progress = progress or (trainer_damage > 0 and self.config.get("trainer_damage_reward", 0) > 0)
        if progress:
            self.last_progress_step = self.steps
            if self.stage_memory:
                self.stage_last_progress_step = self.steps
        if previous["party"] and sum(previous["hp"]) > 0 and s["party"] and sum(s["hp"]) == 0:
            self.deaths += 1
            reward -= 2.0
        idle = self.steps - self.last_progress_step
        if idle > 128:
            reward -= self.config.get("idle_penalty", 0.002)
        self.return_sum += reward
        truncated = self.steps >= self.max_steps
        if not self.evaluation:
            truncated = truncated or idle >= self.config.get("stuck_reset_steps", 2048)
        terminal_story = self.config.get("terminate_on_story_event")
        terminated = bool(not self.evaluation and terminal_story in STORY_NAMES
                          and new_story[STORY_NAMES.index(terminal_story)] > 0)
        return self._observation(), float(reward), terminated, truncated, {"game":self.metrics()} if truncated or terminated else {}

    def metrics(self):
        s = self.state
        gained_story = [name for name, bit, initial in zip(STORY_NAMES, self.story_max, self.initial["story"]) if bit > initial]
        # Objective is identical across reward variants; it is not PPO's reward.
        objective = (100 * (self.badges_max-self.initial["badges"]) + 20*len(gained_story)
                     + 3*max(0,self.level_max-sum(self.initial["levels"]))
                     + 2*len(self.seen_maps) + 0.01*len(self.visits))
        return dict(steps=self.steps, map=s["map_name"], x=s["x"], y=s["y"],
                    starter=bool(self.story_max[0]), party=s["party"],
                    max_level=max(s["levels"]), level_sum=sum(s["levels"]),
                    experience_gain=max(0, self.xp_max-sum(self.initial["xp"])),
                    trainers_defeated=max(0, self.trainers_max-self.initial["trainers"]),
                    battle_mode=s["battle"],
                    cherrygrove_scene=s["cherrygrove_scene"],
                    enemy_damage_total=self.enemy_damage_total,
                    trainer_damage_total=self.trainer_damage_total,
                    return_progress_max=float(self.return_progress_max),
                    badges=self.badges_max, story_count=len(gained_story), story_events=gained_story,
                    unique_tiles=len(self.visits), unique_maps=len(self.seen_maps),
                    visited_maps=sorted(MAPS.get(k,str(k)) for k in self.seen_maps),
                    deaths=self.deaths, idle_steps=self.steps-self.last_progress_step,
                    objective=float(objective), shaped_return=float(self.return_sum), start_state=self.start_state)

    def snapshot(self):
        return {"metrics":self.metrics(), "screen":self.pyboy.screen.ndarray[:,:,:3].copy()}

    def render(self):
        return self.pyboy.screen.ndarray[:,:,:3].copy()

    def close(self):
        if not self.closed:
            self.pyboy.stop(save=False)
            self.closed = True
