from __future__ import annotations
import ctypes,json,math,os,threading,time,uuid,subprocess,msvcrt
from pathlib import Path
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
HOME=ROOT/'dashboard'
JOBS=HOME/'jobs'
CAMPAIGN=ROOT/'campaigns/20261102_reliability'
PYTHON=ROOT/'.venv/Scripts/python.exe'
ACTIVE={'starting','loading','preparing','training','saving','evaluating','stopping'}
ROLES={'early':'Early-game skills','return':'Return to Elm'}

def read(path,default=None):
    try:return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError,ValueError):return {} if default is None else default

def write(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+f'.{os.getpid()}.{threading.get_ident()}.tmp')
    temp.write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')
    for attempt in range(30):
        try:os.replace(temp,path);return
        except PermissionError:time.sleep(.03)
    os.replace(temp,path)

def update(folder,**changes):
    path=Path(folder)/'job.json';data=read(path);data.update(changes,updated=time.time());write(path,data);return data

def process_identity(pid):
    """Return creation time only while this exact Windows process is alive."""
    if not pid:return None
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=[ctypes.c_ulong,ctypes.c_int,ctypes.c_ulong]
    kernel.OpenProcess.restype=ctypes.c_void_p
    kernel.GetExitCodeProcess.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_ulong)]
    kernel.GetProcessTimes.argtypes=[ctypes.c_void_p]+[ctypes.c_void_p]*4
    kernel.CloseHandle.argtypes=[ctypes.c_void_p]
    handle=kernel.OpenProcess(0x1000,False,int(pid))
    if not handle:return None
    try:
        code=ctypes.c_ulong();times=[ctypes.c_ulonglong() for _ in range(4)]
        if not kernel.GetExitCodeProcess(handle,ctypes.byref(code)) or code.value!=259:return None
        if not kernel.GetProcessTimes(handle,*[ctypes.byref(t) for t in times]):return None
        return str(times[0].value)
    finally:kernel.CloseHandle(handle)

def file_url(path):
    if not path:return None
    p=Path(path)
    if not p.is_absolute():p=ROOT/p
    try:return '/files/'+quote(p.resolve().relative_to(ROOT.resolve()).as_posix(),safe='/')
    except ValueError:return None

def locked():
    path=CAMPAIGN/'experiment.lock';path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as handle:
        # Reading a byte-range locked file can itself fail on Windows. Inspect
        # its size without reading the protected byte, then probe the lock.
        if os.fstat(handle.fileno()).st_size==0:handle.write(b'0');handle.flush()
        handle.seek(0)
        try:msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:return True
        handle.seek(0);msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
    return False

def selection():return read(CAMPAIGN/'selection_frozen.json')

def reference_pair():
    s=selection();return {'early':Path(s['model']),'return':Path(s['return_model'])}

def job_records():
    return sorted((read(p) for p in JOBS.glob('*/job.json')),key=lambda j:j.get('created',0),reverse=True)

def latest_pair():
    pair=reference_pair()
    for role in ROLES:
        for job in job_records():
            if job.get('role')!=role or job.get('purpose')=='control_test' or job.get('phase') in ACTIVE:continue
            folder=JOBS/job['id']
            if (folder/'REJECTED.flag').exists():continue
            p=next((folder/name for name in ('model.zip','checkpoint.zip','warm_start.zip') if (folder/name).is_file()),None)
            if p:
                pair[role]=p;break
    return pair

def summarize_evaluation(path):
    data=read(path)
    if not data.get('games') or 'quality' not in data:return None
    games=data['games'];n=len(games)
    example=min(games,key=lambda g:(not g.get('success',False),-g.get('badges',0),g.get('battles_lost',0),g.get('steps',0)))
    video=Path(example['video'])
    return dict(target=data.get('target','egg_delivery'),label=data.get('label','check'),
        deterministic=data['quality']['groups']['deterministic'],sampled=data['quality']['groups']['sampled'],
        games=n,starter=sum(bool(g.get('starter')) for g in games),
        egg=sum('EVENT_GOT_MYSTERY_EGG_FROM_MR_POKEMON' in g.get('story_events',[]) for g in games),
        delivered=sum(bool(g.get('success')) for g in games),badges=max(g.get('badges',0) for g in games),
        peak_level=max(g.get('max_level',0) for g in games),
        combat_measured=all('battles_won' in g for g in games),
        battles_won=sum(g.get('battles_won',0) for g in games),battles_fled=sum(g.get('battles_fled',0) for g in games),
        battles_lost=sum(g.get('battles_lost',0) for g in games),healthy_flees=sum(g.get('healthy_flees',0) for g in games),
        unnecessary_flees=sum(g.get('unnecessary_flees',g.get('healthy_flees',0)) for g in games),
        resource_flees=sum(g.get('resource_flees',0) for g in games),
        video=file_url(video),poster=file_url(video.with_name('last_frame.png')),
        notes=file_url(Path(path).with_name('notes.txt')),updated=Path(path).stat().st_mtime,
        clips=[dict(mode=g['mode'],name=g.get('case',{}).get('id',str(i+1)),success=g.get('success',False),
                    steps=g.get('steps',0),video=file_url(g['video']),notes=file_url(Path(g['video']).with_name('notes.txt')))
               for i,g in enumerate(games)])

def telemetry(folder):
    folder=Path(folder);data=read(folder/'training_status.json');result=read(folder/'training_result.json')
    episodes=data.get('recent_episodes',[])
    points=[]
    try:
        lines=(folder/'training_samples.jsonl').read_text().splitlines()
        for line in lines[-240:]:
            try:points.append(json.loads(line))
            except ValueError:pass
    except OSError:pass
    live=folder/'live_frame.png'
    stamp=(folder/'training_status.json').stat().st_mtime if (folder/'training_status.json').exists() else None
    return dict(phase=data.get('phase','loading'),steps=result.get('new_steps',data.get('new_steps',0)),
                elapsed=result.get('ppo_elapsed_seconds',data.get('elapsed_seconds',0)),
                budget=data.get('budget_seconds',read(folder/'config.json').get('duration_seconds',0)),
                fps=data.get('actions_per_second',0),updates=data.get('updates',0),
                episodes=len(episodes),practice_successes=sum(bool(e.get('target_success')) for e in episodes),
                workers=data.get('current_games',[]),series=points,updated=stamp,
                losses=data.get('losses',{}),device=result.get('device','cuda'),
                live_image=file_url(live)+f'?t={int(live.stat().st_mtime)}' if live.exists() else None,
                saved=bool(result and (folder/'model.zip').exists()))

def archived_runs():
    rows=[]
    assessments=[]
    paths=list((CAMPAIGN/'assessments').glob('*/evaluation.json'))+list((CAMPAIGN/'runs').glob('*/development*/evaluation.json'))
    for path in paths:
        data=read(path)
        if data.get('games'):assessments.append((path,data))
    assessments.sort(key=lambda item:(len(item[1]['games']),item[0].stat().st_mtime),reverse=True)
    for base,role in ((CAMPAIGN/'runs','early'),(CAMPAIGN/'return_runs','return')):
        for path in base.glob('*/training_result.json'):
            if (path.parent/'REJECTED.flag').exists():continue
            r=read(path)
            if r.get('new_steps',0)<4096:continue
            matched=next((p for p,data in assessments if data.get(role+'_sha256')==r.get('sha256') and r.get('sha256')),None)
            rows.append(dict(id=path.parent.name,role=role,title=ROLES[role],phase='stopped' if r.get('stopped') else 'complete',created=path.stat().st_mtime,
                steps=r.get('new_steps',0),seconds=r.get('seconds',0),notes=file_url(path.parent/'notes.txt'),archived=True,
                evaluation=summarize_evaluation(matched) if matched else None))
    return sorted(rows,key=lambda r:r['created'],reverse=True)

class Controller:
    def __init__(self):
        JOBS.mkdir(parents=True,exist_ok=True);self.guard=threading.Lock();self.children={};self.cache_at=0;self.cached={}
    def active_job(self):
        for job in job_records():
            if job.get('phase') not in ACTIVE:continue
            identity=process_identity(job.get('pid'))
            if identity and identity==job.get('process_identity'):return job
            # Initial Popen pid is recorded before a child can import torch.
            child=self.children.get(job.get('id'))
            if child and child.poll() is None:return job
            if time.time()-job.get('updated',job.get('created',0))<8:return job
            update(JOBS/job['id'],phase='interrupted',finished=time.time(),error='The worker exited before finishing. Saved checkpoints are preserved.')
        return None
    def start(self,request):
        role=request.get('role','early');minutes=request.get('minutes',10);check=request.get('check',8);source=request.get('source','latest');plan=request.get('plan','continue')
        if plan not in ('continue','improve'):raise ValueError('Unknown training plan')
        if plan=='improve':role='early';check=40
        if role not in ROLES or type(minutes) is not int or not 1<=minutes<=120 or check not in (8,40) or source not in ('latest','reference'):
            raise ValueError('Choose a valid skill, 1–120 minutes, and an 8- or 40-game check.')
        with self.guard:
            if self.active_job() or locked():raise RuntimeError('A Gold training or evaluation job is already running.')
            pair=latest_pair() if source=='latest' else reference_pair()
            for p in pair.values():
                if not p.resolve().is_relative_to(ROOT.resolve()) or not p.exists():raise RuntimeError('A required checkpoint is missing.')
            job_id=time.strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:6]
            folder=JOBS/job_id;folder.mkdir()
            job=dict(id=job_id,role=role,title=ROLES[role],minutes=minutes,check=check,source=source,
                     phase='starting',created=time.time(),updated=time.time(),pid=None,process_identity=None,
                     early_model=str(pair['early']),return_model=str(pair['return']),parent_model=str(pair[role]),purpose='training',plan=plan)
            if request.get('recovery_from'):
                previous=str(request['recovery_from'])
                if Path(previous).name!=previous or not (JOBS/previous/'combat_summary.json').is_file():
                    raise ValueError('Recovery requires an existing assessed combat session.')
                if plan!='improve':raise ValueError('Recovery is an improvement plan.')
                job['recovery_from']=previous
            if request.get('confirm_from'):
                previous=str(request['confirm_from'])
                if Path(previous).name!=previous or not (JOBS/previous/'selection_frozen.json').is_file() or plan!='improve':
                    raise ValueError('Confirmation requires an existing frozen improvement candidate.')
                job['confirm_from']=previous
            if request.get('resources_from'):
                previous=str(request['resources_from'])
                if Path(previous).name!=previous or not (JOBS/previous/'selection_frozen.json').is_file() or plan!='improve':
                    raise ValueError('Combat refinement requires a frozen improvement candidate.')
                job['resources_from']=previous
            if plan=='improve':job['title']='Combat & quest recovery'
            if job.get('confirm_from'):job['title']='Frozen model reliability check'
            if job.get('resources_from'):job['title']='Combat resource handling'
            # An explicit Start resumes the Gold experiment; preserve old stop
            # instructions in this session instead of silently discarding them.
            for name,marker in (('global',ROOT/'STOP.flag'),('campaign',CAMPAIGN/'STOP.flag')):
                if marker.exists():
                    (folder/f'previous_{name}_stop.txt').write_bytes(marker.read_bytes());marker.unlink()
            write(folder/'job.json',job)
            with (folder/'worker.log').open('a',encoding='utf-8') as log:
                child=subprocess.Popen([str(PYTHON),'-m','dashboard.worker','--job',job_id],cwd=str(ROOT),
                    stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
            self.children[job_id]=child
            # Worker waits for launch.json before writing its own PID, avoiding
            # a parent/child overwrite race in the persistent control record.
            job=update(folder,pid=child.pid,process_identity=process_identity(child.pid))
            write(folder/'launch.json',{'pid':child.pid});self.cache_at=0
            return job
    def stop(self,job_id):
        with self.guard:
            job=self.active_job()
            if not job:return {'phase':'idle','message':'No training session is running.'}
            if job_id and job_id!=job['id']:raise RuntimeError('The active session changed. Refresh before stopping it.')
            folder=JOBS/job['id']
            (folder/'STOP.flag').write_text('User requested Stop training from the local Gold dashboard. Save checkpoint and stop.\n')
            checkfolder=folder/('check_'+job['id']);checkfolder.mkdir(exist_ok=True)
            (checkfolder/'STOP.flag').write_text('Dashboard stop request; preserve partial video and notes.\n')
            return {'id':job['id'],'phase':'stopping','message':'Saving the checkpoint before stopping.'}
    def snapshot(self):
        active=self.active_job();jobs=job_records();latest=jobs[0] if jobs else None
        if time.time()-self.cache_at>10:
            self.cached={'reference':summarize_evaluation(CAMPAIGN/'assessments/candidate_batch1/evaluation.json'),
                         'baseline':summarize_evaluation(CAMPAIGN/'assessments/baseline_batch1/evaluation.json'),
                         'archived':archived_runs()}
            self.cache_at=time.time()
        selected=active or latest
        stats=telemetry(selected.get('active_run') or JOBS/selected['id']) if selected else None
        if selected:
            selected=dict(selected)
            selected['stop_requested']=(JOBS/selected['id']/'STOP.flag').exists()
            if active and selected['stop_requested']:selected['display_phase']='stopping'
            elif active and selected['phase']=='loading' and stats and stats['phase']=='training':selected['display_phase']='training'
            else:selected['display_phase']=selected['phase']
            selected['notes']=file_url(JOBS/selected['id']/'notes.txt')
            selected['log']=file_url(JOBS/selected['id']/'worker.log')
            progress=read(Path(selected.get('evaluation_folder') or JOBS/selected['id']/('check_'+selected['id']))/'status.json')
            selected['evaluation_progress']=progress
        candidates=[]
        history=[]
        for job in jobs:
            folder=JOBS/job['id'];result=read(folder/'training_result.json')
            completed_training=[read(p) for p in folder.rglob('training_result.json')]
            session_steps=sum(r.get('new_steps',0) for r in completed_training)
            session_seconds=sum(r.get('ppo_elapsed_seconds',r.get('seconds',0)) for r in completed_training)
            evaluation=summarize_evaluation(job.get('assessment') or folder/('check_'+job['id'])/'evaluation.json')
            history.append(dict(id=job['id'],title=job.get('title',ROLES.get(job.get('role'),'Training')),role=job.get('role'),
                phase=job.get('phase'),created=job.get('created'),steps=session_steps,seconds=session_seconds,
                purpose=job.get('purpose'),notes=file_url(folder/'notes.txt'),evaluation=evaluation,archived=False,
                combat=summarize_evaluation(job['combat_assessment']) if job.get('combat_assessment') else None))
            if job.get('purpose')!='control_test' and (((folder/'model.zip').exists() and result) or evaluation or (job.get('battle_model') and completed_training)):
                candidates.append(dict(id=job['id'],role=job['role'],created=job['created'],phase=job['phase'],
                         title=job.get('title',ROLES.get(job['role'],'Training')),evaluation=evaluation,
                         steps=session_steps,notes=file_url(folder/'notes.txt'),accepted=job.get('accepted')))
        ref=selection();total=sum(r['steps'] for r in self.cached['archived'])
        combat_choice=read(HOME/'combat_selection.json')
        current=summarize_evaluation(combat_choice['quest_assessment']) if combat_choice.get('quest_assessment') else None
        current_models={'early':Path(combat_choice.get('early_model',ref['model'])).parent.name,
                        'return':Path(combat_choice.get('return_model',ref['return_model'])).parent.name,
                        'early_hash':combat_choice.get('early_sha256',ref.get('sha256',''))[:12],
                        'return_hash':combat_choice.get('return_sha256',ref.get('return_sha256',''))[:12],
                        'battle':Path(combat_choice['model']).parent.name if combat_choice.get('model') else None,
                        'battle_hash':combat_choice.get('sha256','')[:12]}
        return dict(now=time.time(),active=bool(active),job=selected,telemetry=stats,
                    current=current or self.cached['reference'],current_label=combat_choice.get('label','Assessed reference model') if current else 'Assessed reference model',
                    current_models=current_models,
                    reference=self.cached['reference'],baseline=self.cached['baseline'],candidate=candidates[0] if candidates else None,
                    history=history+self.cached['archived'],reference_models={'early':Path(ref['model']).parent.name,
                         'return':Path(ref['return_model']).parent.name,'early_hash':ref.get('sha256','')[:12],
                         'return_hash':ref.get('return_sha256','')[:12]},
                    total_training_actions=total+sum(r['steps'] for r in history if r.get('purpose')!='control_test'),
                    external_job=not active and locked(),report=file_url(ROOT/'campaigns/20261102_combat_recovery/RESULTS.html')
                        if (ROOT/'campaigns/20261102_combat_recovery/RESULTS.html').is_file() else file_url(CAMPAIGN/'index.html'),
                    hardware=read(HOME/'hardware.json',{'gpu':'NVIDIA GPU','device':'CUDA'}),
                    combat=next((h['combat'] for h in history if h.get('combat')),None),
                    combat_selected=bool(read(HOME/'combat_selection.json').get('assessment')==next((j.get('combat_assessment') for j in jobs if j.get('combat_assessment')),None)
                                         and read(HOME/'combat_selection.json').get('model')),
                    next_stage=read(JOBS/latest['id']/'next_stage_gate.json') if latest else {})
