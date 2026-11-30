"""Search-only routing around live NPCs, using ordinary buttons and RAM reads.

The matching game source's IsNPCAtCoord tests both current and previous map
coordinates of active non-emote objects. Coordinates include a four-tile border.
Do not modify v2's historical static planner or learned model observations.
"""
from collections import defaultdict
from functools import lru_cache
import heapq
import importlib.util
import re
from copy import deepcopy

from gold_env import ROOT, EVENTS
from v2.teacher import EarlyTeacher, nav as legacy_nav, phase_edges as legacy_phase_edges, route, stage

# Isolate later route maps from legacy rewards, observations and the baseline.
_spec=importlib.util.spec_from_file_location('policy_search_navigation',ROOT/'navigation.py')
nav=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(nav)
nav.SPECS=deepcopy(legacy_nav.SPECS);nav.BLOCKED=deepcopy(legacy_nav.BLOCKED)
LATER_MAPS={
    'MOVE_DELETERS_HOUSE':('House1',4,4,'house'),
    **{f'GOLDENROD_DEPT_STORE_{n}F':(f'DeptStore{n}F',8,4,'mart') for n in range(1,6)},
    'ROUTE_45':('Route45',10,45,'johto'),
    'ROUTE_46':('Route46',10,18,'johto'),
    'ROUTE_29_ROUTE_46_GATE':('NorthSouthGate',5,4,'gate'),
    'ROUTE_27':('Route27',40,9,'johto'),
    'TOHJO_FALLS':('TohjoFalls',15,9,'cave'),
    'ROUTE_26':('Route26',10,54,'johto'),
    'ROUTE_26_HEAL_HOUSE':('House1',4,4,'house'),
    'VICTORY_ROAD_GATE':('VictoryRoadGate',10,9,'gate'),
    'VICTORY_ROAD':('VictoryRoad',10,36,'cave'),
    'ROUTE_23':('Route23',10,9,'kanto'),
    'INDIGO_PLATEAU_POKECENTER_1F':('IndigoPlateauPokecenter1F',9,7,'pokecenter'),
    'WILLS_ROOM':('WillsRoom',5,9,'elite_four_room'),
    'KOGAS_ROOM':('KogasRoom',5,9,'elite_four_room'),
    'BRUNOS_ROOM':('BrunosRoom',5,9,'elite_four_room'),
    'KARENS_ROOM':('KarensRoom',5,9,'elite_four_room'),
    'LANCES_ROOM':('LancesRoom',5,12,'champions_room'),
    'HALL_OF_FAME':('HallOfFame',5,7,'ice_path'),
    'ROUTE_44':('Route44',30,9,'johto'),
    'ICE_PATH_1F':('IcePath1F',20,18,'ice_path'),
    'ICE_PATH_B1F':('IcePathB1F',10,18,'ice_path'),
    'ICE_PATH_B2F_MAHOGANY_SIDE':('IcePathB2FMahoganySide',10,9,'ice_path'),
    'ICE_PATH_B2F_BLACKTHORN_SIDE':('IcePathB2FBlackthornSide',5,9,'ice_path'),
    'ICE_PATH_B3F':('IcePathB3F',10,9,'ice_path'),
    'BLACKTHORN_MART':('Mart',6,4,'mart'),
    'BLACKTHORN_CITY':('BlackthornCity',20,18,'johto'),
    'BLACKTHORN_GYM_1F':('BlackthornGym1F',5,9,'elite_four_room'),
    'BLACKTHORN_GYM_2F':('BlackthornGym2F',5,9,'elite_four_room'),
    'BLACKTHORN_POKECENTER_1F':('Pokecenter1F',5,4,'pokecenter'),
    'DRAGONS_DEN_1F':('DragonsDen1F',5,9,'cave'),
    'DRAGONS_DEN_B1F':('DragonsDenB1F',20,18,'johto'),
    'ROUTE_32':('Route32',10,45,'johto'),
    'UNION_CAVE_1F':('UnionCave1F',10,18,'cave'),
    'ROUTE_33':('Route33',10,9,'johto_modern'),
    'AZALEA_TOWN':('AzaleaTown',20,9,'johto_modern'),
    'ROUTE_32_POKECENTER_1F':('Pokecenter1F',5,4,'pokecenter'),
    'AZALEA_POKECENTER_1F':('Pokecenter1F',5,4,'pokecenter'),
    'VIOLET_KYLES_HOUSE':('House2',4,4,'traditional_house'),
    'SPROUT_TOWER_1F':('SproutTower1F',10,8,'tower'),
    'KURTS_HOUSE':('KurtsHouse',8,4,'traditional_house'),
    'SLOWPOKE_WELL_B1F':('SlowpokeWellB1F',10,9,'cave'),
    'AZALEA_GYM':('AzaleaGym',5,8,'elite_four_room'),
    'ILEX_FOREST_AZALEA_GATE':('EastWestGate',5,4,'gate'),
    'ILEX_FOREST':('IlexForest',15,27,'forest'),
    'ROUTE_34_ILEX_FOREST_GATE':('NorthSouthGate',5,4,'gate'),
    'ROUTE_34':('Route34',10,27,'johto_modern'),
    'GOLDENROD_CITY':('GoldenrodCity',20,18,'johto_modern'),
    'GOLDENROD_POKECENTER_1F':('Pokecenter1F',5,4,'pokecenter'),
    'GOLDENROD_GYM':('GoldenrodGym',10,9,'elite_four_room'),
    'POKECENTER_2F':('Pokecenter2F',8,4,'pokecenter'),
    'GOLDENROD_FLOWER_SHOP':('GoldenrodFlowerShop',4,4,'house'),
    'ROUTE_35_GOLDENROD_GATE':('NorthSouthGate',5,4,'gate'),
    'ROUTE_35':('Route35',10,18,'johto'),
    'ROUTE_35_NATIONAL_PARK_GATE':('Route35NationalParkGate',4,4,'gate'),
    'NATIONAL_PARK':('NationalPark',20,27,'park'),
    'ROUTE_36_NATIONAL_PARK_GATE':('Route36NationalParkGate',5,4,'gate'),
    'ROUTE_36':('Route36',30,9,'johto'),
    'ROUTE_37':('Route37',10,9,'johto'),
    'ECRUTEAK_CITY':('EcruteakCity',20,18,'johto'),
    'ECRUTEAK_POKECENTER_1F':('Pokecenter1F',5,4,'pokecenter'),
    'DANCE_THEATER':('DanceTheater',6,7,'traditional_house'),
    'ECRUTEAK_GYM':('EcruteakGym',5,9,'tower'),
    'ROUTE_38_ECRUTEAK_GATE':('EastWestGate',5,4,'gate'),
    'ROUTE_38':('Route38',20,9,'johto'),
    'ROUTE_39':('Route39',10,18,'johto'),
    'OLIVINE_CITY':('OlivineCity',20,18,'johto'),
    'OLIVINE_POKECENTER_1F':('Pokecenter1F',5,4,'pokecenter'),
    'OLIVINE_GOOD_ROD_HOUSE':('House1',4,4,'house'),
    'OLIVINE_MART':('Mart',6,4,'mart'),
    'ECRUTEAK_MART':('Mart',6,4,'mart'),
    'OLIVINE_CAFE':('OlivineCafe',4,4,'game_corner'),
    'OLIVINE_GYM':('OlivineGym',5,8,'champions_room'),
    'ROUTE_40':('Route40',10,18,'johto'),
    'ROUTE_41':('Route41',25,27,'johto'),
    'CIANWOOD_CITY':('CianwoodCity',15,27,'johto'),
    'CIANWOOD_GYM':('CianwoodGym',5,9,'tower'),
    'CIANWOOD_POKECENTER_1F':('Pokecenter1F',5,4,'pokecenter'),
    'CIANWOOD_PHARMACY':('House1',4,4,'house'),
    'ROUTE_42_ECRUTEAK_GATE':('EastWestGate',5,4,'gate'),
    'ROUTE_42':('Route42',30,9,'johto'),
    'MAHOGANY_TOWN':('MahoganyTown',10,9,'johto'),
    'MAHOGANY_POKECENTER_1F':('Pokecenter1F',5,4,'pokecenter'),
    'MAHOGANY_MART_1F':('GiftShop',4,4,'traditional_house'),
    'MAHOGANY_GYM':('MahoganyGym',5,9,'elite_four_room'),
    'ROUTE_43_MAHOGANY_GATE':('NorthSouthGate',5,4,'gate'),
    'ROUTE_43':('Route43',10,27,'johto'),
    'LAKE_OF_RAGE':('LakeOfRage',20,18,'johto'),
    'TEAM_ROCKET_BASE_B1F':('TeamRocketBaseB1F',15,9,'underground'),
    'TEAM_ROCKET_BASE_B2F':('TeamRocketBaseB2F',15,9,'facility'),
    'TEAM_ROCKET_BASE_B3F':('TeamRocketBaseB3F',15,9,'facility'),
    'GOLDENROD_UNDERGROUND':('GoldenrodUnderground',15,18,'gate'),
    'GOLDENROD_UNDERGROUND_SWITCH_ROOM_ENTRANCES':('GoldenrodUndergroundSwitchRoomEntrances',15,18,'elite_four_room'),
    'GOLDENROD_UNDERGROUND_WAREHOUSE':('GoldenrodUndergroundWarehouse',10,9,'underground'),
}
LATER_MAPS.update({f'RADIO_TOWER_{n}F':(f'RadioTower{n}F',9,4,'radio_tower') for n in range(1,6)})
LATER_MAPS.update({f'OLIVINE_LIGHTHOUSE_{n}F':(f'OlivineLighthouse{n}F',10,9,'lighthouse') for n in range(1,7)})
nav.SPECS.update(LATER_MAPS)
MORTY_SELF_WARPS=frozenset((int(x),int(y)) for x,y in re.findall(
    r'warp_event\s+(\d+),\s*(\d+),\s*ECRUTEAK_GYM,',
    (ROOT/'vendor/pokegold/maps/EcruteakGym.asm').read_text(encoding='utf-8')))
MORTY_FALSE_FLOORS=frozenset(p for p in MORTY_SELF_WARPS if nav.grid('ECRUTEAK_GYM')[p[1]][p[0]]==0x60)
KIMONO_TARGETS=(('NAOKO',(0,3)),('SAYO',(2,2)),('ZUKI',(6,3)),('KUNI',(9,2)),('MIKI',(11,3)))


@lru_cache(maxsize=64)
def phase_edges(name,phase):
    if phase.startswith('blackthorn:'):
        g=deepcopy(nav.grid(name));bits=int(phase.split(':')[1])
        entries=[line.split(';')[0].strip()[9:].split(',') for line in (nav.SOURCE/'data/tilesets/elite_four_room_collision.asm').read_text().splitlines() if line.strip().startswith('tilecoll ')]
        for i,(bx,by,block) in enumerate(((8,2,0x3b),(2,4,0x3a),(8,6,0x3b))):
            if not bits&(1<<i):continue
            values=[nav.constants()[c.strip()] for c in entries[block]]
            for dy in range(2):
                for dx in range(2):g[by+dy][bx+dx]=values[dy*2+dx]
        valid={(x,y) for y,row in enumerate(g) for x,c in enumerate(row) if nav.land(g,x,y)}
        return {p:[(p[0]+dx,p[1]+dy) for dx,dy in nav.DIRS if (p[0]+dx,p[1]+dy) in valid] for p in valid}
    if phase.startswith('league:'):
        g=deepcopy(nav.grid(name));_,closed,opened=phase.split(':');changes=[]
        lance=name=='LANCES_ROOM'
        if int(closed):changes.append((4,22 if lance else 14,0x34 if lance else 0x2a))
        if int(opened):changes.append((4,0 if lance else 2,0x0b if lance else 0x16))
        entries=[line.split(';')[0].strip()[9:].split(',') for line in (nav.SOURCE/f'data/tilesets/{nav.SPECS[name][3]}_collision.asm').read_text().splitlines() if line.strip().startswith('tilecoll ')]
        for bx,by,block in changes:
            values=[nav.constants()[c.strip()] for c in entries[block]]
            for dy in range(2):
                for dx in range(2):g[by+dy][bx+dx]=values[dy*2+dx]
        valid={(x,y) for y,row in enumerate(g) for x,c in enumerate(row) if nav.land(g,x,y)}
        return {p:[(p[0]+dx,p[1]+dy) for dx,dy in nav.DIRS if (p[0]+dx,p[1]+dy) in valid] for p in valid}
    if phase.startswith('radio:'):
        g=deepcopy(nav.grid(name));bits=int(phase.split(':')[1]);changes=[]
        if name=='RADIO_TOWER_3F' and bits:changes=[(14,2,0x2a),(14,4,1)]
        elif name=='GOLDENROD_UNDERGROUND':changes=[(18,6,0x2e if bits else 0x3d)]
        elif name=='GOLDENROD_UNDERGROUND_SWITCH_ROOM_ENTRANCES':
            source=(nav.SOURCE/'maps/GoldenrodUndergroundSwitchRoomEntrances.asm').read_text()
            doors=[line.split(';')[0].strip()[11:].split(',') for line in source.splitlines() if line.strip().startswith('ugdoor_def ')]
            for i,door in enumerate(doors):
                values=[int(v.strip()[1:],16) if '$' in v else int(v) for v in door]
                for j in range(0,len(values),4):changes.append((values[j],values[j+1],values[j+3] if bits&(1<<i) else values[j+2]))
        entries=[line.split(';')[0].strip()[9:].split(',') for line in (nav.SOURCE/f'data/tilesets/{nav.SPECS[name][3]}_collision.asm').read_text().splitlines() if line.strip().startswith('tilecoll ')]
        for bx,by,block in changes:
            values=[nav.constants()[c.strip()] for c in entries[block]]
            for dy in range(2):
                for dx in range(2):g[by+dy][bx+dx]=values[dy*2+dx]
        valid={(x,y) for y,row in enumerate(g) for x,c in enumerate(row) if nav.land(g,x,y)}
        return {p:[(p[0]+dx,p[1]+dy) for dx,dy in nav.DIRS if (p[0]+dx,p[1]+dy) in valid] for p in valid}
    if phase in ('rocket_open','mart_open'):
        g=deepcopy(nav.grid(name))
        bx,by,block=(6,2,0x1e) if phase=='mart_open' else (14,12,7) if name=='TEAM_ROCKET_BASE_B2F' else (10,8,7)
        entries=[line.split(';')[0].strip()[9:].split(',') for line in (nav.SOURCE/f'data/tilesets/{nav.SPECS[name][3]}_collision.asm').read_text().splitlines() if line.strip().startswith('tilecoll ')]
        values=[nav.constants()[c.strip()] for c in entries[block]]
        for dy in range(2):
            for dx in range(2):g[by+dy][bx+dx]=values[dy*2+dx]
        valid={(x,y) for y,row in enumerate(g) for x,c in enumerate(row) if nav.land(g,x,y)}
        return {p:[(p[0]+dx,p[1]+dy) for dx,dy in nav.DIRS if (p[0]+dx,p[1]+dy) in valid] for p in valid}
    if phase in ('surf','den_surf','waterfall_surf'):
        g=nav.grid(name)
        valid={(x,y) for y,row in enumerate(g) for x,c in enumerate(row) if nav.land(g,x,y) or c in (0x21,0x29) or (phase=='den_surf' and c==0x24) or (phase=='waterfall_surf' and c in (0x33,0x3b))}
        result={p:[(p[0]+dx,p[1]+dy) for dx,dy in nav.DIRS if (p[0]+dx,p[1]+dy) in valid] for p in valid}
        if phase=='waterfall_surf':
            result={p:[q for q in ns if (g[p[1]][p[0]] not in (0x33,0x3b) and g[q[1]][q[0]] not in (0x33,0x3b)) or q[0]==p[0]] for p,ns in result.items()}
        for p in valid:
            for dx,dy in nav.HOPS.get(g[p[1]][p[0]],()):
                q=(p[0]+2*dx,p[1]+2*dy)
                if (p[0]+dx,p[1]+dy) not in valid and q in valid:result[p].append(q)
        return result
    if name=='ECRUTEAK_GYM':
        # False floors are walkable collision tiles with internal warp events.
        # Exclude entering them; keep outbound edges so a saved fall can recover.
        return {p:[n for n in ns if n not in MORTY_FALSE_FLOORS] for p,ns in nav.edges(name).items()}
    if name=='ILEX_FOREST' and phase=='forest_cut':
        g=deepcopy(nav.grid(name));g[25][8]=0
        valid={(x,y) for y,row in enumerate(g) for x,_ in enumerate(row) if nav.land(g,x,y)}
        return {p:[(p[0]+dx,p[1]+dy) for dx,dy in nav.DIRS if (p[0]+dx,p[1]+dy) in valid] for p in valid}
    return nav.edges(name) if name in LATER_MAPS else legacy_phase_edges(name,phase)


def edge_targets(name,side):
    graph=phase_edges(name,'violet');grid=nav.grid(name)
    if side=='south':return tuple(p for p in graph if p[1]==len(grid)-1)
    if side=='north':return tuple(p for p in graph if p[1]==0)
    if side=='east':return tuple(p for p in graph if p[0]==len(grid[0])-1)
    return tuple(p for p in graph if p[0]==0)


def event_set(env,name):
    index=EVENTS[name]
    return bool(env.read('wEventFlags',256)[index//8] & (1<<(index%8)))


def face_then_talk(env,action):
    # Gold facing constants: DOWN=0, UP=4, LEFT=8, RIGHT=12.
    wanted={0:0,3:4,1:8,2:12}[action]
    return 4 if env.read('wPlayerDirection')&12==wanted else action


def occupied_tiles(env):
    """Remember seen NPCs on this map, including temporarily unloaded sprites.

    Gold unloads objects outside the viewport. Forgetting them caused the
    measured Azalea Gym UP/DOWN loop as twins alternately loaded and vanished.
    Object IDs retain their identity while a moving NPC updates its position.
    History resets on a map transition; it never changes game RAM.
    """
    raw=env.read('wObjectStructs',13*40)
    point=(env.state['x'],env.state['y'])
    # A map transition can momentarily leave coordinates from the previous map.
    # Refuse those rather than blocking unrelated tiles in the new graph.
    if ((raw[0x10]-4)&255,(raw[0x11]-4)&255)!=point:
        return frozenset()
    name=env.state['map_name']
    if getattr(env,'_search_npc_map',None)!=name:
        env._search_npc_map=name;env._search_npc_positions={}
    positions=env._search_npc_positions
    if name.startswith(('TEAM_ROCKET_BASE_','RADIO_TOWER_','GOLDENROD_UNDERGROUND','ICE_PATH_','BLACKTHORN_','DRAGONS_DEN_')) or name in ('LAKE_OF_RAGE','MAHOGANY_TOWN','MAHOGANY_MART_1F','ROUTE_45','ROUTE_26','VICTORY_ROAD','LANCES_ROOM','INDIGO_PLATEAU_POKECENTER_1F'):
        # Story-hidden objects differ from offscreen objects: forget only a
        # matching source hide-event, while retaining unloaded live blockers.
        stem='MahoganyMart1F' if name=='MAHOGANY_MART_1F' else nav.SPECS[name][0]
        source=nav.SOURCE/f'maps/{stem}.asm'
        if source.exists():
            rows=[line for line in source.read_text().splitlines() if line.strip().startswith('object_event ')]
            for i,line in enumerate(rows,2):
                flag=line.split(',')[-1].strip()
                if flag in EVENTS and event_set(env,flag):positions.pop(i,None)
                elif (name.startswith(('ICE_PATH_','BLACKTHORN_GYM_','DRAGONS_DEN_')) or name in ('ROUTE_45','ROUTE_26','VICTORY_ROAD','LANCES_ROOM','INDIGO_PLATEAU_POKECENTER_1F')) and i not in positions:
                    xy=re.match(r'\s*object_event\s+(\d+),\s*(\d+),',line)
                    if xy:positions[i]={(int(xy[1]),int(xy[2]))}
    if name=='ROUTE_36' and event_set(env,'EVENT_ROUTE_36_SUDOWOODO'):
        positions.pop(4,None)  # object_const_def starts at2; tree is third object
    if name=='ILEX_FOREST':
        # The puzzle explicitly hides one bird and shows another. Unlike
        # viewport unloading, these story events mean the old blocker is gone.
        for i in range(1,11):
            if event_set(env,f'EVENT_ILEX_FOREST_FARFETCHD_{i}'):positions.pop(i+1,None)
        for i,flag in ((12,'EVENT_ILEX_FOREST_APPRENTICE'),(13,'EVENT_ILEX_FOREST_CHARCOAL_MASTER')):
            if event_set(env,flag):positions.pop(i,None)
    for offset in range(40,len(raw),40):
        obj=raw[offset:offset+40]
        if not obj[0] or obj[4]&0x80:continue  # no sprite or EMOTE_OBJECT
        object_id=obj[1]
        if not 1<=object_id<16:continue  # player, temporary effects, invalid map slot
        positions[object_id]={((x-4)&255,(y-4)&255)
            for x,y in ((obj[0x10],obj[0x11]),(obj[0x12],obj[0x13]))}
    occupied=set().union(*positions.values()) if positions else set()
    occupied.discard(point)
    return frozenset(occupied)


@lru_cache(maxsize=256)
def _distances(name,phase,targets,occupied,weighted):
    graph=phase_edges(name,phase);grid=nav.grid(name)
    reverse=defaultdict(list)
    for point,neighbors in graph.items():
        if point in occupied:continue
        for neighbor in neighbors:
            if neighbor not in occupied:reverse[neighbor].append(point)
    distances={p:0 for p in targets if p in graph and p not in occupied}
    queue=[(0,p) for p in distances];heapq.heapify(queue)
    while queue:
        cost,p=heapq.heappop(queue)
        if cost!=distances[p]:continue
        tile_cost=8 if weighted and grid[p[1]][p[0]] in (0x10,0x14,0x18,0x1c) else 1
        for before in reverse[p]:
            new=cost+tile_cost
            if new<distances.get(before,float('inf')):
                distances[before]=new;heapq.heappush(queue,(new,before))
    return distances


def live_path(env,targets,exit_action,weighted=False):
    """Recompute a route around loaded NPCs; None means no safe known route."""
    s=env.state;name=s['map_name'];point=(s['x'],s['y']);phase='forest_cut' if name=='ILEX_FOREST' and getattr(env,'_search_forest_cut',False) else stage(s)
    if name not in nav.SPECS:return None
    if name in ('OLIVINE_CITY','ROUTE_40','ROUTE_41','CIANWOOD_CITY','ROUTE_42','ROUTE_43','LAKE_OF_RAGE','ROUTE_44','BLACKTHORN_CITY','DRAGONS_DEN_B1F','NEW_BARK_TOWN','ROUTE_27','TOHJO_FALLS','ROUTE_26'):
        from policy_lab.surf_acquisition import party_surf
        if party_surf(env)[0]:phase='surf'
    if name=='DRAGONS_DEN_B1F' and phase=='surf':phase='den_surf'
    if name=='TOHJO_FALLS' and phase=='surf':
        from policy_lab.waterfall_teaching import party_waterfall
        if party_waterfall(env)[0] and env.read('wJohtoBadges')&128:phase='waterfall_surf'
    if name in ('WILLS_ROOM','KOGAS_ROOM','BRUNOS_ROOM','KARENS_ROOM','LANCES_ROOM'):
        phase='league:'+str(int(event_set(env,'EVENT_'+name+'_ENTRANCE_CLOSED')))+':'+str(int(event_set(env,'EVENT_'+name+'_EXIT_OPEN') or (name=='LANCES_ROOM' and event_set(env,'EVENT_BEAT_CHAMPION_LANCE'))))
    if name=='BLACKTHORN_GYM_1F':phase='blackthorn:'+str(sum(1<<(i-1) for i in range(1,4) if event_set(env,f'EVENT_BOULDER_IN_BLACKTHORN_GYM_{i}')))
    if name=='MAHOGANY_MART_1F' and event_set(env,'EVENT_UNCOVERED_STAIRCASE_IN_MAHOGANY_MART'):phase='mart_open'
    if name in ('TEAM_ROCKET_BASE_B2F','TEAM_ROCKET_BASE_B3F') and event_set(env,'EVENT_OPENED_DOOR_TO_ROCKET_HIDEOUT_TRANSMITTER' if name.endswith('B2F') else 'EVENT_OPENED_DOOR_TO_GIOVANNIS_OFFICE'):phase='rocket_open'
    if name=='RADIO_TOWER_3F':phase='radio:'+str(int(event_set(env,'EVENT_USED_THE_CARD_KEY_IN_THE_RADIO_TOWER')))
    if name=='GOLDENROD_UNDERGROUND':phase='radio:'+str(int(event_set(env,'EVENT_USED_BASEMENT_KEY')))
    if name=='GOLDENROD_UNDERGROUND_SWITCH_ROOM_ENTRANCES':phase='radio:'+str(sum((1<<(i-1)) for i in range(1,12) if event_set(env,f'EVENT_DOOR_{i}_OPEN')))
    occupied=occupied_tiles(env)
    if name.startswith(('OLIVINE_LIGHTHOUSE_','TEAM_ROCKET_BASE_','RADIO_TOWER_','GOLDENROD_UNDERGROUND','ICE_PATH_','BLACKTHORN_GYM_','DRAGONS_DEN_')) or name in ('ROUTE_42','ROUTE_43','BLACKTHORN_CITY','ROUTE_45','ROUTE_46','ROUTE_26','ROUTE_27','TOHJO_FALLS','VICTORY_ROAD_GATE','VICTORY_ROAD','ROUTE_23','INDIGO_PLATEAU_POKECENTER_1F','WILLS_ROOM','KOGAS_ROOM','BRUNOS_ROOM','KARENS_ROOM','LANCES_ROOM'):
        # A ladder/hole entered en route changes floors; only enter the intended
        # destination, not a shorter path through a different warp.
        stem=nav.SPECS[name][0]
        warps={(int(x),int(y)) for x,y in re.findall(r'warp_event\s+(\d+),\s*(\d+),',(nav.SOURCE/f'maps/{stem}.asm').read_text())}
        if name=='BLACKTHORN_GYM_1F':warps &= {(4,17),(5,17),(1,7),(7,9)}  # Other entries only receive falling objects/player.
        if name=='ICE_PATH_B2F_MAHOGANY_SIDE':warps &= {(17,1),(9,11)}  # The four remaining entries only receive falls; their tiles remain ice.
        occupied=occupied | (warps-set(targets)-{point})
    if name=='MAHOGANY_GYM' or name.startswith('ICE_PATH_'):
        return ice_path(env,targets,exit_action,occupied)
    d=_distances(name,phase,tuple(sorted(targets)),occupied,weighted)
    if point not in d:return None
    if d[point]==0:return exit_action
    neighbors=[p for p in phase_edges(name,phase).get(point,()) if p in d and p not in occupied]
    if not neighbors:return None
    # Unlike independent random nudges, the complete detour retains a decreasing
    # distance to its destination, so it does not immediately return to the NPC.
    target=min(neighbors,key=d.get)
    dx,dy=target[0]-point[0],target[1]-point[1]
    action=2 if dx>0 else 1 if dx<0 else 0 if dy>0 else 3
    if phase in ('surf','den_surf','waterfall_surf') and nav.grid(name)[target[1]][target[0]] in (0x21,0x29) and env.read('wPlayerState') not in (4,8):
        return face_then_talk(env,action)
    if phase=='waterfall_surf' and action==3 and nav.grid(name)[target[1]][target[0]] in (0x33,0x3b) and nav.grid(name)[point[1]][point[0]] not in (0x33,0x3b):
        return face_then_talk(env,3)
    if phase=='den_surf' and target==(10,20) and not getattr(env,'_search_whirlpool_crossed',False):
        # Check actual facing collision; the source whirlpool is replaced only by the real field move.
        field={0:'wTileDown',3:'wTileUp',1:'wTileLeft',2:'wTileRight'}[action]
        if env.read(field)==0x24:return face_then_talk(env,action)
    return action


def ice_path(env,targets,exit_action,occupied):
    """Pryce routing over actual stopping positions, retaining slide direction."""
    from collections import deque
    point=(env.state['x'],env.state['y']);g=nav.grid(env.state['map_name'])
    pending=getattr(env,'_search_ice_slide',None)
    if pending and pending[3]==env.state['map_name'] and point!=pending[0] and env.steps-pending[2]<48 and g[point[1]][point[0]]==0x23:
        return pending[1]
    env._search_ice_slide=None
    if point in targets:return exit_action
    queue=deque([(point,None)]);seen={point}
    while queue:
        p,first=queue.popleft()
        for action,(dx,dy) in ((0,(0,1)),(3,(0,-1)),(1,(-1,0)),(2,(1,0))):
            q=(p[0]+dx,p[1]+dy)
            if q in occupied or not nav.land(g,*q):
                if (dx,dy) in nav.HOPS.get(g[p[1]][p[0]],{}):q=(p[0]+2*dx,p[1]+2*dy)
                if q in occupied or not nav.land(g,*q):continue
            while g[q[1]][q[0]]==0x23:
                nxt=(q[0]+dx,q[1]+dy)
                if nxt in occupied or not nav.land(g,*nxt):break
                q=nxt
            initial=first or (q,action)
            if q in targets:
                env._search_ice_slide=(initial[0],initial[1],env.steps,env.state['map_name']);return initial[1]
            if q not in seen:seen.add(q);queue.append((q,initial))
    return None


class SearchTeacher(EarlyTeacher):
    """Labelled scripted search policy; legacy teacher stays unchanged."""
    def __init__(self,target='egg_exit'):
        super().__init__(target);self.live_reroutes=0;self.subgoal='first_badge'
        self.puzzle=None;self.eighth_started=False
        self.teaching_cut=False;self.cut_cleanup=0;self.cut_tree_seen=False

    def league_route(self,env,healing=False):
        """Staged ordinary-button route; no League victory is inferred here."""
        s=env.state;name=s['map_name'];x,y=s['x'],s['y'];targets=None;button=5
        self.subgoal='reach_indigo_plateau'
        if getattr(self,'league_resource_failure',None):self.subgoal='league_resource_staging';return 5
        if name=='INDIGO_PLATEAU_POKECENTER_1F' and getattr(self,'league_losses',0)>=3:self.subgoal='league_loss_staging';return 5
        def crossing(side,other,offset=0):
            graph=phase_edges(name,'surf');other_graph=phase_edges(other,'surf');g=nav.grid(name);og=nav.grid(other)
            if side=='east':return tuple(p for p in graph if p[0]==len(g[0])-1 and (0,p[1]+offset) in other_graph)
            if side=='west':return tuple(p for p in graph if p[0]==0 and (len(og[0])-1,p[1]+offset) in other_graph)
            return tuple(p for p in graph if p[1]==len(g)-1 and (p[0]+offset,0) in other_graph)
        def restored():
            from policy_lab.league_recovery import lead
            current=lead(env)
            return current['hp']==current['max_hp'] and not current['status'] and current['pp']==current['max_pp']
        if name.startswith('DRAGONS_DEN_'):return self.eighth_route(env,healing=True)
        if name=='BLACKTHORN_CITY':
            targets,button=(((21,29),),3) if not getattr(self,'league_departure_healed',False) else (tuple(p for p in crossing('south','ROUTE_45') if p[0]<=13),0)
        elif name=='BLACKTHORN_POKECENTER_1F':
            if restored():self.league_departure_healed=True
            targets,button=(((3,7),(4,7)),0) if getattr(self,'league_departure_healed',False) else (((3,3),),face_then_talk(env,3))
        elif name=='ROUTE_45':
            if y<24 and not event_set(env,'EVENT_ROUTE_45_ELIXER'):
                action=live_path(env,((4,22),),face_then_talk(env,3),weighted=True)
                if action is not None:self.subgoal='collect_route45_elixer';return action
            if y<36 and not event_set(env,'EVENT_ROUTE_45_MAX_POTION'):
                action=live_path(env,((9,33),),face_then_talk(env,1),weighted=True)
                if action is not None:self.subgoal='collect_route45_max_potion';return action
            targets,button=crossing('west','ROUTE_46',-72),1
        elif name=='ROUTE_46':targets,button=((7,33),(8,33)),0
        elif name=='ROUTE_29_ROUTE_46_GATE':targets,button=((4,7),(5,7)),0
        elif name=='ROUTE_29':targets,button=crossing('east','NEW_BARK_TOWN'),2
        elif name=='NEW_BARK_TOWN':targets,button=crossing('east','ROUTE_27'),2
        elif name=='ROUTE_27':
            targets,button=(((26,5),),3) if x<30 else (crossing('east','ROUTE_26',90),2)
        elif name=='TOHJO_FALLS':
            from policy_lab.waterfall_teaching import party_waterfall
            if not party_waterfall(env)[0]:self.subgoal='missing_actual_waterfall';return 5
            self.subgoal='ascend_actual_tohjo_waterfall';targets,button=((25,15),),0
        elif name=='ROUTE_26':
            if y>=50 and not getattr(self,'league_route26_healed',False):targets,button=((15,57),),3
            elif not event_set(env,'EVENT_ROUTE_26_MAX_ELIXER'):
                self.subgoal='collect_route26_max_elixer';targets,button=((8,15),),face_then_talk(env,2)
            else:targets,button=((7,5),),3
        elif name=='ROUTE_26_HEAL_HOUSE':
            if restored():self.league_route26_healed=True
            targets,button=(((2,7),(3,7)),0) if getattr(self,'league_route26_healed',False) else (((2,4),),face_then_talk(env,3))
        elif name=='VICTORY_ROAD_GATE':targets,button=((9,0),(10,0)),3
        elif name=='VICTORY_ROAD':
            self.subgoal='victory_road_and_rival'
            targets,button=(((1,49),),3) if y>=48 else (((13,31),),3) if y>=24 else (((13,5),),3)
        elif name=='ROUTE_23':targets,button=((9,5),(10,5)),3
        elif name=='INDIGO_PLATEAU_POKECENTER_1F':
            if restored() and getattr(self,'league_indigo_heal_started',False):self.league_indigo_healed=True
            if (x,y)==(3,9) and env.read('wPlayerDirection')&12==4:self.league_indigo_heal_started=True
            self.subgoal='prepare_league' if not getattr(self,'league_indigo_healed',False) else 'enter_league'
            targets,button=(((3,9),),face_then_talk(env,3)) if not getattr(self,'league_indigo_healed',False) else (((14,3),),3)
        elif name in ('WILLS_ROOM','KOGAS_ROOM','BRUNOS_ROOM','KARENS_ROOM'):
            boss={'WILLS_ROOM':'WILL','KOGAS_ROOM':'KOGA','BRUNOS_ROOM':'BRUNO','KARENS_ROOM':'KAREN'}[name]
            won=event_set(env,'EVENT_BEAT_ELITE_4_'+boss);self.subgoal='league_'+boss.lower()
            targets,button=(((4,2),(5,2)),3) if won else (((5,8),),face_then_talk(env,3))
        elif name=='LANCES_ROOM':
            self.subgoal='champion_lance';targets,button=(((4,0),(5,0)),3) if event_set(env,'EVENT_BEAT_CHAMPION_LANCE') else (((4,5),(5,5)),3)
        elif name=='HALL_OF_FAME':self.subgoal='hall_induction_waiting_strict_proof';return 4
        else:return None
        result=live_path(env,targets,button,weighted=True)
        if result is None:self.subgoal+=':no_known_path'
        return result if result is not None else 5

    def eighth_route(self,env,healing=False):
        """Gold's source-specific Ice Path, Clair and Dragon Fang sequence."""
        s=env.state;name=s['map_name'];x,y=s['x'],s['y'];targets=None;button=5
        self.subgoal='reach_blackthorn'
        if name.startswith(('RADIO_TOWER_','GOLDENROD_UNDERGROUND')):return self.radio_route(env,healing=True)
        if name=='GOLDENROD_POKECENTER_1F':targets,button=((3,7),(4,7)),0
        elif name=='GOLDENROD_CITY':targets,button=((19,1),),3
        elif name=='ROUTE_35_GOLDENROD_GATE':targets,button=((4,0),(5,0)),3
        elif name=='ROUTE_35':targets,button=((3,5),),3
        elif name=='ROUTE_35_NATIONAL_PARK_GATE':targets,button=((3,0),(4,0)),3
        elif name=='NATIONAL_PARK':targets,button=((33,18),(33,19)),2
        elif name=='ROUTE_36_NATIONAL_PARK_GATE':targets,button=((9,4),(9,5)),2
        elif name=='ROUTE_36':targets,button=tuple(p for p in edge_targets(name,'north') if 20<=p[0]<40),3
        elif name=='ROUTE_37':targets,button=edge_targets(name,'north'),3
        elif name=='ECRUTEAK_CITY':
            if getattr(self,'carrier_needed',False):targets,button=((27,16),),3
            else:targets,button=((35,26),(35,27)),2
        elif name=='ECRUTEAK_POKECENTER_1F':targets,button=((3,7),(4,7)),0
        elif name=='ROUTE_42_ECRUTEAK_GATE':targets,button=((9,4),(9,5)),2
        elif name=='ROUTE_42':targets,button=edge_targets(name,'east'),2
        elif name=='MAHOGANY_TOWN':targets,button=((19,8),(19,9)),2
        elif name=='MAHOGANY_POKECENTER_1F':targets,button=((3,7),(4,7)),0
        elif name=='MAHOGANY_GYM':targets,button=((4,17),(5,17)),0
        elif name=='ROUTE_44':targets,button=((56,7),),3
        elif name=='ICE_PATH_1F':
            self.subgoal='ice_path_slides'
            if y>=12 and x>=30:targets,button=((36,27),),0
            elif not env.read('wTMsHMs',57)[56]:targets,button=((30,7),),face_then_talk(env,2)
            else:targets,button=((37,5),),3
        elif name=='ICE_PATH_B1F':
            if y>=20:targets,button=((5,25),),3
            else:
                from policy_lab.strength_puzzles import StrengthPuzzle
                if self.puzzle is None:self.puzzle=StrengthPuzzle()
                self.subgoal='ice_strength_puzzle';action=self.puzzle.action(env)
                if action is not None:return action
                targets,button=((17,3),),3
        elif name=='ICE_PATH_B2F_MAHOGANY_SIDE':targets,button=((9,11),),3
        elif name=='ICE_PATH_B3F':targets,button=((15,5),),3
        elif name=='ICE_PATH_B2F_BLACKTHORN_SIDE':targets,button=((3,15),),0
        elif name=='BLACKTHORN_CITY':
            if getattr(self,'clair_losses',0)>=6 and not event_set(env,'EVENT_BEAT_CLAIR'):
                self.subgoal='clair_review_staging';action=live_path(env,((21,29),),3);return action if action is not None else 5
            if (x,y)==(36,9):return 0  # Step out of the cave mouth before routing.
            self.subgoal='rising_verified_staging' if env.read('wJohtoBadges')&128 else 'dragon_fang_quest' if event_set(env,'EVENT_BEAT_CLAIR') else 'defeat_clair'
            targets,button=(((21,29),),3) if healing or env.read('wJohtoBadges')&128 else (((20,1),),3) if event_set(env,'EVENT_BEAT_CLAIR') else (((18,11),),3)
        elif name=='BLACKTHORN_POKECENTER_1F':
            if getattr(self,'clair_losses',0)>=6 and not event_set(env,'EVENT_BEAT_CLAIR'):self.subgoal='clair_review_staging';return 5
            if env.read('wJohtoBadges')&128:self.subgoal='rising_verified_staging';return 5
            targets,button=((3,7),(4,7)),0
        elif name=='BLACKTHORN_GYM_1F':
            self.subgoal='defeat_clair'
            done=all(event_set(env,f'EVENT_BOULDER_IN_BLACKTHORN_GYM_{i}') for i in range(1,4))
            if healing or event_set(env,'EVENT_BEAT_CLAIR'):
                # After the bridges the eastern stair is still needed to return.
                action=live_path(env,((4,17),(5,17)),0)
                if action is not None:return action
                targets,button=((7,9),),0
            elif done:
                action=live_path(env,((5,4),),face_then_talk(env,3))
                if action is not None:return action
                targets,button=((1,7),),3
            else:targets,button=((1,7),),3
        elif name=='BLACKTHORN_GYM_2F':
            if healing or event_set(env,'EVENT_BEAT_CLAIR'):targets,button=((1,7),),3
            else:
                from policy_lab.strength_puzzles import StrengthPuzzle
                if self.puzzle is None:self.puzzle=StrengthPuzzle()
                self.subgoal='blackthorn_strength_puzzle';action=self.puzzle.action(env)
                if action is not None:return action
                targets,button=((7,9),),0
        elif name=='DRAGONS_DEN_1F':
            returning=healing or bool(env.read('wJohtoBadges')&128)
            targets,button=(((5,13),),3) if returning and y>8 else (((3,5),),0) if returning else (((3,3),),3) if y<8 else (((5,15),),0)
        elif name=='DRAGONS_DEN_B1F':
            self.subgoal='dragon_fang_quest'
            targets,button=(((20,3),),3) if healing or env.read('wJohtoBadges')&128 else (((34,16),),face_then_talk(env,2))
        else:return None
        result=live_path(env,targets,button,weighted=True)
        return result if result is not None else 5

    def radio_route(self,env,healing=False):
        """Actual key-gated Gold Radio Tower rescue, including self-map warps."""
        s=env.state;name=s['map_name'];x,y=s['x'],s['y'];targets=None;button=5
        count=env.read('wNumKeyItems');bag=env.read('wKeyItems',26)
        valid=0<=count<=25 and bag[count]==255
        basement=valid and 0x85 in bag[:count];card=valid and 0x7f in bag[:count]
        cleared=event_set(env,'EVENT_CLEARED_RADIO_TOWER')
        descending=healing or cleared or (basement and not card)
        self.subgoal='rescue_radio_tower'
        if name=='MAHOGANY_GYM':targets,button=((4,17),(5,17)),0
        elif name in ('MAHOGANY_POKECENTER_1F','ECRUTEAK_POKECENTER_1F'):targets,button=((3,7),(4,7)),0
        elif name=='MAHOGANY_TOWN':targets,button=((0,6),(0,7)),1
        elif name=='ROUTE_42':targets,button=((0,8),(0,9)),1
        elif name=='ROUTE_42_ECRUTEAK_GATE':targets,button=((0,4),(0,5)),1
        elif name=='ECRUTEAK_CITY':
            if getattr(self,'carrier_needed',False):self.subgoal='waterfall_carrier_fishing';targets,button=((27,16),),face_then_talk(env,3)
            else:targets,button=edge_targets(name,'south'),0
        elif name=='ROUTE_37':targets,button=edge_targets(name,'south'),0
        elif name=='ROUTE_36':targets,button=((18,8),(18,9)),1
        elif name=='ROUTE_36_NATIONAL_PARK_GATE':targets,button=((0,4),(0,5)),1
        elif name=='NATIONAL_PARK':targets,button=((10,47),(11,47)),0
        elif name=='ROUTE_35_NATIONAL_PARK_GATE':targets,button=((3,7),(4,7)),0
        elif name=='ROUTE_35':targets,button=((9,33),(10,33)),0
        elif name=='ROUTE_35_GOLDENROD_GATE':targets,button=((4,7),(5,7)),0
        elif name=='GOLDENROD_CITY':
            if cleared:self.subgoal='radio_verified_staging';target=(15,27)
            elif basement and not card:target=(9,5)
            else:target=(5,15)
            targets,button=(target,),3
        elif name=='GOLDENROD_POKECENTER_1F':
            if cleared:self.subgoal='radio_verified_staging';return 5
            targets,button=((3,7),(4,7)),0
        elif name.startswith('RADIO_TOWER_'):
            floor=int(name[-2])
            if floor==1:targets,button=(((2,7),(3,7)),0) if descending else (((15,0),),3)
            elif floor==2:targets,button=(((15,0),),3) if descending else (((0,0),),3)
            elif floor==3:
                if descending:targets,button=((0,0),),3
                elif card:
                    if event_set(env,'EVENT_USED_THE_CARD_KEY_IN_THE_RADIO_TOWER'):targets,button=((17,0),),3
                    else:self.subgoal='open_radio_card_door';targets,button=((14,3),),face_then_talk(env,3)
                else:targets,button=((7,0),),3
            elif floor==4:
                if descending:
                    targets,button=((9,0),),3
                    if live_path(env,targets,button) is None:targets,button=((17,0),),3
                else:targets,button=(((12,0),),3) if card else (((0,0),),3)
            else:
                if descending:targets,button=(((12,0),),3) if x>=10 else (((0,0),),3)
                else:targets,button=(((16,5),),0) if card else (((0,3),),0)
        elif name=='GOLDENROD_UNDERGROUND':
            annex=x>=18 and y>=25
            if card or healing:targets,button=(((21,31),(22,31)),0) if annex else (((3,2),),3)
            elif annex:targets,button=((22,27),),3
            elif event_set(env,'EVENT_USED_BASEMENT_KEY'):targets,button=((18,6),),3
            else:self.subgoal='open_underground_basement';targets,button=((18,7),),face_then_talk(env,3)
        elif name=='GOLDENROD_UNDERGROUND_SWITCH_ROOM_ENTRANCES':
            if y>=20:
                east=x>=15
                if card or healing:targets,button=(((20,29),(21,29)),0) if east else (((4,29),(5,29)),0)
                else:targets,button=(((21,25),),3) if east else (((5,25),),3)
            elif card or healing:
                targets,button=((23,3),),3
                if y>6 and live_path(env,targets,button) is None and not event_set(env,'EVENT_EMERGENCY_SWITCH'):
                    self.subgoal='underground_emergency_exit';targets,button=((20,12),),face_then_talk(env,3)
            else:
                pending=next((i for i in (3,2,1) if not event_set(env,f'EVENT_SWITCH_{i}')),None)
                if pending:
                    self.subgoal='underground_switch_'+str(pending)
                    targets,button=(({3:2,2:10,1:16}[pending],2),),face_then_talk(env,3)
                else:self.subgoal='reach_real_director';targets,button=((22,10),(23,10)),3
        elif name=='GOLDENROD_UNDERGROUND_WAREHOUSE':
            self.subgoal='receive_card_key'
            targets,button=(((2,12),(3,12)),0) if card or healing else (((12,9),),face_then_talk(env,3))
        if targets is None:return None
        action=live_path(env,targets,button,weighted=True)
        return 5 if action is None else action

    def mahogany_route(self,env,healing=False):
        """Six-badge frontier: real Lake/Hideout interactions, then Pryce."""
        s=env.state;name=s['map_name'];x,y=s['x'],s['y']
        help_lance=event_set(env,'EVENT_DECIDED_TO_HELP_LANCE')
        cleared=event_set(env,'EVENT_CLEARED_ROCKET_HIDEOUT')
        glacier=bool(env.read('wJohtoBadges')&0x40)
        passwords=event_set(env,'EVENT_LEARNED_SLOWPOKETAIL') and event_set(env,'EVENT_LEARNED_RATICATE_TAIL')
        hail=event_set(env,'EVENT_LEARNED_HAIL_GIOVANNI')
        self.subgoal='mahogany_hideout_route';targets=None;button=5
        if name in ('OLIVINE_POKECENTER_1F','ECRUTEAK_POKECENTER_1F'):targets,button=((3,7),(4,7)),0
        elif name=='OLIVINE_GYM':targets,button=((4,15),(5,15)),0
        elif name=='OLIVINE_CITY':targets,button=edge_targets(name,'north'),3
        elif name=='ROUTE_39':targets,button=edge_targets(name,'east'),2
        elif name=='ROUTE_38':targets,button=((35,8),(35,9)),2
        elif name=='ROUTE_38_ECRUTEAK_GATE':targets,button=((9,4),(9,5)),2
        elif name=='ECRUTEAK_CITY':targets,button=((35,26),(35,27)),2
        elif name=='ROUTE_42_ECRUTEAK_GATE':targets,button=((9,4),(9,5)),2
        elif name=='ROUTE_42':targets,button=edge_targets(name,'east'),2
        elif name=='MAHOGANY_TOWN':
            if healing or glacier:self.subgoal='glacier_verified_staging' if glacier else 'mahogany_heal';target=(15,13)
            elif cleared:target=(6,13)
            elif help_lance:target=(11,7)
            else:target=(9,1)
            targets,button=(target,),3
        elif name=='MAHOGANY_POKECENTER_1F':
            if glacier:self.subgoal='glacier_verified_staging';return 5
            targets,button=((3,7),(4,7)),0
        elif name=='ROUTE_43_MAHOGANY_GATE':targets,button=(((4,7),(5,7)),0) if help_lance or healing else (((4,0),(5,0)),3)
        elif name=='ROUTE_43':targets,button=(((9,51),(10,51)),0) if help_lance or healing else (tuple(p for p in edge_targets(name,'north') if p[0]>=10),3)
        elif name=='LAKE_OF_RAGE':
            if help_lance or healing:targets,button=tuple(p for p in edge_targets(name,'south') if 10<=p[0]<30),0
            elif not event_set(env,'EVENT_LAKE_OF_RAGE_RED_GYARADOS'):
                self.subgoal='red_gyarados';targets,button=((18,23),),face_then_talk(env,3)
                if live_path(env,targets,button) is None:targets,button=tuple(p for p in edge_targets(name,'south') if 10<=p[0]<30),0
            else:self.subgoal='agree_lance';targets,button=((21,29),),face_then_talk(env,3)
        elif name=='MAHOGANY_MART_1F':
            targets,button=(((2,7),(3,7)),0) if cleared or healing else (((7,3),),3)
        elif name=='TEAM_ROCKET_BASE_B1F':
            if cleared or healing:targets,button=((27,2),),3
            elif not event_set(env,'EVENT_TURNED_OFF_SECURITY_CAMERAS'):
                self.subgoal='disable_security';targets,button=((19,12),),face_then_talk(env,3)
            else:targets,button=((3,14),),0
        elif name=='TEAM_ROCKET_BASE_B2F':
            if cleared or healing:
                targets,button=((3,14),),0
                if live_path(env,targets,button) is None:targets,button=(((27,2),),3) if y<5 else (((3,6),),3)
            elif hail:
                if not event_set(env,'EVENT_OPENED_DOOR_TO_ROCKET_HIDEOUT_TRANSMITTER'):
                    targets,button=((14,13),),face_then_talk(env,3)
                    if live_path(env,targets,button) is None:targets,button=(((27,2),),3) if y<5 else (((3,6),),3)
                elif not event_set(env,'EVENT_BEAT_ROCKET_EXECUTIVEF_2'):targets,button=((14,11),),3
                else:
                    pending=next((i for i in range(1,4) if not event_set(env,f'EVENT_TEAM_ROCKET_BASE_B2F_ELECTRODE_{i}')),None)
                    if pending:self.subgoal='electrode_'+str(pending);targets,button=((8,3+pending*2),),face_then_talk(env,1)
                    else:return 4
            elif passwords:targets,button=((3,2),),3
            else:targets,button=((27,14),),0
        elif name=='TEAM_ROCKET_BASE_B3F':
            if cleared or healing or hail:
                targets,button=((27,14),),0
                if live_path(env,targets,button) is None:targets,button=((3,2),),3
            elif not event_set(env,'EVENT_LEARNED_SLOWPOKETAIL'):
                self.subgoal='slowpoketail_password';targets,button=((21,8),),face_then_talk(env,3)
            elif not event_set(env,'EVENT_LEARNED_RATICATE_TAIL'):
                self.subgoal='raticate_password';targets,button=((5,16),),face_then_talk(env,3)
            else:
                office=event_set(env,'EVENT_OPENED_DOOR_TO_GIOVANNIS_OFFICE')
                targets,button=(((7,3),),face_then_talk(env,3)) if office else (((10,10),),face_then_talk(env,3))
                if live_path(env,targets,button) is None:targets,button=((27,2),),3
                self.subgoal='hail_giovanni_password'
        elif name=='MAHOGANY_GYM':
            self.subgoal='defeat_pryce'
            targets,button=(((4,17),(5,17)),0) if glacier or healing else (((5,4),),face_then_talk(env,3))
        if targets is None:return None
        action=live_path(env,targets,button,weighted=True)
        return 5 if action is None else action

    def western_route(self,env,descending=False):
        """Source-derived lighthouse/sea/Strength route; every interaction is a button."""
        s=env.state;name=s['map_name'];point=(s['x'],s['y'])
        requested=event_set(env,'EVENT_JASMINE_EXPLAINED_AMPHYS_SICKNESS')
        potion=event_set(env,'EVENT_GOT_SECRETPOTION_FROM_PHARMACY')
        returned=event_set(env,'EVENT_JASMINE_RETURNED_TO_GYM')
        storm=bool(env.read('wJohtoBadges')&0x20);mineral=bool(env.read('wJohtoBadges')&0x10)
        defer_chuck=getattr(self,'chuck_losses',0)>=3 and not mineral
        chuck_blocked=getattr(self,'chuck_losses',0)>=6
        self.subgoal='western_medicine_route'
        targets=None;button=5
        if name=='OLIVINE_CITY':
            from policy_lab.surf_acquisition import party_surf
            if not party_surf(env)[0]:return None
            if not event_set(env,'EVENT_GOT_HM04_STRENGTH'):targets,button=((7,21),),3
            elif not requested or (potion and not returned):targets,button=((29,27),),3
            elif returned and not mineral:targets,button=((10,11),),3
            elif not storm:targets,button=((0,26),(0,27)),1
            else:self.subgoal='western_verified_staging';targets,button=((13,21),),3
        elif name=='OLIVINE_CAFE':
            targets,button=(((2,7),(3,7)),0) if event_set(env,'EVENT_GOT_HM04_STRENGTH') else (((4,4),),face_then_talk(env,3))
        elif name.startswith('OLIVINE_LIGHTHOUSE_'):
            floor=int(name[-2]);down=descending or returned or (requested and not potion)
            self.subgoal='leave_lighthouse' if down else 'jasmine_medicine_request' if not requested else 'deliver_secretpotion'
            if down:
                targets,button=(((10,17),(11,17)),0) if floor==1 else (((16,17-floor*2),),0)
            elif floor==1:targets,button=((3,11),),3
            elif floor==2:targets,button=((5,3),),3
            elif floor==3:
                action=live_path(env,((9,5),),0,weighted=True)
                if action is not None:return action
                targets,button=((13,3),),3
            elif floor==4:
                action=live_path(env,((9,7),),0,weighted=True)
                if action is not None:return action
                targets,button=((9,3),),3
            elif floor==5:targets,button=((9,15),),0
            else:targets,button=((8,9),),face_then_talk(env,3)
        elif name=='ROUTE_40':
            targets,button=(((19,8),(19,9)),2) if potion and (storm or defer_chuck) or descending else (((15,35),),0)
        elif name=='ROUTE_41':
            # Northern water corridor avoids the measured central swimmer loss.
            if potion and (storm or defer_chuck):
                target=(0,1) if s['x']==0 and s['y']>1 else (32,1) if s['x']<32 else (45,0)
                targets,button=(target,),3
            else:
                target=(32,0) if s['x']>32 else (0,1) if s['x']>0 else (0,28)
                targets,button=(target,),1
        elif name=='CIANWOOD_CITY':
            if not potion:targets,button=((15,47),),3
            elif chuck_blocked:self.subgoal='chuck_review_staging';targets,button=((23,43),),3
            elif not storm and not defer_chuck:targets,button=((8,43),),3
            else:targets,button=((29,28),),2
        elif name=='CIANWOOD_PHARMACY':
            targets,button=(((2,7),(3,7)),0) if potion else (((2,4),),face_then_talk(env,3))
        elif name=='CIANWOOD_POKECENTER_1F':
            if chuck_blocked:self.subgoal='chuck_review_staging';return 5
            targets,button=((3,7),(4,7)),0
        elif name=='OLIVINE_POKECENTER_1F' and storm and mineral:
            self.subgoal='western_verified_staging';return 5
        elif name=='CIANWOOD_GYM':
            if storm or defer_chuck or chuck_blocked:targets,button=((4,17),(5,17)),0
            else:
                self.subgoal='chuck_strength_puzzle'
                raw=env.read('wObjectStructs',13*40)
                objects={o[1]:((o[0x10]-4)&255,(o[0x11]-4)&255) for o in (raw[i:i+40] for i in range(40,len(raw),40)) if o[0]}
                if objects.get(8,(3,7))==(3,7):target,direction=(3,8),3
                elif objects.get(10,(5,7))==(5,7):target,direction=(5,8),3
                elif objects.get(9,(4,7))==(4,7):target,direction=(5,7),1
                else:self.subgoal='defeat_chuck';target,direction=(4,2),3
                button=direction if self.subgoal=='chuck_strength_puzzle' and env.read('wBikeFlags')&1 else face_then_talk(env,direction)
                targets=(target,)
        elif name=='OLIVINE_GYM':
            self.subgoal='defeat_jasmine'
            targets,button=(((4,15),(5,15)),0) if mineral else (((5,4),),face_then_talk(env,3))
        if targets is None:return None
        result=live_path(env,targets,button,weighted=True)
        return 5 if result is None else result

    @staticmethod
    def screen_lines(env):
        def char(n):
            if 0x80<=n<=0x99:return chr(ord('A')+n-0x80)
            if 0xa0<=n<=0xb9:return chr(ord('a')+n-0xa0)
            if 0xf6<=n<=0xff:return str(n-0xf6)
            return '>' if n==0xed else ' '
        raw=env.read('wTilemap',360)
        return [''.join(char(n) for n in raw[y*20:(y+1)*20]).upper() for y in range(18)]

    def teach_cut(self,env):
        """Select HM01 through actual Pack/party menus; replace a status move."""
        lines=self.screen_lines(env);text=' '.join(lines);moves=env.read('wPartyMon1Moves',4)
        if 15 in moves:
            self.cut_cleanup=self.cut_cleanup+1 if not text.strip() else 0
            if self.cut_cleanup>=4:
                self.teaching_cut=False;return None
            return 5
        if not self.teaching_cut:
            self.teaching_cut=True;return 6
        arrow=next((y for y,line in enumerate(lines) if '>' in line),None)
        def select(word):
            row=next((y for y,line in enumerate(lines) if word in line),None)
            if row is None or arrow is None:return 4
            return 0 if arrow<row else 3 if arrow>row else 4
        if 'WHICH MOVE' in text and 'FORGOTTEN' in text:
            from v3.combat import move_table
            table,_=move_table();slot=next((i for i,m in enumerate(moves) if table.get(m,table[0])['power']==0),0)
            current=env.read('wMenuCursorY')-1
            return 0 if current<slot else 3 if current>slot else 4
        if 'YES' in text and 'NO' in text:
            return select('NO') if 'TEACH ' in text and 'TEACH CUT ' not in text else select('YES')
        if 'TEACH WHICH' in text or ('ABLE' in text and env.read('wPartyMenuActionText')==3 and arrow is not None and arrow<6):
            return 3 if env.read('wMenuCursorY')>1 else 4
        if 'PACK' in text and 'SAVE' in text and 'OPTION' in text:return select('PACK')
        if env.read('wCurPocket')!=3 and any(w in text for w in ('CANCEL','ITEMS','BALLS','KEY','USE ON WHICH')):
            return 5 if any(w in text for w in ('GIVE','TOSS','USE ON WHICH')) else 1
        if any(line.lstrip(' >').startswith('USE') for line in lines):return select('USE')
        if 'QUIT' in text or 'ITEMS' in text or 'BALLS' in text or 'KEY' in text or 'CUT' in text:
            if env.read('wCurPocket')!=3:return 1
            if any('CUT' in line and 'H1' in line for line in lines):return select('H1 CUT')
        return 4 if text.strip() else 1

    def after_falkner(self,env):
        """Bounded scripted curriculum through Kurt, Slowpoke Well and Bugsy.

        The actual Togepi Egg event gates Route32 in the matching game source.
        This is navigation assistance, never a claimed neural learned ability.
        """
        from v2.environment import ui_flags
        from v3.combat import word
        s=env.state;name=s['map_name'];egg=bool(s['story'][4])
        cleared=bool(s['story'][14]) if len(s['story'])>14 else False
        kurt_started=event_set(env,'EVENT_AZALEA_TOWN_SLOWPOKETAIL_ROCKET')
        self.subgoal=('reach_ecruteak' if s['badges']>=3 else 'reach_goldenrod' if s['badges']>=2 else 'defeat_bugsy' if cleared
                      else 'clear_slowpoke_well' if kurt_started else 'meet_kurt' if egg else 'receive_togepi_egg')
        _,_,naming=ui_flags(env)
        if naming:return 4 if int(round(env.actions[0]*6))==6 else 6
        if any(word(env,w) for w in ('WITHDRAW','DEPOSIT')) or (word(env,'TURN') and word(env,'OFF')):return 5
        if name=='ILEX_FOREST' and event_set(env,'EVENT_GOT_HM01_CUT'):
            known=15 in env.read('wPartyMon1Moves',4)
            visible=' '.join(self.screen_lines(env))
            if any(t in visible for t in ('CANCEL','QUIT','TEACH WHICH','WHICH MOVE')):self.teaching_cut=True
            if self.teaching_cut or (not known and not env.read('wScriptMode')):
                self.subgoal='teach_cut'
                menu_action=self.teach_cut(env)
                if menu_action is not None:return menu_action
        if env.read('wScriptMode'):return 4
        if any(word(env,w) for w in ('SAVE','OPTION','ITEMS','CANCEL')):return 5
        if env.read('wJohtoBadges')==255:
            later=self.league_route(env)
            if later is not None:return later
        if s['badges']>=7 and event_set(env,'EVENT_CLEARED_RADIO_TOWER'):
            later=self.eighth_route(env)
            if later is not None:return later
        if s['badges']>=7:
            later=self.radio_route(env)
            if later is not None:return later
        if env.read('wJohtoBadges')&0x3f==0x3f:
            later=self.mahogany_route(env)
            if later is not None:return later
        if s['badges']>=4:
            later=self.western_route(env)
            if later is not None:return later
        if name=='VIOLET_GYM':targets,exit_action=((4,15),(5,15)),0
        elif name=='VIOLET_CITY':
            targets,exit_action=(edge_targets(name,'south'),0) if egg else (((31,25),),3)
        elif name=='VIOLET_POKECENTER_1F':
            targets,exit_action=(((3,7),(4,7)),0) if egg else (((4,4),),3 if env.steps%2==0 else 4)
        elif name=='ROUTE_32':
            targets,exit_action=(((6,79),),3) if egg else (edge_targets(name,'north'),3)
        elif name=='UNION_CAVE_1F':targets,exit_action=((17,31),),0
        elif name=='ROUTE_33':targets,exit_action=edge_targets(name,'west'),1
        elif name=='AZALEA_TOWN':
            if s['badges']>=2:targets,exit_action=((2,10),(2,11)),1
            else:
                point=(10,15) if cleared else (31,7) if kurt_started else (9,5)
                targets,exit_action=(point,),3
        elif name=='AZALEA_POKECENTER_1F':
            # The next curriculum is deliberately bounded by Bugsy; preserve
            # earned progress while the next route receives an evidence review.
            targets,exit_action=((3,7),(4,7)),0
        elif name=='KURTS_HOUSE':
            targets,exit_action=(((3,7),(4,7)),0) if kurt_started or cleared else (((3,3),),3 if env.steps%2==0 else 4)
        elif name=='SLOWPOKE_WELL_B1F':
            targets,exit_action=(((17,15),),0) if cleared else (((5,3),),3 if env.steps%2==0 else 4)
        elif name=='AZALEA_GYM':
            targets,exit_action=(((4,15),(5,15)),0) if s['badges']>=2 else (((5,8),),3 if env.steps%2==0 else 4)
        elif name=='ILEX_FOREST_AZALEA_GATE':targets,exit_action=((0,4),(0,5)),1
        elif name=='ILEX_FOREST':
            if not event_set(env,'EVENT_HERDED_FARFETCHD'):
                self.subgoal='herd_farfetchd'
                # Approach from the source-script direction that returns the
                # bird to its owner: 1 -> 2 -> 8 -> 9 -> 10.
                active=next((i for i in range(1,10) if not event_set(env,f'EVENT_ILEX_FOREST_FARFETCHD_{i}')),1)
                goals={1:((14,32),3),2:((15,24),0),3:((21,24),1),
                       4:((29,23),3),5:((27,31),2),6:((25,35),1),
                       7:((22,32),3),8:((15,28),0),9:((11,35),1)}
                target,face=goals[active];targets,exit_action=(target,),face_then_talk(env,face)
            elif not event_set(env,'EVENT_GOT_HM01_CUT'):
                self.subgoal='receive_cut';targets,exit_action=((5,29),),3 if env.steps%2==0 else 4
            else:
                self.subgoal='cut_ilex_tree'
                if name!=getattr(env,'_search_cut_map',None):
                    env._search_cut_map=name;env._search_forest_cut=False
                if (s['x'],s['y'])==(8,26):
                    collision=env.read('wTileUp')
                    if collision==0x12:self.cut_tree_seen=True
                    elif self.cut_tree_seen:
                        env._search_forest_cut=True
                        env._search_cut_proof=dict(action=env.steps,position=[8,26],before=0x12,after=collision)
                if getattr(env,'_search_forest_cut',False):targets,exit_action=((1,5),),3
                else:targets,exit_action=((8,26),),3 if env.steps%2==0 else 4
        elif name=='ROUTE_34_ILEX_FOREST_GATE':targets,exit_action=((4,0),(5,0)),3
        elif name=='ROUTE_34':targets,exit_action=edge_targets(name,'north'),3
        elif name=='GOLDENROD_CITY':
            self.subgoal='claim_plain_badge' if s['badges']==2 else 'reach_ecruteak' if event_set(env,'EVENT_GOT_SQUIRTBOTTLE') else 'receive_squirtbottle'
            target=(24,7) if s['badges']==2 else (19,1) if event_set(env,'EVENT_GOT_SQUIRTBOTTLE') else (33,5)
            targets,exit_action=(target,),3
        elif name=='GOLDENROD_GYM':
            if s['badges']>=3:targets,exit_action=((2,17),(3,17)),0
            elif event_set(env,'EVENT_MADE_WHITNEY_CRY'):
                # Winning does not award Plain Badge. Step on Bridget's real
                # coordinate script, then return to Whitney after it clears.
                self.subgoal='whitney_crying_dialogue';targets,exit_action=((8,5),),0
            else:
                self.subgoal='claim_plain_badge' if event_set(env,'EVENT_BEAT_WHITNEY') else 'defeat_whitney'
                targets,exit_action=((8,4),),face_then_talk(env,3)
        elif name=='GOLDENROD_POKECENTER_1F':
            self.subgoal='reach_ecruteak' if s['badges']>=3 else 'defeat_whitney'
            targets,exit_action=((3,7),(4,7)),0
        elif name=='POKECENTER_2F':
            # Arrival lands on the stairs; step off before re-entering the
            # warp tile. Pushing LEFT from x0 cannot trigger another warp.
            targets,exit_action=((0,7),),2
        elif name=='GOLDENROD_FLOWER_SHOP':
            targets,exit_action=(((2,7),(3,7)),0) if event_set(env,'EVENT_GOT_SQUIRTBOTTLE') else (((3,4),),face_then_talk(env,1))
        elif name=='ROUTE_35_GOLDENROD_GATE':targets,exit_action=((4,0),(5,0)),3
        elif name=='ROUTE_35':targets,exit_action=((3,5),),3
        elif name=='ROUTE_35_NATIONAL_PARK_GATE':targets,exit_action=((3,0),(4,0)),3
        elif name=='NATIONAL_PARK':targets,exit_action=((33,18),(33,19)),2
        elif name=='ROUTE_36_NATIONAL_PARK_GATE':targets,exit_action=((9,4),(9,5)),2
        elif name=='ROUTE_36':
            if not event_set(env,'EVENT_FOUGHT_SUDOWOODO'):
                self.subgoal='clear_sudowoodo';targets,exit_action=((35,10),),face_then_talk(env,3)
            else:
                self.subgoal='reach_ecruteak';targets,exit_action=tuple(p for p in edge_targets(name,'north') if 20<=p[0]<40),3
        elif name=='ROUTE_37':targets,exit_action=edge_targets(name,'north'),3
        elif name=='ECRUTEAK_CITY':
            if not event_set(env,'EVENT_GOT_HM03_SURF'):
                self.subgoal='kimono_surf_gift';targets,exit_action=((23,21),),3
            elif s['badges']<4:self.subgoal='defeat_morty';targets,exit_action=((6,27),),3
            else:self.subgoal='reach_olivine';targets,exit_action=((0,18),(0,19)),1
        elif name=='ECRUTEAK_POKECENTER_1F':targets,exit_action=((3,7),(4,7)),0
        elif name=='DANCE_THEATER':
            if event_set(env,'EVENT_GOT_HM03_SURF'):targets,exit_action=((5,13),(6,13)),0
            else:
                pending=next(((who,pos) for who,pos in KIMONO_TARGETS if not event_set(env,'EVENT_BEAT_KIMONO_GIRL_'+who)),None)
                if pending:self.subgoal='kimono_'+pending[0].lower();targets,exit_action=(pending[1],),face_then_talk(env,3)
                else:self.subgoal='receive_hm03';targets,exit_action=((7,11),),face_then_talk(env,3)
        elif name=='ECRUTEAK_GYM':
            self.subgoal='defeat_morty'
            targets,exit_action=(((4,17),(5,17)),0) if s['badges']>=4 else (((5,2),),face_then_talk(env,3))
        elif name=='ROUTE_38_ECRUTEAK_GATE':targets,exit_action=((0,4),(0,5)),1
        elif name=='ROUTE_38':targets,exit_action=edge_targets(name,'west'),1
        elif name=='ROUTE_39':targets,exit_action=edge_targets(name,'south'),0
        elif name=='OLIVINE_CITY':
            if not event_set(env,'EVENT_GOT_GOOD_ROD'):self.subgoal='receive_good_rod';targets,exit_action=((13,15),),3
            else:
                from policy_lab.surf_acquisition import party_surf
                learned,_=party_surf(env)
                if learned and env.read('wPlayerState') in (4,8):
                    self.subgoal='surf_water_staging';return 0 if s['y']<25 else 5
                self.subgoal='surf_acquisition_staging'
                targets,exit_action=((15,23),),face_then_talk(env,0) if learned else 0
        elif name=='OLIVINE_GOOD_ROD_HOUSE':
            targets,exit_action=(((2,7),(3,7)),0) if event_set(env,'EVENT_GOT_GOOD_ROD') else (((2,4),),face_then_talk(env,3))
        elif name=='OLIVINE_POKECENTER_1F':targets,exit_action=((3,7),(4,7)),0
        elif name in ('ROUTE_32_POKECENTER_1F','CHERRYGROVE_POKECENTER_1F'):
            targets,exit_action=((3,7),(4,7)),0
        elif name=='VIOLET_KYLES_HOUSE':targets,exit_action=((2,7),(3,7)),0
        elif name=='SPROUT_TOWER_1F':targets,exit_action=((9,15),(10,15)),0
        else:return super().action(env)  # recover the early route after a blackout
        action=live_path(env,targets,exit_action,weighted=True)
        return action if action is not None else 5

    def action(self,env):
        if env.state['badges'] in (1,2,3,4,5,6,7,8) and not env.state['battle']:
            return self.after_falkner(env)
        action=super().action(env)
        s=env.state
        if not s['story'][2] or s['battle'] or env.read('wScriptMode') or action>=4:
            return action
        d,exit_action=route(s['map_name'],stage(s));point=(s['x'],s['y'])
        # Goal interactions, notably talking to Falkner from the adjacent tile,
        # belong to the original teacher; NPC cells are never walking targets.
        if point not in d or d[point]==0:return action
        targets=tuple(p for p,distance in d.items() if distance==0)
        corrected=live_path(env,targets,exit_action,weighted=True)
        if corrected is None:return 5  # wait/close a menu instead of pushing an occupied tile
        if corrected!=action:self.live_reroutes+=1
        return corrected
