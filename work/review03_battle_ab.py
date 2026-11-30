"""Paired ordinary-button rival strategy trials; requires stopped fleet."""
import hashlib
import json
import time
import sys
from pathlib import Path
from policy_lab.common import HOME, read_json, write_json, append_event
from policy_lab.control import snapshot
from policy_lab.policies import SearchPolicy
from policy_lab.navigation import event_set
from policy_lab.worker import TrialVideo
from v2.locking import ExperimentLock
from v3.combat import CombatGoldEnv


def main():
    assert not snapshot().get('active'),'Fleet must be stopped'
    session=Path(read_json(HOME/'control.json')['session'])
    kind=sys.argv[1] if len(sys.argv)>1 else 'rival'
    assert kind in ('rival','whitney')
    out=HOME/'diagnostics'/(kind+'_tactics_'+time.strftime('%Y%m%d_%H%M%S'));out.mkdir()
    results=[]
    cases=(('hybrid',2),('battle',5),('exploration',1)) if kind=='rival' else (('hybrid',1),('exploration',1))
    def goal_met(env):return event_set(env,'EVENT_GOT_HM01_CUT') if kind=='rival' else env.state['badges']>=3
    with ExperimentLock():
        for case,(lane,run) in enumerate(cases,1):
            source=session/'lanes'/lane/'generation_0001'/f'run_{run:02d}'/'attempt_01'
            original=read_json(source/'evaluation.json');state=source/('milestones/badge_2.state' if kind=='rival' else 'end.state')
            for variant in ('normal','smokescreen'):
                folder=out/f'case{case}_{variant}';folder.mkdir()
                note=('EARNED BADGE2 SAVED-STATE DIAGNOSTIC, not a fresh-start or League win.\n'
                      'Paired same state, seed, policy family, parameters and8192-action cap; only targeted accuracy setup is disabled/enabled. '
                      'Goal is actual HM Cut after the Azalea rival/forest, recording all losses and actions. '
                      'Setup uses existing Smokescreen only against rival Croconaw while HP>60%, max2 accuracy drops/max3 PP uses. '
                      'All game actions ordinary buttons; no game-memory edits or neural retraining.\nSource: '+str(state)+'\n')
                if kind=='whitney':
                    note=note.replace('Goal is actual HM Cut after the Azalea rival/forest','Goal is the actual third badge after Whitney and her post-win dialogue').replace('rival Croconaw','Whitney Miltank').replace('EARNED BADGE2 SAVED-STATE','EARNED GOLDENROD SAVED-STATE')
                (folder/'notes.txt').write_text(note,encoding='utf-8')
                env=CombatGoldEnv(dict(start_states=[str(state)],episode_steps=8193,target='hall_of_fame',action_frames=24),evaluation=True)
                video=TrialVideo(folder,f'{kind.upper()} TACTICS {case} {variant} | earned save')
                try:
                    obs,_=env.reset(seed=original['seed']);initial=env.metrics();assert not goal_met(env)
                    policy=SearchPolicy(lane,dict(original['params']),None,original['seed'])
                    if variant=='normal':policy.battle_tactics.action=lambda env,info:None
                    video.add(env,force=True);last_battles=0;events=[]
                    for _ in range(8192):
                        action=policy.action(env,obs);obs,_,done,truncated,_=env.step(action);video.add(env)
                        if len(env.battle_records)!=last_battles:
                            last_battles=len(env.battle_records);events.append(dict(action=env.steps,map=env.state['map_name'],record=env.battle_records[-1]))
                            video.add(env,force=True)
                        if goal_met(env) or done or truncated:break
                    video.add(env,force=True);media=video.close()
                    with (folder/'end.state').open('wb') as f:env.pyboy.save_state(f)
                    result=dict(case=case,variant=variant,source_state=str(state),source_state_sha256=hashlib.sha256(state.read_bytes()).hexdigest(),
                                initial=initial,**env.metrics(),**media,cut_obtained=event_set(env,'EVENT_GOT_HM01_CUT'),
                                goal_achieved=goal_met(env),policy_actions=dict(policy.counts),tactics_pp_uses=getattr(policy.battle_tactics,'total_pp_uses',None),
                                battles=events,full_game_success=False,notes=str(folder/'notes.txt'))
                    write_json(folder/'evaluation.json',result)
                    with (folder/'notes.txt').open('a',encoding='utf-8') as f:f.write(json.dumps(result,indent=2))
                    results.append(result);print(json.dumps({k:result.get(k) for k in ('case','variant','steps','goal_achieved','badges','battles_lost','tactics_pp_uses')}),flush=True)
                finally:env.close()
    write_json(out/'comparison.json',results)
    append_event(HOME,'review3_'+kind+'_tactics_comparison',dict(folder=str(out),results=[{k:r.get(k) for k in ('case','variant','steps','goal_achieved','badges','battles_lost','tactics_pp_uses')} for r in results],limitation='Paired earned-state diagnostics; fresh validation still required.'))
    print('DIAGNOSTIC',out,flush=True)


if __name__=='__main__':main()
