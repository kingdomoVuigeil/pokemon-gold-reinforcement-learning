"""Five explicitly labelled policy-search families, with frozen neural weights.

Only observations and ordinary buttons are used. Hybrid heuristics are never
presented as a learned neural result. Search changes policy parameters, not PPO.
"""
from collections import Counter, defaultdict, deque
from functools import lru_cache
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import numpy as np
import torch
from stable_baselines3 import PPO
from v2.model import policy_observation
from v2.environment import ui_flags
from v3.combat import battle_info, word

LANES = ('baseline', 'temperature', 'exploration', 'battle', 'hybrid')
BASE_PARAMS = {
    'baseline': dict(temperature=0.0, exploration=0.0, stall_after=128, emergency_hp=0.0, pp_weight=0.0),
    'temperature': dict(temperature=0.75, exploration=0.0, stall_after=128, emergency_hp=0.0, pp_weight=0.0, guided_after_delivery=False),
    'exploration': dict(temperature=0.55, exploration=0.22, stall_after=32, emergency_hp=0.0, pp_weight=0.0, guided_after_delivery=False),
    'battle': dict(temperature=0.65, exploration=0.0, stall_after=128, emergency_hp=0.1, pp_weight=0.15, guided_after_delivery=False),
    'hybrid': dict(temperature=0.5, exploration=0.3, stall_after=24, emergency_hp=0.08, pp_weight=0.1, skip_optional_sudowoodo=True),
}
LABELS = {
    'baseline': 'Frozen greedy neural baseline + trainer RUN guard',
    'temperature': 'Neural temperature search + battle recovery + shared scripted route when adopted',
    'exploration': 'Neural exploration + battle recovery + shared scripted route when adopted',
    'battle': 'Neural navigation + scripted battle and shared route when adopted',
    'hybrid': 'HYBRID scripted route through Rising Badge + battles; not neural-only',
}
BOUNDS = {'temperature':(0.15,1.6),'exploration':(.05,.65),'stall_after':(12,256),
          'emergency_hp':(0,.18),'pp_weight':(0,.5)}

def _summary_key(summary):
    return tuple(summary.get('aggregate_rank', []))


def _source(summary, kind):
    return dict(lane=summary['lane'],generation=summary['generation'],kind=kind,
                summary_path=summary.get('summary_path'),source_session=summary.get('source_session'),
                origin_generation=summary.get('origin_generation',summary['generation']))

def choose_params(lane, generation, summaries, seed=0):
    """Cross-lane evidence informs successors; preserve one fixed control lane.

    Completed five-game batches only. Select a same-family parent by objective
    rank (never reward); copy a compatible temperature from the best other
    non-hybrid batch, then mutate. Negative stall/flee evidence changes limits.
    """
    if lane not in LANES: raise ValueError('Unknown policy lane')
    params = deepcopy(BASE_PARAMS[lane])
    rationale = ['Starting policy family: '+LABELS[lane]]
    valid = [s for s in summaries if s.get('completed') and s.get('completed_runs') == 5
             and s.get('generation', 0) < generation and s.get('aggregate_rank')]
    if lane == 'baseline':
        return params, rationale+['Fixed control: no parameter mutation or cross-lane adoption.'], []
    rationale.append('Current labelled hybrid controller revision: preserve the verified route through Morty, capture and actual Surf; obtain and teach Strength without deleting Surf, visit Lighthouse Jasmine before Cianwood medicine, cross ordinary sea water, solve Chuck boulders, return medicine and defeat Jasmine. After three measured Chuck losses, try Jasmine first and then return; six losses pause that frontier for review. Badge identities are explicit. Earlier routes, capture restock, battle recovery and bounded Smokescreen remain inherited. Neural weights remain frozen; scripted intermediate milestones are not neural learning or Hall of Fame success.')
    rationale.append('Current six-badge extension: ordinary Surf across Route42, Lake Red Gyarados battle with at most six existing capture balls, Lance agreement, security switch, both grunt password retalks, office and transmitter doors, three Electrode fights without RUN, HM06 gift and Pryce ice sliding for actual Glacier Badge. HM possession is distinct from learned field moves. Navigation remains scripted with frozen neural weights; seven badges are not Hall of Fame success.')
    rationale.append('Measured level-up repair: decline optional Swift through its actual Yes/No prompts when the four-move learner still has a fire attack, preserving Flame Wheel/Flamethrower and HMs rather than deleting the first move. This is a shared guided-policy menu guard; baseline is unchanged.')
    rationale.append('Seven-badge extension: return to Goldenrod, earn actual BasementKey, solve underground switches3-2-1, use emergency return switch after warehouse reset, receive CardKey and defeat the final RadioTower executive. Restore actual fire PP before the rival and keep that requirement latched across maps until the nurse heals. Teach Whirlpool while preserving Surf/Strength; optionally obtain Poliwag through bounded Ecruteak fishing and one verified purchase of up to12 Poke Balls preserving3000cash. These are scripted preparations and intermediate story milestones, not learned Waterfall or League success.')
    rationale.append('Current eighth-badge extension: cross Route44, solve Ice Path slides and four real Strength boulder falls, obtain and actually teach HM07 when a compatible carrier exists, solve Blackthorn bridges, fight Clair, use ordinary Whirlpool and collect Dragon Fang for the actual Rising Badge. A bounded five-Full-Heal purchase preserves 3000 cash; at most two actual paralysis cures are used per Clair attempt. Six observed Clair losses stage safely for review. After Rising, return to Blackthorn Center. Bounded carrier capture preserves its original budgets and reports actual switch, damage and ball usage. Eight badges are intermediate progress; no Elite Four or Hall of Fame success is implied, and neural weights remain frozen.')
    rationale.append('Fresh counterexamples repaired: Ice B2 receiving-only warp coordinates remain traversable ice, allowing the true boulder-assisted slide. Before Clair, guided candidates buy at most one X Attack for500 while preserving3000 cash; only a healthy, status-free Strength lead at the first Dragonair command may use it. Actual item debit and Attack stage7->8 are required. Two matched earned-state comparisons changed six-loss stops into zero-loss Clair wins, but fresh confirmation is still required; original six-loss cap remains.')
    rationale.append('Eight-badge continuation candidate: ordinary descent to New Bark, Surf and actual Waterfall through Tohjo, Route26 free MaxElixer and real healing, Victory Road/rival, Indigo nurse and bounded paid supplies, then ordered Elite Four and Lance. Finite existing-item recovery requires item debit plus actual lead effect between fights. Only the strict canonical Hall conjunction can claim completion; navigation/flags alone cannot. These stages remain scripted with frozen weights and require fresh evaluation.')
    rationale.append('Seven-hour continuation resource repair: bounded Ecruteak recovery buys up to12 Poke Balls for2400, with12 actual throw limit and unchanged1600-button/20-cast/2-target guards. Exhausted recovery with no compatible carrier stages explicitly. After an observed League loss and actual Indigo nurse restoration, at most one exact-deficit refill may spend6000 beyond the initial7500 while keeping3000 cash; three-loss cap stays. Startup kept the verified ordinary ThunderPunch shop/Cut-deleter/teaching candidate disabled; the current Review02 cohort decision below enables it only for the exploratory hybrid arm, without claiming faster completion.')
    rationale.append('Chuck counterexample repair: after one actually observed Chuck loss, teach Strength to the Quilava/Typhlosion lead only when Ember is redundant with a stronger learned fire move. Replace only Ember through ordinary menus; preserve the stronger fire move, Cut, Smokescreen and the separate Surf carrier. This improves damage before Hypnosis can prolong the fight; it does not guarantee immunity to sleep. No loss-cap increase or new stat-scoring policy.')
    rng = np.random.default_rng(seed + generation*1009 + LANES.index(lane)*997)
    parents = [s for s in valid if s.get('lane') == lane and isinstance(s.get('params'),dict)]
    sources=[];parent=None
    if parents:
        parent=max(parents,key=_summary_key)
        params.update({k:v for k,v in parent['params'].items() if k in params})
        sources.append(_source(parent,'same-family parent'))
        rationale.append('Inherited the best completed five-game same-family batch by real objective milestones.')
    peers=[s for s in valid if s.get('lane') in ('temperature','exploration','battle') and s.get('params',{}).get('temperature',0)>0]
    if peers:
        peer=max(peers,key=_summary_key)
        if generation==1 and parent and 'temperature' in parent['params']:
            params['temperature']=deepcopy(parent['params']['temperature'])
            rationale.append('First-generation source comparison preserves the selected same-family parent temperature exactly. Peer-temperature blending is deferred until generation2; other inherited numeric settings are unchanged. Selected-parent provenance still determines whether this is an exact match to the preceding session.')
        else:
            params['temperature']=.7*params['temperature']+.3*float(peer['params']['temperature'])
            sources.append(_source(peer,'shared temperature evidence'))
            rationale.append('Blended a compatible action temperature from the best completed peer batch. This transfer changes temperature only; any scripted route adoption is recorded separately.')
    if generation>1:
        keys=['temperature']
        if lane in ('exploration','hybrid'):keys+=['exploration','stall_after']
        if lane in ('battle','hybrid'):keys+=['emergency_hp','pp_weight']
        key=keys[(generation-2)%len(keys)]
        old=params[key]
        if key=='stall_after':params[key]=int(round(old*float(rng.choice([.7,1.3]))))
        elif key=='emergency_hp':params[key]=old+float(rng.choice([-.04,.04]))
        else:params[key]=old*float(rng.choice([.8,1.2]))
        low,high=BOUNDS[key];params[key]=float(np.clip(params[key],low,high))
        if key=='stall_after':params[key]=int(params[key])
        rationale.append(f'Mutation: {key} {old:g} -> {params[key]:g}.')
        if parents:
            last=max(parents,key=lambda s:s['generation'])
            runs=last.get('runs',[])
            if lane in ('exploration','hybrid') and any(r.get('longest_stationary_streak',0)>1000 for r in runs):
                params['stall_after']=max(12,int(params['stall_after']*.8))
                rationale.append('Previous batch contained a >1000-action stationary stall: shorten recovery trigger.')
            if lane in ('battle','hybrid') and any(r.get('unnecessary_flees',0)>0 for r in runs):
                params['emergency_hp']=max(0,params['emergency_hp']-.04)
                rationale.append('Unnecessary escape evidence: reduce emergency escape threshold.')
    else:rationale.append('First generation starts from defaults or preserved prior-session evidence.')
    # The previous search showed 180/501 Violet arrivals for the hybrid, zero
    # for each neural navigation family. Transfer the measured route behavior,
    # not merely another scalar temperature. This remains explicitly scripted.
    route_peers=[s for s in valid if
                 (s.get('lane')=='hybrid' or
                  (s.get('lane')==lane and s.get('params',{}).get('guided_after_delivery'))) and
                 any(r.get('violet_reached') for r in s.get('runs',[]))]
    # Evaluate the parent whose parameters we actually copied. An unselected
    # guided batch's success does not prove an older unguided parent can route.
    selected_violet=bool(parent and any(r.get('violet_reached') for r in parent.get('runs',[])))
    if lane in ('temperature','exploration','battle') and route_peers and not selected_violet:
        peer=max(route_peers,key=_summary_key)
        params['guided_after_delivery']=True
        sources.append(_source(peer,'shared scripted post-delivery navigation'))
        rationale.append('The selected parent has no Violet arrival, while a completed scripted-route batch reached it. Retain or adopt that ordinary-button post-delivery route and healing; preserve this family\'s battle/exploration settings. This is a labelled hybrid policy, not learned neural navigation.')
    if lane=='hybrid' and params.get('skip_optional_sudowoodo',False):
        rationale.append('Hybrid candidate intentionally uses RUN only for the optional wild Sudowoodo quest encounter, whose ordinary game script clears the roadblock after escape. Other fights retain their existing behavior, trainer RUN stays guarded, and raw flee counters remain visible. This is a quest skip, not a Sudowoodo victory.')
    # Fixed review02 cohorts are applied AFTER inheritance. Numeric search
    # parameters may inherit, but old dictionaries cannot silently switch arms.
    supported=lane in ('exploration','battle','hybrid')
    params['prepare_clair_strength']=True
    params['lance_battle_healing']=supported
    params['lance_status_cure']=supported
    params['league_hp_recoveries']=5 if supported else 4
    params['thunderpunch_candidate']=lane=='hybrid'
    rationale.append('Review02 shared Clair readiness: before Clair, guided families teach actual HM04 Strength only when lead Ember is redundant with a stronger fire move. Replace only Ember and preserve stronger Fire/Cut/Smokescreen. This repaired a missing-move defect; fresh counterexamples still lose despite Strength/XAttack, so original six-loss cap remains.')
    if supported:
        rationale.append('Review02 shared bounded Lance support: at most two real Hyper Potions below halfHP and two existing Full Heals for actual paralysis above halfHP, each with independent effect plus exact inventory-debit proof. Existing item menus own inputs exclusively; lowHP healing has priority. Limits180HP-helper/160status-helper buttons per actual Lance encounter, original three-League-loss cap, one Indigo refill and7500/6000spend caps with3000reserve stay. Initial/refill targets are five recovery-equivalents, not guaranteed five Hyper Potions. Three matched earned-save comparisons yielded one prepared Hall induction with status cure versus zero controls; two candidates still lost. This is not canonical fresh success or a reliability guarantee.')
    else:
        rationale.append('Review02 temperature comparison control: four/four HP recovery-equivalent targets, no in-battle Lance HP healing or paralysis cure, ThunderPunch off. It shares the existing route/Clair readiness repair only. Frozen baseline remains a separate unchanged control.')
    rationale.append('Review04 recorded-stall repair: recognize Gold graphic Pack menus, wait with B while command labels redraw before the active cursor exists, then read the actual visible command cursor. Existing item helpers keep ownership. In wild battles only, actual partial-trapping turns or Mean Look suppress impossible RUN and use normal combat until escape becomes legal. Exact saved-state tests changed a 2048-action Lance menu stall into prepared Hall and a Fire Spin RUN loop into a40-action Ponyta win. Prepared rescues are not canonical fresh proofs. Routes, neural weights, model observations, item/cash budgets and retry caps stay unchanged; the fixed baseline bypasses these search-only guards.')
    if lane=='hybrid':
        rationale.append('Review02 exploratory HYBRID coverage arm: same bounded HP/status support plus ordinary Goldenrod TM41 purchase and actual Blackthorn Cut deletion/ThunderPunch teaching after Rising. Real shop/deletion/teaching were verified. One legitimately upgraded pre-Lance action-set ablation reached Hall with AND without allowing move9; ThunderPunch defeated early opponents faster but totalHall took1112 versus1091actions, and the lead fainted before the final enemy. No faster full-game or necessary-coverage claim is justified. Fresh runs now measure added route cost and PP effects; comparisons involve multiple features. PP gate waivers remain OFF, all weights frozen.')
    else:
        rationale.append('ThunderPunch remains disabled in this family. No PP readiness waiver is adopted. Only strict canonical ordered Elite Four/Lance/Hall proof can count full completion.')
    return params,rationale,sources


def carrier_prerequisite_blocked(carrier,supply,map_name):
    """Hold a failed carrier search, allowing its still-unused shop trip."""
    if not carrier or not carrier.failure or carrier.compatible_slot or map_name!='ECRUTEAK_CITY':return False
    if supply and (supply.active or (carrier.needs_balls and not supply.failure and not supply.completed)):return False
    return True


def search_battle_info(env):
    """A move name in dialogue is not proof that the move-selection panel is open.

    The frozen observation schema remains unchanged. Only these labelled search
    policies use the visible TYPE or Disabled panel to identify a fight menu.
    This dismisses the measured 'learned EMBER!' trap with A instead of trying
    to move an invisible cursor for thousands of actions.
    """
    info=battle_info(env)
    info['legacy_moves']=info['moves']
    info['disabled_move']=env.read('wDisabledMove')
    # Gold's MoveInfoBox replaces TYPE with mixed-case "Disabled!" at
    # (1,10). A full-screen word search would also match battle narrative.
    disabled_panel=bytes(env.read('wTilemap',360)[201:209])==bytes((0x83,0xA8,0xB2,0xA0,0xA1,0xAB,0xA4,0xA3))
    # Gold Pack's pocket title is a graphics strip, not the word ITEM/BALL.
    # Only an actual Pack header plus active cursor may override text matches;
    # Full Heal's description otherwise looks like dialogue to the legacy UI.
    # Item helpers retain first ownership; this affects ordinary battle fallback.
    tiles=list(env.read('wTilemap',360))
    info['graphic_pack']=bool(tiles[:20]==list(range(0x28,0x3c)) and 0xED in tiles)
    if info['graphic_pack']:
        info['bag']=True
        info['main']=False
        info['party']=False
    # The four command labels are drawn before the 2D cursor is initialized.
    # RAM x/y still describe the prior item submenu during that redraw frame.
    # Waiting with B is safe: this command menu sets STATICMENU_DISABLE_B.
    def label_at(x,y,text):
        return tiles[y*20+x:y*20+x+len(text)]==[0x80+ord(c)-ord('A') for c in text]
    command_grid=not info['graphic_pack'] and label_at(10,14,'FIGHT') and label_at(10,16,'PACK') and label_at(16,16,'RUN')
    visible_choices=[(column,row) for column,x in ((1,9),(2,15)) for row,y in ((1,14),(2,16)) if tiles[y*20+x]==0xED]
    info['main_menu_settling']=bool(command_grid and len(visible_choices)!=1)
    if command_grid:
        info['main']=not info['main_menu_settling']
        if info['main']:info['x'],info['y']=visible_choices[0]
    info['moves']=bool(not info['graphic_pack'] and not info['main_menu_settling'] and not info['main'] and (word(env,'TYPE') or (info['disabled_move'] and disabled_panel)))
    # Gold rejects RUN during partial trapping/Mean Look without consuming a
    # turn. Repeating RUN cannot expire Fire Spin; choose normal combat until
    # the actual trap clears. The frozen neural observation stays unchanged.
    wild=getattr(env,'state',{}).get('battle')==1
    info['escape_blocked']=bool(wild and (env.read('wPlayerWrapCount')>0 or env.read('wEnemySubStatus5')&128))
    if info.get('party') and info.get('hp',1)<=0 and hasattr(env,'state'):
        species=env.read('wPartySpecies',6)
        info['forced_party_slot']=next((i+1 for i,hp in enumerate(env.state['hp']) if hp>0 and species[i]!=253),None)
        info['switch_menu']=word(env,'SWITCH')
    return info


def resource_battle_action(info, kind, previous=4, emergency_hp=.1, pp_weight=.15):
    """PP-aware strongest expected-damage choice, with rare resource escape.

    Trainer battles never choose RUN. If no damaging move is usable, trainer
    battles select an available move (or FIGHT to trigger Struggle), while wild
    battles may escape. No health/PP modification is performed.
    """
    if info.get('main_menu_settling'):return 5
    if info['naming']:return 4 if previous==6 else 6
    if info.get('forced_party_slot'):
        target=1 if info.get('switch_menu') else info['forced_party_slot']
        return 0 if info['y']<target else 3 if info['y']>target else 4
    usable=[i for i in range(4) if info['ids'][i] and info['pp'][i]>0 and info['ids'][i]!=info.get('disabled_move',0)]
    damaging=[i for i in usable if info['power'][i]*info['effect'][i]>0]
    emergency=kind==1 and not info.get('escape_blocked') and (not damaging or
        (info['hp']<=emergency_hp and info['enemy_hp']>.25))
    if info['main']:
        x,y=(2,2) if emergency else (1,1)
        if info['y']!=y:return 0 if info['y']<y else 3
        if info['x']!=x:return 2 if info['x']<x else 1
        return 4
    if info['moves']:
        if emergency:return 5
        choices=damaging or usable
        best=max(choices,key=lambda i: info['power'][i]*info['effect'][i]*(1+pp_weight*min(info['pp'][i],20)/20)) if choices else 0
        current=max(0,info['y']-1)
        if current!=best:return 0 if current<best else 3
        return 4
    if info['bag'] or info['party']:return 5
    return 4


@lru_cache(maxsize=256)
def _healing_distances(name, phase, targets):
    from v2.teacher import phase_edges
    graph=phase_edges(name,phase);reverse=defaultdict(list)
    for a,bs in graph.items():
        for b in bs:reverse[b].append(a)
    distances={p:0 for p in targets if p in graph};queue=deque(distances)
    while queue:
        p=queue.popleft()
        for before in reverse[p]:
            if before not in distances:distances[before]=distances[p]+1;queue.append(before)
    return distances


def _healing_path(env,targets,exit_action):
    from policy_lab.navigation import live_path
    return live_path(env,targets,exit_action)


class PolicyBundle:
    def __init__(self,models):
        torch.set_num_threads(1)
        self.models={name:PPO.load(path,device='cpu') for name,path in models.items() if path}
        if 'early' not in self.models:raise ValueError('Missing early model')
        for model in self.models.values():model.policy.set_training_mode(False)

    def probabilities(self, role, obs):
        model=self.models.get(role,self.models['early'])
        selected=policy_observation(model,obs)
        with torch.inference_mode():
            tensors,_=model.policy.obs_to_tensor(selected)
            return model.policy.get_distribution(tensors).distribution.probs.cpu().numpy().reshape(-1)


class SearchPolicy:
    def __init__(self,lane,params,bundle,seed):
        self.lane=lane;self.params=params;self.bundle=bundle
        self.rng=np.random.default_rng(seed);self.return_active=False;self.later_active=False
        self.previous=None;self.still=0;self.visits=Counter();self.failed_moves=Counter()
        self.last_action=None;self.counts=Counter();self.recovery_left=0
        self.teacher=None;self.healing=False;self.heal_exit=False;self.heal_started=0;self.heal_cooldown=0
        self.gym_recovery=None
        self.ecruteak_supply=None
        self.carrier_resupplied=False
        self.clair_supply=None;self.clair_cure=None;self.clair_x_attack=None;self.clair_x_supply=None
        self.clair_battle_starts=set()
        self.radio_restoring=False
        self.league_recovery=None;self.indigo_supply=None;self.league_last_map=None;self.league_attempt=0;self.league_battle_starts=set();self.victory_rival_starts=set()
        self.thunderpunch_supply=None;self.thunderpunch_upgrade=None
        self.lance_battle_healing=None;self.lance_status_cure=None
        self.waterfall_teaching=None
        self.waterfall_carrier=None
        self.whirlpool_teaching=None
        self.red_capture=None
        self.surf_acquisition=None
        self.ball_supply=None
        self.strength_teaching=None
        self.lead_strength_teaching=None
        self.chuck_battle_starts=set()
        self.battle_tactics=None
        if lane!='baseline':
            from policy_lab.battle_tactics import BattleTactics
            self.battle_tactics=BattleTactics()
        if lane=='hybrid' or params.get('guided_after_delivery'):
            from policy_lab.navigation import SearchTeacher
            from policy_lab.gym_recovery import GymRecovery
            from policy_lab.surf_acquisition import SurfAcquisition
            from policy_lab.ball_supply import BallSupply
            from policy_lab.hm_teaching import StrengthTeaching
            from policy_lab.lead_strength_teaching import LeadStrengthTeaching
            self.teacher=SearchTeacher(target='egg_exit')
            self.gym_recovery=GymRecovery()
            from policy_lab.red_gyarados_capture import RedGyaradosCapture
            from policy_lab.waterfall_carrier import WaterfallCarrierAcquisition
            from policy_lab.whirlpool_teaching import WhirlpoolTeaching
            from policy_lab.ecruteak_ball_supply import EcruteakBallSupply
            self.ecruteak_supply=EcruteakBallSupply()
            from policy_lab.blackthorn_full_heal_supply import BlackthornFullHealSupply
            from policy_lab.clair_status_cure import ClairStatusCure
            self.clair_supply=BlackthornFullHealSupply();self.clair_cure=ClairStatusCure()
            from policy_lab.clair_x_attack import ClairXAttack
            from policy_lab.blackthorn_x_attack_supply import BlackthornXAttackSupply
            self.clair_x_attack=ClairXAttack();self.clair_x_supply=BlackthornXAttackSupply()
            from policy_lab.league_recovery import LeagueRecovery
            from policy_lab.indigo_supply import IndigoSupply
            self.league_recovery=LeagueRecovery();self.indigo_supply=IndigoSupply(initial_hp_recoveries=self.params.get("league_hp_recoveries",4),refill_hp_recoveries=self.params.get("league_hp_recoveries",4))
            from policy_lab.lance_battle_healing import LanceBattleHealing
            self.lance_battle_healing=LanceBattleHealing()
            from policy_lab.lance_status_cure import LanceStatusCure
            self.lance_status_cure=LanceStatusCure()
            from policy_lab.thunderpunch import ThunderPunchSupply,ThunderPunchUpgrade
            self.thunderpunch_supply=ThunderPunchSupply();self.thunderpunch_upgrade=ThunderPunchUpgrade()
            from policy_lab.waterfall_teaching import WaterfallTeaching
            self.waterfall_teaching=WaterfallTeaching()
            self.waterfall_carrier=WaterfallCarrierAcquisition()
            self.whirlpool_teaching=WhirlpoolTeaching()
            self.red_capture=RedGyaradosCapture()
            self.surf_acquisition=SurfAcquisition()
            self.ball_supply=BallSupply()
            self.strength_teaching=StrengthTeaching()
            self.lead_strength_teaching=LeadStrengthTeaching()

    def telemetry(self):
        result={'route':{'phase':getattr(self.teacher,'subgoal',None)}}
        for name in ('waterfall_carrier','waterfall_teaching','whirlpool_teaching','ecruteak_supply','clair_supply','clair_cure','clair_x_attack','clair_x_supply','league_recovery','indigo_supply','thunderpunch_supply','thunderpunch_upgrade','lance_battle_healing','lance_status_cure'):
            helper=getattr(self,name,None)
            if helper is None:continue
            if callable(getattr(helper,'telemetry',None)):result[name]=helper.telemetry()
            else:result[name]={key:getattr(helper,key,None) for key in ('phase','failure','complete','completed','learned_slot','owns_menu','buttons')}
        puzzle=getattr(self.teacher,'puzzle',None)
        if puzzle:result['puzzle']={key:getattr(puzzle,key,None) for key in ('map_name','index','phase','failure')}
        return result

    def _neural(self,env,obs):
        s=env.state
        if s['story'][1] and s['map_name']!='MR_POKEMONS_HOUSE' and not self.return_active:
            obs=env.begin_return_observations();self.return_active=True
            self.counts['return_handoffs']+=1
        if self.lane!='baseline' and s['story'][2] and 'later' in self.bundle.models and not self.later_active:
            obs=env.begin_next_observations();self.later_active=True
            self.counts['later_handoffs']+=1
        role='battle' if s['battle'] and 'battle' in self.bundle.models else 'later' if self.later_active else 'return' if self.return_active else 'early'
        p=self.bundle.probabilities(role,obs)
        temperature=self.params['temperature']
        if temperature<=0:action=int(p.argmax())
        else:
            logits=np.log(np.clip(p,1e-12,1))/temperature
            weights=np.exp(logits-logits.max());weights/=weights.sum()
            action=int(self.rng.choice(len(weights),p=weights))
        self.counts['neural_'+role]+=1
        return action

    def _explore(self,env):
        s=env.state;pos=(s['map_name'],s['x'],s['y'])
        if self.still>self.params['stall_after']:
            # Stalled hidden menus/dialogues need A/B, not endless wall pushes.
            if self.still%9==0:return 4
            if self.still%13==0:return 5
        deltas=[(0,1),(-1,0),(1,0),(0,-1)]
        scores=[]
        for a,(dx,dy) in enumerate(deltas):
            neighbor=(pos[0],pos[1]+dx,pos[2]+dy)
            scores.append(-math.log1p(self.visits[neighbor])-2*self.failed_moves[(pos,a)]+self.rng.uniform(0,1))
        return int(np.argmax(scores))

    def _heal(self,env):
        """Hybrid only: ordinary-button Center detours, no healing RAM writes."""
        s=env.state;name=s['map_name']
        if not s['party']:return None
        from v3.combat import move_table
        table,_=move_table();ids=env.read('wPartyMon1Moves',4);pp=env.read('wPartyMon1PP',4)
        attack_pp=sum((p&63) for move,p in zip(ids,pp) if table.get(move,table[0])['power']>0)
        # The lead is the actual fighter; a carried egg must not dilute its
        # low-HP signal after the required aide interaction.
        hp=s['hp'][0]/max(1,s['max_hp'][0])
        centers=('CHERRYGROVE_POKECENTER_1F','VIOLET_POKECENTER_1F','ROUTE_32_POKECENTER_1F','AZALEA_POKECENTER_1F','GOLDENROD_POKECENTER_1F','ECRUTEAK_POKECENTER_1F','OLIVINE_POKECENTER_1F','CIANWOOD_POKECENTER_1F','MAHOGANY_POKECENTER_1F','BLACKTHORN_POKECENTER_1F')
        from policy_lab.navigation import event_set
        ghost_task=(s['badges']==3 and event_set(env,'EVENT_GOT_HM03_SURF') and name in ('ECRUTEAK_CITY','ECRUTEAK_GYM','ECRUTEAK_POKECENTER_1F'))
        ghost_pp=sum((p&63) for move,p in zip(ids,pp) if table.get(move,table[0])['power']>0 and table.get(move,table[0]).get('type',0) not in (0,1))
        pp_ready=attack_pp>=8 and (not ghost_task or ghost_pp>=10)
        approaching_gym=(s['badges']==0 and name in ('VIOLET_CITY','VIOLET_GYM') or
                         s['badges']==1 and name in ('AZALEA_TOWN','AZALEA_GYM') or
                         s['badges']==2 and name in ('AZALEA_TOWN','GOLDENROD_CITY','GOLDENROD_GYM') or
                         s['badges']==3 and name in ('ECRUTEAK_CITY','ECRUTEAK_GYM','DANCE_THEATER') or
                         s['badges']>=4 and name in ('OLIVINE_CITY','OLIVINE_GOOD_ROD_HOUSE','CIANWOOD_CITY','CIANWOOD_GYM','OLIVINE_GYM','MAHOGANY_TOWN','MAHOGANY_GYM','BLACKTHORN_CITY','BLACKTHORN_GYM_1F'))
        radio_ready=s['badges']>=7 and not event_set(env,'EVENT_CLEARED_RADIO_TOWER') and (name in ('GOLDENROD_CITY','RADIO_TOWER_1F') or (name=='GOLDENROD_UNDERGROUND_SWITCH_ROOM_ENTRANCES' and s['x']>=20 and s['y']<=5))
        fire_pp=sum(p&63 for m,p in zip(ids,pp) if m in (52,172,53))
        if radio_ready and (hp<.95 or fire_pp<10):self.radio_restoring=True
        if self.radio_restoring:pp_ready=pp_ready and fire_pp>=10
        gym_unready=(approaching_gym or radio_ready) and (hp<.95 or not pp_ready)
        if not self.healing and not self.heal_exit and env.steps>=self.heal_cooldown and (hp<=.45 or attack_pp<=3 or gym_unready):
            self.healing=True;self.heal_started=env.steps;self.counts['healing_detours']+=1
            if gym_unready:self.counts['gym_readiness_detours']+=1
        if self.healing and hp>=.95 and pp_ready:
            self.healing=False;self.heal_exit=name in centers;self.heal_cooldown=env.steps+64
            self.radio_restoring=False
            self.counts['heals_completed']+=1
        if self.healing and env.steps-self.heal_started>1600:
            self.healing=False;self.heal_exit=False;self.heal_cooldown=env.steps+256
            self.counts['healing_watchdog']+=1;return None
        if self.heal_exit:
            if name not in centers:self.heal_exit=False;return None
            # B dismisses the completed nurse dialogue without immediately
            # starting another heal conversation during the same held input.
            if env.read('wScriptMode'):return 5
            return _healing_path(env,((3,7),(4,7)),0)
        if not self.healing:return None
        if env.read('wScriptMode'):return 4
        if word(env,'SAVE') or word(env,'OPTION') or word(env,'ITEMS') or word(env,'CANCEL'):return 5
        if name in centers:
            action=_healing_path(env,((3,3),),3 if env.steps%2==0 else 4)
        elif name=='CHERRYGROVE_CITY':action=_healing_path(env,((29,3),),3)
        elif name=='VIOLET_CITY':action=_healing_path(env,((31,25),),3)
        elif name=='VIOLET_GYM':action=_healing_path(env,((4,15),(5,15)),0)
        elif name=='ROUTE_31':action=_healing_path(env,((4,6),(4,7)),1)
        elif name=='ROUTE_31_VIOLET_GATE':action=_healing_path(env,((0,4),(0,5)),1)
        elif name=='ROUTE_32':action=_healing_path(env,((11,73),),3)
        elif name=='UNION_CAVE_1F':action=_healing_path(env,((17,3),),3)
        elif name=='ROUTE_33':
            from policy_lab.navigation import edge_targets
            action=_healing_path(env,edge_targets(name,'west'),1)
        elif name=='AZALEA_TOWN':action=_healing_path(env,((15,9),),3)
        elif name=='AZALEA_GYM':action=_healing_path(env,((4,15),(5,15)),0)
        elif name=='SLOWPOKE_WELL_B1F':action=_healing_path(env,((17,15),),0)
        elif name=='KURTS_HOUSE':action=_healing_path(env,((3,7),(4,7)),0)
        elif name=='ILEX_FOREST':action=_healing_path(env,((3,42),(3,43)),2)
        elif name=='ILEX_FOREST_AZALEA_GATE':action=_healing_path(env,((9,4),(9,5)),2)
        elif name=='ROUTE_34':
            from policy_lab.navigation import edge_targets
            action=_healing_path(env,edge_targets(name,'north'),3)
        elif name=='GOLDENROD_CITY':action=_healing_path(env,((15,27),),3)
        elif name=='GOLDENROD_GYM':action=_healing_path(env,((2,17),(3,17)),0)
        elif name=='POKECENTER_2F':action=_healing_path(env,((0,7),),2)
        elif name=='GOLDENROD_FLOWER_SHOP':action=_healing_path(env,((2,7),(3,7)),0)
        elif name=='ROUTE_35_GOLDENROD_GATE':action=_healing_path(env,((4,7),(5,7)),0)
        elif name=='ROUTE_35':action=_healing_path(env,((9,33),(10,33)),0)
        elif name=='ROUTE_35_NATIONAL_PARK_GATE':action=_healing_path(env,((3,7),(4,7)),0)
        elif name=='NATIONAL_PARK':action=_healing_path(env,((10,47),(11,47)),0)
        elif name=='ROUTE_36_NATIONAL_PARK_GATE':action=_healing_path(env,((0,4),(0,5)),1)
        elif name=='ROUTE_36':
            from policy_lab.navigation import edge_targets,event_set
            action=(_healing_path(env,tuple(p for p in edge_targets(name,'north') if 20<=p[0]<40),3)
                    if event_set(env,'EVENT_FOUGHT_SUDOWOODO') else _healing_path(env,((18,8),(18,9)),1))
        elif name=='ROUTE_37':
            from policy_lab.navigation import edge_targets
            action=_healing_path(env,edge_targets(name,'north'),3)
        elif name=='ECRUTEAK_CITY':action=_healing_path(env,((23,27),),3)
        elif name=='DANCE_THEATER':action=_healing_path(env,((5,13),(6,13)),0)
        elif name=='ECRUTEAK_GYM':action=_healing_path(env,((4,17),(5,17)),0)
        elif name=='ROUTE_38_ECRUTEAK_GATE':action=_healing_path(env,((9,4),(9,5)),2)
        elif name=='ROUTE_38':action=_healing_path(env,((35,8),(35,9)),2)
        elif name=='ROUTE_39':
            from policy_lab.navigation import edge_targets
            action=_healing_path(env,edge_targets(name,'south'),0)
        elif name=='OLIVINE_CITY':action=_healing_path(env,((13,21),),3)
        elif name=='OLIVINE_GOOD_ROD_HOUSE':action=_healing_path(env,((2,7),(3,7)),0)
        elif name=='OLIVINE_CAFE':action=_healing_path(env,((2,7),(3,7)),0)
        elif name=='OLIVINE_GYM':action=_healing_path(env,((4,15),(5,15)),0)
        elif name.startswith('OLIVINE_LIGHTHOUSE_'):action=self.teacher.western_route(env,descending=True)
        elif name in ('CIANWOOD_CITY','CIANWOOD_GYM','CIANWOOD_PHARMACY','ROUTE_40','ROUTE_41'):
            from policy_lab.navigation import live_path
            targets,button={'CIANWOOD_CITY':(((23,43),),3),'CIANWOOD_GYM':(((4,17),(5,17)),0),
                'CIANWOOD_PHARMACY':(((2,7),(3,7)),0),'ROUTE_40':(((19,8),(19,9)),2),'ROUTE_41':(((0,28),),1)}[name]
            action=live_path(env,targets,button,weighted=True)
        elif name in ('MAHOGANY_TOWN','MAHOGANY_GYM','MAHOGANY_MART_1F','ROUTE_42','ROUTE_43','ROUTE_43_MAHOGANY_GATE','LAKE_OF_RAGE','TEAM_ROCKET_BASE_B1F','TEAM_ROCKET_BASE_B2F','TEAM_ROCKET_BASE_B3F'):
            action=self.teacher.mahogany_route(env,healing=True)
        elif name.startswith(('RADIO_TOWER_','GOLDENROD_UNDERGROUND')):
            action=self.teacher.radio_route(env,healing=True)
        elif name=='BLACKTHORN_POKECENTER_1F':action=_healing_path(env,((3,3),),3 if env.steps%2==0 else 4)
        elif name.startswith(('BLACKTHORN_','DRAGONS_DEN_')):action=self.teacher.eighth_route(env,healing=True)
        elif name=='ROUTE_30':
            from v2.teacher import nav
            graph=nav.edges(name);height=len(nav.grid(name))
            action=_healing_path(env,tuple((x,y) for x,y in graph if y==height-1),0)
        else:action=None  # Existing planner exits houses and approaches a town.
        if action is not None:self.counts['healing_buttons']+=1
        return action

    def action(self,env,obs):
        s=env.state;pos=(s['map_name'],s['x'],s['y'])
        ordinary=not s['battle'] and not env.read('wScriptMode')
        if ordinary:
            self.still=self.still+1 if pos==self.previous else 0
            self.visits[pos]+=1
            if pos==self.previous and self.last_action is not None and self.last_action<4:
                self.failed_moves[(pos,self.last_action)]+=1
        else:self.still=0
        self.previous=pos
        guided=self.lane=='hybrid' or (self.lane!='baseline' and self.params.get('guided_after_delivery') and s['story'][2])
        # Observe battles even when healing/combat owns the button, so only
        # genuinely observed Violet Gym losses trigger recovery practice.
        recovery_action=self.gym_recovery.recovery_action(env) if guided and self.gym_recovery else None
        if guided and self.gym_recovery:
            self.counts['gym_recovery_activations']=self.gym_recovery.activations
        # Once Whitney is beaten there is no further fight before her badge.
        # Finish the real crying/claim sequence before a low-HP Center detour.
        from policy_lab.navigation import event_set
        league_maps=('WILLS_ROOM','KOGAS_ROOM','BRUNOS_ROOM','KARENS_ROOM','LANCES_ROOM')
        if guided and env.read('wJohtoBadges')==255:
            name=s['map_name']
            if name!=self.league_last_map:
                if name=='INDIGO_PLATEAU_POKECENTER_1F':
                    self.league_attempt+=1;self.teacher.league_indigo_healed=False;self.teacher.league_indigo_heal_started=False
                self.league_last_map=name
            current=getattr(env,'current_battle',None) or {}
            if s['battle']==2 and name in league_maps and current.get('start_action') is not None:self.league_battle_starts.add(current['start_action'])
            self.teacher.league_losses=sum(r.get('outcome')=='loss' and r.get('start_action') in self.league_battle_starts for r in getattr(env,'battle_records',[]))
            if s['battle']==2 and name=='VICTORY_ROAD' and env.read('wOtherTrainerClass')==9 and current.get('start_action') is not None:self.victory_rival_starts.add(current['start_action'])
            self.teacher.victory_rival_losses=sum(r.get('outcome')=='loss' and r.get('start_action') in self.victory_rival_starts for r in getattr(env,'battle_records',[]))
        claiming_plain=(s['map_name']=='GOLDENROD_GYM' and s['badges']==2 and event_set(env,'EVENT_BEAT_WHITNEY'))
        if guided and self.teacher:
            current=getattr(env,'current_battle',None) or {}
            if s['battle']==2 and s['map_name']=='CIANWOOD_GYM' and s['y']<=2 and current.get('start_action') is not None:
                self.chuck_battle_starts.add(current['start_action'])
            self.teacher.chuck_losses=sum(r.get('outcome')=='loss' and r.get('start_action') in self.chuck_battle_starts for r in getattr(env,'battle_records',[]))
            if s['battle']==2 and s['map_name']=='BLACKTHORN_GYM_1F' and env.read('wOtherTrainerClass')==8 and env.read('wOtherTrainerID')==1 and current.get('start_action') is not None:self.clair_battle_starts.add(current['start_action'])
            self.teacher.clair_losses=sum(r.get('outcome')=='loss' and r.get('start_action') in self.clair_battle_starts for r in getattr(env,'battle_records',[]))
            self.counts['clair_losses']=self.teacher.clair_losses
        combat=search_battle_info(env) if s['battle'] and self.lane!='baseline' else None
        if combat and combat.get('main_menu_settling'):
            # Do not let any item helper confirm or release ownership before
            # the real battle command cursor exists. Baseline is excluded.
            self.counts['battle_command_redraw_waits']+=1
            self.last_action=5;return 5
        # Optional coverage candidate owns its menus exclusively. Buy on the
        # mandatory seven-badge Goldenrod visit; delete Cut only AFTER Rising,
        # when this route no longer needs the field move. Baseline never enters.
        if guided and self.params.get('thunderpunch_candidate',False) and not s['battle']:
            tm_action=self.thunderpunch_supply.action(env,enabled=bool(ordinary and s['badges']>=7 and s['map_name']=='GOLDENROD_CITY'))
            if tm_action is not None:
                self.counts['scripted_thunderpunch_supply']+=1;self.last_action=int(tm_action);return int(tm_action)
            upgrade=self.thunderpunch_upgrade
            tm_owned=bool(env.read('wTMsHMs',57)[40])
            upgrade_action=upgrade.action(env,enabled=bool(ordinary and env.read('wJohtoBadges')==255 and s['map_name']=='BLACKTHORN_CITY' and tm_owned))
            if upgrade_action is not None:
                self.counts['scripted_thunderpunch_upgrade']+=1;self.last_action=int(upgrade_action);return int(upgrade_action)
            if upgrade.failure and upgrade.deleted and not upgrade.learned:
                self.teacher.subgoal='thunderpunch_upgrade_staging';self.last_action=5;return 5
        # An already-open item menu has exclusive ownership. At a new command,
        # low-HP healing wins priority over optional paralysis cure.
        status_owned=bool(guided and self.lance_status_cure and (self.lance_status_cure.pending or self.lance_status_cure.cleaning))
        if status_owned:
            status_action=self.lance_status_cure.action(env,combat,enabled=self.params.get('lance_status_cure',False))
            if status_action is not None:
                self.counts['scripted_lance_status_cure']+=1;self.last_action=int(status_action);return int(status_action)
        lance_healing_action=self.lance_battle_healing.action(env,combat,enabled=self.params.get('lance_battle_healing',False)) if guided and self.lance_battle_healing else None
        if lance_healing_action is not None:
            self.counts['scripted_lance_battle_healing']+=1;self.last_action=int(lance_healing_action);return int(lance_healing_action)
        if guided and self.lance_status_cure and not status_owned and not(self.lance_battle_healing and (self.lance_battle_healing.pending or self.lance_battle_healing.cleaning)):
            status_action=self.lance_status_cure.action(env,combat,enabled=self.params.get('lance_status_cure',False))
            if status_action is not None:
                self.counts['scripted_lance_status_cure']+=1;self.last_action=int(status_action);return int(status_action)
        from policy_lab.levelup_guard import preserve_fire_action
        levelup_action=preserve_fire_action(env) if guided else None
        strength_action=self.strength_teaching.action(env) if guided and s['badges']>=4 and self.strength_teaching else None
        from policy_lab.clair_strength_gate import should_prepare_clair_strength
        clair_strength_ready=bool(self.params.get('prepare_clair_strength',False) and should_prepare_clair_strength(env,guided))
        lead_strength_action=self.lead_strength_teaching.action(env,enabled=(getattr(self.teacher,'chuck_losses',0)>=1 and not(env.read('wJohtoBadges')&0x20)) or clair_strength_ready) if guided and s['badges']>=4 and self.lead_strength_teaching else None
        # Pre-Clair teaching owns all normal menu inputs until actual cleanup.
        if lead_strength_action is not None and guided and s['badges']==7 and s['map_name'].startswith('BLACKTHORN_'):
            self.counts['scripted_preclair_strength_upgrade']+=1;self.last_action=int(lead_strength_action);return int(lead_strength_action)
        supply_action=self.ball_supply.action(env,combat,enabled=self.surf_acquisition.needs_balls) if guided and s['badges']>=4 and self.ball_supply else None
        shopping=bool(self.ball_supply and self.ball_supply.active)
        surf_action=self.surf_acquisition.action(env,combat) if guided and s['badges']>=4 and self.surf_acquisition and not shopping else None
        waterfall_action=self.waterfall_teaching.action(env) if guided and s['badges']>=7 and self.waterfall_teaching and not((self.clair_supply and self.clair_supply.active) or (self.clair_x_supply and self.clair_x_supply.active)) else None
        waterfall_owns=waterfall_action is not None or bool(self.waterfall_teaching and self.waterfall_teaching.owns_menu)
        clair_supply_action=self.clair_supply.action(env,combat,enabled=s['map_name']=='BLACKTHORN_CITY' and s['badges']>=7 and not event_set(env,'EVENT_BEAT_CLAIR')) if guided and self.clair_supply and not waterfall_owns else None
        clair_x_supply_action=self.clair_x_supply.action(env,combat,enabled=(bool(self.clair_supply and self.clair_supply.completed) and s['map_name']=='BLACKTHORN_CITY' and not event_set(env,'EVENT_BEAT_CLAIR'))) if guided and self.clair_x_supply and not waterfall_owns else None
        clair_x_action=self.clair_x_attack.action(env,combat,enabled=True) if guided and self.clair_x_attack else None
        clair_cure_action=self.clair_cure.action(env,combat,enabled=True) if guided and self.clair_cure and not(self.clair_x_attack and self.clair_x_attack.owns_menu) else None
        whirlpool_action=self.whirlpool_teaching.action(env) if guided and s['badges']>=7 and self.whirlpool_teaching else None
        ecruteak_action=self.ecruteak_supply.action(env,combat,enabled=bool(self.waterfall_carrier and self.waterfall_carrier.needs_balls)) if guided and self.ecruteak_supply and not(whirlpool_action is not None or (self.whirlpool_teaching and self.whirlpool_teaching.owns_menu)) else None
        if self.ecruteak_supply and self.ecruteak_supply.completed and self.ecruteak_supply.bought>0 and not self.carrier_resupplied:
            from policy_lab.waterfall_carrier import WaterfallCarrierAcquisition
            old=self.waterfall_carrier;self.waterfall_carrier=WaterfallCarrierAcquisition();self.waterfall_carrier.enabled=True
            for field in ('casts','total_ball_uses','target_encounters','buttons'):setattr(self.waterfall_carrier,field,getattr(old,field))
            self.carrier_resupplied=True
        carrier_action=self.waterfall_carrier.action(env,combat,enabled=s['badges']>=7 and s['map_name']=='ECRUTEAK_CITY') if guided and self.waterfall_carrier and not(whirlpool_action is not None or (self.whirlpool_teaching and self.whirlpool_teaching.owns_menu) or (self.ecruteak_supply and self.ecruteak_supply.active)) else None
        if self.teacher and self.waterfall_carrier:
            self.teacher.carrier_needed=bool(s['badges']>=7 and not self.waterfall_carrier.complete and not self.waterfall_carrier.failure)
            self.counts['ecruteak_capture_balls_bought']=self.ecruteak_supply.bought if self.ecruteak_supply else 0
            self.counts['waterfall_carrier_casts']=self.waterfall_carrier.casts
            self.counts['waterfall_carrier_balls']=self.waterfall_carrier.total_ball_uses
            self.counts['waterfall_compatible_slot']=self.waterfall_carrier.compatible_slot or 0
        red_action=self.red_capture.action(env,combat) if guided and self.red_capture else None
        league_ready=guided and env.read('wJohtoBadges')==255
        league_checkpoint=(self.league_attempt,s['map_name']) if s['map_name'] in league_maps else ('victory_rival',getattr(self.teacher,'victory_rival_losses',0)) if s['map_name']=='VICTORY_ROAD' and s['y']<=20 else None
        recovery_enable=league_ready and ordinary and league_checkpoint is not None
        league_recovery_action=self.league_recovery.action(env,combat,enabled=recovery_enable,checkpoint=league_checkpoint) if league_ready and self.league_recovery else None
        if league_ready and self.indigo_supply:
            self.indigo_supply.observe_retry(env,league_losses=getattr(self.teacher,'league_losses',0),center_healed=getattr(self.teacher,'league_indigo_healed',False))
        indigo_supply_action=self.indigo_supply.action(env,combat,enabled=bool(league_ready and ordinary and s['map_name']=='INDIGO_PLATEAU_POKECENTER_1F' and getattr(self.teacher,'league_indigo_healed',False))) if league_ready and self.indigo_supply else None
        if league_ready and self.league_recovery and self.league_recovery.failure and league_checkpoint is not None:
            self.teacher.league_resource_failure=self.league_recovery.failure
        elif league_ready:self.teacher.league_resource_failure=None
        if league_ready and s['map_name']=='INDIGO_PLATEAU_POKECENTER_1F' and self.indigo_supply and (self.indigo_supply.failure or (self.indigo_supply.completed and not self.indigo_supply.ready)):
            self.teacher.league_resource_failure=self.indigo_supply.failure or 'indigo_supply_shortfall'
        surf_menu=bool((self.league_recovery and self.league_recovery.owns_menu) or (self.indigo_supply and self.indigo_supply.active) or (self.clair_x_supply and self.clair_x_supply.active) or (self.clair_x_attack and self.clair_x_attack.owns_menu) or (self.clair_supply and self.clair_supply.active) or (self.clair_cure and self.clair_cure.owns_menu) or (self.waterfall_teaching and self.waterfall_teaching.owns_menu) or (self.ecruteak_supply and self.ecruteak_supply.active) or (self.waterfall_carrier and self.waterfall_carrier.owns_menu) or (self.whirlpool_teaching and self.whirlpool_teaching.owns_menu) or (self.red_capture and self.red_capture.owns_menu) or shopping or (self.surf_acquisition and self.surf_acquisition.owns_menu) or (self.strength_teaching and self.strength_teaching.owns_menu) or (self.lead_strength_teaching and self.lead_strength_teaching.owns_menu))
        if self.red_capture:
            self.counts['optional_red_capture_balls']=self.red_capture.total_ball_uses
            self.counts['optional_red_capture_caught']=int(self.red_capture.caught)
        if self.surf_acquisition:
            self.counts['surf_capture_balls']=self.surf_acquisition.total_ball_uses
            self.counts['surf_fishing_casts']=self.surf_acquisition.casts
            self.counts['surf_great_balls_bought']=self.ball_supply.bought if self.ball_supply else 0
        healing_action=self._heal(env) if guided and not s['battle'] and not claiming_plain and not surf_menu and not league_ready else None
        tactics_action=self.battle_tactics.action(env,combat) if guided and combat and self.battle_tactics else None
        if self.battle_tactics:self.counts['targeted_smokescreen_pp_uses']=self.battle_tactics.total_pp_uses
        quest_skip=None
        if combat and self.lane=='hybrid' and self.params.get('skip_optional_sudowoodo',False):
            from policy_lab.battle_tactics import sudowoodo_skip_action
            quest_skip=sudowoodo_skip_action(env,combat)
        carrier_blocked=guided and carrier_prerequisite_blocked(self.waterfall_carrier,self.ecruteak_supply,s['map_name'])
        if carrier_blocked:
            self.teacher.subgoal='waterfall_carrier_prerequisite_staging';self.last_action=5;return 5
        if lance_healing_action is not None:
            action=int(lance_healing_action);self.counts['scripted_lance_battle_healing']+=1
        elif league_recovery_action is not None:
            action=int(league_recovery_action);self.counts['scripted_league_recovery']+=1
        elif indigo_supply_action is not None:
            action=int(indigo_supply_action);self.counts['scripted_indigo_supply']+=1
        elif levelup_action is not None:
            action=int(levelup_action);self.counts['preserved_fire_levelup_buttons']+=1
        elif clair_x_action is not None:
            action=int(clair_x_action);self.counts['scripted_clair_x_attack']+=1
        elif clair_x_supply_action is not None:
            action=int(clair_x_supply_action);self.counts['scripted_clair_x_supply']+=1
        elif clair_cure_action is not None:
            action=int(clair_cure_action);self.counts['scripted_clair_status_cure']+=1
        elif clair_supply_action is not None:
            action=int(clair_supply_action);self.counts['scripted_clair_status_supply']+=1
        elif waterfall_action is not None:
            action=int(waterfall_action);self.counts['scripted_waterfall_teaching']+=1
        elif whirlpool_action is not None:
            action=int(whirlpool_action);self.counts['scripted_whirlpool_teaching']+=1
        elif ecruteak_action is not None:
            action=int(ecruteak_action);self.counts['scripted_ecruteak_ball_supply']+=1
        elif carrier_action is not None:
            action=int(carrier_action);self.counts['scripted_waterfall_carrier']+=1
        elif red_action is not None:
            action=int(red_action);self.counts['optional_red_capture_buttons']+=1
        elif lead_strength_action is not None:
            action=int(lead_strength_action);self.counts['scripted_chuck_strength_upgrade']+=1
        elif strength_action is not None:
            action=int(strength_action);self.counts['scripted_strength_teaching']+=1
        elif supply_action is not None:
            action=int(supply_action);self.counts['scripted_ball_supply']+=1
        elif surf_action is not None:
            action=int(surf_action);self.counts['scripted_surf_acquisition']+=1
        elif quest_skip is not None:
            action=int(quest_skip);self.counts['planned_sudowoodo_skip_buttons']+=1
        elif tactics_action is not None:
            action=int(tactics_action);self.counts['targeted_smokescreen_buttons']+=1
        elif guided and combat and (s['map_name'] in ('LAKE_OF_RAGE','TEAM_ROCKET_BASE_B1F','TEAM_ROCKET_BASE_B2F','TEAM_ROCKET_BASE_B3F') or (s['map_name']=='ECRUTEAK_CITY' and self.waterfall_carrier and self.waterfall_carrier.enabled)):
            action=resource_battle_action(combat,2,int(round(env.actions[0]*6)),0,self.params['pp_weight']);self.counts['mandatory_battle_no_run']+=1
        elif combat and (combat.get('forced_party_slot') or combat.get('disabled_move') or combat.get('escape_blocked')):
            # Share only the measured Disable/fainted-party recovery with every
            # candidate family. Normal family combat and baseline stay intact.
            action=resource_battle_action(combat,s['battle'],int(round(env.actions[0]*6)),self.params['emergency_hp'],self.params['pp_weight'])
            self.counts['shared_battle_recovery']+=1
        elif s['battle'] and self.lane in ('battle','hybrid'):
            action=resource_battle_action(search_battle_info(env),s['battle'],int(round(env.actions[0]*6)),self.params['emergency_hp'],self.params['pp_weight'])
            self.counts['scripted_battle']+=1
        elif s['battle'] and self.lane!='baseline' and (lambda b:b['legacy_moves'] and not b['moves'] and not b['main'])(search_battle_info(env)):
            action=4;self.counts['move_message_guard']+=1
        elif healing_action is not None:
            action=int(healing_action);self.counts['scripted_healing']+=1
        elif recovery_action is not None:
            action=int(recovery_action);self.counts['scripted_gym_recovery']+=1
        elif guided and s['badges']<=8:
            # Reuse a known ordinary-button planner only in the labelled hybrid.
            # Delivery routing is valid only once the Mystery Egg is held.
            # Before that, the outbound target must let the lab door exit DOWN.
            self.teacher.target='first_badge' if s['story'][2] else 'egg_delivery' if s['story'][1] else 'egg_exit'
            action=int(self.teacher.action(env));self.counts['scripted_navigation']+=1
            if s['badges']>=1:self.counts['scripted_post_falkner']+=1
            self.counts['live_npc_reroutes']=getattr(self.teacher,'live_reroutes',0)
            if ordinary and s['badges']<8 and not surf_menu and not getattr(self.teacher,'teaching_cut',False) and self.teacher.subgoal not in ('surf_acquisition_staging','surf_water_staging','western_verified_staging','chuck_review_staging','glacier_verified_staging','radio_verified_staging','rising_verified_staging','clair_review_staging','ice_path_slides','ice_strength_puzzle','blackthorn_strength_puzzle','ascend_actual_tohjo_waterfall','league_resource_staging','league_loss_staging','hall_induction_waiting_strict_proof') and self.still>self.params['stall_after'] and self.rng.random()<self.params['exploration']:
                action=self._explore(env);self.counts['exploration']+=1
        else:
            action=self._neural(env,obs)
            explore=(self.lane in ('exploration','hybrid') and ordinary and
                (self.still>=self.params['stall_after'] or (s['story'][2] and self.rng.random()<self.params['exploration'])))
            if explore:
                action=self._explore(env);self.counts['exploration']+=1
        if s['battle']==2 and action==4:
            b=battle_info(env)
            if b['main'] and b['x']==2 and b['y']==2:
                action=1;self.counts['trainer_run_guard']+=1
        self.last_action=action
        return action
