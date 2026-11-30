"""Fresh, unique and disjoint reliability checks of an unchanged candidate."""
import argparse,time
from pathlib import Path
from dashboard.runtime import ROOT,JOBS,read,write,update
from v2.common import notes,sha256,stop_requested


def run(folder,job):
    from v2.data import prepare_manifest
    from v2.evaluate import evaluate
    from v2.pipeline import gate_next_stage
    folder=Path(folder);source=JOBS/job['confirm_from'];old=read(source/'job.json')
    frozen=read(source/'selection_frozen.json')
    early=Path(frozen['model']);returning=Path(frozen['return_model']);battle=Path(frozen['battle_model'])
    assert sha256(early)==frozen['sha256'] and sha256(returning)==frozen['return_sha256'] and sha256(battle)==frozen['battle_sha256']
    write(folder/'selection_frozen.json',frozen)
    notes(folder,'FROZEN MODEL CONFIRMATION\nThe evaluated policy hashes remain unchanged across these cohorts. Prepare unique saves through ordinary gameplay/idle frames, or resume an interrupted confirmation using its original immutable manifest and completed first cohort. Rejected parallel candidate versions never contribute scores. Assessment states never enter training. Each rollout has an MP4 and text notes.')
    update(folder,combat_assessment=old['combat_assessment'],battle_model=str(battle))
    def stage(phase,description,evaluation_folder=None):
        if stop_requested(folder):raise RuntimeError('Stopped by dashboard request')
        update(folder,phase=phase,description=description,evaluation_folder=str(evaluation_folder) if evaluation_folder else None)
        notes(folder,description)
    stage('preparing','Validating unique, disjoint starts and frozen policy hashes.')
    from dashboard.runtime import CAMPAIGN
    prior_hashes=set()
    for path in [*JOBS.glob('*/*manifest.json'),*CAMPAIGN.glob('*manifest.json')]:
        for group in read(path).get('batches',[]):prior_hashes.update(c['sha256'] for c in group)
    first_path=source/'assessments/candidate_batch1/evaluation.json';first=read(first_path)
    resume=bool(source!=folder and old.get('phase')=='stopped' and first.get('quality',{}).get('passed')
                and not (source/'assessments/candidate_batch2/evaluation.json').exists()
                and first.get('early_sha256')==sha256(early) and first.get('return_sha256')==sha256(returning)
                and first.get('battle_sha256')==sha256(battle))
    if resume:
        manifest_file=next(p for p in source.glob('*manifest.json') if sha256(p)==first['manifest_sha256'])
        manifest=read(manifest_file)
        notes(folder,'RESUME: reuse the complete first cohort at '+str(first_path)+'. Its policy hashes match exactly. Previously partial second-cohort videos stay preserved; record the complete second cohort in this new session folder.')
    else:
        name=folder.name+'_confirmation'
        manifest=prepare_manifest(name,seed_base=200000+int(job['created'])*100,campaign=folder,excluded_hashes=prior_hashes)
        manifest_file=folder/f'{name}_manifest.json'
    hashes=[{c['sha256'] for c in group} for group in manifest['batches']]
    assert all(len(group)==20 for group in hashes) and not hashes[0]&hashes[1]
    results=[first] if resume else [];result_paths=[str(first_path)] if resume else []
    for batch in range(1 if resume else 0,2):
        dest=folder/f'assessments/candidate_batch{batch+1}'
        stage('evaluating',f'Frozen model: cohort {batch+1}/2, 20 unique starts in each action mode.',dest)
        result=evaluate(dest,early,returning,batch=batch,label='heldout',battle_model=battle,manifest_file=manifest_file)
        results.append(result);result_paths.append(str(dest/'evaluation.json'));update(folder,assessment=str(dest/'evaluation.json'))
        if not result['quality']['passed']:break
    passed=gate_next_stage(results,'egg_delivery')
    write(folder/'next_stage_gate.json',dict(passed=passed,next_goal='violet_city',required='Two disjoint 20-start cohorts, identical policies, >=90% in both action modes',
        assessments=result_paths))
    # Show every completed cohort in the current-model statistics, including
    # a weaker confirmation. This is an aggregate, not another gameplay run.
    from v2.evaluate import quality
    combined_folder=folder/'combined_assessment';games=[g for r in results for g in r['games']]
    combined=dict(results[0],label='combined_heldout',games=games,quality=quality(games,minimum=20*len(results)),
                  source_assessments=result_paths,cases=list({g['case']['id']:g['case'] for g in games}.values()))
    write(combined_folder/'evaluation.json',combined)
    notes(combined_folder,'AGGREGATE OF EXISTING FROZEN-MODEL COHORTS, NOT AN ADDITIONAL ROLLOUT. Includes all completed games, successes and failures. Original MP4 and per-run notes are linked in evaluation.json. Per-cohort progression gate is recorded separately.\nSources: '+str(result_paths))
    update(folder,assessment=str(combined_folder/'evaluation.json'))
    acceptable=all(r['quality']['groups']['deterministic']['rate']>=.65 and r['quality']['groups']['sampled']['rate']>=.8 for r in results)
    current=read(ROOT/'dashboard/combat_selection.json')
    already_selected=current.get('sha256')==sha256(battle) and current.get('early_model')==str(early) and current.get('return_model')==str(returning)
    if acceptable or already_selected:
        write(ROOT/'dashboard/combat_selection.json',dict(model=str(battle),sha256=sha256(battle),assessment=old['combat_assessment'],
              quest_assessment=str(combined_folder/'evaluation.json'),early_model=str(early),return_model=str(returning),
              early_sha256=sha256(early),return_sha256=sha256(returning),
              label='combat plus house-exit recovery',updated=time.time()))
        update(source,accepted=True,confirmation=str(folder/'next_stage_gate.json'))
    else:
        (source/'REJECTED.flag').write_text('Frozen-model confirmation failed navigation acceptance floors. Preserve without selecting.\n')
        update(source,accepted=False)
    # Only development states from the source candidate can seed the next
    # objective; keep their provenance without copying or relabeling tests.
    development=source/'quest_development/evaluation.json'
    if not development.exists():development=early.parent/'quest_development/evaluation.json'
    write(folder/'development_sources.json',[str(development)])
    if passed:
        stage('loading','Both unique quest cohorts passed. Training the bounded Violet City objective.')
        from v2.advance import advance
        advance('violet_city',seconds=job['minutes']*60,campaign=folder,battle_model=battle)
    notes(folder,f'RESULT: selected={acceptable or already_selected}; retention floors met={acceptable}; next stage gate={passed}. No teacher actions used in these evaluations.')
    update(folder,phase='complete',finished=time.time(),accepted=acceptable or already_selected,next_stage_unlocked=passed,description='Frozen model confirmation complete.')
    from v3.report import compile_report
    compile_report()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source',required=True);parser.add_argument('--minutes',type=int,default=3);args=parser.parse_args()
    from dashboard.runtime import Controller
    print(Controller().start(dict(plan='improve',source='latest',minutes=args.minutes,confirm_from=args.source))['id'])
