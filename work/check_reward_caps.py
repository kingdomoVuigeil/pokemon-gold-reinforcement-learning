import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from gold_env import GoldEnv

def episode(cap_damage,cap_xp):
    env=GoldEnv({'start_states':['route29_battle.state'], 'battle_damage_reward':0.05,
                 'battle_damage_reward_cap':cap_damage,'xp_reward':0.01,'xp_reward_cap':cap_xp})
    env.reset(seed=1)
    total=0
    for i in range(600):
        _,reward,_,_,_=env.step(4)
        total+=reward
        if env.state['battle']==0: break
    result=(total,env.enemy_damage_total,env.state['xp'][0])
    env.close()
    return result

uncapped=episode(float('inf'),float('inf'))
capped=episode(5,0)
assert uncapped[1:]==capped[1:]==(14,151)
assert abs((uncapped[0]-capped[0])-(9*0.05+16*0.01))<1e-6
print({'uncapped':uncapped,'capped':capped,'difference':uncapped[0]-capped[0]})
env=GoldEnv({'start_states':['post_egg.state'],'return_home_reward':10})
env.reset(seed=42)
assert env.state['story'][1] and not env.state['story'][2]
assert env.state['map_name']=='ROUTE_30' and env.state['party']==1
print({'post_egg_reset':env.metrics()})
env.close()
