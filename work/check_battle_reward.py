import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gold_env import GoldEnv
env = GoldEnv({'start_states':['route29_battle.state'], 'battle_damage_reward':0.05, 'return_home_reward':5})
env.reset(seed=1)
initial = env.state['xp'][0]
start_hp = env.state['enemy_hp']
total = 0
for i in range(600):
    _, reward, _, _, _ = env.step(4)
    total += reward
    if env.state['battle'] == 0:
        break
print({'actions':i+1, 'initial_enemy_hp':start_hp, 'damage_recorded':env.enemy_damage_total,
       'initial_xp':initial, 'current_xp':env.state['xp'][0], 'reward':total, 'battle_mode':env.state['battle']})
env.pyboy.screen.image.save(Path(__file__).parent/'battle_reward_check.png')
assert env.enemy_damage_total > 0
env.close()
