from pathlib import Path
import json,time,sys
from policy_lab.common import HOME,write_json,append_event
from policy_lab.worker import TrialVideo
from policy_lab.policies import SearchPolicy,BASE_PARAMS,resource_battle_action,search_battle_info
from v3.combat import CombatGoldEnv,move_table
from policy_lab.lead_strength_teaching import LeadStrengthTeaching
from v2.locking import ExperimentLock
source=HOME/'sessions/20261105_044523_a8fae4/lanes'/((sys.argv[1] if len(sys.argv)>1 else 'temperature')+'/generation_0001/run_02/attempt_01/end.state')
seed=int(sys.argv[2]) if len(sys.argv)>2 else 99201
root=HOME/'diagnostics'/('chuck_strength_'+time.strftime('%Y%m%d_%H%M%S'));root.mkdir()
with ExperimentLock():
 for variant in ['lead_strength']:
  p=root/variant;p.mkdir();note=f'Paired earned failed-Center replay, source {source}; variant{variant}. Ordinary buttons, read-only actual stats. Not fresh game/League. Seed{seed}, budget3072, stopactualStormBadge. Candidate teaches lead Strength70 through real menus, replacing only redundant Ember52 when stronger fire172/53 exists. Ordinary legacy combat otherwise unchanged; no stat-scoring adoption.\n';(p/'notes.txt').write_text(note)
  env=CombatGoldEnv(dict(start_states=[str(source)],episode_steps=3073,target='hall_of_fame'),evaluation=True);v=TrialVideo(p,'CHUCK DAMAGE '+variant+' | earned failed save')
  try:
   obs,_=env.reset(seed=seed);pol=SearchPolicy('temperature',{**BASE_PARAMS['temperature'],'guided_after_delivery':True},None,seed);helper=LeadStrengthTeaching();v.add(env,True);trace=[];initial=env.metrics();seen=set()
   for i in range(3072):
    button=helper.action(env, enabled=True)
    act=button if button is not None else pol.action(env,obs)
    if env.state['battle']==2 and env.state['map_name']=='CIANWOOD_GYM':
     b=search_battle_info(env);tab,_=move_table()
     stats={n:int.from_bytes(bytes(env.read(n,2)),'big') for n in ['wBattleMonAttack','wBattleMonSpclAtk','wEnemyMonDefense','wEnemyMonSpclDef']}
     scores=[power*effect*(stats['wBattleMonSpclAtk']/max(1,stats['wEnemyMonSpclDef']) if tab.get(move,tab[0])['type']>=20 else stats['wBattleMonAttack']/max(1,stats['wEnemyMonDefense'])) for move,power,effect in zip(b['ids'],b['power'],b['effect'])]
     if variant=='never_stat_estimate':
      b['power']=scores;b['effect']=[1]*4;act=resource_battle_action(b,2,pol.last_action or 4,0,0)
     key=(env.read('wEnemyMonSpecies'),tuple(b['pp']))
     if b['moves'] and key not in seen:
      seen.add(key);trace.append(dict(action=env.steps,enemy=key[0],move_ids=b['ids'],pp=b['pp'],scores=scores,stats=stats,button=act,hp=b['hp'],enemyhp=b['enemy_hp']))
    obs,_,d,t,_=env.step(act);v.add(env)
    if env.read('wJohtoBadges')&32 or d or t:break
   v.add(env,True);media=v.close()
   with (p/'end.state').open('wb') as f:env.pyboy.save_state(f)
   e=dict(initial=initial,**env.metrics(),**media,variant=variant,move_trace=trace,badge_mask=env.read('wJohtoBadges'),species=env.read('wPartySpecies',6),party_moves=[env.read(f'wPartyMon{j+1}Moves',4) for j in range(env.state['party'])],helper_phase=helper.phase,helper_failure=helper.failure,full_game_success=False);write_json(p/'evaluation.json',e)
   with(p/'notes.txt').open('a')as f:f.write(json.dumps(e,indent=2))
   print(variant,{k:e[k] for k in ['steps','badges','battles_lost','battles_won','badge_mask']},trace[:4],flush=True)
  finally:env.close()
print(root)



