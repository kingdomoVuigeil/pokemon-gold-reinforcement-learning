"""Bounded local experiment with explicit stop/resume and strict success gates."""
import argparse,json,os,time,traceback,ctypes
from pathlib import Path
from gold_env import ROOT
from v2.common import CAMPAIGN,notes,write_json,sha256,stop_requested,resume_run_directory
from v2.locking import ExperimentLock
from v2.configuration import config_for,NEXT_STAGES
from v2.report import compile_report

def status(phase,**details):
    write_json(CAMPAIGN/'status.json',dict(phase=phase,pid=os.getpid(),updated=time.time(),**details));compile_report()

def load_or_evaluate(folder,*args,**kwargs):
    from v2.evaluate import evaluate
    path=folder/'evaluation.json'
    if path.exists():
        result=json.loads(path.read_text())
        if (result['early_sha256']!=sha256(args[0]) or result.get('return_sha256')!=(sha256(args[1]) if args[1] else None)
                or result.get('target','egg_delivery')!=kwargs.get('target','egg_delivery')
                or result.get('after_delivery_sha256')!=(sha256(kwargs['after_delivery_model']) if kwargs.get('after_delivery_model') else None)
                or result.get('battle_sha256')!=(sha256(kwargs['battle_model']) if kwargs.get('battle_model') else None)):
            raise RuntimeError('Refusing to reuse an assessment for different model/goal')
        return result
    actual=folder
    if folder.exists() and any(folder.iterdir()):
        actual=folder/f'recovery_{int(time.time())}'
        notes(folder,f'Preserving interrupted evaluation. Retrying into {actual}.')
    result=evaluate(actual,*args,**kwargs)
    if actual!=folder:write_json(path,result)
    return result

def development_cases(round_number):
    # Development seeds never overlap training or held-out assessment seeds.
    state='new_bark.state'
    return [dict(id=f'dev{round_number}_{i}',state=state,seed=11000+round_number*100+i,sha256=sha256(ROOT/'assets'/state)) for i in range(4)]

def gate_next_stage(assessments,target):
    """Unlock only after two separate complete held-out cohorts; no score gate."""
    if len(assessments)<2:return False
    a,b=assessments[-2:]
    first={g['case']['sha256'] for g in a['games']};second={g['case']['sha256'] for g in b['games']}
    models=('early_sha256','return_sha256','battle_sha256','after_delivery_sha256')
    same_models=bool(a.get('early_sha256')) and all(a.get(k)==b.get(k) for k in models)
    return bool(same_models and len(first)>=20 and len(second)>=20
                and a['quality']['passed'] and b['quality']['passed'] and not (first & second)
                and a['target']==b['target']==target and a['label']==b['label']=='heldout')

def run(rounds=3,seconds=600):
    from v2.train import train
    from v2.data import collect,prepare_manifest
    prepare_manifest()
    if stop_requested(CAMPAIGN):raise RuntimeError('Stop marker present; leave it intact until the user explicitly resumes')
    returning=ROOT/'best_agent/return_policy.zip'
    datasets=[CAMPAIGN/'data/teacher_02/dataset.npz']
    candidates=[];parent=None
    for number in range(1,rounds+1):
        if stop_requested(CAMPAIGN):break
        folder,parent=resume_run_directory(CAMPAIGN/f'runs/{number:03d}',seconds,parent)
        if not (folder/'config.json').exists():write_json(folder/'config.json',config_for(number,datasets,parent,seconds))
        status('training',round=number,run=str(folder),maximum_rounds=rounds)
        if not (folder/'training_result.json').exists():train(folder)
        if stop_requested(CAMPAIGN):break
        parent=folder/'model.zip'
        status('development_evaluation',round=number,run=str(folder))
        result=load_or_evaluate(folder/f'development_{number:03d}',parent,returning,cases=development_cases(number),label='development')
        groups=result['quality']['groups'];rates=[groups[m]['rate'] for m in ('deterministic','sampled')]
        score=(min(rates),sum(rates));candidates.append((score,parent,folder,result,returning))
        notes(folder,f'Development gameplay: deterministic {groups["deterministic"]["successes"]}/4, sampled {groups["sampled"]["successes"]}/4. Development is diagnostic only and cannot authorize a long run.')
        handoffs=sum(g['handoff_action'] is not None for g in result['games'])
        if min(rates)<.75 and handoffs>=6:
            notes(folder,'Diagnosis: at least 6/8 games reached the return policy. Refining only the early policy would miss this bottleneck. Train a separate return candidate with naming-screen context and corrective demonstrations.')
            status('refining_return_policy',round=number,early_model=str(parent),return_model=str(returning))
            from v2.refine_return import refine_return
            returning=refine_return(returning,number,seconds)
            if stop_requested(CAMPAIGN):break
            status('development_return_evaluation',round=number)
            result=load_or_evaluate(folder/f'development_return_{number:03d}_{sha256(returning)[:8]}',parent,returning,
                                   cases=development_cases(number+20),label='development')
            groups=result['quality']['groups'];rates=[groups[m]['rate'] for m in ('deterministic','sampled')]
            score=(min(rates),sum(rates));candidates.append((score,parent,folder,result,returning))
        if min(rates)>=.75:
            notes(folder,'Proceed to the untouched 20-start assessment; development improvement is not yet accepted reliability.');break
        if number<rounds:
            datafolder=CAMPAIGN/f'data/dagger_{number:03d}'
            status('collecting_corrections',round=number,learner=str(parent))
            if not (datafolder/'dataset.npz').exists():
                collect(datafolder,seeds=list(range(9000+number*100,9006+number*100)),learner=parent,
                        beta=.65 if number==1 else .35,perturb=.04,horizon=4000)
            datasets.append(datafolder/'dataset.npz')
            notes(folder,'Decision: poor full-route reliability. Collect corrections on the current learner\'s own visited states, retain all earlier demonstrations, and retrain the early policy. No long run authorized.')
    if stop_requested(CAMPAIGN):
        status('stopped',message='Latest checkpoint preserved; no further work started.');return
    selected=max(candidates,key=lambda c:c[0]);model=selected[1];returning=selected[4]
    write_json(CAMPAIGN/'selection_frozen.json',dict(model=str(model),sha256=sha256(model),return_model=str(returning),return_sha256=sha256(returning),reason='Chosen on development outcomes only, before held-out evaluation',scores=[dict(run=str(c[2]),score=c[0],return_model=str(c[4])) for c in candidates]))
    status('baseline_assessment',model=str(ROOT/'best_agent/early_policy.zip'))
    baseline=load_or_evaluate(CAMPAIGN/'assessments/baseline_batch1',ROOT/'best_agent/early_policy.zip',ROOT/'best_agent/return_policy.zip',batch=0,label='baseline')
    status('heldout_assessment',batch=1,model=str(model))
    first=load_or_evaluate(CAMPAIGN/'assessments/candidate_batch1',model,returning,batch=0,label='heldout')
    assessments=[first]
    if first['quality']['passed']:
        status('heldout_confirmation',batch=2,model=str(model))
        second=load_or_evaluate(CAMPAIGN/'assessments/candidate_batch2',model,returning,batch=1,label='heldout');assessments.append(second)
    passed=gate_next_stage(assessments,'egg_delivery')
    write_json(CAMPAIGN/'next_stage_gate.json',dict(passed=passed,required='Two disjoint cohorts; >=18/20 egg deliveries per mode per cohort',
        assessments=[str(CAMPAIGN/f'assessments/candidate_batch{i+1}/evaluation.json') for i in range(len(assessments))],next_stages=NEXT_STAGES,
        decision='Violet City training unlocked' if passed else 'Continue improving early quest; do not train longer or move to badges yet'))
    if passed:
        from v2.advance import advance
        status('training_violet_city',model=str(model))
        advance('violet_city',seconds=1200)
    status('finished',selected_early_model=str(model),selected_return_model=str(returning),gate_passed=passed,
           reason='Bounded comparison complete. No overnight loop or recurring automation was started.')
    compile_report()

if __name__=='__main__':
    import multiprocessing;multiprocessing.freeze_support()
    p=argparse.ArgumentParser();p.add_argument('--rounds',type=int,default=3);p.add_argument('--seconds',type=int,default=600);a=p.parse_args()
    with ExperimentLock():
        if (CAMPAIGN/'status.json').exists() and json.loads((CAMPAIGN/'status.json').read_text()).get('phase')=='finished':
            raise SystemExit('This bounded campaign is already complete. Open its results; use a new campaign for further experiments.')
        # Keep awake only for this bounded foreground experiment, no persistent
        # Windows power-plan changes. This is released even after exceptions.
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
        try:run(a.rounds,a.seconds)
        except Exception as exc:
            status('failed',error=str(exc));notes(CAMPAIGN,'FAILURE\n'+traceback.format_exc());raise
        finally:ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
