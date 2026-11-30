from pathlib import Path
from collections import Counter
import json,subprocess,imageio_ffmpeg
from PIL import Image,ImageDraw
root=Path.cwd();s=root/'campaigns/20261104_policy_search/sessions/20261105_130000_647f58';out=root/'campaigns/20261104_policy_search/windows/20261105_093428_seven_hours/reviews/20261105_123428_review03';frames=[]
cases=[('hybrid',2,3,[60912,60932,60952,60972,60992,61012,61032,62908,62928,62948,62968,62988,63008,63028,63048,63068,63088,63108])]
for lane,g,r,actions in cases:
 p=s/f'lanes/{lane}/generation_{g:04d}/run_{r:02d}/attempt_01/evaluation.json';d=json.loads(p.read_text());extra=Counter(m['objective']['steps'] for m in d['milestone_checkpoints']);seq=[0]
 for a in range(1,d['steps']+1):
  if a%4==0:seq.append(a)
  seq.extend([a]*extra[a])
 seq.append(d['steps']);assert len(seq)==d['video_frames'],(len(seq),d['video_frames'])
 indices=sorted(set(min(range(len(seq)),key=lambda i:abs(seq[i]-a)) for a in actions));dest=out/f'curse_frames/{lane}_{g}_{r}';dest.mkdir(parents=True,exist_ok=True)
 expr='+'.join('eq(n\\,%d)'%i for i in indices)
 subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-threads','1','-i',d['video'],'-vf','select='+expr,'-vsync','0','-y',str(dest/'frame_%02d.png')],check=True,capture_output=True)
 for n,i in enumerate(indices,1):frames.append(dict(label=f'{lane} gen{g} run{r} action{seq[i]}',action=seq[i],video=d['video'],index=i,path=str(dest/f'frame_{n:02d}.png')))
canvas=Image.new('RGB',(1280,360*((len(frames)+3)//4)),'#101b2b');draw=ImageDraw.Draw(canvas)
for n,f in enumerate(frames):
 x=(n%4)*320;y=(n//4)*360;draw.text((x+2,y+2),f['label'],fill='white');canvas.paste(Image.open(f['path']),(x,y+24))
canvas.save(out/'karen_curse_actual.png');(out/'karen_curse_frames.json').write_text(json.dumps(frames,indent=2));print(out/'karen_curse_actual.png')
