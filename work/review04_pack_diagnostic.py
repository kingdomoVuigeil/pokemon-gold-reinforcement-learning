"""One exclusive matched-state replay; not a fresh canonical success test."""
import argparse
from collections import Counter
from pathlib import Path
from datetime import datetime, timezone
import hashlib
from policy_lab.common import ROOT, HOME, read_json, write_json
from policy_lab.control import snapshot as fleet_snapshot
from policy_lab.worker import TrialVideo
from policy_lab.policies import SearchPolicy, search_battle_info
from policy_lab.objectives import _read_state
from policy_lab.navigation import event_set
from policy_lab.surf_acquisition import screen_lines, SurfAcquisition
from policy_lab.league_recovery import inventory
from v2.locking import ExperimentLock
from v3.combat import CombatGoldEnv

def main():
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=['control','candidate','candidate_v2','candidate_cursor','wild_control','wild_candidate','wild_probe','wild_candidate_v3']);args=parser.parse_args()
    report=HOME/'windows/20261105_093428_seven_hours/reviews/20261105_133428_review04'
    evidence=read_json(report/'evidence_index.json')
    wild=args.mode.startswith('wild_')
    original=next(r for r in evidence['rows'] if r['lane']==('battle' if wild else 'hybrid') and r['generation']==(2 if wild else 3) and r['run']==(3 if wild else 1))
    trial=read_json(original['evaluation']);state=Path(trial['end_state']);source_sha=hashlib.sha256(state.read_bytes()).hexdigest()
    assert source_sha==trial['end_state_sha256']
    fleet=fleet_snapshot();assert fleet['active_workers']==0 and fleet['alive_workers']==0 and not fleet['active']
    folder=report/'diagnostics'/args.mode;folder.mkdir(parents=True,exist_ok=False)
    source_hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'policy_lab').glob('*.py')}
    policy_class=SearchPolicy;observe_battle=search_battle_info
    if args.mode=='wild_control':
        import importlib.util
        archived=report/'source_snapshot/policies.py'
        spec=importlib.util.spec_from_file_location('review04_original_policies',archived)
        original_module=importlib.util.module_from_spec(spec);spec.loader.exec_module(original_module)
        policy_class=original_module.SearchPolicy;observe_battle=original_module.search_battle_info
        source_hashes['policy_lab/policies.py']=hashlib.sha256(archived.read_bytes()).hexdigest()
    write_json(folder/'source_hashes.json',source_hashes)
    budget=8 if args.mode=='wild_probe' else 2048
    note=f'''REVIEW4 PREPARED EARNED-STATE PACK CLEANUP {args.mode.upper()}
Source: {state}; SHA256={source_sha}; seed={trial['seed']}; cap={budget}actions.
The old canonical run hit81920actions while alive in a Lance item menu. This replay uses that exact saved game state, unchanged family parameters and seed. Python helper/controller state is initialized fresh in BOTH arms; this tests fallback escape from the actual orphaned menu, not a recreation of its earlier cure bookkeeping. Control is original archived runtime; candidate differs only in narrow graphic-Pack detection. Exact source manifest retained.
No game RAM, HP, inventory, RNG or progress changes. Ordinary buttons only. Stop at one actual battle loss, Hall induction or cap. Both modes use identical2048action cap. Any win here is prepared diagnostic success, never canonical full-game proof. All previous checkpoints and videos retained.\n'''
    if wild:
        note=f'REVIEW4 PREPARED WILD MENU COMPARISON {args.mode}. Exact source{state},SHA{source_sha},seed{trial["seed"]},{budget}actions. Old source archived versus narrow Pack/redraw/cursor candidate, later trap probe or explicitly documented trap candidate. No RAM/resource/RNG edits. Stops at actual wild-battle end, loss or cap; not canonical full-game success. Python helper state initialized in both modes.\n'
    (folder/'notes.txt').write_text(note,encoding='utf-8')
    def observe(env,policy):
        info=observe_battle(env);rows=screen_lines(env);raw=_read_state(env)
        return dict(action=env.steps,map=env.state['map_name'],battle=env.state['battle'],lead_hp=env.state['hp'],
                    enemy_species=env.read('wEnemyMonSpecies'),enemy_hp=int.from_bytes(bytes(env.read('wEnemyMonHP',2)),'big'),
                    own_pp=env.read('wBattleMonPP',4),status=env.read('wBattleMonStatus'),inventory=inventory(env),
                    main=info['main'],moves=info['moves'],bag=info['bag'],party=info['party'],x=info['x'],y=info['y'],
                    cursor=env.read('wMenuCursorPosition'),battle_cursor=env.read('wBattleMenuCursorPosition'),
                    tilemap=env.read('wTilemap',360),last_action=policy.last_action,
                    wrap_turns=env.read('wPlayerWrapCount'),enemy_substatus5=env.read('wEnemySubStatus5'),battle_type=env.read('wBattleType'),
                    graphic_pack=SurfAcquisition._pack_visible(env,rows),submenu=SurfAcquisition._submenu(rows),
                    screen_rows=rows,hall_count=raw['hall_count'],hall_status=raw['hall_status'],
                    status_helper=policy.lance_status_cure.telemetry(),hp_helper=policy.lance_battle_healing.telemetry())
    with ExperimentLock():
        env=CombatGoldEnv(dict(start_states=[str(state)],episode_steps=budget+1,target='hall_of_fame'),evaluation=True)
        video=TrialVideo(folder,'REVIEW4 PACK | prepared replay | '+args.mode.upper())
        try:
            obs,_=env.reset(seed=trial['seed']);policy=policy_class(trial['lane'],dict(trial['params']),None,trial['seed'])
            initial=env.metrics();initial_raw=_read_state(env);first=observe(env,policy);trace=[first]
            actions=Counter();video.add(env,force=True);hall=False;first_main=first_progress=None
            for _ in range(budget):
                action=policy.action(env,obs);actions[action]+=1;obs,_,done,truncated,_=env.step(action);video.add(env)
                now=observe(env,policy);raw=_read_state(env)
                if now['main'] and first_main is None:first_main=env.steps;video.add(env,force=True)
                if first_progress is None and (now['enemy_hp']!=first['enemy_hp'] or now['own_pp']!=first['own_pp']):
                    first_progress=env.steps;video.add(env,force=True)
                if env.steps<=32 or env.steps%32==0:trace.append(now)
                hall=bool(raw['hall_count']>initial_raw['hall_count'] and raw['hall_status'] and env.state['map_name']=='HALL_OF_FAME')
                if hall or env.metrics()['battles_lost'] or (wild and not env.state['battle']) or done or truncated:break
            video.add(env,force=True);media=video.close()
            with (folder/'end.state').open('wb') as handle:env.pyboy.save_state(handle)
            result=dict(mode=args.mode,source=str(state),source_sha256=source_sha,seed=trial['seed'],params=trial['params'],budget=budget,
                        initial=initial,initial_snapshot=first,final_snapshot=observe(env,policy),**env.metrics(),**media,
                        first_main_action=first_main,first_combat_progress_action=first_progress,
                        lance_flag=event_set(env,'EVENT_BEAT_CHAMPION_LANCE'),advanced_hall_induction=hall,
                        canonical=False,full_game_success=False,source_hashes=source_hashes,policy_diagnostics=policy.telemetry(),completed_at=datetime.now(timezone.utc).isoformat())
            write_json(folder/'evaluation.json',result);write_json(folder/'trace.json',trace)
            outcome={k:result[k] for k in ['mode','steps','first_main_action','first_combat_progress_action','battles_lost','lance_flag','advanced_hall_induction']}
            with (folder/'notes.txt').open('a',encoding='utf-8') as handle:handle.write('\nObserved outcome: '+str(outcome)+'\n')
            print(outcome,flush=True)
        finally:env.close()

if __name__=='__main__':main()
