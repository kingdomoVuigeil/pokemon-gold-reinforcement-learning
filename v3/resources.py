"""Training-only resource augmentation, followed by real policy gameplay."""
import argparse,time
from pathlib import Path
import numpy as np
from dashboard.runtime import ROOT,JOBS,read,write,update
from v2.common import notes,sha256,stop_requested
from v3.combat import demonstration_action


def label(vector):
    power=vector[33:37];pp=vector[29:33];effect=vector[37:41]
    b={k:bool(vector[i]) for i,k in enumerate(('main','moves','naming','bag','party'))}
    b.update(hp=vector[5],enemy_hp=vector[6],ids=[int(p>0 or n>0) for p,n in zip(power,pp)],
             pp=pp,power=power,effect=effect,x=int(vector[10:13].argmax()),y=int(vector[13:19].argmax()))
    return demonstration_action(b,int(vector[7:10].argmax()),int(vector[43:50].argmax()))


def augment(folder,source):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    if (folder/'dataset.npz').exists():raise FileExistsError(folder)
    rows=[];actions=[];groups=[];rng=np.random.default_rng(28741)
    with np.load(source) as original:
        indices=np.concatenate([rng.choice(np.flatnonzero(original['groups']==g),min(500,int((original['groups']==g).sum())),replace=False) for g in (0,1,2)])
        for index in indices:
            v=original['combat'][index];group=original['groups'][index]
            if int(v[7:10].argmax())!=1:continue
            for variant in ('empty_attack_pp','one_attack_pp','critical_health','trainer_empty_attack_pp','trainer_critical_health','trainer_healthy'):
                x=v[:50].copy();damaging=(x[33:37]>0)&(x[37:41]>0)
                if not damaging.any():continue
                if variant.endswith('empty_attack_pp'):x[29:33][damaging]=0
                elif variant=='one_attack_pp':x[29:33][damaging]=1/63
                elif variant.endswith('critical_health'):x[5]=.12;x[6]=max(.5,x[6])
                if variant.startswith('trainer_'):x[7:10]=[0,0,1]
                # Cover every live cursor position, including selections not
                # visited by the narrow original battle demonstrations. Vary
                # health/levels independently of menu location.
                positions=[(1,1),(2,1),(1,2),(2,2)] if x[0] else [(1,y) for y in range(1,5)] if x[1] else [(cx,cy) for cx in range(3) for cy in range(6)]
                for cx,cy in positions:
                    z=x.copy();z[10:13]=0;z[10+cx]=1;z[13:19]=0;z[13+cy]=1
                    z[5]=rng.uniform(.02,.18) if variant.endswith('critical_health') else rng.uniform(.2,1.)
                    z[6]=rng.uniform(.05,1.);z[41:43]=rng.uniform(.02,.12,2)
                    flags=((z[29:33]>0)&(z[33:37]>0)&(z[37:41]>0)).astype(np.float32)
                    z=np.concatenate((z,flags));rows.append(z);actions.append(label(z));groups.append(group)
    np.savez_compressed(folder/'dataset.npz',combat=np.asarray(rows,np.float32),actions=np.asarray(actions,np.int64),groups=np.asarray(groups))
    write(folder/'result.json',dict(examples=len(rows),source=str(source),source_sha256=sha256(source),
          kind='synthetic training-only feature augmentation',variants=['empty attacking PP','one attacking PP','critical health','trainer mode with empty PP/critical HP/normal health']))
    notes(folder,'TRAINING-ONLY AUGMENTATION, NOT GAMEPLAY\nStart with actual recorded training observations. Add explicit usable-damaging-move flags and counterfactual zero/one attacking PP or critical HP features, with demonstration labels. These are synthetic learning examples, not achieved game states or measured successes. No emulator RAM is edited. All later gameplay evaluations use actual game-derived features with no augmentation, teacher or action overrides. Status-move PP alone must not cause the policy to retry an exhausted damaging attack.')
    return folder/'dataset.npz'


def run(folder,job):
    from v3 import battle_training as bt
    from v2.evaluate import evaluate
    folder=Path(folder);source=JOBS/job['resources_from'];old=read(source/'selection_frozen.json')
    early=Path(old['model']);returning=Path(old['return_model']);parent=Path(old['battle_model'])
    from dashboard.runtime import job_records
    for prior_job in job_records():
        if prior_job['id']==job['id'] or prior_job.get('resources_from')!=job['resources_from']:continue
        candidate=Path(prior_job.get('battle_model','__missing__'))
        check=read(JOBS/prior_job['id']/'combat_regression/evaluation.json')
        if candidate.is_file() and check.get('quality',{}).get('passed'):
            parent=candidate;break
    data=ROOT/'campaigns/20261102_combat_recovery'
    notes(folder,'COMBAT RESOURCE REFINEMENT\nA recorded policy failure repeatedly selected Tackle with 0/35 PP despite other non-damaging moves retaining PP. A first retrain then selected Run but repeated Right. Read-only tracing showed live cursor X/Y=2/2 while selection metadata still said 1. Changes: explicit damaging-move availability, remove stale selection/history inputs for this versioned policy, ignore irrelevant status-move PP in wild battles, and cover all live menu positions with synthetic training-only resource examples. Separate justified escapes from avoidable healthy escapes. Navigation checkpoints are unchanged. Earlier scores cannot promote a new combat checkpoint.\nCombat parent: '+str(parent))
    def stage(phase,description,active=None,check=None):
        if stop_requested(folder):raise RuntimeError('Stopped by dashboard request')
        update(folder,phase=phase,description=description,active_run=str(active or folder),evaluation_folder=str(check) if check else None)
        notes(folder,description)
    stage('preparing','Preparing exhausted-move and critical-health learning examples.')
    augmented=augment(folder/'resource_lessons',data/'battle_lessons/dataset.npz')
    manifest=read(data/'battle_starts/manifest.json');training=folder/'combat_training'
    stage('loading','Training combat resource handling while rehearsing successful fights.',training)
    battle=bt.train(training,manifest['train'],[data/'battle_lessons/dataset.npz',augmented],seconds=120,parent=parent)
    check=folder/'combat_regression';stage('evaluating','Checking that resource learning preserves ordinary battle wins.',training,check)
    result=bt.evaluate(check,battle,manifest['test'],label='combat_resource_regression')
    update(folder,combat_assessment=str(check/'evaluation.json'),battle_model=str(battle))
    if not result['quality']['passed'] or sum(g.get('unnecessary_flees',g['healthy_flees']) for g in result['games']):
        notes(folder,'Combat regression failed; preserve the candidate without deploying it.')
        update(folder,phase='complete',finished=time.time(),accepted=False,description='Resource training needs further correction.');return
    # Replaying a previously inspected failure is explicitly a regression check,
    # never an unseen reliability result and never a source of training states.
    failure_source=JOBS/'20261102_205118_c127c4/assessments/candidate_batch1/evaluation.json'
    prior=read(failure_source)
    case=next(g['case'] for g in prior['games'] if g['mode']=='deterministic' and g['case']['id'].endswith('b1_10'))
    case=dict(case,id=folder.name+'_known_pp_failure')
    check=folder/'resource_regression';stage('evaluating','Replaying the recorded empty-PP failure under the new policy.',training,check)
    regression=evaluate(check,early,returning,cases=[case],label='known_failure_regression',battle_model=battle)
    notes(check,'This start was previously inspected and is a development regression, not a heldout assessment. No saved evaluation state entered training; synthetic combat features came only from the original training dataset.')
    if not all(g['success'] for g in regression['games']):
        notes(folder,'Known resource regression still failed. Preserve without promoting or spending a full quest assessment on this candidate.')
        update(folder,phase='complete',finished=time.time(),accepted=False,description='Known resource failure remains; candidate not selected.')
        from v3.report import compile_report
        compile_report();return
    cases=[dict(id=f'{folder.name}_dev_{i}',state='bedroom.state' if i>=2 else 'new_bark.state',seed=17200+i,
                sha256=sha256(ROOT/'assets'/('bedroom.state' if i>=2 else 'new_bark.state'))) for i in range(4)]
    check=folder/'quest_development';stage('evaluating','Checking full-quest navigation with the refined battle policy.',training,check)
    dev=evaluate(check,early,returning,cases=cases,label='development_repeat',battle_model=battle)
    update(folder,assessment=str(check/'evaluation.json'))
    if not all(g['success'] for g in regression['games']) or min(g['rate'] for g in dev['quality']['groups'].values())<.75:
        notes(folder,'Resource regression or development check failed. Do not promote this candidate or combine it with earlier-model assessment scores.')
        update(folder,phase='complete',finished=time.time(),accepted=False,description='Resource handling tested; further correction needed.');return
    frozen=dict(old,battle_model=str(battle),battle_sha256=sha256(battle),reason='Navigation unchanged; new resource-aware combat checkpoint, frozen before fresh assessment')
    write(folder/'selection_frozen.json',frozen)
    # Reuse the confirmation workflow with this new, frozen combination.
    from v3.confirm import run as confirm
    confirm(folder,dict(job,confirm_from=folder.name))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',required=True);parser.add_argument('--minutes',type=int,default=3);args=parser.parse_args()
    from dashboard.runtime import Controller
    print(Controller().start(dict(plan='improve',source='latest',minutes=args.minutes,resources_from=args.source))['id'])
