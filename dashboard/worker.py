"""One isolated continuation session. The shared Gold lock prevents overlap."""
import argparse,ctypes,os,time,traceback
from pathlib import Path
from dashboard.runtime import ROOT,JOBS,CAMPAIGN,read,write,update,process_identity,reference_pair

def run(job_id):
    folder=JOBS/job_id
    if folder.parent.resolve()!=JOBS.resolve() or not (folder/'job.json').exists():raise ValueError('Invalid session')
    for _ in range(100):
        if (folder/'launch.json').exists():break
        time.sleep(.05)
    job=update(folder,pid=os.getpid(),process_identity=process_identity(os.getpid()),phase='loading')
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    try:
        from v2.locking import ExperimentLock
        from v2.common import notes,sha256,stop_requested
        with ExperimentLock():
            if job.get('plan')=='improve':
                from v3.pipeline import run as improve
                improve(folder,job);return
            parent=Path(job['parent_model']);config=read(parent.with_name('config.json'))
            if not config:config=read(reference_pair()[job['role']].with_name('config.json'))
            config.update(parent_model=str(parent),duration_seconds=job['minutes']*60,seed=int(time.time())%1000000000,
                          imitation_updates=0,dashboard_telemetry=True,context_schema='gold-v2-211',
                          rationale='Dashboard continuation: keep learned policy weights and existing demonstration rehearsal; new optimizer and random seed. No new imitation warm-start. No automatic model promotion.')
            combat_selection=read(ROOT/'dashboard/combat_selection.json')
            if combat_selection:config['exclude_battle_demonstrations']=True
            write(folder/'config.json',config)
            notes(folder,'DASHBOARD SESSION\nSkill: '+job['title']+'\nParent: '+str(parent)+
                  '\nChanges: continue selected checkpoint with a fresh optimizer and seed. Keep the same curriculum, learning rate and rehearsal. Skip redoing initial imitation. '+
                  '\nTraining duration excludes loading and the following gameplay check. Stopping saves a new checkpoint and skips the check. Earlier checkpoints remain unchanged.')
            if stop_requested(folder):
                update(folder,phase='stopped',finished=time.time());return
            import torch
            write(ROOT/'dashboard/hardware.json',dict(gpu=torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU',device='CUDA' if torch.cuda.is_available() else 'CPU'))
            from v2.train import train
            result=train(folder)
            if result['stopped'] or stop_requested(folder):
                notes(folder,'Stopped by user. New policy saved to model.zip. Gameplay quality has not been assessed.')
                update(folder,phase='stopped',finished=time.time());return
            update(folder,phase='evaluating')
            checkfolder=folder/('check_'+job_id)
            if job['check']==8:
                cases=[dict(id=f'{job_id}_quick{i}',state='new_bark.state',seed=config['seed']+i,
                            sha256=sha256(ROOT/'assets/new_bark.state')) for i in range(4)]
                checklabel='dashboard_quick_canonical'
                notes(checkfolder,'Quick diagnostic: four seeds from the canonical outdoor start, each in two modes. This is not a varied-start reliability assessment. Compare cautiously with the 40-game reference.')
            else:
                cases=read(CAMPAIGN/'test_manifest.json')['batches'][0]
                cases=[dict(c,id=job_id+'_'+c['id']) for c in cases]
                checklabel='dashboard_reused_reference'
                notes(checkfolder,'Repeated reference diagnostic: the same 20 varied starts and seeds as the reference, in both modes. Reused for comparison; not an unseen confirmation batch. No automatic promotion.')
            from v2.evaluate import evaluate
            pair={'early':job['early_model'],'return':job['return_model']};pair[job['role']]=str(folder/'model.zip')
            evaluation=evaluate(checkfolder,pair['early'],pair['return'],cases=cases,label=checklabel,battle_model=combat_selection.get('model'))
            notes(folder,'Gameplay check complete. See '+str(checkfolder/'notes.txt')+' for measured outcomes and MP4 videos. Higher training reward alone is not evidence of progress.')
            update(folder,phase='complete',finished=time.time(),assessment=str(checkfolder/'evaluation.json'))
    except Exception as error:
        traceback.print_exc()
        stopped=(folder/'STOP.flag').exists()
        with (folder/'notes.txt').open('a',encoding='utf-8') as handle:
            handle.write('\n'+('Stopped; partial evaluation is not a complete score. ' if stopped else 'Session failed. ')+str(error)+'\nSaved checkpoints and videos are preserved.\n')
        update(folder,phase='stopped' if stopped else 'failed',finished=time.time(),error=None if stopped else str(error))
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        if job.get('plan')=='improve':
            try:
                from v3.report import compile_report
                compile_report()
            except Exception as report_error:print('Report refresh failed:',report_error,flush=True)

if __name__=='__main__':
    import multiprocessing;multiprocessing.freeze_support()
    parser=argparse.ArgumentParser();parser.add_argument('--job',required=True);run(parser.parse_args().job)
