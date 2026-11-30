"""Select an actual canonical rollout; retain source MP4 and exact provenance."""
from pathlib import Path
import json, shutil, subprocess
import numpy as np
import imageio_ffmpeg
from PIL import Image, ImageDraw
from policy_lab.common import HOME,read_json,write_json

report=HOME/'hourly_reviews/20261105_093208_final'
report.mkdir(parents=True,exist_ok=True)
sessions={Path(read_json(HOME/'control.json')['session']),HOME/'sessions/20261105_083739_ae9a66'}
choices=[]
for session in sessions:
    for p in session.glob('lanes/*/generation_*/run_*/attempt_*/evaluation.json'):
        d=read_json(p)
        if not d.get('start_verified') or d.get('proof_errors') or not d.get('video_verified'):continue
        if not Path(d['video']).is_file() or not Path(d['notes']).is_file():continue
        rank=(int(bool(d.get('success'))),int(bool(d.get('champion_defeated'))),d.get('elite_four_defeated',0),d.get('johto_badges',0),int(bool(d.get('waterfall_used'))),int(bool(d.get('waterfall_learned'))),len(d.get('story_milestones',[])),-d.get('completion_frames',None) if d.get('completion_frames') else -d.get('last_milestone_frame',0))
        choices.append((rank,str(p),d))
rank,source,d=max(choices,key=lambda row:row[0])
video=Path(d['video']);dest=report/'best_verified_rollout.mp4'
assert not dest.exists(),'Preserve prior exported media'
# Keep the entire uninterrupted source recording, including losses and staging.
shutil.copy2(video,dest);shutil.copy2(d['notes'],report/'best_run_notes.txt')
reader=imageio_ffmpeg.read_frames(str(dest));meta=next(reader);decoded=sum(1 for _ in reader)
assert decoded==d['video_frames'] and decoded>0
checkpoints=list((Path(source).parent/'milestones').glob('*.json'))
wanted=['story_rising_badge_earned','story_waterfall_used','league_1','league_2','league_3','league_4','league_5','hall_of_fame']
selected=[]
for name in wanted:
    cp=next((p for p in checkpoints if p.stem==name),None)
    if cp:selected.append(cp)
selected=selected[-5:];images=[];matches=[]
for cp in selected:
    proof=read_json(cp);obj=proof['objective'];step=obj['steps']
    target=np.asarray(Image.open(proof['frame']).convert('RGB')).astype('float32')
    start=max(0,step/60-2);r=imageio_ffmpeg.read_frames(str(dest),input_params=['-ss',str(start)])
    m=next(r);best=None
    for i,raw in enumerate(r):
        if i>180:break
        arr=np.frombuffer(raw,np.uint8).reshape(m['size'][1],m['size'][0],3)
        mse=float(np.mean((arr.astype('float32')-target)**2))
        if best is None or mse<best[0]:best=(mse,start+i/15,Image.fromarray(arr.copy()))
    r.close()
    assert best and best[0]<250,(cp,best[0] if best else None)
    images.append((cp.stem,best[2]));matches.append(dict(milestone=cp.stem,action=step,mse=best[0],video_seconds=best[1],proof=str(cp)))
r=imageio_ffmpeg.read_frames(str(dest),input_params=['-ss',str(max(0,meta['duration']-.6))]);m=next(r)
for raw in r:last=raw
images.append(('Final recorded frame',Image.fromarray(np.frombuffer(last,np.uint8).reshape(m['size'][1],m['size'][0],3))))
sheet=Image.new('RGB',(320*len(images),370),'white');draw=ImageDraw.Draw(sheet)
for i,(label,im) in enumerate(images):sheet.paste(im,(i*320,0));draw.text((i*320+3,340),label,fill='black')
sheet.save(report/'best_actual_frames.png')
result=dict(source_evaluation=source,source_video=str(video),video=str(dest),notes=str(report/'best_run_notes.txt'),source_notes=d['notes'],rank=rank,completed=d['completed'],steps=d['steps'],lane=d['lane'],run=d['run'],seed=d['seed'],badges=d.get('johto_badges'),waterfall_used=d.get('waterfall_used'),elite_four=d.get('elite_four_defeated'),champion=d.get('champion_defeated'),hall=d.get('hall_of_fame'),success=d.get('success'),completion_frames=d.get('completion_frames'),decoded_frames=decoded,video_seconds=meta['duration'],matches=matches,disclosure='Uncut actual canonical rollout,24x speed,no audio. Includes all losses/staging; interrupted status remains explicit. Adaptive development,not optimality.')
write_json(report/'video_selection.json',result);print(json.dumps(result,indent=2))
