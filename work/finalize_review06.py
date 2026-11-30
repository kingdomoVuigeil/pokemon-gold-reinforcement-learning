"""Finalize review6 only after completed fresh games and actual video review."""
from pathlib import Path
from datetime import datetime,timezone
import json
from policy_lab.common import HOME,read_json,write_json,append_event
from policy_lab.control import snapshot
report=HOME/'hourly_reviews/20261105_053654_review06';slot='2026-11-05T04:36:54.058Z'
w=read_json(HOME/'hourly_review_window.json');a=read_json(report/'after_summary.json');video=read_json(report/'video_selection.json');tests=read_json(report/'final_test_count.json');src=read_json(report/'fresh_source_validation.json');state=snapshot();session=Path(state['session'])
assert a['ready'] and a['session']==str(session) and src['session']==str(session)
assert w['deadline_utc']=='2026-11-05T08:32:08.000Z' and w['current_review']['scheduled_slot']==slot
assert not any(x.get('scheduled_slot')==slot and x.get('status')=='completed' for x in w['reviews'])
assert tests['successful'] and src['source_unchanged'] and state['active'] and state['active_workers']==5
for name in ('VISUAL_REVIEW.txt','CONTROLLER_HANDOFF.txt','OBJECTIVE_EVIDENCE_HANDOFF.txt','fresh_family_endings_actual.png','fresh_milestones_actual.png'):assert (report/name).is_file(),name
lines=[]
for lane,v in a['validation'].items():
 assert v['trials']==2 and v['hall_finishes']==0
 if lane!='baseline':assert v['badge7']==v['glacier']==v['hideout']==v['hm06']==2,(lane,v)
 times=[next((t['action'] for t in r['milestone_timeline'] if t['milestone']=='johto_badge_7'),None) for r in a['runs'] if r['lane']==lane]
 v['first_seven_badge_actions']=times
 v['mean_first_seven_badge_actions']=sum(times)/len(times) if all(t is not None for t in times) else None
 lines.append(f"{lane:12} {v['badge7']}/2      {v['hideout']}/2      {v['gyarados_caught']}/2      {str(v['losses']):12} {times}")
now=datetime.now(timezone.utc).isoformat()
text=f"""POKEMON GOLD - HOURLY REVIEW 6
Scheduled slot: {slot}
Completed: {now}

RESULT
All four revised families earned seven badges, including Pryce's GlacierBadge, and cleared the Rocket Hideout in both completed canonical fresh-start games. Eight candidate trajectories use two paired seeds; this is adaptive development, not eight independent seeds or proof of an optimal full-game policy. The unchanged baseline earned no badges. No Elite Four, Champion Lance or Hall of Fame completion occurred. All eight candidates defeated Red Gyarados; none caught it. All obtained HM06, but none learned Whirlpool. The implemented route currently ends at Mahogany Center.

Family       7badges  Hideout  Gyarados catches  Total losses  First 7badge actions
{chr(10).join(lines)}

On the two paired seeds, hybrid had the lowest mean time to seven badges (35,314 actions), followed by temperature (35,854), exploration (35,858) and battle (39,137.5). Temperature produced the fastest individual run at 34,799 actions. These shared-route, adaptive comparisons are too small to establish an optimal full-game policy. Total losses shown above were inherited from earlier sections: no candidate added a loss while advancing from six to seven badges.

A completed action budget is only a completed evaluation. It does not mean the story was won. Neural weights remain frozen: these are explicitly scripted hybrid controllers with policy-parameter search, not neural retraining. The previous six-badge route and guarded Chuck Strength repair remain inherited.

BEFORE
All 20 completed candidate games in the prior session reached6 badges and then intentionally staged in Olivine Center. The baseline had0 badges in4 completed games. Hybrid had the lowest mean first6badge action count on the5 paired seeds:27,964.6, followed by temperature 28,330.4, exploration 28,477.6 and battle 29,962.8. Actual latest completed MP4 endings were inspected for all 5 families. This small comparison does not establish global superiority.

CHANGES, FAILURES AND DECISIONS
{(report/'CONTROLLER_HANDOFF.txt').read_text(encoding='utf-8')}

EVIDENCE
{tests['passed']} regression checks passed. All 10 fresh games have verified canonical starts, no proof errors, fully decoded actual MP4s and plain-text notes. The baseline retains its fixed parameters. All 5 lanes used the same frozen source files, seed schedule and {src['common_horizon']:,}-action budget. The inherited milestone schedule raised this common budget because prior completed batches reached6 badges; it was not raised to disguise a route failure. Direct comparisons use actual milestone attainment actions/emulator frames, not time spent idling afterward. One action advances 24 emulator frames.

Red Gyarados capture, defeat and raw quest flags are separate evidence. Gold can returnWIN=0 for RUN, so a removed object or Red Scale alone does not count as defeating/catching it. Each Electrode needs its own observed real battle outcome; Hideout clear requires all 3 verified outcomes plus the story event. Passwords require actual postbattle dialogue flags. HM06 obtained is separate from Whirlpool learned; learned moves require a real non-egg party member. The strict canonical, Surf, medicine and ordered Elite Four/Lance/Hall requirements remain in place.

{(report/'VISUAL_REVIEW.txt').read_text(encoding='utf-8')}

WATCH / CHANGE LOGS
Selected actual uninterrupted fresh-game MP4: {video['review_video']}
Full original MP4: {video['source_video']}
Source run notes: {video['source_notes']}
Video trim/frame-match proof: {report/'video_selection.json'}
Per-family evaluation data: {report/'after_summary.json'}
Before comparison and inspected frames: {report/'before_comparison.json'}
Controller changes and diagnostic failures: {report/'CONTROLLER_HANDOFF.txt'}
Detailed objective proof rules: {report/'OBJECTIVE_EVIDENCE_HANDOFF.txt'}
First-game independent video and checkpoint audit: {report/'FRESH_OBJECTIVE_AUDIT.txt'}
Post-six-badge battle records: {report/'post_six_badge_battle_audit.json'}
Completed diagnostic index: {report/'diagnostic_summary.json'}
Capture helper limits: {report/'CAPTURE_AND_ROUTE_RESEARCH.txt'}
Working log: {report/'notes.txt'}
All previous checkpoints, failed recordings and source snapshots remain preserved. Sibling PokemonRedExperiments was not modified.

NEXT DECISION
Continue five workers with five games per generation with inherited successful behavior, shared locked findings, unchanged baseline and current resource/plateau/deadline guards. Next meaningful route is Goldenrod Radio Tower rescue before Clair. Seven badges opening Route 44 does not clear Clair's Gym gate. The new read-only plan flags that the Underground rival event is set before battle, so it is not a win; Basement Key and Card Key gifts need actual inventory proof. If Red Gyarados capture fails, a bounded Poliwag fallback is researched but not implemented or demonstrated. Whirlpool learning, Waterfall acquisition, Clair, League readiness and full-game speed still need real validation.

Next objective research: {report/'NEXT_REVIEW_OBJECTIVE_PLAN.txt'}
Waterfall contingency: {report/'WATERFALL_FALLBACK_PLAN.txt'}
Future battle upgrades, move slots and PP/healing costs (untested): {report/'NEXT_BATTLE_PLAN.txt'}
Measured idle-budget recommendation for the next stopped revision: {report/'NEXT_REVIEW_BUDGET_NOTE.txt'}
Remaining Gold story gates and optional ThunderPunch research: {HOME/'hourly_reviews/20261105_043153_review05/NEXT_STAGE_PLAN.txt'}
Active source-frozen session: {session}
Fixed deadline: 2026-11-05T08:32:08.000Z unchanged. Review 6 of 10. No new ten-hour window.
"""
(report/'RESULTS.txt').write_text(text,encoding='utf-8');(session/'review_changes.txt').write_text(text,encoding='utf-8')
a.update(at=now,checks=tests['passed'],video_selection=video,full_game_success=False);write_json(report/'after_summary.json',a)
for r in a['runs']:
 with Path(r['notes']).open('a',encoding='utf-8') as f:f.write('\nREVIEW6 completed evidence and source changes: '+str(report/'RESULTS.txt')+'\n')
(report/'after_run_notes.txt').write_text(Path(video['source_notes']).read_text(encoding='utf-8'),encoding='utf-8')
review=dict(number=6,scheduled_slot=slot,started_at=w['current_review']['started_at'],completed_at=now,status='completed',source_before=w['current_review']['source_before'],source_after=str(session),report=str(report/'RESULTS.txt'),work_log=str(report/'notes.txt'),video=video['review_video'],validation=a['validation'],decision='Continue verified7badge candidates; nextRadio Tower and Waterfall-compatible party.',full_game_success=False)
append_event(session,'hourly_review_completed',review)
w['reviews'].append(review);w['completed_reviews']=sum(r.get('status')=='completed' for r in w['reviews']);w['current_review']=review;write_json(HOME/'hourly_review_window.json',w)
active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(session=str(session),latest_review=str(report/'RESULTS.txt'),best_verified_video=video['review_video'],revision='Mahogany/Lake/Hideout/Pryce7badge route; bounded actualcapture; conservative battleproof',validation='Review6:4candidatefamilies reached7badges/verifiedHideout/HM06 inbothfreshgames; baseline0/2. MP4s and objectiveproof inspected.',limitations='NoClair,EliteFour,LanceorHall. Frozen-weightscriptedhybrids;2pairedseeds,notoptimality.');write_json(HOME/'ACTIVE_SEARCH.json',active)
with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:
 f.write('\nHOURLY REVIEW6 COMPLETE\nReport: '+str(report/'RESULTS.txt')+'\nLatest session: '+str(session)+'\nFourcandidatefamilies earned7badges and clearedHideout/HM06 inbothfreshgames; baseline0/2. ActualMP4s and proof inspected. Saved-state diagnostics are separate. Preserve earlierroute/Chuckfix/baseline/checkpoints/sources. NextRadio Tower; readNEXT_REVIEW_OBJECTIVE_PLAN and WATERFALL_FALLBACK_PLAN inreview6. Strictrealbattleevidence separates RUN/objectflags fromwins. Neuralweightsfrozen. Read review6/NEXT_REVIEW_BUDGET_NOTE.txt: current131072budget has measured71-73percent idle tail after7badges; consider shared65536nextstage only if measuredroutefits. ReadNEXT_BATTLE_PLAN for ThunderPunch/Cut-deleter/PP choices, all untested. Fixeddeadlineunchanged.\n')
print(json.dumps(dict(review=6,completed_reviews=w['completed_reviews'],validation=a['validation'],report=str(report/'RESULTS.txt')),indent=2))
