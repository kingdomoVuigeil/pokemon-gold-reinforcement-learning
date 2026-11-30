"""Bounded combat + house/menu recovery, with recorded comparisons and gates."""
import json,shutil,time
from pathlib import Path
from dashboard.runtime import ROOT,read,write,update,reference_pair
from v2.common import notes,sha256,stop_requested

DATA=ROOT/'campaigns/20261102_combat_recovery'

def run(folder,job):
    if job.get('resources_from'):
        from v3.resources import run as resources
        return resources(folder,job)
    if job.get('confirm_from'):
        from v3.confirm import run as confirm
        return confirm(folder,job)
    if job.get('recovery_from'):
        from v3.recover import run as recover
        return recover(folder,job)
    from v3 import battle_training as bt
    from v2.data import collect,prepare_manifest
    from v2.train import train
    from v2.evaluate import evaluate
    from v2.pipeline import gate_next_stage
    folder=Path(folder);DATA.mkdir(parents=True,exist_ok=True)
    notes(folder,'COMBAT AND QUEST RECOVERY\nRoot cause: the previous teacher explicitly chose RUN for every wild battle. New combat demonstrations choose Fight and a usable damaging move; escape labels are reserved for critical HP / exhausted moves in wild encounters. Evaluation uses a separately learned neural battle policy, never the teacher.\nNext: house/menu corrections, a bounded early-policy continuation, frozen full-route assessment and a separate confirmation only if the first reaches 90% in both modes. Violet City remains gated. Earlier checkpoints stay immutable.')
    def stage(phase,description,active_run=None,evaluation_folder=None):
        if stop_requested(folder):raise RuntimeError('Stopped by dashboard request')
        update(folder,phase=phase,description=description,active_run=str(active_run or folder),
               evaluation_folder=str(evaluation_folder) if evaluation_folder else None)
        notes(folder,description)
    stage('preparing','Preparing independent combat starts and corrective battle lessons.')
    manifest=bt.prepare(DATA/'battle_starts')
    dataset=bt.collect(DATA/'battle_lessons',manifest['train'])
    baseline_folder=folder/'combat_baseline'
    stage('evaluating','Measuring the original policy: battle wins, escapes and losses.',evaluation_folder=baseline_folder)
    baseline=bt.evaluate(baseline_folder,reference_pair()['early'],manifest['test'],baseline=True,label='combat_diagnostic_baseline')
    battle=None;combat_result=None;combat_folder=None;datasets=[dataset]
    for attempt in range(2):
        battle_run=folder/f'combat_training_{attempt+1}'
        stage('loading',f'Training battle skills, attempt {attempt+1}/2. New policy; existing navigation stays intact.',active_run=battle_run)
        battle=bt.train(battle_run,manifest['train'],datasets,seconds=120,parent=battle)
        combat_folder=folder/f'combat_check_{attempt+1}'
        stage('evaluating','Checking learned battle decisions in both action modes.',active_run=battle_run,evaluation_folder=combat_folder)
        combat_result=bt.evaluate(combat_folder,battle,manifest['test'],label='combat_diagnostic')
        if combat_result['quality']['passed'] and sum(g.get('unnecessary_flees',g['healthy_flees']) for g in combat_result['games'])==0:break
        if attempt==0:
            stage('preparing','Combat check was weak. Collecting corrections on the new policy’s own mistakes.')
            datasets.append(bt.collect(folder/(folder.name+'_combat_dagger'),manifest['train'],passes=3,learner=battle))
    combat_ok=bool(combat_result['quality']['passed'] and not sum(g.get('unnecessary_flees',g['healthy_flees']) for g in combat_result['games']))
    write(folder/'combat_summary.json',dict(passed=combat_ok,baseline=str(baseline_folder/'evaluation.json'),
          candidate=str(combat_folder/'evaluation.json'),model=str(battle),sha256=sha256(battle)))
    update(folder,combat_assessment=str(combat_folder/'evaluation.json'),battle_model=str(battle))
    if not combat_ok:
        notes(folder,'Battle policy did not pass the diagnostic gate. Preserve it for diagnosis; do not deploy or train the next game objective.')
        update(folder,phase='complete',finished=time.time(),description='Combat trial complete; candidate needs further correction.');return
    stage('preparing','Collecting house, starter and menu recovery examples from learner-visited states.')
    parent=Path(job['parent_model'])
    home=folder/(folder.name+'_house_lessons');menus=folder/(folder.name+'_menu_lessons')
    collect(home,seeds=list(range(16500,16508)),learner=parent,beta=.8,horizon=3500,
            perturb=.025,start_states=['bedroom.state'],menu_perturb=.01)
    collect(menus,seeds=list(range(16700,16708)),learner=parent,beta=.65,horizon=3500,
            perturb=.04,start_states=['new_bark.state','elms_lab.state'],menu_perturb=.025)
    config=read(parent.with_name('config.json'));config.update(parent_model=str(parent),duration_seconds=job['minutes']*60,
          seed=16900,imitation_updates=1200,rehearsal_updates=28,learning_rate=.00003,dashboard_telemetry=True,
          exclude_battle_demonstrations=True,datasets=config['datasets']+[str(home/'dataset.npz'),str(menus/'dataset.npz')],
          rationale='Correct house/menu mistakes with learner-state labels. Drop obsolete wild-flee battle labels from rehearsal. A separately assessed neural combat policy controls battles at evaluation; no action mask or scripted recovery.')
    # Increase hard-start practice; retain original lab/house/route subtasks.
    original=config['curriculum'];config['curriculum']=[dict(target='starter',states=['bedroom.state']),
          dict(target='starter',states=['bedroom.state','new_bark.state']),original[0],original[2],original[3],original[5],original[-1],original[-1]]
    write(folder/'config.json',config)
    stage('loading','Training house and menu recovery while rehearsing earlier navigation skills.',active_run=folder)
    trained=train(folder)
    if trained['stopped']:raise RuntimeError('Stopped after saving early policy')
    early=folder/'model.zip';returning=Path(job['return_model'])
    cases=[dict(id=f'{folder.name}_dev_{i}',state='bedroom.state' if i>=2 else 'new_bark.state',seed=17200+i,
                sha256=sha256(ROOT/'assets'/('bedroom.state' if i>=2 else 'new_bark.state'))) for i in range(4)]
    dev_folder=folder/'quest_development'
    stage('evaluating','Checking the complete quest from outdoor and bedroom starts.',evaluation_folder=dev_folder)
    development=evaluate(dev_folder,early,returning,cases=cases,label='development',battle_model=battle)
    update(folder,assessment=str(dev_folder/'evaluation.json'))
    if min(g['rate'] for g in development['quality']['groups'].values())<.75:
        (folder/'REJECTED.flag').write_text('Development check failed. Preserve candidate; correct the measured failure before full assessment.\n')
        notes(folder,'Development check below 75% in one or both modes. No full assessment or next-stage training; use targeted recovery before trying again.')
        update(folder,phase='complete',finished=time.time(),accepted=False,description='Development check exposed a navigation failure; candidate preserved.')
        from v3.report import compile_report
        compile_report();return
    # Freeze the actual candidate BEFORE looking at the independent cohort.
    write(folder/'selection_frozen.json',dict(model=str(early),sha256=sha256(early),return_model=str(returning),
          return_sha256=sha256(returning),battle_model=str(battle),battle_sha256=sha256(battle),reason='Frozen before fresh full-route assessment'))
    stage('preparing','Preparing two disjoint full-route assessment cohorts; these starts never enter training.')
    manifest_name=folder.name+'_quest';fresh=prepare_manifest(manifest_name,seed_base=81000,campaign=folder)
    manifest_file=folder/f'{manifest_name}_manifest.json'
    first_folder=folder/'assessments/candidate_batch1'
    stage('evaluating','Measuring quest reliability on 20 fresh starts in each action mode.',evaluation_folder=first_folder)
    first=evaluate(first_folder,early,returning,label='heldout',battle_model=battle,manifest_file=manifest_file)
    update(folder,assessment=str(first_folder/'evaluation.json'))
    results=[first]
    if first['quality']['passed']:
        second_folder=folder/'assessments/candidate_batch2'
        stage('evaluating','First reliability gate passed. Confirming on a second disjoint cohort.',evaluation_folder=second_folder)
        second=evaluate(second_folder,early,returning,batch=1,label='heldout',battle_model=battle,manifest_file=manifest_file)
        results.append(second)
    passed=gate_next_stage(results,'egg_delivery')
    write(folder/'next_stage_gate.json',dict(passed=passed,next_goal='violet_city',
           required='Two disjoint 20-start cohorts; at least 90% egg delivery in each action mode',
           assessments=[str(first_folder/'evaluation.json')]+([str(folder/'assessments/candidate_batch2/evaluation.json')] if len(results)>1 else [])))
    # Retain the candidate only if the whole quest is at least as reliable as
    # the established reference in BOTH modes; tiny combat checks cannot decide this.
    acceptable=first['quality']['groups']['deterministic']['rate']>=.65 and first['quality']['groups']['sampled']['rate']>=.8
    if acceptable:
        write(ROOT/'dashboard/combat_selection.json',dict(model=str(battle),sha256=sha256(battle),
              assessment=str(combat_folder/'evaluation.json'),quest_assessment=str(first_folder/'evaluation.json'),
              early_model=str(early),return_model=str(returning),label='combat plus quest candidate',updated=time.time()))
    else:
        (folder/'REJECTED.flag').write_text('Fresh quest result did not retain both reference-mode rates. Preserve this candidate without making it the continuation default.\n')
    if passed:
        stage('loading','Two quest cohorts passed. Starting bounded Violet City training.')
        from v2.advance import advance
        advance('violet_city',seconds=job['minutes']*60,campaign=folder,battle_model=battle)
    notes(folder,'RESULT\n'+json.dumps(dict(combat_passed=combat_ok,quest=first['quality'],next_stage_unlocked=passed,
              continuation_candidate_accepted=acceptable),indent=2)+'\nNo teacher or scripted battle actions were used in any evaluation. Every evaluation has MP4s and notes.')
    update(folder,phase='complete',finished=time.time(),description='Combat and quest assessment complete.',accepted=acceptable,next_stage_unlocked=passed)
    from v3.report import compile_report
    compile_report()
