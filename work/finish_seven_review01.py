from pathlib import Path
from datetime import datetime,timezone
import json,shutil
from policy_lab.common import HOME,read_json,write_json,append_event,FileLock
from policy_lab.control import snapshot

folder=HOME/'windows/20261105_093428_seven_hours';r=folder/'reviews/20261105_103428_review01'
w=read_json(HOME/'hourly_review_window.json');s=snapshot();a=read_json(r/'after_comparison.json');b=read_json(r/'before_comparison.json');source=read_json(r/'fresh_source_validation.json');tests=read_json(r/'startup_tests.json')
assert w['current_review']['number']==1 and w['current_review']['status']=='in_progress'
assert b['ready'] and a['ready'] and a['session']==s['session']==source['session']
assert tests['successful'] and source['source_unchanged'] and s['active'] and s['active_workers']==5
for name in ('PRECHANGE_AUDIT.txt','DIAGNOSTIC_AUDIT.txt','FRESH_AUDIT.txt','CONTROLLER_HANDOFF.txt','COUNTEREXAMPLE_NOTES.txt'):assert (r/name).is_file(),name
c=[x for x in a['runs'] if x['lane']!='baseline'];old=[x for x in b['runs'] if x['lane']!='baseline' and x['seed'] in (4110402,4110403)]
assert len(c)==len(old)==8
counts=lambda ds:dict(candidates=len(ds),eight_badges=sum(x['johto_badges']==8 for x in ds),waterfall=sum(bool(x.get('waterfall_used')) for x in ds),elite_four=sum(x['elite_four_defeated']==4 for x in ds),lance=sum(bool(x['champion_defeated']) for x in ds),hall=sum(bool(x['hall_of_fame']) for x in ds))
comparison=dict(before_same_seeds=counts(old),after_same_seeds=counts(c))
lines=[]
for lane,d in a['summary'].items():lines.append(f"{lane:12} games={d['trials']}, badges={d['badges']}, actual Waterfall={d['waterfall']}, ordered Elite Four={d['elite_four']}, Lance={d['lance']}, Hall={d['hall']}, total losses={d['losses']}")
best=max(c,key=lambda d:(bool(d['success']),bool(d['champion_defeated']),d['elite_four_defeated'],d['johto_badges'],int(d['lane']=='battle'),-d.get('last_milestone_frame',0)))
video=r/'representative_fresh_rollout.mp4';assert not video.exists();shutil.copy2(best['video'],video);shutil.copy2(best['notes'],r/'representative_run_notes.txt')
selection=dict(video=str(video),source_video=best['video'],source_evaluation=best['evaluation'],source_notes=best['notes'],notes=str(r/'representative_run_notes.txt'),lane=best['lane'],seed=best['seed'],success=best['success'],hall=best['hall_of_fame'],elite_four=best['elite_four_defeated'],rule='Highest verified goal progress; on ties show the exploratory battle cohort. Uncut original canonical MP4,24x speed; this is not a fastest full-game claim.')
write_json(r/'video_selection.json',selection);write_json(r/'paired_regression_comparison.json',comparison)
now=datetime.now(timezone.utc).isoformat()
text=f'''POKEMON GOLD - SEVEN-HOUR WINDOW REVIEW1
Nominal slot:2026-11-05T10:34:28Z; early heartbeat delivered10:30:26.754Z.
Completed:{now}
Fixed final deadline:2026-11-05T16:34:28Z (17:34Berlin), unchanged.

OUTCOME
{chr(10).join(lines)}
Same two canonical regression seeds4110402/4110403, eight candidate trajectories:
Before:{json.dumps(comparison['before_same_seeds'])}
After:{json.dumps(comparison['after_same_seeds'])}
These are correlated guided policy families and adaptive development runs. Inherited temperature also changed slightly in several families; this fresh comparison is not a single-variable causal experiment or independent reliability estimate. Prepared matched mechanism tests are separate. Only strict canonical EliteFour+Lance+Hall proof counts as full-game success. No reward or completed budget substitutes for it.

BEFORE: COMPLETE FIVE-GAME GENERATIONS
All25 games finished before the fleet was drained; five partial successor-generation attempts were preserved separately. All20 candidates learned actual Waterfall,15 used it and14 achieved a real ordered four-member EliteFour chain; none beat Lance/Hall. Baseline0/5 badges. Five Clair failures had not taught the lead Strength and never proved XAttack use. The twelve-throw carrier cap mattered in one capture requiring8 debits, with actual Gotcha proof. The first startup seed is included once in this denominator.

CHANGES AND PREPARED RESULTS
{(r/'CONTROLLER_HANDOFF.txt').read_text(encoding='utf-8')}

ROOT SCHEDULE AND REGRESSION CHOICE
New-session base_seed4110402 deliberately replays the prior third/fourth failed canonical seeds first, rather than repeat only the already successful first two. All five lanes share it. control.review_window_config validates/freezes this optional choice only for an active future window; old frozen budgets/seeds/configs and assets remain intact. The merged config path is tested. Shared horizon81920 and final deadline unchanged.
All guided families receive the proven guarded pre-Clair redundant-Ember Strength prerequisite. Only BATTLE receives exploratory two-use Lance healing and five/five shopping targets. Other guided families retain four/four targets and no battle healing; baseline exact. ThunderPunch remains off, PP-readiness hypothesis unpromoted. The candidate family is a measured exploration, not an announced Lance solution.

FRESH VERIFICATION AND FAILURES
{(r/'FRESH_AUDIT.txt').read_text(encoding='utf-8')}

COUNTEREXAMPLE / NEXT REVIEW
{(r/'COUNTEREXAMPLE_NOTES.txt').read_text(encoding='utf-8')}
Read final live game statistics before the next change; retain all failures. Missing Strength is a real repaired prerequisite, but one first boosted Clair fight still loses to Kingdra and later retries lack XAttack stock. This does not justify claiming every Clair game is solved or blindly raising loss caps. Actual Lance healing can prolong survival while stock/status/PP remain limiting. Any new stock/status/PP policy needs a bounded normal-menu test and fresh confirmation. Current source stays frozen while five-game generations run.

CHECKS
{tests['passed']} standard checks passed,{tests['skipped']} opt-in real-emulator check skipped in that suite; separate real canonical reset passed. {source['source_count']} identical frozen source files across all five lanes, same neural model/asset hashes and baseline action parameters. No neural weights were trained. This is frozen-weight policy/controller search with labelled scripted helpers.

VIDEOS AND LOGS
Representative canonical video:{video}
Original:{best['video']}
Plaintext run notes:{r/'representative_run_notes.txt'}
All after-change MP4/evaluation/notes links:{r/'after_comparison.json'}
All25 pre-change results:{r/'before_comparison.json'}
Prepared12-run evidence:{r/'CONTROLLER_DIAGNOSTICS.json'}
Independent prepared proof/video audit:{r/'DIAGNOSTIC_AUDIT.txt'}
Final source validation:{r/'fresh_source_validation.json'}

DECISION
Continue five workers, five trials per generation, inherited findings and original resource/plateau/loss guards until the next review. New source session:{s['session']}. Next nominal review11:34:28UTC. Final stop16:34:28UTC. No automatic extension or old automation revival. SiblingPokemonRedExperiments remains untouched.
'''
(r/'RESULTS.txt').write_text(text,encoding='utf-8');(Path(s['session'])/'review_changes.txt').write_text(text,encoding='utf-8')
for d in a['runs']:
    with Path(d['notes']).open('a',encoding='utf-8') as f:f.write('\nSEVEN-HOUR REVIEW1 changes/evidence: '+str(r/'RESULTS.txt')+'\n')
review={**w['current_review'],'status':'completed','completed_at':now,'report':str(r/'RESULTS.txt'),'validation':a['summary'],'paired_comparison':comparison,'video':str(video),'notes':str(r/'representative_run_notes.txt'),'full_game_success':a['full_game_success'],'decision':'Continue measured cohorts; remaining Clair retry and Lance resource/status failures documented. Original deadline preserved.'}
with FileLock(HOME/'review_window.lock'):
    w=read_json(HOME/'hourly_review_window.json');assert w['current_review']['status']=='in_progress'
    assert not any(x.get('scheduled_slot')==review['scheduled_slot'] and x.get('status')=='completed' for x in w['reviews'])
    append_event(Path(s['session']),'hourly_review_completed',review)
    w['reviews'].append(review);w['current_review']=review;w['completed_reviews']=sum(x.get('status')=='completed' for x in w['reviews']);write_json(HOME/'hourly_review_window.json',w)
active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(latest_review=str(r/'RESULTS.txt'),best_verified_video=str(video),validation=f"Review1: {comparison['after_same_seeds']}; read controls and failures in report.");active.pop('pending_review',None);write_json(HOME/'ACTIVE_SEARCH.json',active)
with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:f.write('\nSEVEN-HOUR REVIEW1 COMPLETE\n'+str(r/'RESULTS.txt')+'\nCurrent session:'+s['session']+'\nFirst two fresh seeds4110402/4110403 replay prior Clair failures. Read exact fresh counts/counterexamples. Clair readiness allguided; battle-only exploratory healing/five-stock; other guided controls four/nohealing. ThunderPunch off; PP option unpromoted. Next review11:34:28UTC, end16:34:28UTC unchanged. Do not erase old states or blindly raise retry caps.\n')
print(json.dumps(dict(completed_reviews=w['completed_reviews'],report=str(r/'RESULTS.txt'),comparison=comparison,video=str(video)),indent=2))
