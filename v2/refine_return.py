"""Correct a return-stage bottleneck diagnosed from canonical policy evidence."""
import json
from gold_env import ROOT
from v2.common import CAMPAIGN,notes,write_json,stop_requested,resume_run_directory

def refine_return(parent,number=1,seconds=600):
    from v2.data import collect
    from v2.train import train
    starts=['post_egg.state','return_lab.state']
    prior=CAMPAIGN/f'return_runs/{number:03d}_corrected_naming/model.zip'
    if prior.exists():
        # Continue the completed, explicitly diagnosed contextual return trial;
        # never initialize from the interrupted obsolete-data checkpoint.
        completed=json.loads(prior.with_name('training_result.json').read_text())
        if completed.get('new_steps',0)>=4096 and completed.get('seconds',0)>=480:
            parent=prior
            seconds=min(seconds,300)
    teacher=CAMPAIGN/'data/return_teacher_v2'
    if not (teacher/'dataset.npz').exists():
        collect(teacher,seeds=list(range(8000,8008)),start_states=starts,target='egg_delivery',horizon=6000,perturb=.04)
    evidence=json.loads((teacher/'result.json').read_text())
    if sum(e['metrics']['target_success'] for e in evidence['episodes'])<.75*len(evidence['episodes']):
        raise RuntimeError('Training teacher validation failed; preserve failed video and fix teacher before fitting its labels')
    correction=CAMPAIGN/f'data/return_dagger_v3_{number:03d}'
    if not (correction/'dataset.npz').exists():
        collect(correction,seeds=list(range(8200+number*20,8206+number*20)),start_states=starts,
                target='egg_delivery',learner=parent,beta=.5,horizon=4000,perturb=.02)
    if stop_requested(CAMPAIGN):return parent
    datasets=[teacher/'dataset.npz']+[p for pattern in ('return_dagger_v2_*/dataset.npz','return_dagger_v3_*/dataset.npz') for p in sorted((CAMPAIGN/'data').glob(pattern))]
    entries=json.loads((teacher/'result.json').read_text())['curriculum']
    lab=[e['state'] for e in entries if e['map']=='ELMS_LAB']
    general=[e['state'] for e in entries if e['map']!='ELMS_LAB']
    base=CAMPAIGN/f'return_runs/{number:03d}_context211'
    folder,parent=resume_run_directory(base,seconds,parent)
    config=dict(version=2,context_schema='gold-v2-211-menu-pp-naming-history',n_envs=8,seed=24000+number,
        target='egg_delivery',start_states=['post_egg.state']*4+['return_lab.state'],
        curriculum=[dict(target='egg_delivery',states=['post_egg.state'])]*4+
                   [dict(target='egg_delivery',states=general or ['post_egg.state'])]*2+
                   [dict(target='egg_delivery',states=lab or ['return_lab.state'])]*2,
        episode_steps=8192,stuck_reset_steps=1024,exploration_reward=.005,map_reward=.3,story_reward=35,
        target_reward=40,xp_reward=0,battle_damage_reward=0,early_guide_reward=0,return_guide_version=2,return_home_reward=5,
        idle_penalty=.005,learning_rate=.00003,ent_coef=.003,duration_seconds=seconds,parent_model=str(parent),
        datasets=[str(p) for p in datasets],imitation_updates=1800,imitation_lr=.00015,rehearsal_updates=32,
        rationale='3/4 deterministic and4/4 sampled development successes, with one START-only keyboard loop. Balance naming A/START labels separately from ordinary dialogue; reserve25% rehearsal for this UI mode and add explicit previous-START/A features. Keep all original and previous contextual checkpoints.')
    if (folder/'config.json').exists():
        existing=json.loads((folder/'config.json').read_text())
        if existing['datasets']!=config['datasets'] or existing['parent_model']!=config['parent_model']:
            raise RuntimeError('Refusing to resume a return run with different parent/data; use a new run directory')
    if not (folder/'config.json').exists():write_json(folder/'config.json',config)
    if not (folder/'training_result.json').exists():train(folder)
    return folder/'model.zip'
