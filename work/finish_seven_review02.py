from pathlib import Path
from datetime import datetime,timezone
import json,shutil
from policy_lab.common import HOME,read_json,write_json,append_event,FileLock
from policy_lab.control import snapshot

folder=HOME/'windows/20261105_093428_seven_hours';r=folder/'reviews/20261105_113428_review02'
w=read_json(HOME/'hourly_review_window.json');s=snapshot();a=read_json(r/'after_comparison.json');b=read_json(r/'before_comparison.json');src=read_json(r/'fresh_source_validation.json');tests=read_json(r/'startup_tests.json')
assert w['current_review']['number']==2 and w['current_review']['status']=='in_progress'
assert a['ready'] and b['ready'] and a['session']==s['session']==src['session'] and s['active_workers']==5 and s['active']
assert tests['successful'] and src['source_unchanged']
for name in ('PRECHANGE_AUDIT.txt','DIAGNOSTIC_AUDIT.txt','FRESH_AUDIT.txt','FIRST_CANONICAL_SUCCESS_AUDIT.txt','CONTROLLER_HANDOFF.txt'):assert (r/name).is_file(),name
c=[d for d in a['runs'] if d['lane']!='baseline'];old=[d for d in b['runs'] if d['lane']!='baseline' and d['seed'] in (4110403,4110404)]
assert len(c)==len(old)==8
counts=lambda ds:dict(candidates=len(ds),eight_badges=sum(d['johto_badges']==8 for d in ds),waterfall=sum(bool(d.get('waterfall_used')) for d in ds),elite_four=sum(d['elite_four_defeated']==4 for d in ds),lance=sum(bool(d['champion_defeated']) for d in ds),hall=sum(bool(d['hall_of_fame']) for d in ds))
comparison=dict(before_same_seeds=counts(old),after_same_seeds=counts(c));wins=[d for d in c if d['success']]
assert wins,'This report is for the first independently verified canonical completions'
best=min(wins,key=lambda d:d['completion_frames']);video=r/'best_verified_canonical_rollout.mp4';assert not video.exists()
shutil.copy2(best['video'],video);shutil.copy2(best['notes'],r/'best_verified_run_notes.txt')
selection=dict(video=str(video),source_video=best['video'],source_evaluation=best['evaluation'],source_notes=best['notes'],notes=str(r/'best_verified_run_notes.txt'),lane=best['lane'],seed=best['seed'],completion_frames=best['completion_frames'],completion_actions=best['completion_actions'],rule='Fastest strict full-goal win in this first two-seed paired comparison; uncut actual canonical MP4 with all losses/retries retained. Not a global speed optimum.')
write_json(r/'video_selection.json',selection);write_json(r/'paired_regression_comparison.json',comparison)
lines=[f"{lane:12} games={d['trials']}, badges={d['badges']}, Waterfall={d['waterfall']}, ordered EliteFour={d['elite_four']}, Lance={d['lance']}, Hall={d['hall']}, total losses={d['losses']}" for lane,d in a['summary'].items()]
winning_lines=[f"{d['lane']} seed{d['seed']}: {d['completion_actions']:,.0f}actions / {d['completion_frames']:,}frames; losses={d['battles_lost']}; League resets={d.get('league_resets')}; {d['video']}" for d in sorted(wins,key=lambda d:d['completion_frames'])]
drive=read_json(r/'drive_uploads.json');drive_lines=[f"{x['title']}: {x['url']}" for x in drive.get('files',[])]
now=datetime.now(timezone.utc).isoformat()
text=f'''POKEMON GOLD - SEVEN-HOUR REVIEW2: FIRST CANONICAL HALL COMPLETIONS
Scheduled slot:2026-11-05T11:34:28Z; completed:{now}.
Fixed window end:2026-11-05T16:34:28Z (17:34Berlin), unchanged.

OUTCOME
The full requested goal is now verified in uninterrupted canonical fresh games: all eight badges, ordered EliteFour, Champion Lance and actual Hall of Fame induction. This is not a prepared save replay, a reward threshold, or merely the Hall room visit. Normal failed battles and League retries remain included in timing and video.
{chr(10).join(lines)}

Winning games in this paired comparison:
{chr(10).join(winning_lines)}
Fastest in this paired sample: {best['lane']}, {best['completion_actions']:,.0f}actions / {best['completion_frames']:,}emulatorframes, measured since first policy action after the canonical introductory save. Intro/reset seeded idle is excluded by the established timing basis. No fastest-possible claim is supported.

SAME-SEED COMPARISON
Before:{json.dumps(comparison['before_same_seeds'])}
After:{json.dumps(comparison['after_same_seeds'])}
Two paired seeds4110403/4110404, four correlated guided families; these eight trajectories are not independent population samples. The previous full five-game batch had19/20 eightbadge+Waterfall,17/20 orderedEliteFour,0Lance/Hall. Baseline0/5badges. Its fifth games completed before fleet stop; partial successor runs were preserved separately.

ADOPTED COHORTS AND DIAGNOSTICS
{(r/'CONTROLLER_HANDOFF.txt').read_text(encoding='utf-8')}

INDEPENDENT CANONICAL PROOF
{(r/'FIRST_CANONICAL_SUCCESS_AUDIT.txt').read_text(encoding='utf-8')}

FULL TWO-SEED AUDIT / FAILURES
{(r/'FRESH_AUDIT.txt').read_text(encoding='utf-8')}

COMPARISON LIMITS
New session starts at4110403 to include the prepared status-cure win's source seed, then4110404 for confirmation. All lanes share that seed schedule and81920horizon. Baseline parameters, neural model hashes and canonical start asset are unchanged. First-generation temperature now retains the selected same-family parent, with normal peer blending/mutation deferred to generation2. Actual numeric matches to the immediately previous session: {json.dumps({x['lane']:x['numeric_matches_previous'] for x in src['lanes']})}. Hybrid selected an older parent and changes multiple support/coverage features; it is an exploratory combined policy, not a clean single-feature A/B. ThunderPunch did not prove a prepared total-time advantage; its whole-route benefit remains under measurement. PP waivers and automatic level grinding remain unadopted. The result is frozen-weight scripted hybrid/controller search, not neural retraining.

VERIFICATION
{tests['passed']} standard checks passed;{tests['skipped']} opt-in real-emulator check skipped there. Separate actual canonical reset passed. All five lanes share{src['source_count']} frozen sources; no runtime edits occurred while they ran. Strict proof for ordered trainer identities, observed wins, Lance event, Hall room/event/status/new counter remains unchanged.

WATCH / CHANGE LOGS
Fastest audited paired canonical recording:{video}
Original:{best['video']}
Plaintext notes:{r/'best_verified_run_notes.txt'}
All first-two evaluations/MP4s/notes:{r/'after_comparison.json'}
Complete pre-change25-game comparison:{r/'before_comparison.json'}
Prepared9diagnostics:{r/'CONTROLLER_DIAGNOSTICS.json'}
Proof audits:{r/'FIRST_CANONICAL_SUCCESS_AUDIT.txt'} and {r/'FRESH_AUDIT.txt'}
Drive folder:{drive.get('folder')}
{chr(10).join(drive_lines)}
Drive uploads were read back with metadata. Sharing permissions unchanged. Previous recordings, checkpoints, source snapshots and all failures remain. SiblingPokemonRedExperiments was not modified.

DECISION
Leave the successful source-frozen fleet progressing through its five-game generations, confirming more seeds and seeking lower full-game completion frames. Do not erase winning behavior or raise budgets blindly. The hybrid has completed two similar-duration canonical wins on distinct paired seeds; the already-running longer population search continues under the same budget/guards and hourly reviews. Preserve the guided no-support control and fixed neural baseline. Investigate failures and speed costs using all completed runs at the next review, with current best full-goal frames as the benchmark.
Current session:{s['session']}. Next slot12:34:28UTC. Final stop16:34:28UTC. First Hall success does not authorize extending the seven-hour window. At final completion archive configuration and delete only the new seven-hour heartbeat per current heartbeat instructions.
'''
(r/'RESULTS.txt').write_text(text,encoding='utf-8');(Path(s['session'])/'review_changes.txt').write_text(text,encoding='utf-8')
for d in a['runs']:
    with Path(d['notes']).open('a',encoding='utf-8') as f:f.write('\nSEVEN-HOUR REVIEW2 changes/proof/paired comparison: '+str(r/'RESULTS.txt')+'\n')
review={**w['current_review'],'status':'completed','completed_at':now,'report':str(r/'RESULTS.txt'),'validation':a['summary'],'paired_comparison':comparison,'video':str(video),'notes':str(r/'best_verified_run_notes.txt'),'full_game_success':True,'best_completion_frames':best['completion_frames'],'best_completion_actions':best['completion_actions'],'drive_uploads':str(r/'drive_uploads.json'),'decision':'Continue successful frozen cohorts for robustness and lower full-goal frames until original deadline.'}
with FileLock(HOME/'review_window.lock'):
    w=read_json(HOME/'hourly_review_window.json');assert w['current_review']['status']=='in_progress'
    assert not any(x.get('scheduled_slot')==review['scheduled_slot'] and x.get('status')=='completed' for x in w['reviews'])
    append_event(Path(s['session']),'hourly_review_completed',review);w['reviews'].append(review);w['current_review']=review;w['completed_reviews']=sum(x.get('status')=='completed' for x in w['reviews']);w['goal_first_proven_at']=now;w['best_verified_completion_frames']=best['completion_frames'];write_json(HOME/'hourly_review_window.json',w)
active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(latest_review=str(r/'RESULTS.txt'),best_verified_video=str(video),best_verified_drive_video=next((x['url'] for x in drive.get('files',[]) if x.get('key')==best['lane']+'_mp4'),None),status='running_verified_hall_speed_search',validation=f"Review2 paired sample: {comparison['after_same_seeds']}; fastest{best['completion_frames']}frames. Canonical proof audited; broader reliability still under test.");active.pop('pending_review',None);write_json(HOME/'ACTIVE_SEARCH.json',active)
with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:f.write('\nSEVEN-HOUR REVIEW2 COMPLETE - CANONICAL HALL PROVEN\n'+str(r/'RESULTS.txt')+'\nCurrent session:'+s['session']+'\nPaired first two seeds: hybrid2/2Hall, exploration1/2Hall, battle0/2, temperature0/2, baseline0/2; allguided8badges/Waterfall/E4. Bestauditedpaired59230actions/1421520frames. Normal losses/retries included, no save-state restart. Leave successful frozen fleet progressing; confirm more seeds and optimize full-goal frames, not partial rewards. Next12:34:28UTC; final16:34:28UTC unchanged. Read latest complete logs and keep all success behavior before any future source change.\n')
print(json.dumps(dict(completed_reviews=w['completed_reviews'],report=str(r/'RESULTS.txt'),comparison=comparison,best_frames=best['completion_frames'],best_video=str(video)),indent=2))
