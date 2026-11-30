from pathlib import Path
from datetime import datetime
import hashlib,json,os,time
import numpy as np
import imageio_ffmpeg
from PIL import Image, ImageDraw
from gold_env import ROOT

CAMPAIGN=ROOT/'campaigns/20261102_reliability'

def write_json(path,data):
    from experiment import write_json as write
    write(path,data)

def sha256(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def notes(folder,text):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    with (folder/'notes.txt').open('a',encoding='utf-8') as f:
        f.write(datetime.now().astimezone().isoformat()+'\n'+text+'\n\n')

class Video:
    def __init__(self,folder,label):
        self.folder=Path(folder); self.folder.mkdir(parents=True,exist_ok=True)
        self.path=self.folder/'rollout.mp4'
        if self.path.exists(): raise FileExistsError(self.path)
        self.label=label; self.count=0
        self.writer=imageio_ffmpeg.write_frames(str(self.path),(320,336),fps=15,codec='libx264',
            pix_fmt_out='yuv420p',output_params=['-preset','veryfast','-movflags','+faststart'])
        self.writer.send(None)
    def add(self,env,caption,force=False):
        if env.steps%4 and not force:return
        frame=Image.new('RGB',(320,336),'#101b2b')
        frame.paste(env.pyboy.screen.image.resize((320,288),Image.Resampling.NEAREST),(0,48))
        draw=ImageDraw.Draw(frame)
        draw.text((4,2),self.label[:48],fill='white')
        draw.text((4,16),caption[:50],fill='white')
        draw.text((4,31),'Actual buttons | 24x game speed | no audio',fill='#b6c7db')
        self.writer.send(np.asarray(frame));self.count+=1
        if self.count==1 or force or env.steps%1024==0:
            frame.save(self.folder/f'frame_{self.count:05d}.png')
        self.last=frame
    def close(self):
        self.writer.close()
        reader=imageio_ffmpeg.read_frames(str(self.path)); meta=next(reader)
        decoded=sum(1 for _ in reader)
        if decoded!=self.count or not decoded:raise RuntimeError('MP4 verification failed')
        self.last.save(self.folder/'last_frame.png')
        return dict(path=str(self.path),frames=decoded,duration=meta['duration'])

def archive_source(folder):
    import shutil
    destination=Path(folder)/'source';destination.mkdir(parents=True,exist_ok=True)
    for f in (ROOT/'v2').glob('*.py'):shutil.copy2(f,destination/f.name)
    for name in ('gold_env.py','experiment.py','navigation.py'):
        shutil.copy2(ROOT/name,destination/name)
    if (ROOT/'v3').exists():
        (destination/'v3').mkdir(exist_ok=True)
        for f in (ROOT/'v3').glob('*.py'):shutil.copy2(f,destination/'v3'/f.name)

def stop_requested(folder):
    path=Path(folder).resolve()
    ancestors=[path]+[p for p in path.parents if p.is_relative_to(ROOT.resolve())]
    return (CAMPAIGN/'STOP.flag').exists() or (ROOT/'STOP.flag').exists() or any((p/'STOP.flag').exists() for p in ancestors)

def resume_run_directory(base,seconds,parent):
    """Preserve an interrupted attempt and continue its latest saved weights."""
    base=Path(base);folder=base;suffix=0
    while True:
        folder.mkdir(parents=True,exist_ok=True)
        result_path=folder/'training_result.json'
        result=json.loads(result_path.read_text()) if result_path.exists() else {}
        complete=(result.get('new_steps',0)>=4096 and result.get('seconds',0)>=seconds*.8 and not result.get('stopped',False))
        saved=next((folder/name for name in ('model.zip','checkpoint.zip','warm_start.zip') if (folder/name).exists()),None)
        if complete or saved is None:return folder,parent
        if not (folder/'REJECTED.flag').exists():
            if saved.name=='model.zip' and result.get('sha256') and sha256(saved)!=result['sha256']:
                raise RuntimeError('Interrupted checkpoint hash mismatch; refusing to resume corrupt weights')
            parent=saved
        notes(folder,'Interrupted attempt preserved. A new continuation directory resumes the latest saved weights; this attempt does not count as a completed-duration trial.')
        suffix+=1;folder=base.with_name(base.name+f'_continued_{suffix:02d}')
