"""Targeted follow-up after a recorded house-exit development failure."""
import argparse,time
from pathlib import Path
from dashboard.runtime import ROOT,JOBS,read,write,update
from v2.common import notes,sha256,stop_requested


def run(folder,job):
    from v2.data import collect,prepare_manifest
    from v2.train import train
    from v2.evaluate import evaluate
    from v2.pipeline import gate_next_stage
    folder=Path(folder);previous=JOBS/job['recovery_from'];old=read(previous/'job.json')
    combat=read(previous/'combat_summary.json');assert combat['passed']
    battle=Path(combat['model']);assert sha256(battle)==combat['sha256']
    parent=previous/'model.zip';returning=Path(old['return_model'])
    notes(folder,'TARGETED HOUSE-EXIT RECOVERY\nThe prior development check delivered the egg in only 1/4 deterministic runs (4/4 sampled). Videos and action counts showed a B/START loop at Mr Pokemon house, after receiving the egg.\nChanges: continue the preserved navigation model, collect corrections on training-only house starts, reserve 40% of demonstration rehearsal for this map, and dedicate two curriculum workers to this exit. Retain bedroom, starter, lab, outdoor and whole-route rehearsal. Reuse the separately measured combat policy (24/24 prepared wild wins, no escapes). No heldout failures enter training. All evaluation buttons remain neural-policy decisions. No state/health edits.')
    update(folder,combat_assessment=old['combat_assessment'],battle_model=str(battle),parent_model=str(parent))

    def stage(phase,description,evaluation_folder=None):
        if stop_requested(folder):raise RuntimeError('Stopped by dashboard request')
        update(folder,phase=phase,description=description,active_run=str(folder),evaluation_folder=str(evaluation_folder) if evaluation_folder else None)
        notes(folder,description)

    stage('preparing','Collecting focused corrections for the house exit and accidental menus.')
    curriculum=[]
    for p in previous.glob('*lessons/result.json'):
        curriculum += [x for x in read(p)['curriculum'] if x['map']=='MR_POKEMONS_HOUSE']
    assert curriculum
    states=[x['state'] for x in curriculum]
    lessons=folder/(folder.name+'_exit_lessons')
    result=collect(lessons,seeds=list(range(18500,18516)),learner=parent,beta=.45,horizon=1200,
                   start_states=states,perturb=.015,menu_perturb=.015)
    config=read(previous/'config.json');old_tasks=config['curriculum']
    config.update(parent_model=str(parent),duration_seconds=job['minutes']*60,seed=18600,
                  datasets=config['datasets']+[str(lessons/'dataset.npz')],imitation_updates=900,
                  imitation_lr=.0001,rehearsal_updates=28,rehearsal_focus_map='MR_POKEMONS_HOUSE',
                  rehearsal_focus_fraction=.4,learning_rate=.00002,
                  curriculum=[dict(target='egg_exit',states=states)]*2+[old_tasks[0],old_tasks[2],old_tasks[3],old_tasks[4],old_tasks[-1],old_tasks[-1]],
                  rationale='Measured B/START house-exit loop: focused training-state DAgger and map-balanced rehearsal, preserving earlier skills. Combat checkpoint reused without retraining.')
    write(folder/'config.json',config)
    stage('loading','Training the house exit with balanced rehearsal of earlier skills.')
    trained=train(folder)
    if trained['stopped']:raise RuntimeError('Stopped after saving recovery policy')
    early=folder/'model.zip'
    cases=[dict(id=f'{folder.name}_dev_{i}',state='bedroom.state' if i>=2 else 'new_bark.state',seed=17200+i,
                sha256=sha256(ROOT/'assets'/('bedroom.state' if i>=2 else 'new_bark.state'))) for i in range(4)]
    dev_folder=folder/'quest_development'
    stage('evaluating','Retesting the complete quest after the house-exit correction.',dev_folder)
    dev=evaluate(dev_folder,early,returning,cases=cases,label='development_repeat',battle_model=battle)
    update(folder,assessment=str(dev_folder/'evaluation.json'))
    development_ok=min(g['rate'] for g in dev['quality']['groups'].values())>=.75
    if not development_ok:
        (folder/'REJECTED.flag').write_text('Targeted recovery still below development threshold. Preserve without promoting.\n')
        notes(folder,'Recovery did not reach 75% in both development modes. No large assessment or next-stage training is authorized by these results.')
        update(folder,phase='complete',finished=time.time(),accepted=False,description='Recovery tested; further navigation correction needed.')
        from v3.report import compile_report
        compile_report();return
    write(folder/'selection_frozen.json',dict(model=str(early),sha256=sha256(early),return_model=str(returning),
          return_sha256=sha256(returning),battle_model=str(battle),battle_sha256=sha256(battle),reason='Frozen after development, before fresh full-route assessment'))
    stage('preparing','Preparing fresh assessment starts excluded from correction data.')
    name=folder.name+'_quest';prepare_manifest(name,seed_base=101000,campaign=folder)
    manifest=folder/f'{name}_manifest.json';first_folder=folder/'assessments/candidate_batch1'
    stage('evaluating','Checking the frozen model on 20 fresh starts in each action mode.',first_folder)
    first=evaluate(first_folder,early,returning,label='heldout',battle_model=battle,manifest_file=manifest)
    update(folder,assessment=str(first_folder/'evaluation.json'))
    results=[first]
    if first['quality']['passed']:
        second_folder=folder/'assessments/candidate_batch2'
        stage('evaluating','Confirming quest reliability on a second disjoint cohort.',second_folder)
        results.append(evaluate(second_folder,early,returning,batch=1,label='heldout',battle_model=battle,manifest_file=manifest))
    passed=gate_next_stage(results,'egg_delivery')
    write(folder/'next_stage_gate.json',dict(passed=passed,next_goal='violet_city',required='Two disjoint 20-start cohorts; at least 90% in both modes',
          assessments=[str(first_folder/'evaluation.json')]+([str(folder/'assessments/candidate_batch2/evaluation.json')] if len(results)>1 else [])))
    acceptable=first['quality']['groups']['deterministic']['rate']>=.65 and first['quality']['groups']['sampled']['rate']>=.8
    if acceptable:
        write(ROOT/'dashboard/combat_selection.json',dict(model=str(battle),sha256=sha256(battle),assessment=old['combat_assessment'],
              quest_assessment=str(first_folder/'evaluation.json'),early_model=str(early),return_model=str(returning),
              label='combat plus house-exit recovery',updated=time.time()))
    else:(folder/'REJECTED.flag').write_text('Full-route result did not meet the existing navigation acceptance floors. Preserve without selecting.\n')
    if passed:
        stage('loading','Two independent quest cohorts passed. Starting bounded Violet City training.')
        from v2.advance import advance
        advance('violet_city',seconds=job['minutes']*60,campaign=folder,battle_model=battle)
    notes(folder,f'RESULT: combat checkpoint reused; navigation accepted={acceptable}; next stage unlocked={passed}.\n{first["quality"]}\nAcceptance floors are 65% deterministic / 80% sampled on a fresh cohort, not a paired proof of improvement. The 90% two-cohort gate remains separate.')
    update(folder,phase='complete',finished=time.time(),accepted=acceptable,next_stage_unlocked=passed,description='Combat and house-exit recovery assessment complete.')
    from v3.report import compile_report
    compile_report()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',required=True);parser.add_argument('--minutes',type=int,default=3);args=parser.parse_args()
    from dashboard.runtime import Controller
    print(Controller().start(dict(plan='improve',source='latest',minutes=args.minutes,recovery_from=args.source))['id'])
