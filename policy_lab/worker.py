"""A fresh five-game local policy-search worker; not an LLM or PPO trainer."""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import traceback
import numpy as np
import torch
from PIL import Image, ImageDraw
import imageio_ffmpeg
from policy_lab.common import (ROOT,read_json,write_json,append_event,generation_dir,
    stop_requested,read_journal,read_summaries,process_identity,FileLock)
from policy_lab.policies import LANES,LABELS,PolicyBundle,SearchPolicy,choose_params
from policy_lab.objectives import ObjectiveTracker,STORY_MILESTONES,rank_result
from v3.combat import CombatGoldEnv


def sha256(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def text_note(path,text):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    with Path(path).open('a',encoding='utf-8') as f:f.write(text+'\n\n')


def policy_diagnostics(policy):
    """Optional helper evidence must never prevent saving the actual rollout."""
    getter=getattr(policy,'telemetry',None)
    if not callable(getter):return {}
    try:
        result=getter()
        if not isinstance(result,dict):raise TypeError('Policy telemetry must be a JSON object')
        json.dumps(result,allow_nan=False)
        return result
    except Exception:
        return {'telemetry_error':traceback.format_exc()}

def atomic_frame(path,frame):
    path=Path(path);tmp=path.with_name(path.name+f'.{os.getpid()}.tmp')
    frame.save(tmp,format='PNG')
    for _ in range(20):
        try:os.replace(tmp,path);return
        except PermissionError:time.sleep(.025)
    os.replace(tmp,path)


def save_milestone_checkpoints(folder,env,video,objective,recorded):
    """Retain each actually observed milestone once, including learned/used Surf."""
    keys=[]
    if objective.get('violet_reached'):keys.append('violet_city')
    keys.extend('story_'+name for name in objective.get('story_milestones',[])
                if name in STORY_MILESTONES)
    if objective.get('johto_badges'):keys.append('badge_'+str(objective['johto_badges']))
    if objective.get('elite_four_defeated'):keys.append('league_'+str(objective['elite_four_defeated']))
    if objective.get('hall_of_fame'):keys.append('hall_of_fame')
    saved_proofs=[]
    for key in keys:
        if key in recorded:continue
        mf=Path(folder)/'milestones';mf.mkdir(exist_ok=True)
        saved=mf/(key+'.state')
        with saved.open('wb') as handle:env.pyboy.save_state(handle)
        video.add(env,force=True);video.last.save(mf/(key+'.png'))
        proof=dict(milestone=key,objective=objective,state=str(saved),sha256=sha256(saved),
                   frame=str(mf/(key+'.png')),kind='adaptive_search_development')
        write_json(mf/(key+'.json'),proof)
        recorded.add(key);saved_proofs.append(proof)
    return saved_proofs


class TrialVideo:
    def __init__(self,folder,label):
        self.folder=Path(folder);self.path=self.folder/'rollout.mp4'
        if self.path.exists():raise FileExistsError(self.path)
        self.label=label;self.count=0;self.frame_paths=[];self.last=None
        self.writer=imageio_ffmpeg.write_frames(str(self.path),(320,336),fps=15,codec='libx264',
            pix_fmt_out='yuv420p',output_params=['-preset','veryfast','-threads','1','-movflags','+faststart'])
        self.writer.send(None)
    def add(self,env,force=False):
        if env.steps%4 and not force:return
        frame=Image.new('RGB',(320,336),'#101b2b')
        frame.paste(env.pyboy.screen.image.resize((320,288),Image.Resampling.NEAREST),(0,48))
        d=ImageDraw.Draw(frame);d.text((4,2),self.label[:51],fill='white')
        d.text((4,17),f'Action {env.steps} | badges {env.state["badges"]} | {env.state["map_name"][:19]}',fill='white')
        d.text((4,32),'Actual buttons | 24x speed | no audio',fill='#b6c7db')
        self.writer.send(np.asarray(frame));self.count+=1;self.last=frame
        if self.count==1 or force or env.steps%2048==0:
            path=self.folder/f'frame_{env.steps:07d}.png';frame.save(path);self.frame_paths.append(str(path))
    def close(self):
        self.writer.close()
        reader=imageio_ffmpeg.read_frames(str(self.path));meta=next(reader)
        decoded=sum(1 for _ in reader)
        if not decoded or decoded!=self.count:raise RuntimeError('MP4 decode/frame-count check failed')
        self.last.save(self.folder/'last_frame.png')
        return dict(video=str(self.path),video_frames=decoded,video_seconds=meta['duration'],
                    representative_frames=list(dict.fromkeys(self.frame_paths)),video_verified=True,
                    visual_review='Representative frames saved; automated decode is not human visual review.')


def horizon_for(config,generation,session=None):
    if config.get('purpose')=='control_test':return int(config.get('horizon',128))
    if session is None:return int(config.get('horizon',8192))
    session=Path(session);folder=session/'generation_budgets';path=folder/f'{generation:04d}.json'
    with FileLock(folder/'budget.lock'):
        prior=read_json(path)
        if prior:return int(prior['horizon'])
        override=config.get('shared_horizon_actions')
        if 'shared_horizon_actions' in config and (type(override) is not int or not 8192<=override<=262144):
            raise ValueError('Frozen shared_horizon_actions must be an integer from 8192 to 262144')
        summaries=[s for s in read_summaries(session) if s.get('generation',0)<generation]
        runs=[r for s in summaries for r in s.get('runs',[]) if r.get('completed')]
        badges=max([r.get('johto_badges',r.get('badges',0)) for r in runs] or [0])
        violet=any(r.get('violet_reached') for r in runs)
        strong_egg=any(sum(bool(r.get('egg_delivered')) for r in s.get('runs',[]))>=4 for s in summaries)
        # Measured seven-badge arrivals take 35-40k actions. The former 5-badge
        # jump spent most of 131k actions at the scripted frontier, preventing
        # five-game batches from finishing between reviews. Keep 65k through
        # the Radio Tower stage; retain the existing later League allowance.
        # Existing per-generation budgets and earlier session maxima stay frozen.
        target=262144 if badges>=8 else 65536 if badges>=2 else 32768 if badges>=1 else 16384 if violet or strong_egg else 8192
        # An explicit active-window choice is frozen in the session config by
        # control. It changes only the new shared budget, never baseline actions
        # or a previously frozen generation. The worker never rereads the window.
        if override is not None:target=override
        previous=max([read_json(p).get('horizon',0) for p in folder.glob('*.json')] or [0])
        horizon=max(int(config.get('horizon',8192)),previous,target)
        write_json(path,dict(generation=generation,horizon=horizon,max_johto_badges=badges,
            violet_reached=violet,strong_egg_batch=strong_egg,previous_batches=len(summaries),
            shared_horizon_actions=override,
            reason=(f'Explicit frozen review-window target {override} actions shared by all five lanes. '+config.get('shared_horizon_reason','')+' Existing generation budgets and larger previous maxima are preserved.' if override is not None else 'Shared budget frozen once for all five lanes. Measured seven-badge/Radio Tower development uses 65536 actions; eight prior badges unlock the existing League allowance. No reward-based increase or reduction of already-frozen budgets.'),created=time.time()))
        return horizon


def _status(session,folder,lane,generation,run,completed,env,tracker,started,params,phase='playing',**extra):
    result=dict(phase=phase,lane=lane,generation=generation,run=run,completed_runs=completed,
        total_runs=5,pid=os.getpid(),process_identity=process_identity(os.getpid()),updated=time.time(),
        actions=env.steps if env else 0,steps=env.steps if env else 0,run_index=run,seconds=time.monotonic()-started,params=params,
        policy_label=LABELS[lane],**extra)
    if env:
        result.update(map=env.state['map_name'],badges=env.state['badges'],party=env.state['party'],
                      hp=sum(env.state['hp']),max_hp=sum(env.state['max_hp']))
    if tracker:result.update(objective=tracker.result(),metrics=tracker.result())
    if (folder.parent/'live_frame.png').exists():result['live_frame_path']=str(folder.parent/'live_frame.png')
    write_json(folder/'status.json',result);write_json(folder.parent/'status.json',result)
    return result


def run_trial(session,folder,*,lane,generation,run,completed,seed,horizon,params,bundle,frozen,rationale):
    """One uninterrupted fresh-start trial; budget exhaustion is an honest failure."""
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=False)
    generation_folder=folder.parent.parent
    notes_path=folder/'notes.txt'
    text_note(notes_path,f'POLICY SEARCH / DEVELOPMENT TRIAL — {LABELS[lane]}\n'
        f'Lane {lane}; generation {generation}; game {run}/5; seed {seed}; horizon {horizon} actions.\n'
        'Start: canonical assets/new_bark.state after introductory dialogue, zero Pokemon and badges.\n'
        'Frozen neural weights; adaptive policy parameters only. No neural-weight training in this search.\n'
        'Every move uses ordinary buttons. Hybrid labels include scripted navigation/combat. Trainer RUN confirmation is guarded in all lanes.\n'
        'Success requires verified Elite Four, Lance and Hall of Fame events, never shaped reward. A horizon-limited game is partial progress, not a completed story.\n'
        'Changes/rationale:\n'+'\n'.join('- '+s for s in rationale)+'\nParameters:\n'+json.dumps(params,indent=2))
    provenance=dict(lane=lane,generation=generation,run=run,seed=seed,horizon=horizon,params=params,
        policy_label=LABELS[lane],models=frozen['models'],start_sha256=frozen['start_sha256'],
        source_hashes=frozen['source_hashes'],goal=frozen['goal'],evaluation_kind='adaptive_search_development')
    write_json(folder/'frozen_inputs.json',provenance)
    env=None;video=None;tracker=None;error=None;stopped=False;finished=False
    started=time.monotonic();actions=Counter();policy=None;milestone_files=[];recorded_milestones=set()
    try:
        env=CombatGoldEnv({'start_states':['new_bark.state'],'episode_steps':horizon+1,
                          'target':'hall_of_fame','action_frames':24},evaluation=True)
        obs,_=env.reset(seed=seed)
        # Record the actual reset screen even if start validation rejects it.
        video=TrialVideo(folder,f'{lane} gen {generation} game {run} | '+('HYBRID' if lane in ('battle','hybrid','exploration') or params.get('guided_after_delivery') else 'NEURAL + guard'))
        video.add(env,force=True)
        tracker=ObjectiveTracker(env,goal=frozen['goal'],strict_start=True)
        policy=SearchPolicy(lane,params,bundle,seed)
        for step in range(horizon):
            if step%64==0 and stop_requested(session):stopped=True;break
            action=policy.action(env,obs);actions[action]+=1
            obs,_,done,truncated,_=env.step(action)
            objective=tracker.update(env)
            video.add(env)
            # Preserve actual intermediate achievements for inspection and
            # future development curricula, even if this run later gets stuck.
            milestone_files.extend(save_milestone_checkpoints(
                folder,env,video,objective,recorded_milestones))
            if step%128==0:
                _status(session,generation_folder,lane,generation,run,completed,env,tracker,started,params,horizon=horizon,policy_diagnostics=policy_diagnostics(policy))
                atomic_frame(generation_folder/'live_frame.png',video.last)
                atomic_frame(generation_folder.parent/'live_frame.png',video.last)
            if done or truncated:raise RuntimeError('Environment terminated before the explicit evaluation horizon')
            if objective['success']:finished=True;break
        else:finished=True
    except Exception:
        error=traceback.format_exc()
    finally:
        # A Stop/crash is an interrupted attempt, preserved and excluded from five.
        result=dict(**provenance,phase='complete' if finished and not error else 'stopped' if stopped else 'error',
            completed=bool(finished and not error),success=False,stopped=stopped,wall_seconds=time.monotonic()-started,
            notes=str(notes_path),evaluation=str(folder/'evaluation.json'),action_counts=dict(actions),
            policy_actions=dict(policy.counts) if policy else {},milestone_checkpoints=milestone_files)
        result['policy_diagnostics']=policy_diagnostics(policy)
        if env:
            result.update(env.metrics())
            if tracker:result.update(tracker.result())
            result['success']=bool(result['completed'] and result.get('success'))
            result['termination_reason']='verified_goal' if result['success'] else 'horizon' if result['completed'] else 'stop_requested' if stopped else 'exception'
            result['rank']=list(rank_result(result))
            state_path=folder/'end.state'
            with state_path.open('wb') as handle:env.pyboy.save_state(handle)
            result.update(end_state=str(state_path),end_state_sha256=sha256(state_path))
        if video:
            try:
                video.add(env,force=True);result.update(video.close())
            except Exception:
                error=(error or '')+'\nVideo finalization failed:\n'+traceback.format_exc()
                result.update(phase='error',completed=False,success=False,video_verified=False)
        if error:result['error']=error
        write_json(folder/'evaluation.json',result)
        text_note(notes_path,'RESULT\n'+json.dumps({k:v for k,v in result.items() if k!='battle_records'},indent=2))
        if env:env.close()
    append_event(session,'trial_finished',dict(lane=lane,generation=generation,run=run,
        completed=result['completed'],success=result['success'],badges=result.get('badges',0),
        elite_four_defeated=result.get('elite_four_defeated',0),egg_delivered=result.get('egg_delivered',False),
        violet_reached=result.get('violet_reached',False),steps=result.get('steps',0),
        battles_won=result.get('battles_won',0),unnecessary_flees=result.get('unnecessary_flees',0),
        termination_reason=result.get('termination_reason'),video=result.get('video'),notes=str(notes_path),
        evaluation=str(folder/'evaluation.json'),error=error))
    if error:raise RuntimeError(error)
    return result


def completed_trial(run_folder):
    for path in sorted(Path(run_folder).glob('attempt_*/evaluation.json')):
        r=read_json(path)
        if r.get('completed') and r.get('phase')=='complete' and r.get('video_verified'):
            if not Path(r['video']).is_file() or not Path(r['notes']).is_file():
                raise RuntimeError('Completed evaluation artifact missing; refusing to count it')
            return r
    return None


def aggregate_results(runs):
    """Five-game reliability first, then median objective rank, no shaped reward."""
    if len(runs)!=5 or not all(r.get('completed') for r in runs):raise ValueError('Exactly five completed games required')
    ranked=sorted(tuple(rank_result(r)) for r in runs)
    completed=[r['completion_frames'] for r in runs if r.get('success') and r.get('completion_frames') is not None]
    # Choose an actual middle game's lexicographic rank; never synthesize a
    # badge/story vector from different games. Real completions compare speed.
    return [len(completed),-float(np.median(completed)) if completed else 0]+list(ranked[2])


def generation(session,lane,number):
    session=Path(session).resolve();folder=generation_dir(session,lane,number)
    if not session.is_relative_to(ROOT.resolve()):raise ValueError('Session must remain in Gold project')
    config=read_json(session/'config.json')
    if config.get('runs_per_generation',5)!=5:raise ValueError('Every generation requires five games')
    existing=read_json(folder/'generation_summary.json')
    if existing.get('completed'):return existing
    folder.mkdir(parents=True,exist_ok=True)
    # Read shared journal on EVERY process start, including retries. Exact read
    # is preserved, so successor inheritance is auditable instead of asserted.
    journal=read_journal(session);summaries=read_summaries(session)
    context_path=folder/f'journal_read_{os.getpid()}_{time.time_ns()}.txt'
    context_path.write_text(journal,encoding='utf-8')
    base_seed=int(config.get('base_seed',410000));horizon=horizon_for(config,number,session)
    frozen_path=folder/'policy.json';frozen=read_json(frozen_path)
    if not frozen:
        params,rationale,sources=choose_params(lane,number,summaries,base_seed)
        selected=config.get('selected_models',{})
        models={}
        for role,value in selected.items():
            if not value:continue
            path=Path(value['path'] if isinstance(value,dict) else value).resolve()
            if not path.is_relative_to(ROOT.resolve()) or not path.is_file():raise ValueError('Invalid frozen model path')
            models[role]=dict(path=str(path),sha256=sha256(path))
        if not all(k in models for k in ('early','return','battle')):raise ValueError('Frozen early/return/battle models required')
        if 'later' in models:
            rationale.append('Optional later-stage candidate is ignored by the fixed baseline.' if lane=='baseline' else config.get('later_model_note','After delivery, try an experimental later-stage candidate. This is not the selected reference and full-game capability remains unproven.'))
        source_dir=folder/'source';source_dir.mkdir(exist_ok=True)
        sources_code={}
        dependency_paths=[ROOT/name for name in ('gold_env.py','experiment.py','navigation.py')]
        dependency_paths+=list((ROOT/'v2').glob('*.py'))+list((ROOT/'v3').glob('*.py'))
        dependency_paths+=[p for p in (ROOT/'policy_lab').glob('*.py') if not p.name.startswith('verify_')]
        for p in dependency_paths:
            relative=p.relative_to(ROOT);destination=source_dir/relative;destination.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(p,destination);sources_code[str(relative)]=sha256(p)
        frozen=dict(lane=lane,generation=number,params=params,rationale=rationale,inherited_from=sources,
            models=models,start_sha256=sha256(ROOT/'assets/new_bark.state'),source_hashes=sources_code,
            horizon=horizon,base_seed=base_seed,goal=config.get('goal','hall_of_fame'),created=time.time())
        write_json(frozen_path,frozen)
        text_note(folder/'notes.txt','NEW WORKER GENERATION\n'+json.dumps(frozen,indent=2))
    else:
        params=frozen['params'];rationale=frozen['rationale'];horizon=frozen['horizon']
        # A retry must not mix changed worker source or model weights into one batch.
        for name,digest in frozen['source_hashes'].items():
            if sha256(ROOT/name)!=digest:raise RuntimeError('Worker source changed during incomplete generation; start a new session')
    for model in frozen['models'].values():
        if sha256(model['path'])!=model['sha256']:raise RuntimeError('Frozen model hash changed')
    if sha256(ROOT/'assets/new_bark.state')!=frozen['start_sha256']:raise RuntimeError('Canonical start changed')
    append_event(session,'worker_started',dict(lane=lane,generation=number,pid=os.getpid(),
        journal_read=str(context_path),journal_chars=len(journal),completed_peer_batches_read=len(summaries),
        params=params,inherited_from=frozen['inherited_from'],changes=rationale,horizon=horizon,
        label=LABELS[lane],learning='Policy parameter search; neural weights remain frozen.'))
    torch.set_num_threads(1)
    bundle=PolicyBundle({key:val['path'] for key,val in frozen['models'].items()})
    runs=[];started=time.monotonic()
    for index in range(5):
        run_folder=folder/f'run_{index+1:02d}';prior=completed_trial(run_folder)
        if prior:runs.append(prior);continue
        if stop_requested(session):
            _status(session,folder,lane,number,index+1,len(runs),None,None,started,params,phase='stopped',horizon=horizon)
            return dict(completed=False,completed_runs=len(runs),phase='stopped')
        attempt=1
        while (run_folder/f'attempt_{attempt:02d}').exists():attempt+=1
        result=run_trial(session,run_folder/f'attempt_{attempt:02d}',lane=lane,generation=number,
            run=index+1,completed=len(runs),seed=base_seed+(number-1)*5+index,horizon=horizon,
            params=params,bundle=bundle,frozen=frozen,rationale=rationale)
        if not result['completed']:
            _status(session,folder,lane,number,index+1,len(runs),None,None,started,params,phase='stopped',horizon=horizon)
            return dict(completed=False,completed_runs=len(runs),phase='stopped')
        runs.append(result)
    result=dict(completed=True,phase='complete',completed_runs=5,lane=lane,generation=number,
        params=params,runs=runs,aggregate_rank=aggregate_results(runs),successes=sum(r['success'] for r in runs),
        horizon=horizon,policy_label=LABELS[lane],models=frozen['models'],
        inherited_from=frozen['inherited_from'],rationale=rationale,finished=time.time(),
        warning='Adaptive search/development evidence; any discovered winner needs independent confirmation. No optimality claim.')
    write_json(folder/'generation_summary.json',result)
    lessons=[]
    if not result['successes']:lessons.append('No Hall of Fame completion in this batch; speed optimum remains unknown.')
    if any(r.get('longest_stationary_streak',0)>1000 for r in runs):lessons.append('Long stationary stalls remain; successors should investigate recovery/navigation.')
    if any(r.get('unnecessary_flees',0)>0 for r in runs):lessons.append('Unnecessary escapes observed; resource/combat thresholds need improvement.')
    if any(r.get('battles_lost',0)>0 for r in runs):lessons.append('Battle losses observed; inspect PP, healing and encounter policy.')
    text_note(folder/'notes.txt','FIVE-GAME SUMMARY\n'+json.dumps({k:v for k,v in result.items() if k!='runs'},indent=2)+'\nLessons:\n'+'\n'.join(lessons))
    append_event(session,'worker_completed_five_games',dict(lane=lane,generation=number,
        completed_runs=5,successes=result['successes'],aggregate_rank=result['aggregate_rank'],params=params,
        max_badges=max(r.get('badges',0) for r in runs),max_elite_four=max(r.get('elite_four_defeated',0) for r in runs),
        egg_deliveries=sum(r.get('egg_delivered',False) for r in runs),violet_reached=sum(r.get('violet_reached',False) for r in runs),
        lessons=lessons,summary=str(folder/'generation_summary.json'),next='This process exits; coordinator starts a new successor that reads the shared journal.'))
    _status(session,folder,lane,number,5,5,None,None,started,params,phase='complete',horizon=horizon)
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);parser.add_argument('--lane',choices=LANES,required=True);parser.add_argument('--generation',type=int,required=True)
    args=parser.parse_args()
    try:generation(args.session,args.lane,args.generation)
    except Exception:
        details=traceback.format_exc()
        try:
            append_event(args.session,'worker_error',dict(lane=args.lane,generation=args.generation,error=details))
            folder=generation_dir(args.session,args.lane,args.generation)
            write_json(folder/'worker_error.json',dict(error=details,time=time.time()))
        except Exception:pass
        raise

if __name__=='__main__':main()
