"""Read-only combat observations and a TRAINING-ONLY demonstrator.

The neural combat policy selects every evaluation button. This module's teacher
is never invoked by evaluation. Game memory is never changed by these helpers.
"""
from functools import lru_cache
import re
import numpy as np
from gymnasium import ObservationWrapper,spaces
from gold_env import ROOT
from v2.environment import ContextGoldEnv,one_hot,ui_flags

@lru_cache(None)
def move_table():
    types={};number=0
    for line in (ROOT/'vendor/pokegold/constants/type_constants.asm').read_text().splitlines():
        s=line.split(';')[0].strip()
        if s.startswith('const_next '):number=int(s.split()[1])
        elif s.startswith('const '):types[s.split()[1]]=number;number+=1
    moves={0:dict(power=0,type=0,accuracy=0)}
    for line in (ROOT/'vendor/pokegold/data/moves/moves.asm').read_text().splitlines():
        s=line.strip()
        if not s.startswith('move '):continue
        parts=[p.strip() for p in s[5:].split(',')]
        moves[len(moves)]=dict(power=int(parts[2]),type=types[parts[3]],accuracy=int(parts[4]))
    matchups={}
    for line in (ROOT/'vendor/pokegold/data/types/type_matchups.asm').read_text().splitlines():
        m=re.match(r'\s*db (\w+),\s*(\w+),\s*(\w+)',line)
        if m and m[1] in types and m[2] in types:
            matchups[types[m[1]],types[m[2]]]={'NO_EFFECT':0,'NOT_VERY_EFFECTIVE':.5,'SUPER_EFFECTIVE':2}.get(m[3],1)
    return moves,matchups

def word(env,text):
    return bytes(0x80+ord(c)-ord('A') for c in text) in bytes(env.read('wTilemap',360))

def battle_info(env):
    main,oldmoves,naming=ui_flags(env)
    # TYPE is the move-menu panel label, independent of the selected move name.
    moves=bool(not main and (oldmoves or word(env,'TYPE')))
    hp=int.from_bytes(bytes(env.read('wBattleMonHP',2)),'big')
    maxhp=int.from_bytes(bytes(env.read('wBattleMonMaxHP',2)),'big')
    own_types=set(env.read('wBattleMonType1',2));enemy_types=set(env.read('wEnemyMonType1',2))
    table,matchups=move_table();ids=env.read('wBattleMonMoves',4);pp=[p&63 for p in env.read('wBattleMonPP',4)]
    power=[];effect=[]
    for move in ids:
        spec=table.get(move,table[0]);e=1.
        for enemy in enemy_types:e*=matchups.get((spec['type'],enemy),1.)
        power.append(spec['power']*spec['accuracy']/100*(1.5 if spec['type'] in own_types else 1))
        effect.append(e)
    return dict(main=main,moves=moves,naming=naming,bag=word(env,'ITEM') or word(env,'BALL'),
                party=word(env,'CANCEL') and not main and not moves,
                hp=hp/max(1,maxhp),enemy_hp=env.state['enemy_hp']/max(1,env.state['enemy_max_hp']),
                ids=ids,pp=pp,power=power,effect=effect,x=env.read('wMenuCursorX'),y=env.read('wMenuCursorY'),
                position=env.read('wMenuCursorPosition'),move_cursor=env.read('wCurMoveNum'))

def combat_observation(env):
    b=battle_info(env)
    v=[b[k] for k in ('main','moves','naming','bag','party','hp','enemy_hp')]
    v+=one_hot(min(env.state['battle'],2),3)
    v+=one_hot(min(b['x'],2),3)+one_hot(min(b['y'],5),6)+one_hot(min(b['position'],5),6)
    v+=one_hot(min(b['move_cursor'],3),4)
    v += [p/63 for p in b['pp']]+[min(p/375,1) for p in b['power']]+[e/4 for e in b['effect']]
    v += [env.read('wBattleMonLevel')/100,env.read('wEnemyMonLevel')/100]
    v += one_hot(int(round(env.actions[0]*6)),7)
    # Explicit availability avoids confusing zero PP with a nearly-empty move.
    # Append only: existing 50-input checkpoints retain their original schema.
    v += [float(pp>0 and power>0 and effect>0) for pp,power,effect in zip(b['pp'],b['power'],b['effect'])]
    return np.clip(np.asarray(v,np.float32),0,1)

COMBAT_SIZE=54

def resource_policy_input(vector,schema='resource-v2'):
    """Remove stale menu metadata; preserve live X/Y and actual move resources.

    This is observation preprocessing, never an action override. Old checkpoints
    retain their original inputs; new policies explicitly store this schema.
    """
    x=np.array(vector,copy=True)
    x[...,19:29]=0  # selection metadata updates on confirmation, not movement
    x[...,43:50]=np.where((x[...,2]>.5)[...,None],x[...,43:50],0)
    irrelevant=(x[...,8]>.5)[...,None]&((x[...,33:37]==0)|(x[...,37:41]==0))
    x[...,29:33]=np.where(irrelevant,0,x[...,29:33])
    if schema=='resource-v3':
        dialogue=~((x[...,0]>.5)|(x[...,1]>.5))
        # Cursor and move resources are stale/irrelevant during message boxes.
        # Keep visible UI flags (including party/bag/naming), so the learned
        # policy can distinguish confirmation from cancellation.
        for begin,end in ((5,19),(29,43),(50,54)):
            x[...,begin:end]=np.where(dialogue[...,None],0,x[...,begin:end])
    return x

def teacher_action(env,allow_emergency_escape=True):
    """Demonstration labels only; no hard action filter in neural playback."""
    return demonstration_action(battle_info(env),env.state['battle'],int(round(env.actions[0]*6)),allow_emergency_escape)

def demonstration_action(b,battle_kind,previous_action=4,allow_emergency_escape=True):
    """Training labels from read-only features, also used for data augmentation."""
    if b['naming']:return 4 if previous_action==6 else 6
    usable=[i for i in range(4) if b['ids'][i] and b['pp'][i]>0]
    damaging=[i for i in usable if b['power'][i]*b['effect'][i]>0]
    emergency=battle_kind==1 and allow_emergency_escape and (
        (b['hp']<=.18 and b['enemy_hp']>.25) or not damaging)
    if b['main']:
        x,y=(2,2) if emergency else (1,1)
        if b['y']!=y:return 0 if b['y']<y else 3
        if b['x']!=x:return 2 if b['x']<x else 1
        return 4
    if b['moves']:
        if emergency:return 5
        best=max(usable,key=lambda i:b['power'][i]*b['effect'][i]) if usable else 0
        current=max(0,b['y']-1)
        if current!=best:return 0 if current<best else 3
        return 4
    if b['bag'] or b['party']:return 5
    return 4

class CombatGoldEnv(ContextGoldEnv):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.observation_space.spaces['combat']=spaces.Box(0,1,(COMBAT_SIZE,),np.float32)
    def _observation(self):
        obs=super()._observation();obs['combat']=combat_observation(self)
        assert obs['combat'].shape==(COMBAT_SIZE,),obs['combat'].shape
        return obs
    def step(self,action):
        obs,r,done,truncated,info=super().step(action)
        if self.config.get('target')=='battle_win' and self.battle_records:
            self.target_seen=self.battle_records[-1]['outcome']=='win'
            r+=8 if self.target_seen else -4
            done=True;info['game']=self.metrics()
        return obs,r,done,truncated,info

class CombatOnly(ObservationWrapper):
    def __init__(self,env):
        super().__init__(env);self.observation_space=spaces.Dict({'combat':env.observation_space['combat']})
    def observation(self,observation):
        x=observation['combat']
        schema=self.env.config.get('resource_context')
        return {'combat':resource_policy_input(x,schema) if schema else x}
