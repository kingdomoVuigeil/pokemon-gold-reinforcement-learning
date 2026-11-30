"""Gated next-goal training, from real learner-reached states only."""
import argparse,json
from pathlib import Path
from gold_env import ROOT
from v2.common import CAMPAIGN,notes,write_json,sha256,stop_requested
from v2.configuration import NEXT_STAGES

def advance(target,seconds=1200,campaign=None,battle_model=None):
    campaign=Path(campaign or CAMPAIGN)
    def progress(phase,description,run=None,check=None):
        if (campaign/'job.json').exists():
            from dashboard.runtime import update
            update(campaign,phase=phase,description=description,active_run=str(run or campaign),
                   evaluation_folder=str(check) if check else None)
    from v2.pipeline import gate_next_stage,load_or_evaluate,development_cases,status
    from v2.train import train
    from v2.data import collect,prepare_manifest
    previous='egg_delivery' if target=='violet_city' else 'violet_city'
    prefix='candidate' if target=='violet_city' else 'violet_city'
    paths=[campaign/f'assessments/{prefix}_batch{i}/evaluation.json' for i in (1,2)]
    if target=='violet_city' and (campaign/'next_stage_gate.json').exists():
        gate=json.loads((campaign/'next_stage_gate.json').read_text())
        if gate.get('assessments'):paths=[Path(p) for p in gate['assessments']]
    if not all(p.exists() for p in paths):raise RuntimeError('Next goal remains locked: two complete prerequisite assessments are required')
    assessments=[json.loads(p.read_text()) for p in paths]
    if not gate_next_stage(assessments,previous):raise RuntimeError('Next goal remains locked: prerequisite success gate did not pass')
    selected=json.loads((campaign/'selection_frozen.json').read_text());early=Path(selected['model'])
    parent=early if target=='violet_city' else campaign/'stages/violet_city/model.zip'
    # Assessment states never enter training. Use only separately recorded
    # development successes to prepare the next stage.
    successes=[]
    development_paths=list(campaign.rglob('evaluation.json'))
    if (campaign/'development_sources.json').exists():
        development_paths += [Path(p) for p in json.loads((campaign/'development_sources.json').read_text())]
    for path in development_paths:
        data=json.loads(path.read_text())
        if data.get('label') in ('development','development_repeat') and data.get('target')==previous:
            successes += [g for g in data['games'] if g['success'] and g.get('reached_state')]
    if not successes:raise RuntimeError('No development-only learner states available for next-goal curriculum')
    states=sorted({g['reached_state'] for g in successes})
    for g in successes:assert sha256(ROOT/'assets'/g['reached_state'])==g['reached_state_sha256']
    datafolder=campaign/f'data/{target}_teacher'
    if not (datafolder/'dataset.npz').exists():
        progress('preparing',f'Preparing {target.replace("_"," ")} lessons from development-only learner states.',datafolder)
        collect(datafolder,seeds=list(range(21000 if target=='violet_city' else 22000,21008 if target=='violet_city' else 22008)),
                start_states=states,target=target,perturb=.04,horizon=12000)
    folder=campaign/f'stages/{target}';folder.mkdir(parents=True,exist_ok=True)
    base=json.loads(early.with_name('config.json').read_text())
    if target=='first_badge':base=json.loads((campaign/'stages/violet_city/config.json').read_text())
    config={**base,'target':target,'curriculum':[],'start_states':states,'parent_model':str(parent),
            'datasets':base['datasets']+[str(datafolder/'dataset.npz')], 'duration_seconds':seconds,
            'episode_steps':NEXT_STAGES[target]['episode_steps'],'early_guide_reward':0,
            'terminate_on_story_event':None,'imitation_updates':1600,'rehearsal_updates':24,
            'rehearsal_focus_map':None,
            'reason':f'Two independent prerequisite assessments passed. Practice {target}; retain earlier demonstrations. No terminal-on-egg setting.'}
    write_json(folder/'config.json',config)
    if not (folder/'training_result.json').exists():
        progress('loading',f'Training the {target.replace("_"," ")} objective.',folder)
        train(folder)
    if stop_requested(folder):return
    returning=Path(selected.get('return_model',str(ROOT/'best_agent/return_policy.zip')))
    progress('evaluating',f'Checking full-route {target.replace("_"," ")} gameplay.',folder,folder/f'{target}_development')
    dev=load_or_evaluate(folder/f'{target}_development',early,returning,
             cases=development_cases(8 if target=='violet_city' else 9),horizon=config['episode_steps'],target=target,
             label='development',after_delivery_model=folder/'model.zip',battle_model=battle_model)
    notes(folder,'The new objective was trained after the prerequisite gate. Further promotion still requires fresh full-route assessments; development success alone never qualifies.')
    if not all(g['rate']>=.75 for g in dev['quality']['groups'].values()):return
    manifest_name=campaign.name+'_'+target
    prepare_manifest(manifest_name,seed_base=50000 if target=='violet_city' else 70000,campaign=campaign)
    results=[]
    for batch in range(2):
        progress('evaluating',f'Assessing {target.replace("_"," ")}, cohort {batch+1}/2.',folder,campaign/f'assessments/{target}_batch{batch+1}')
        result=load_or_evaluate(campaign/f'assessments/{target}_batch{batch+1}',early,returning,batch=batch,
                  horizon=config['episode_steps'],target=target,label='heldout',after_delivery_model=folder/'model.zip',manifest_file=campaign/f'{manifest_name}_manifest.json',battle_model=battle_model)
        results.append(result)
        if not result['quality']['passed']:break
    if target=='violet_city' and gate_next_stage(results,'violet_city'):advance('first_badge',seconds=seconds,campaign=campaign,battle_model=battle_model)

if __name__=='__main__':
    import multiprocessing;multiprocessing.freeze_support()
    p=argparse.ArgumentParser();p.add_argument('target',choices=list(NEXT_STAGES));p.add_argument('--seconds',type=int,default=1200);a=p.parse_args()
    from v2.locking import ExperimentLock
    with ExperimentLock():advance(a.target,a.seconds)
