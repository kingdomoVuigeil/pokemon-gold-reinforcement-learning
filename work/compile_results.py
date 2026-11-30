"""Compile auditable morning results. --final requires a stopped supervisor."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import argparse,json,html,os,shutil,subprocess
from datetime import datetime
import imageio_ffmpeg
from gold_env import ROOT

parser=argparse.ArgumentParser(); parser.add_argument('--final',action='store_true'); args=parser.parse_args()
reports=ROOT/'reports'; state=json.loads((ROOT/'supervisor_state.json').read_text())
if args.final:
    assert state['phase']=='finished', 'Do not finalize while the supervisor is active'
    assert datetime.now().hour>=9, 'Final delivery is intended for the morning deadline'
RETURN='EVENT_GAVE_MYSTERY_EGG_TO_ELM'; EGG='EVENT_GOT_MYSTERY_EGG_FROM_MR_POKEMON'
def count(result,event): return sum(event in g['story_events'] for g in result['games'])
def rank(result):
    rivals=sum(EGG in g['story_events'] and g.get('cherrygrove_scene')==0 and g['map']!='MR_POKEMONS_HOUSE' for g in result['games'])
    return (result['max_badges'],count(result,RETURN),rivals,count(result,EGG),result['starter_rate'],result['mean_objective'])
def local(path):
    p=Path(path); return p if p.is_absolute() else ROOT/p
def link(path): return os.path.relpath(path,reports).replace('\\','/')

candidates=[]
for path in sorted((ROOT/'runs').rglob('evaluation.json')):
    result=json.loads(path.read_text())
    if not isinstance(result,dict) or not result.get('model') or result.get('horizon')!=8192: continue
    if len(result.get('games',[]))!=4 or not all(g.get('start_state')=='new_bark.state' for g in result['games']): continue
    result['video']=str(local(result['video']))
    if not Path(result['video']).exists() or not (path.parent/'notes.txt').exists(): continue
    candidates.append((path,result))
assert candidates
best_path,best=max(candidates,key=lambda item:rank(item[1]))
training=[json.loads(p.read_text()) for p in (ROOT/'runs').glob('[0-9][0-9][0-9]_trial/training_result.json')]
total_actions=sum(t['new_steps'] for t in training); seconds=sum(t['elapsed_seconds'] for t in training)
sampled=sum(RETURN in g['story_events'] for g in best['games'][2:]); greedy=sum(RETURN in g['story_events'] for g in best['games'][:2])
title='POKEMON GOLD — OVERNIGHT RESULTS' if args.final else 'POKEMON GOLD — RESULTS PREVIEW'
lines=[title,'Generated: '+datetime.now().astimezone().isoformat(),'',
       f'Best recorded canonical policy: {best_path.parent.relative_to(ROOT)}',
       f'Mystery Egg delivered: {count(best,RETURN)}/4 games ({sampled}/2 sampled, {greedy}/2 deterministic).',
       f'Starters: {round(best["starter_rate"]*4)}/4. Mystery Eggs obtained: {count(best,EGG)}/4. Maximum badges: {best["max_badges"]}.',
       f'Completed training chunks: {len(training)}. Combined training time: {seconds/3600:.2f} hours. New emulator actions across all branches: {total_actions:,}.',
       'This is early-quest learning, not a policy that beats Pokemon Gold. Later menus and wandering remain visible.',
       'Videos are actual neural-policy gameplay at 24x game speed without audio. Each canonical test starts outside the house in New Bark with no Pokemon, runs 8,192 actions and has no game resets.',
       'Training started from scratch in this separate Gold project. Later experiments used prepared curriculum states, explicit scripted teaching data and two learned neural policies with a hand-designed story-stage switch. Scripted teacher videos are training data, not agent results.',
       'The return specialist may initialize its own observation memory at handoff; this does not alter game RAM or the global score/milestone ledger.',
       'Four fixed seeds are diagnostic, not a broad generalization guarantee. The deterministic and sampled policies can behave very differently.',
       'The sibling PokemonRedExperiments project was not changed.','',
       'Best full four-game video: '+best['video'],'Best change notes: '+str(best_path.parent/'notes.txt'),
       'Best model checkpoint: '+str(local(best['model'])),'']
heldout_path=reports/'heldout_validation/evaluation.json'
if heldout_path.exists():
    heldout=json.loads(heldout_path.read_text())
    source=json.loads((heldout_path.parent/'source.json').read_text())
    assert Path(source['source_evaluation']).resolve()==best_path.resolve(), 'Held-out check belongs to a different selected policy'
    heldout_summary=f'Fresh-seed check: {count(heldout,RETURN)}/4 deliveries; seeds {heldout["seeds"]}. The policy remains unreliable, especially during the early game.'
    lines[7:7]=[heldout_summary,'Next useful improvement: train the early-game policy to enter the lab consistently and finish/exit Mr. Pokemon\'s house promptly; merely extending the return specialist does not fix that bottleneck.']
    lines.extend(['Held-out video: '+heldout['video'],'Held-out review: '+str(heldout_path.parent/'notes.txt'),''])

rows=[]
for path,result in candidates:
    name=str(path.parent.relative_to(ROOT)); returns=count(result,RETURN)
    lines.extend([name,f'Starters {round(result["starter_rate"]*4)}/4; egg obtained {count(result,EGG)}/4; delivered {returns}/4; badges {result["max_badges"]}; max level {result["max_level"]}.',
                  'Video: '+result['video'],'Changes and observations: '+str(path.parent/'notes.txt'),''])
    rows.append('<tr><td>'+html.escape(name)+'</td><td>'+str(round(result['starter_rate']*4))+'/4</td><td>'+str(count(result,EGG))+'/4</td><td>'+str(returns)+'/4</td><td>'+str(result['max_badges'])+'</td><td><a href="'+link(Path(result['video']))+'">Video</a> · <a href="'+link(path.parent/'notes.txt')+'">Changes</a></td></tr>')

prefix='FINAL' if args.final else 'PREVIEW'
text_path=reports/f'{prefix}_RESULTS.txt'; text_path.write_text('\n'.join(lines),encoding='utf-8')
highlight=None
if args.final:
    bundle=ROOT/'best_agent'; bundle.mkdir(exist_ok=True)
    shutil.copy2(local(best['model']),bundle/'return_policy.zip')
    config_path=best_path.parent/'evaluation_config.json'
    if not config_path.exists(): config_path=best_path.parent/'config.json'
    config=json.loads(config_path.read_text()) if config_path.exists() else {}
    if best.get('early_model'):
        shutil.copy2(local(best['early_model']),bundle/'early_policy.zip')
        config['evaluation_early_model']=str(bundle/'early_policy.zip')
    config['parent_model']=str(bundle/'return_policy.zip')
    (bundle/'config.json').write_text(json.dumps(config,indent=2))
    manifest=dict(source_evaluation=str(best_path),model=str(bundle/'return_policy.zip'),configuration=str(bundle/'config.json'),training_actions=total_actions,training_seconds=seconds)
    (bundle/'manifest.json').write_text(json.dumps(manifest,indent=2))
    successes=[i for i,g in enumerate(best['games']) if RETURN in g['story_events']]
    if successes:
        selected=successes[0]; x=(selected%2)*320; y=(selected//2)*320
        highlight=bundle/'selected_successful_game.mp4'
        command=[imageio_ffmpeg.get_ffmpeg_exe(),'-y','-i',best['video'],'-vf',f'crop=320:320:{x}:{y}','-an','-c:v','libx264','-preset','fast','-crf','18','-movflags','+faststart']
        milestone=best['games'][selected].get('milestone_actions',{}).get(RETURN)
        if milestone: command+=['-t',str(min(best['video_duration'],milestone/60+5))]
        subprocess.run(command+[str(highlight)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        reader=imageio_ffmpeg.read_frames(str(highlight)); next(reader); assert sum(1 for _ in reader)>0
        (bundle/'README.txt').write_text('BEST RECORDED AGENT\n\nSource evaluation: '+str(best_path)+'\nBoth policy ZIPs and config.json are needed for a staged agent. The selected video shows one successful game; see the full four-game grid and FINAL_RESULTS.txt for failures and limitations. Videos play at 24x game speed.\n')

page='<!doctype html><html><head><meta charset="utf-8"><title>Pokemon Gold overnight results</title><style>body{font:16px/1.55 system-ui;background:#101b2b;color:#edf4fc;max-width:1120px;margin:auto;padding:32px}a{color:#9ae5bb}video{max-width:100%;background:#000}table{width:100%;border-collapse:collapse;font-size:14px}td,th{text-align:left;border-bottom:1px solid #40516c;padding:10px}section{padding:24px;background:#19283d;border-radius:12px;margin:24px 0}.muted{color:#bdcbdc}</style></head><body>'
page+='<h1>'+html.escape(title)+'</h1><p><strong>Mystery Egg delivered: '+str(count(best,RETURN))+'/4 recorded canonical games.</strong> '+str(sampled)+'/2 sampled games, '+str(greedy)+'/2 deterministic games. Maximum badges: '+str(best['max_badges'])+'.</p>'
if heldout_path.exists():
    page+='<p><strong>Fresh-seed check: '+str(count(heldout,RETURN))+'/4 deliveries.</strong> The early-game policy remains unreliable. <a href="heldout_validation/notes.txt">Validation and remaining problems</a></p>'
page+='<p>'+html.escape(lines[6])+'</p><p>This is progress through the first quest. The agent still has failures and has not learned the full game.</p><p><a href="'+text_path.name+'">Full plain-text report</a></p>'
if highlight: page+='<section><h2>One successful game</h2><p>This selected game is part of the full four-game result below. Playback is 24x game speed.</p><video controls preload="metadata" width="480" src="'+link(highlight)+'"></video></section>'
page+='<section><h2>Best recorded four-game evaluation</h2><p>'+html.escape(str(best_path.parent.relative_to(ROOT)))+' · <a href="'+link(best_path.parent/'notes.txt')+'">Changes and observations</a></p><video controls preload="metadata" width="640" src="'+link(Path(best['video']))+'"></video></section>'
if heldout_path.exists(): page+='<p><a href="heldout_validation/notes.txt">Held-out validation notes</a> · <a href="heldout_validation/evaluation.mp4">Held-out video</a></p>'
page+='<h2>All trained-policy canonical checks</h2><p><a href="../runs/000_random_baseline/evaluation.mp4">Random-action baseline video</a> · <a href="../runs/000_random_baseline/notes.txt">Baseline notes</a></p><table><thead><tr><th>Run / check</th><th>Starter</th><th>Egg obtained</th><th>Egg delivered</th><th>Badges</th><th>Evidence</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table><p class="muted">Canonical gameplay is separate from scripted training demonstrations and later-state curriculum tests. Every linked check has an MP4 and plain-text notes. The game itself is never reset during a canonical evaluation.</p></body></html>'
page_path=reports/f'{prefix}_RESULTS.html'; page_path.write_text(page,encoding='utf-8')
if args.final: shutil.copy2(page_path,reports/'index.html')
summary=dict(best_evaluation=str(best_path),best_video=best['video'],returns=count(best,RETURN),sampled_returns=sampled,deterministic_returns=greedy,total_training_actions=total_actions,training_hours=seconds/3600,html=str(page_path),text=str(text_path))
if heldout_path.exists():
    summary.update(heldout_returns=count(heldout,RETURN),heldout_video=heldout['video'],heldout_seeds=heldout['seeds'])
if highlight: summary['selected_successful_video']=str(highlight)
(reports/f'{prefix}_summary.json').write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
