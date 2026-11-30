from collections import Counter
import numpy as np
from gymnasium import spaces
from gold_env import GoldEnv, MAPS, SYMBOLS

CONTEXT_MAPS = ['NEW_BARK_TOWN','ELMS_LAB','ROUTE_29','CHERRYGROVE_CITY',
               'ROUTE_30','MR_POKEMONS_HOUSE','PLAYERS_HOUSE_1F','CHERRYGROVE_POKECENTER_1F',
               'ROUTE_31','ROUTE_31_VIOLET_GATE','VIOLET_CITY','VIOLET_GYM']

def one_hot(value, size):
    return [float(value == i) for i in range(size)]

def ui_flags(env):
    tiles=bytes(env.read('wTilemap',360))
    # Gold's uppercase character encoding, from matching charmap.asm. These
    # visible labels distinguish nested battle menus without choosing actions.
    def visible(word):return bytes(0x80+ord(c)-ord('A') for c in word) in tiles
    return visible('FIGHT'),visible('TACKLE') or visible('EMBER'),visible('DEL') and visible('END')

def achieved(state, target):
    if target == 'starter': return bool(state['story'][0])
    if target == 'lab_exit': return bool(state['story'][0]) and state['map_name'] == 'NEW_BARK_TOWN'
    if target == 'egg_exit': return bool(state['story'][1]) and state['map_name'] == 'ROUTE_30'
    if target == 'egg_delivery': return bool(state['story'][2])
    if target == 'violet_city': return state['map_name'] == 'VIOLET_CITY'
    if target == 'first_badge': return bool(state['story'][6]) and state['badges'] >= 1
    return False

class ContextGoldEnv(GoldEnv):
    """Read-only additional RAM observations, never a planner or action override.

    Legacy screens/map/stats keep their exact layout. `context` is versioned.
    Menu metadata may be stale outside menus; it is input, not a menu oracle.
    Evaluation resets use manifest saves with provenance, without progress edits.
    """
    def __init__(self, config=None, *, evaluation=False):
        super().__init__(config, evaluation=evaluation)
        self.observation_space.spaces['context'] = spaces.Box(0, 1, (211,), np.float32)

    def context(self):
        s = self.state
        values = [float(s['map_name']==name) for name in CONTEXT_MAPS]
        values += one_hot(min(s['x'],63),64) + one_hot(min(s['y'],63),64)
        values += one_hot(min(self.read('wScriptMode'),3),4)
        values += one_hot(min(self.read('wInputType'),7),8)
        values += one_hot((self.read('wPlayerDirection') >> 2) & 3,4)
        values += one_hot(min(s['battle'],2),3)
        for name in ('wStateFlags','wTextboxFlags','wTilePermissions'):
            values += [float(bool(self.read(name) & (1 << bit))) for bit in range(8)]
        for name in ('wMenuCursorX','wMenuCursorY','wMenuCursorPosition','wBattleMenuCursorPosition',
                     'wCurMoveNum','wWindowStackSize','wSpriteUpdatesEnabled'):
            values.append(min(self.read(name),16)/16)
        values += [self.read(name)/255 for name in ('wTileDown','wTileLeft','wTileRight','wTileUp')]
        values += [float(bool(s['story'][i])) for i in (0,1,2,6)]
        values += [(v & 63)/63 for v in self.read('wBattleMonPP',4)]
        main,moves,naming=ui_flags(self)
        values += [float(main),float(moves)]
        progress_step=self.stage_last_progress_step if self.stage_memory else self.last_progress_step
        values += [min((self.steps-progress_step)/512,1), float(s['party']>0),
                   min(self.read('wTextDelayFrames'),60)/60,float(self.read('wWindowStackSize')>0)]
        values.append(float(naming))
        previous_action=int(round(self.actions[0]*6))
        values += [float(previous_action==6),float(previous_action==4)]
        result = np.asarray(values,dtype=np.float32)
        assert result.shape == (211,), result.shape
        return result

    def _observation(self):
        obs = super()._observation()
        obs['context'] = self.context()
        return obs

    def reset(self, *, seed=None, options=None):
        # GoldEnv chooses canonical state for evaluation. Allow ONLY explicit
        # manifest states here; the parent evaluation behavior stays unchanged.
        was_evaluation = self.evaluation
        self.evaluation = False
        try:
            for attempt in range(16):
                obs, info = super().reset(seed=seed if attempt==0 else None,options=options)
                if was_evaluation or not achieved(self.state,self.config.get('target','egg_exit')):break
            else:raise RuntimeError('All sampled curriculum starts already satisfy the training goal; fix the curriculum')
        finally:
            self.evaluation = was_evaluation
        self.target = self.config.get('target','egg_exit')
        self.target_seen = achieved(self.state,self.target)
        self.context_counts = Counter()
        self.stall_total = self.stall_streak = self.longest_stall = 0
        self.milestones = {}
        self.initial_story = self.state['story'].copy()
        self.previous_location = (self.state['map_name'],self.state['x'],self.state['y'])
        self.initial_script = self.read('wScriptMode')
        self.guide_max = self._guide()
        self.battle_records=[];self.current_battle=None;self.run_latched=False
        if self.state['battle']:self._begin_battle()
        return obs,info

    def _begin_battle(self):
        self.current_battle=dict(mode='wild' if self.state['battle']==1 else 'trainer',start_action=self.steps,
            start_xp=sum(self.state['xp']),start_trainers=self.state['trainers'],run_attempts=0,
            start_hp=sum(self.state['hp'])/max(1,sum(self.state['max_hp'])),last_run_hp=None)

    def _battle_before(self,action):
        if not self.state['battle']:return
        if self.current_battle is None:self._begin_battle()
        main=ui_flags(self)[0]
        run=main and self.read('wMenuCursorX')==2 and self.read('wMenuCursorY')==2 and int(action)==4
        if run and not self.run_latched:
            self.current_battle['run_attempts']+=1
            hp=int.from_bytes(bytes(self.read('wBattleMonHP',2)),'big')
            maximum=int.from_bytes(bytes(self.read('wBattleMonMaxHP',2)),'big')
            self.current_battle['last_run_hp']=hp/max(1,maximum)
            from v3.combat import battle_info
            info=battle_info(self)
            self.current_battle['last_run_can_damage']=any(pp>0 and power*effect>0 for pp,power,effect in zip(info['pp'],info['power'],info['effect']))
        self.run_latched=run

    def _battle_after(self,previous_battle):
        if not previous_battle and self.state['battle']:self._begin_battle()
        if not previous_battle or self.state['battle'] or self.current_battle is None:return 0.
        battle=self.current_battle;code=self.read('wBattleResult')&0x7f
        gained=sum(self.state['xp'])-battle['start_xp']
        won=code==0 and (gained>0 or self.state['trainers']>battle['start_trainers'] or self.state['enemy_hp']==0)
        outcome='win' if won else 'loss' if code==1 else 'fled' if code==2 and battle['run_attempts'] else 'other'
        battle.update(outcome=outcome,result_code=code,end_action=self.steps,xp_gain=max(0,gained),
                      healthy_flee=outcome=='fled' and (battle['last_run_hp'] or 0)>=.35)
        battle['unnecessary_flee']=bool(battle['healthy_flee'] and battle.get('last_run_can_damage',True))
        battle['resource_flee']=bool(outcome=='fled' and not battle.get('last_run_can_damage',True))
        self.battle_records.append(battle);self.current_battle=None;self.run_latched=False
        return (self.config.get('combat_win_reward',0) if won else
                -self.config.get('healthy_flee_penalty',0) if battle['unnecessary_flee'] else 0.)

    def _guide(self):
        if not self.config.get('early_guide_reward',0): return 0.0
        from v2.teacher import early_potential
        return early_potential(self.state)

    def step(self, action):
        previous_battle=self.state['battle'];self._battle_before(action)
        obs,reward,terminated,truncated,info = super().step(action)
        reward+=self._battle_after(previous_battle)
        s=self.state
        kind='battle' if s['battle'] else 'script' if self.read('wScriptMode') else 'overworld_or_menu'
        self.context_counts[kind]+=1
        loc=(s['map_name'],s['x'],s['y'])
        # Stationary battle/dialogue is counted separately, never called a wall stall.
        stationary = loc==self.previous_location and kind=='overworld_or_menu'
        self.stall_streak = self.stall_streak+1 if stationary else 0
        self.stall_total += int(stationary)
        self.longest_stall=max(self.longest_stall,self.stall_streak)
        self.previous_location=loc
        from gold_env import STORY_NAMES
        for i,name in enumerate(STORY_NAMES):
            if s['story'][i]>self.initial_story[i] and name not in self.milestones:
                self.milestones[name]=self.steps
        for goal in ('lab_exit','egg_exit','egg_delivery','violet_city','first_badge'):
            if achieved(s,goal) and goal not in self.milestones: self.milestones[goal]=self.steps
        potential=self._guide()
        reward += max(0,potential-self.guide_max)*self.config.get('early_guide_reward',0)
        self.guide_max=max(self.guide_max,potential)
        success=achieved(s,self.target)
        if success and not self.target_seen:
            reward+=self.config.get('target_reward',30)
            self.target_seen=True
            if not self.evaluation: terminated=True
        if terminated or truncated: info['game']=self.metrics()
        return obs,reward,terminated,truncated,info

    def metrics(self):
        result=super().metrics()
        result.update(target=getattr(self,'target',self.config.get('target','egg_exit')),
                      target_success=getattr(self,'target_seen',False),
                      stationary_overworld_steps=getattr(self,'stall_total',0),
                      longest_stationary_streak=getattr(self,'longest_stall',0),
                      context_steps=dict(getattr(self,'context_counts',{})),
                      milestone_actions=dict(getattr(self,'milestones',{})))
        battles=getattr(self,'battle_records',[])
        result.update(battles_started=len(battles)+int(getattr(self,'current_battle',None) is not None),
            battles_won=sum(b['outcome']=='win' for b in battles),
            wild_battles_won=sum(b['outcome']=='win' and b['mode']=='wild' for b in battles),
            trainer_battles_won=sum(b['outcome']=='win' and b['mode']=='trainer' for b in battles),
            battles_fled=sum(b['outcome']=='fled' for b in battles),
            battles_lost=sum(b['outcome']=='loss' for b in battles),
            healthy_flees=sum(b['healthy_flee'] for b in battles),battle_records=list(battles))
        result.update(unnecessary_flees=sum(b.get('unnecessary_flee',b['healthy_flee']) for b in battles),
                      resource_flees=sum(b.get('resource_flee',False) for b in battles))
        return result

    def save_progress(self,relative_path):
        from gold_env import ROOT
        from pathlib import Path
        path=(ROOT/'assets'/relative_path).resolve()
        assert path.is_relative_to((ROOT/'assets/v2_progress').resolve())
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists():raise FileExistsError(path)
        with path.open('wb') as f:self.pyboy.save_state(f)
        return str(path)

    def begin_next_observations(self):
        # The next specialist also receives local input history; global metrics,
        # game position, health and story remain unchanged.
        self.stage_memory=False
        return self.begin_return_observations()
