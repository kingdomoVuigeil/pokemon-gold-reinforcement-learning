"""Equal-budget saved-state recovery diagnostic; fleet must be stopped."""
import json
import time
from pathlib import Path
from policy_lab.common import HOME, read_json, write_json, append_event
from policy_lab.control import snapshot
from policy_lab.policies import SearchPolicy
from policy_lab.worker import TrialVideo
from v2.locking import ExperimentLock
from v3.combat import CombatGoldEnv


def main():
    if snapshot().get('active'):
        raise RuntimeError('Stop the five-worker fleet first')
    source = HOME/'sessions/20261105_003813_12a9d3/lanes/temperature/generation_0002/run_02/attempt_01'
    state = source/'milestones/violet_city.state'
    params = read_json(source/'evaluation.json')['params']
    folder = HOME/'diagnostics'/('violet_recovery_'+time.strftime('%Y%m%d_%H%M%S'))
    folder.mkdir(parents=True)
    results=[]
    with ExperimentLock():
        for variant in ('disabled', 'enabled'):
            out=folder/variant;out.mkdir()
            note=('EARNED VIOLET SAVE DIAGNOSTIC, not a canonical fresh-start run.\n'
                  'Same saved level9 Cyndaquil arrival, temperature-family guided policy, seed, and8192-action cap. '
                  'Only the new ordinary-button gym-loss recovery is disabled/enabled. Stop at actual badge1. '
                  'Two observed Violet trainer losses trigger Route31 practice to level12 or Ember; existing battle/healing take priority. '
                  'No game-memory edits; frozen neural weights.\nSource: '+str(state)+'\n')
            (out/'notes.txt').write_text(note,encoding='utf-8')
            env=CombatGoldEnv(dict(start_states=[str(state)],episode_steps=8193,target='hall_of_fame',action_frames=24),evaluation=True)
            video=TrialVideo(out,'VIOLET RECOVERY '+variant+' | earned save, not fresh')
            try:
                obs,_=env.reset(seed=4110406);initial=env.metrics()
                policy=SearchPolicy('temperature',dict(params),None,4110406)
                if variant=='disabled':
                    policy.gym_recovery.recovery_action=lambda env:None
                milestones=[];last=None;video.add(env,force=True)
                for _ in range(8192):
                    action=policy.action(env,obs);obs,_,done,truncated,_=env.step(action);video.add(env)
                    s=env.state
                    key=(s['map_name'],s['levels'][0],s['badges'],policy.gym_recovery.activations)
                    if key!=last:
                        last=key
                        milestones.append(dict(action=env.steps,map=s['map_name'],level=s['levels'][0],badges=s['badges'],
                                               recovery_activations=policy.gym_recovery.activations,moves=env.read('wPartyMon1Moves',4)))
                        video.add(env,force=True)
                    if s['badges']>0 or done or truncated:break
                video.add(env,force=True);media=video.close()
                with (out/'end.state').open('wb') as f:env.pyboy.save_state(f)
                result=dict(variant=variant,initial=initial,**env.metrics(),**media,
                            milestones=milestones,policy_actions=dict(policy.counts),
                            recovery_losses=policy.gym_recovery.gym_losses,
                            recovery_activations=policy.gym_recovery.activations,
                            recovery_phase=policy.gym_recovery.phase,
                            badge_gained=env.state['badges']>0,full_game_success=False,
                            notes=str(out/'notes.txt'),source_state=str(state))
                write_json(out/'evaluation.json',result)
                with (out/'notes.txt').open('a',encoding='utf-8') as f:f.write(json.dumps(result,indent=2))
                results.append(result)
                print(json.dumps({k:result.get(k) for k in ('variant','steps','map','max_level','badges','battles_lost','recovery_activations','recovery_phase')}),flush=True)
            finally:env.close()
    write_json(folder/'comparison.json',results)
    append_event(HOME,'hourly_review2_violet_recovery',dict(folder=str(folder),results=[{k:r.get(k) for k in ('variant','steps','badges','battles_lost','recovery_activations')} for r in results],limitation='Earned saved-state diagnostic; not fresh-start or League completion.'))
    print('DIAGNOSTIC',folder,flush=True)


if __name__=='__main__':main()
