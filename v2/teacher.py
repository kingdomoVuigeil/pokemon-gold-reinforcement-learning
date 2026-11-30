"""Training-only corrective teacher. Evaluation must never call this module.

Map graph comes from the matching local game source. Ordinary buttons only;
no position/health/story writes. Static collision is approximate around NPCs.
"""
from collections import defaultdict, deque
from functools import lru_cache
import heapq
import importlib.util
from gold_env import ROOT
# Isolate extended training maps from the legacy return-reward module. Importing
# the teacher must not change the behavior of old environments or checkpoints.
_spec=importlib.util.spec_from_file_location('v2_training_navigation',ROOT/'navigation.py')
nav=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(nav)

nav.SPECS.update(MR_POKEMONS_HOUSE=('MrPokemonsHouse',4,4,'facility'),
                 PLAYERS_HOUSE_1F=('PlayersHouse1F',5,4,'players_house'),
                 PLAYERS_HOUSE_2F=('PlayersHouse2F',4,3,'players_room'),
                 ROUTE_31=('Route31',20,9,'johto'),ROUTE_31_VIOLET_GATE=('EastWestGate',5,4,'gate'),
                 VIOLET_CITY=('VioletCity',20,18,'johto'),VIOLET_GYM=('VioletGym',5,8,'elite_four_room'),
                 VIOLET_POKECENTER_1F=('Pokecenter1F',5,4,'pokecenter'),
                 CHERRYGROVE_POKECENTER_1F=('Pokecenter1F',5,4,'pokecenter'))
nav.BLOCKED['MR_POKEMONS_HOUSE']={(3,5)}
nav.BLOCKED['NEW_BARK_TOWN']={(6,8),(12,8),(12,9),(12,10),(3,2)}

def stage(s):
    return 'violet' if s['story'][2] else 'return' if s['story'][1] else 'outbound' if s['story'][0] else 'starter'

@lru_cache(None)
def phase_edges(name,phase):
    if name!='ROUTE_30' or phase!='violet':return nav.edges(name)
    # Elm sets EVENT_ROUTE_30_BATTLE after the egg quest; these three blocking
    # objects disappear. Keep the remaining real NPC positions blocked.
    g=nav.grid(name);blocked=nav.BLOCKED[name]-{(5,24),(5,25),(5,26)}
    valid={(x,y) for y in range(len(g)) for x in range(len(g[0])) if nav.land(g,x,y) and (x,y) not in blocked}
    edges={}
    for x,y in valid:
        adjacent=[]
        for dx,dy in nav.DIRS:
            if (x+dx,y+dy) in valid:adjacent.append((x+dx,y+dy))
            elif (dx,dy) in nav.HOPS.get(g[y][x],set()) and (x+2*dx,y+2*dy) in valid:adjacent.append((x+2*dx,y+2*dy))
        edges[(x,y)]=adjacent
    return edges

@lru_cache(None)
def route(name,phase):
    if name not in nav.SPECS: return {},None
    g=nav.grid(name); graph=phase_edges(name,phase)
    width,height=len(g[0]),len(g)
    if name=='NEW_BARK_TOWN':
        targets=[(6,3)] if phase=='starter' else [(0,8),(0,9)]; exit_action=3 if phase=='starter' else 1
    elif name=='ELMS_LAB':
        targets=[(5,3)] if phase=='starter' else [(4,11),(5,11)]; exit_action=2 if phase=='starter' else 0
    elif name=='ROUTE_29': targets=[(0,y) for y in range(height) if (0,y) in graph]; exit_action=1
    elif name=='CHERRYGROVE_CITY': targets=[(x,0) for x in range(10,30) if (x,0) in graph]; exit_action=3
    elif name=='ROUTE_30': targets=[(x,0) for x in range(width) if (x,0) in graph] if phase=='violet' else [(17,5)]; exit_action=3
    elif name=='ROUTE_31':targets=[(4,6),(4,7)];exit_action=1
    elif name=='ROUTE_31_VIOLET_GATE':targets=[(0,4),(0,5)];exit_action=1
    elif name=='VIOLET_CITY':targets=[(18,17)];exit_action=3
    elif name=='VIOLET_GYM':targets=[(5,2)];exit_action=3
    elif name=='MR_POKEMONS_HOUSE': targets=[(2,7),(3,7)]; exit_action=0
    elif name=='PLAYERS_HOUSE_1F': targets=[(6,7),(7,7)]; exit_action=0
    elif name=='PLAYERS_HOUSE_2F': targets=[(7,0)]; exit_action=3
    elif name in ('CHERRYGROVE_POKECENTER_1F','VIOLET_POKECENTER_1F'): targets=[(3,7),(4,7)]; exit_action=0
    else: return {},None
    reverse=defaultdict(list)
    for a,bs in graph.items():
        for b in bs: reverse[b].append(a)
    distances={p:0 for p in targets if p in graph}; queue=[(0,p) for p in distances]
    heapq.heapify(queue)
    while queue:
        cost,p=heapq.heappop(queue)
        if cost!=distances[p]: continue
        for predecessor in reverse[p]:
            # Prefer safe paths instead of the shortest route through grass.
            candidate=cost+(8 if g[p[1]][p[0]] in (0x10,0x14,0x18,0x1c) else 1)
            if candidate<distances.get(predecessor,float('inf')):
                distances[predecessor]=candidate; heapq.heappush(queue,(candidate,predecessor))
    return distances,exit_action

def early_potential(s):
    phase=stage(s); name=s['map_name']
    d,_=route(name,phase)
    distance=d.get((s['x'],s['y']))
    fraction=0 if distance is None else 1-distance/max(1,max(d.values()))
    if phase=='starter': return {'NEW_BARK_TOWN':0,'ELMS_LAB':1}.get(name,0)+fraction
    if name=='ELMS_LAB': return 2+fraction
    return {'NEW_BARK_TOWN':3,'ROUTE_29':4,'CHERRYGROVE_CITY':5,
            'ROUTE_30':8 if phase=='return' else 6,'MR_POKEMONS_HOUSE':7}.get(name,2)+fraction

class EarlyTeacher:
    def __init__(self,target='egg_exit'):
        self.target=target
        self.script_steps=0
        self.previous=None
        self.still=0

    def action(self,env):
        s=env.state; pos=(s['map_name'],s['x'],s['y'])
        self.still=self.still+1 if pos==self.previous else 0; self.previous=pos
        script=env.read('wScriptMode')
        from v2.environment import ui_flags
        main,moves,naming=ui_flags(env)
        # START moves the keyboard cursor to END; a subsequent A confirms it.
        # Repeating START alone never exits (verified in naming_screen.asm).
        if naming:return 4 if int(round(env.actions[0]*6))==6 else 6
        if s['battle']:
            self.script_steps=0
            from v3.combat import teacher_action
            return teacher_action(env)
        from v3.combat import word
        if word(env,'SAVE') or word(env,'OPTION') or word(env,'ITEMS') or word(env,'CANCEL'):
            return 5
        if script:
            self.script_steps+=1
            # Naming screens are nested inside script mode. START chooses END.
            return 6 if self.script_steps>80 and self.script_steps%16==0 else 4
        self.script_steps=0
        name=s['map_name']
        if self.target=='egg_delivery' and s['story'][1] and not s['story'][2] and name in ('ROUTE_30','CHERRYGROVE_CITY','ROUTE_29','NEW_BARK_TOWN','ELMS_LAB'):
            phase='rival' if name=='CHERRYGROVE_CITY' and s['cherrygrove_scene']==1 else 'normal'
            d=nav.distances(name,phase)
            exit_action={'ROUTE_30':0,'CHERRYGROVE_CITY':2,'ROUTE_29':2,'NEW_BARK_TOWN':3,'ELMS_LAB':2}[name]
        else:d,exit_action=route(name,stage(s))
        point=(s['x'],s['y'])
        if point in d:
            if d[point]==0:
                if s['map_name']=='ELMS_LAB' and not s['story'][0]:
                    return 2 if env.steps%2==0 else 4
                if name=='ELMS_LAB' and self.target=='egg_delivery':return 2 if env.steps%2==0 else 4
                if s['map_name']=='VIOLET_GYM':return 3 if env.steps%2==0 else 4
                return exit_action
            neighbors=[p for p in phase_edges(s['map_name'],stage(s)).get(point,[]) if p in d]
            if neighbors:
                target=min(neighbors,key=d.get)
                dx,dy=target[0]-point[0],target[1]-point[1]
                action=2 if dx>0 else 1 if dx<0 else 0 if dy>0 else 3
                # Close an accidentally opened menu only after movement stalls.
                if self.still>12 and self.still%5==0: return 5
                return action
        return 5 if self.still%4==0 else 0
