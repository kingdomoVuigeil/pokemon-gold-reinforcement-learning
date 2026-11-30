"""Optional static-terrain reward guide, derived from the matching Gold disassembly.

It supplies distances only: it never chooses a button or writes emulator memory.
NPCs and scripts are dynamic and are not modeled as traversable guarantees.
"""
from collections import defaultdict, deque
from functools import lru_cache
from pathlib import Path
import re

SOURCE=Path(__file__).resolve().parent/'vendor/pokegold'
SPECS={
    'ROUTE_30':('Route30',10,27,'johto'),
    'CHERRYGROVE_CITY':('CherrygroveCity',20,9,'johto'),
    'ROUTE_29':('Route29',30,9,'johto'),
    'NEW_BARK_TOWN':('NewBarkTown',10,9,'johto'),
    'ELMS_LAB':('ElmsLab',5,6,'lab'),
}
DIRS=((0,1),(0,-1),(-1,0),(1,0))
# Fixed objects relevant during the pre-return story phase, from map event data.
BLOCKED={'ROUTE_30':{(5,23),(5,24),(5,25),(5,26),(4,7),(5,39),(11,5),(2,13)},
         'CHERRYGROVE_CITY':{(32,6),(22,7),(23,7),(24,7),(26,12),(27,12),(28,12)},
         'ELMS_LAB':{(5,2)}}
HOPS={0xA0:{(1,0)},0xA1:{(-1,0)},0xA2:{(0,-1)},0xA3:{(0,1)},
      0xA4:{(0,1),(1,0)},0xA5:{(0,1),(-1,0)},0xA6:{(0,-1),(1,0)},0xA7:{(0,-1),(-1,0)}}

@lru_cache(None)
def constants():
    values={}
    for line in (SOURCE/'constants/collision_constants.asm').read_text().splitlines():
        match=re.match(r'DEF COLL_(\w+)\s+EQU \$([0-9a-fA-F]+)',line)
        if match: values[match[1]]=int(match[2],16)
    return values

@lru_cache(None)
def permissions():
    values=[]
    for line in (SOURCE/'data/collision/collision_permissions.asm').read_text().splitlines():
        s=line.split(';')[0].strip()
        if s.startswith('db '): values.append(s[3:].strip().startswith('LAND_TILE'))
    assert len(values)==256,len(values)
    return values

@lru_cache(None)
def grid(name):
    stem,width,height,tileset=SPECS[name]
    blocks=(SOURCE/f'maps/{stem}.blk').read_bytes()
    assert len(blocks)==width*height
    entries=[]
    for line in (SOURCE/f'data/tilesets/{tileset}_collision.asm').read_text().splitlines():
        s=line.split(';')[0].strip()
        if s.startswith('tilecoll '):
            entries.append([constants()[part.strip()] for part in s[9:].split(',')])
    result=[[0]* (width*2) for _ in range(height*2)]
    for by in range(height):
        for bx in range(width):
            tiles=entries[blocks[by*width+bx]]
            for dy in range(2):
                for dx in range(2): result[by*2+dy][bx*2+dx]=tiles[dy*2+dx]
    return result

def land(g,x,y):
    # Side-wall collision behavior is special; exclude it conservatively.
    return 0<=y<len(g) and 0<=x<len(g[0]) and permissions()[g[y][x]] and not 0xB0<=g[y][x]<=0xBF

@lru_cache(None)
def edges(name):
    g=grid(name)
    result={}
    valid={(x,y) for y in range(len(g)) for x in range(len(g[0])) if land(g,x,y) and (x,y) not in BLOCKED.get(name,set())}
    for y in range(len(g)):
        for x in range(len(g[0])):
            if (x,y) not in valid: continue
            adjacent=[]
            for dx,dy in DIRS:
                if (x+dx,y+dy) in valid: adjacent.append((x+dx,y+dy))
                elif (dx,dy) in HOPS.get(g[y][x],set()) and (x+2*dx,y+2*dy) in valid:
                    adjacent.append((x+2*dx,y+2*dy))
            result[(x,y)]=adjacent
    return result

@lru_cache(None)
def distances(name,phase='normal'):
    g=grid(name); width,height=len(g[0]),len(g)
    if name=='ROUTE_30': targets=[(x,height-1) for x in range(width) if land(g,x,height-1)]
    elif name=='CHERRYGROVE_CITY': targets=[(33,6),(33,7)] if phase=='rival' else [(39,6),(39,7)]
    elif name=='ROUTE_29': targets=[(width-1,y) for y in range(height) if land(g,width-1,y)]
    elif name=='NEW_BARK_TOWN': targets=[(6,3)]
    else: targets=[(4,2)]
    graph=edges(name)
    reverse=defaultdict(list)
    for source,destinations in graph.items():
        for destination in destinations: reverse[destination].append(source)
    assert targets and all(p in graph for p in targets),(name,targets)
    result={p:0 for p in targets}; queue=deque(targets)
    while queue:
        p=queue.popleft()
        for predecessor in reverse[p]:
            if predecessor not in result:
                result[predecessor]=result[p]+1
                queue.append(predecessor)
    return result

def potential(state):
    if not state['story'][1] or state['story'][2] or state['map_name'] not in SPECS: return 0.0
    name=state['map_name']
    phase='rival' if name=='CHERRYGROVE_CITY' and state.get('cherrygrove_scene',1)==1 else 'normal'
    d=distances(name,phase)
    value=d.get((state['x'],state['y']))
    if value is None: return 0.0
    fraction=1-value/max(1,max(d.values()))
    if name=='CHERRYGROVE_CITY': return 2+0.7*fraction if phase=='rival' else 2.7+0.3*fraction
    return {'ROUTE_30':1,'ROUTE_29':3,'NEW_BARK_TOWN':4,'ELMS_LAB':5}[name]+fraction
