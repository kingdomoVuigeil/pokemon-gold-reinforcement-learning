import json
from gold_env import ROOT
from v2.common import CAMPAIGN

def config_for(round_number,datasets,parent=None,seconds=600):
    entries=[]
    for dataset in datasets:
        entries.extend(json.loads(dataset.with_name('result.json').read_text())['curriculum'])
    def states(target,maps=None):
        return sorted({e['state'] for e in entries if e['target']==target and (maps is None or e['map'] in maps)})
    starter=['new_bark.state']+states('starter')
    lab=states('lab_exit')
    routes=states('egg_exit',{'NEW_BARK_TOWN','ROUTE_29','CHERRYGROVE_CITY','ROUTE_30'})
    house=states('egg_exit',{'MR_POKEMONS_HOUSE'})
    if not all((starter,lab,routes,house)):raise RuntimeError('Missing verified curriculum stage')
    curriculum=[dict(target='starter',states=starter),dict(target='starter',states=starter),
                dict(target='lab_exit',states=lab),dict(target='egg_exit',states=routes),
                dict(target='egg_exit',states=routes),dict(target='egg_exit',states=house),
                dict(target='egg_exit',states=['new_bark.state']),dict(target='egg_exit',states=['new_bark.state'])]
    return dict(version=2,context_schema='gold-v2-211-menu-pp-naming-history',n_envs=8,seed=18000+round_number,
                curriculum=curriculum,start_states=['new_bark.state'],target='egg_exit',
                episode_steps=8192,stuck_reset_steps=1024,exploration_reward=.005,map_reward=.3,
                story_reward=35,target_reward=40,xp_reward=0,battle_damage_reward=0,early_guide_reward=3,
                idle_penalty=.005,learning_rate=.00003,ent_coef=.003,duration_seconds=seconds,
                parent_model=str(parent or ROOT/'best_agent/early_policy.zip'),
                datasets=[str(d) for d in datasets],imitation_updates=1800 if round_number==1 else 1200,
                imitation_lr=.00015,rehearsal_updates=24,
                rationale='Retrain weak early policy; varied subtask practice, read-only context, full-network corrective imitation and continual rehearsal. Preserve return specialist.')

NEXT_STAGES={
    'violet_city':dict(target='violet_city',terminate_on_story_event=None,episode_steps=16384,
                       initial_state_requirement='A recorded learner state after EVENT_GAVE_MYSTERY_EGG_TO_ELM',
                       gate='Two disjoint 20-start assessments, >=90% egg deliveries in EACH action-selection mode'),
    'first_badge':dict(target='first_badge',terminate_on_story_event=None,episode_steps=32768,
                       initial_state_requirement='A recorded learner state in Violet City',
                       gate='Two disjoint 20-start assessments, >=90% Violet City arrivals in EACH mode'),
}
