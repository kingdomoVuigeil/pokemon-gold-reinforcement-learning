"""Explicit scripted teacher for training data; never used in policy evaluation."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import json, argparse, shutil
from collections import deque,defaultdict
import numpy as np
from PIL import Image,ImageDraw
import imageio_ffmpeg
from gold_env import GoldEnv,ROOT
import navigation as nav

p=argparse.ArgumentParser()
p.add_argument('--seed',type=int,default=778)
p.add_argument('--name',default='return_demonstration')
p.add_argument('--horizon',type=int,default=12000)
p.add_argument('--perturb',type=float,default=0.0)
p.add_argument('--terminal-check',action='store_true')
p.add_argument('--capture-lab')
args=p.parse_args()
folder=ROOT/'reports'/args.name
folder.mkdir(exist_ok=True)
if (folder/'teacher.mp4').exists(): raise SystemExit('Refusing to overwrite a previous demonstration.')
shutil.copy2(__file__,folder/'teacher_source.py')
(folder/'notes.txt').write_text('SCRIPTED TRAINING DEMONSTRATION\n\nThis is an explicitly scripted teacher, not a trained-policy result. It starts from the policy-reached post-egg curriculum state, uses the static map graph to choose movement, and presses ordinary game buttons to advance dialogue and combat. No health, position or story RAM is edited. Its data may train the neural policy; subsequent canonical evaluation must contain only neural-policy actions.\n')
with (folder/'notes.txt').open('a') as f: f.write(f'\nRandom movement perturbation probability: {args.perturb}. Dataset labels remain the teacher correction for the current state; actual exploratory inputs may differ. This adds off-path recovery examples.\n')
nav.SPECS['CHERRYGROVE_POKECENTER_1F']=('Pokecenter1F',5,4,'pokecenter')
nav.BLOCKED['CHERRYGROVE_POKECENTER_1F']={(3,1),(2,3),(8,6),(1,6)}
nav.BLOCKED['CHERRYGROVE_CITY'] |= {(22,7),(23,7),(24,7),(26,12),(27,12),(28,12)}
env=GoldEnv({'start_states':['post_egg.state'],'episode_steps':args.horizon+1,'stuck_reset_steps':args.horizon+1,
             'terminate_on_story_event':'EVENT_GAVE_MYSTERY_EGG_TO_ELM' if args.terminal_check else None})
obs,_=env.reset(seed=args.seed)
writer=imageio_ffmpeg.write_frames(str(folder/'teacher.mp4'),(320,320),fps=15,codec='libx264',pix_fmt_out='yuv420p',output_params=['-preset','veryfast','-movflags','+faststart'])
writer.send(None)
rows={k:[] for k in obs}; actions=[]; trace=[]; frames=0; script_steps=0; last_position=None; still=0
rng=np.random.default_rng(args.seed); perturbations=0

def clinic_distances():
    reverse=defaultdict(list)
    for src,dsts in nav.edges('CHERRYGROVE_POKECENTER_1F').items():
        for dst in dsts: reverse[dst].append(src)
    d={(3,7):0,(4,7):0}; q=deque(d)
    while q:
        p=q.popleft()
        for other in reverse[p]:
            if other not in d: d[other]=d[p]+1; q.append(other)
    return d

clinic=clinic_distances()
success=False
lab_capture=None
try:
    for step in range(args.horizon):
        s=env.state; pos=(s['map_name'],s['x'],s['y'])
        still=still+1 if pos==last_position else 0; last_position=pos
        script=env.read('wScriptMode')
        if s['battle']:
            action=4; script_steps=0
        elif script:
            script_steps+=1
            action=6 if script_steps>80 and script_steps%16==0 else 4
        else:
            script_steps=0
            name=s['map_name']; point=(s['x'],s['y'])
            if name in nav.SPECS:
                phase='rival' if name=='CHERRYGROVE_CITY' and s['cherrygrove_scene']==1 else 'normal'
                d=clinic if name=='CHERRYGROVE_POKECENTER_1F' else nav.distances(name,phase)
                if d.get(point)==0:
                    action={'ROUTE_30':0,'ROUTE_29':2,'CHERRYGROVE_CITY':2,
                            'NEW_BARK_TOWN':3,'CHERRYGROVE_POKECENTER_1F':0}.get(name,2 if step%2==0 else 4)
                else:
                    neighbors=[p for p in nav.edges(name).get(point,[]) if p in d]
                    if neighbors:
                        target=min(neighbors,key=d.get)
                        dx,dy=target[0]-point[0],target[1]-point[1]
                        action=2 if dx>0 else 1 if dx<0 else 0 if dy>0 else 3
                    else: action=4
                if still>12 and step%4==0: action=4
            else:
                action=4 if step%3 else 0
        before={k:v.copy() for k,v in obs.items()}
        executed=action
        if not s['battle'] and not script and rng.random()<args.perturb:
            executed=int(rng.integers(4)); perturbations+=1
        obs,_,terminated,truncated,_=env.step(executed)
        if args.capture_lab and lab_capture is None and env.state['map_name']=='ELMS_LAB':
            target=ROOT/'assets'/args.capture_lab
            if target.exists(): raise RuntimeError('Refusing to overwrite a curriculum state')
            with target.open('wb') as f: env.pyboy.save_state(f)
            lab_capture=dict(state=str(target),action=step+1,x=env.state['x'],y=env.state['y'])
        if action>=4 or pos!=(env.state['map_name'],env.state['x'],env.state['y']) or s['battle']:
            for k in rows: rows[k].append(before[k])
            actions.append(action)
        success=bool(env.state['story'][2])
        if args.terminal_check: assert terminated==success, 'Story terminal must occur exactly on egg delivery'
        if step%4==0 or success:
            frame=Image.new('RGB',(320,320),'#101b2b')
            frame.paste(env.pyboy.screen.image.resize((320,288),Image.Resampling.NEAREST),(0,32))
            draw=ImageDraw.Draw(frame)
            draw.text((5,3),'SCRIPTED TEACHER - TRAINING DATA ONLY',fill='white')
            draw.text((5,17),f'Action {step+1} | {env.state["map_name"]}',fill='white')
            writer.send(np.asarray(frame)); frames+=1
            if step%512==0 or success: frame.save(folder/f'frame_{step+1:05d}.png')
        if step%128==0:
            trace.append(dict(step=step+1,map=env.state['map_name'],x=env.state['x'],y=env.state['y'],battle=env.state['battle'],script=script,action=action,scene=env.state['cherrygrove_scene']))
            (folder/'progress.json').write_text(json.dumps(trace[-4:],indent=2))
        if success: break
    metrics=env.metrics()
finally:
    writer.close(); env.close()
reader=imageio_ffmpeg.read_frames(str(folder/'teacher.mp4')); next(reader)
assert sum(1 for _ in reader)==frames
if success:
    np.savez_compressed(ROOT/f'assets/{args.name}.npz',**{k:np.stack(v) for k,v in rows.items()},actions=np.asarray(actions,dtype=np.int64))
result=dict(seed=args.seed,lab_capture=lab_capture,perturbations=perturbations,terminal_check=args.terminal_check,terminated=terminated,success=success,actions=step+1,examples=len(actions),frames=frames,metrics=metrics,trace=trace)
(folder/'result.json').write_text(json.dumps(result,indent=2))
with (folder/'notes.txt').open('a') as f: f.write('\nRESULT\n'+json.dumps(result,indent=2)+'\nVideo speed: every fourth action at 15 fps, 24x game time. All encoded frames decoded successfully.\n')
print(json.dumps({k:v for k,v in result.items() if k!='trace'}))
if not success: raise SystemExit('Teacher did not return the egg; failed data must not be used for imitation.')
