"""Complete review seven only after paired fresh evidence and actual video review."""
from pathlib import Path
from datetime import datetime, timezone
import json
from policy_lab.common import HOME, read_json, write_json, append_event
from policy_lab.control import snapshot
from work.review07_collect import RADIO_FIELDS

report = HOME / 'hourly_reviews/20261105_063924_review07'
slot = '2026-11-05T05:39:24.410Z'
w = read_json(HOME / 'hourly_review_window.json')
a = read_json(report / 'after_summary.json')
video = read_json(report / 'video_selection.json')
tests = read_json(report / 'final_test_count.json')
src = read_json(report / 'fresh_source_validation.json')
post7 = read_json(report / 'post_seven_badge_battle_audit.json')
state = snapshot()
session = Path(state['session'])
assert a['ready'] and a['session'] == str(session) == src['session']
assert w['deadline_utc'] == '2026-11-05T08:32:08.000Z'
assert w['current_review']['scheduled_slot'] == slot
assert not any(x.get('scheduled_slot') == slot and x.get('status') == 'completed' for x in w['reviews'])
assert tests['successful'] and src['source_unchanged']
assert state['active'] and state['active_workers'] == 5
for name in ('VISUAL_REVIEW.txt', 'CONTROLLER_HANDOFF.txt', 'OBJECTIVE_EVIDENCE_HANDOFF.txt',
             'FRESH_OBJECTIVE_AUDIT.txt', 'SECOND_FRESH_OBJECTIVE_AUDIT.txt', 'fresh_family_endings_actual.png',
             'fresh_milestones_actual.png', 'repaired_source_manifest.json'):
    assert (report / name).is_file(), name

lines = []
means = {}
for lane, v in a['validation'].items():
    assert v['trials'] == 2 and v['hall_finishes'] == 0
    if lane != 'baseline':
        assert v['badge7'] == v['radio_clear'] == v['whirlpool_learned'] == 2, (lane, v)
        assert all(v['radio'][key] == 2 for key in RADIO_FIELDS), (lane, v['radio'])
    times = [next((t['action'] for t in r['milestone_timeline'] if t['milestone'] == 'radio_tower_cleared'), None)
             for r in a['runs'] if r['lane'] == lane]
    v['first_radio_clear_actions'] = times
    v['mean_first_radio_clear_actions'] = sum(times) / len(times) if all(t is not None for t in times) else None
    if v['mean_first_radio_clear_actions'] is not None:
        means[lane] = v['mean_first_radio_clear_actions']
    lines.append(f"{lane:12} {v['badge7']}/2      {v['radio_clear']}/2       {v['whirlpool_learned']}/2       {v['waterfall_compatible']}/2         {str(v['losses']):12} {str(v['flees']):10} {times}")
now = datetime.now(timezone.utc).isoformat()
ranked = ', '.join(f'{lane} {mean:,.1f}' for lane, mean in sorted(means.items(), key=lambda p: p[1]))
failed_session = w['current_review']['failed_validation_session']
carrier_total = sum(v['waterfall_compatible'] for lane, v in a['validation'].items() if lane != 'baseline')
text = f"""POKEMON GOLD - HOURLY REVIEW 7
Scheduled slot: {slot}
Completed: {now}

RESULT
All four revised families retained seven badges and rescued the Radio Tower in both completed canonical fresh-start games. Each game has all eight verified intermediate Radio Tower milestones and actual Whirlpool learned. {carrier_total}/8 candidate games acquired an actual Waterfall-compatible party member; preparation failures remain visible in the table below. These eight candidate trajectories use two paired seeds, not eight independent seeds. The unchanged baseline earned no badges. No eighth badge, Elite Four win, Champion Lance victory or Hall of Fame entry occurred. Having a compatible Pokemon is not learning or using Waterfall.

Family       7badges  RadioClear  Whirlpool  WaterfallParty  Total losses  Raw flees  RadioClear actions
{chr(10).join(lines)}

Mean actions to verified Radio Tower clear on the two paired seeds, lowest first: {ranked}.
Across all eight candidate games, the section after earning the seventh badge added {post7['additional_losses']} losses and {post7['additional_flees']} flees. Earlier-route losses still matter to total completion speed and are not hidden.
The selected video is the fastest fresh rescue that also has learned Whirlpool and an actual Waterfall-compatible carrier: {video['lane']} game {video['run']} at {video['first_verified_radio_clear_action']:,} actions ({video['first_verified_radio_clear_action']*24:,} emulator frames). A faster rescue without that carrier is less prepared for later progression. These small adaptive development comparisons do not establish an optimal full-game policy. Raw flee and loss totals include earlier sections; an intentional optional Sudowoodo escape is not a battle victory. The route stages at Goldenrod after the rescue. A completed action budget is only a completed evaluation.

Neural weights remain frozen. This is policy-parameter search with explicitly scripted hybrid navigation and battle/menu helpers, not neural retraining. Successful earlier starter, gym, Surf, medicine, Chuck recovery, Hideout and Pryce behavior remains inherited.

BEFORE
The prior source's 12 completed candidate games retained seven badges and Hideout/HM06 progress but ended at Mahogany Center. None cleared Radio Tower, caught Red Gyarados or learned Whirlpool. Baseline had no badges in two completed games. The inspected actual MP4 endings and objective comparison are preserved in before_comparison.json and before_family_actual.png. Differences in the later evaluation budget do not change milestone attainment timing.

CHANGES, FAILURES AND DECISIONS
{(report/'CONTROLLER_HANDOFF.txt').read_text(encoding='utf-8')}

CANONICAL SETUP REGRESSION AND REPAIR
Initial validation session {failed_session} failed before its first policy action because new strict-start checks mistook two Gold-initialized object/door flags for earned progress. Those setup failures remain preserved and excluded from gameplay comparisons. Exactly those two source-confirmed defaults are exempt from initial rejection; later earned proof requires observing them clear, then the real key possession/use or matching trainer victory. All other preloaded story flags still fail validation. The unchanged real canonical save was tested before and after, with actual two-second MP4s and notes in canonical_start_repair. The failed launch happened before video creation; worker recording now starts immediately after reset so future start-validation failures also retain actual initial-screen footage. The canonical ROM and start-state asset were unchanged; no progress RAM was written.

VALIDATION AND BUDGET
{tests['passed']} automated regression checks passed; the standard suite skips {tests['skipped']} opt-in real-emulator smoke to avoid overlapping live experiments. That smoke was separately passed with exclusive emulator ownership before launch (101 focused checks including that smoke).
All ten fresh evaluations have verified canonical starts, no objective proof errors, actual MP4s and plaintext notes. All five lanes used the same {src['source_count']} frozen source files, paired seed schedule and {src['common_horizon']:,}-action horizon. The fixed baseline parameters, model hashes and canonical save hash are unchanged.
The new session uses a shared 65,536-action budget, replacing the five-badge jump to 131,072. Measured prior runs spent 71-73 percent of the old horizon idling after their implemented endpoint. The prior slowest seven-badge attainment plus the longest new final continuation predicted 47,648 actions, leaving 17,888 actions of margin. Existing sessions/generation budgets are never rewritten. Budget completion is not a success criterion, and reward growth never expands the budget. Eight-badge budget expansion remains a separate existing rule to reassess when that stage is reached.

{(report/'VISUAL_REVIEW.txt').read_text(encoding='utf-8')}

WATCH AND CHANGE LOGS
Selected actual continuous fresh-game MP4: {video['review_video']}
Full original MP4: {video['source_video']}
Original per-run notes: {video['source_notes']}
Video timing/frame-match proof: {report/'video_selection.json'}
All ten fresh evaluations and note/video paths: {report/'after_summary.json'}
Fresh objective and video audit: {report/'FRESH_OBJECTIVE_AUDIT.txt'}
Second paired-game objective/video audit: {report/'SECOND_FRESH_OBJECTIVE_AUDIT.txt'}
Post-seven-badge battle records: {report/'post_seven_badge_battle_audit.json'}
Controller changes and rejected diagnostic iterations: {report/'CONTROLLER_HANDOFF.txt'}
Fresh capture failure diagnosis and actual throw frames: {report/'CARRIER_FRESH_DIAGNOSIS.txt'}
Diagnostic index: {report/'DIAGNOSTIC_SUMMARY.json'}
Strict objective rules: {report/'OBJECTIVE_EVIDENCE_HANDOFF.txt'}
Canonical repair evidence: {report/'canonical_start_repair/notes.txt'}
Budget decision: {report/'BUDGET_DECISION.txt'}
Working notes: {report/'notes.txt'}
Initial and repaired source snapshots, previous checkpoints, failed recordings and original full videos remain preserved. Sibling PokemonRedExperiments was not changed.

NEXT DECISION
Continue the five workers, five games per generation, with successful behavior inherited and the unchanged baseline. The next meaningful practice is Ice Path, HM07, Blackthorn/Clair and Gold's Dragon Fang badge condition. The route is not implemented beyond the rescued Radio Tower yet; do not mistake repeated staging for new learning or raise budgets to conceal it.
Read-only, untested next-stage plans: {report/'NEXT_ICE_CLAIR_PLAN.txt'} and {report/'NEXT_FIELD_PROOF_PLAN.txt'}.
Battle readiness/ThunderPunch/Move Deleter/PP research: {HOME/'hourly_reviews/20261105_053654_review06/NEXT_BATTLE_PLAN.txt'}.
The first paired fresh capture failures are not a missing route or broken shop: five real full-HP Poliwag throws failed, followed by a Strength knockout. The finite helper and one-trip stock guards correctly ended the optional attempt. Before extending the route, practice safe bounded weakening with an actual healthy Krabby, using live stats and conservative critical-hit damage limits, then the existing finite balls. Do not use Typhlosion Strength to weaken this target. Test from the earned failed pre-detour save against the current method, retaining actual HP/ball/menu evidence, then confirm from fresh starts. This candidate repair is researched but not implemented or validated. More identical full-HP attempts or a larger action budget do not address the mechanism.
The matched rival PP A/B both lost once; the fix proves restoration of the missing Fire PP, not a universal first-attempt win. Future combat work should measure the residual Ghost/Curse and water matchups rather than claim them solved.
Active source-frozen session: {session}
Fixed deadline: 2026-11-05T08:32:08.000Z unchanged. Review 7 of 10. No extension or new overnight schedule.
"""
(report/'RESULTS.txt').write_text(text, encoding='utf-8')
(session/'review_changes.txt').write_text(text, encoding='utf-8')
a.update(at=now,checks=tests['passed'],video_selection=video,full_game_success=False)
write_json(report/'after_summary.json',a)
for r in a['runs']:
    with Path(r['notes']).open('a',encoding='utf-8') as f:
        f.write('\nREVIEW7 completed evidence and source changes: '+str(report/'RESULTS.txt')+'\n')
(report/'after_run_notes.txt').write_text(Path(video['source_notes']).read_text(encoding='utf-8'),encoding='utf-8')
review=dict(number=7,scheduled_slot=slot,started_at=w['current_review']['started_at'],completed_at=now,
    status='completed',source_before=w['current_review']['source_before'],source_after=str(session),
    failed_validation_session=failed_session,report=str(report/'RESULTS.txt'),work_log=str(report/'notes.txt'),
    video=video['review_video'],validation=a['validation'],full_game_success=False,
    decision='Continue verified seven-badge Radio Tower rescue; next Ice Path, HM07, Clair and real eighth-badge proof.')
append_event(session,'hourly_review_completed',review)
w['reviews'].append(review)
w['completed_reviews']=sum(r.get('status')=='completed' for r in w['reviews'])
w['current_review']=review
write_json(HOME/'hourly_review_window.json',w)
active=read_json(HOME/'ACTIVE_SEARCH.json')
active.pop('pending_review',None);active.pop('pending_validation',None)
active.update(session=str(session),latest_review=str(report/'RESULTS.txt'),best_verified_video=video['review_video'],
    revision='Radio Tower rescue, strict earned key/battle proof, Whirlpool and bounded Waterfall-carrier preparation',
    validation='Review7: all four candidate families retained seven badges and cleared Radio Tower in two fresh games each; baseline zero badges. Actual videos and objectives inspected.',
    limitations='No eighth badge, Elite Four, Lance or Hall of Fame. Frozen-weight scripted hybrids; two paired seeds, not optimality.')
write_json(HOME/'ACTIVE_SEARCH.json',active)
with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:
    f.write('\nHOURLY REVIEW 7 COMPLETE\nReport: '+str(report/'RESULTS.txt')+'\nLatest session: '+str(session)+
        f'\nAll four candidate families retained seven badges, cleared Radio Tower and learned Whirlpool in both fresh games. Waterfall-compatible party in {carrier_total}/8 candidate games; inspect preparation failures before next stage. Baseline zero badges. Actual videos and strict proof inspected. No eighth badge or Hall. Two initialized flags caused an earlier pre-action launch failure; repaired narrowly with clear-then-earned proof, actual canonical smoke and preserved failure evidence. Standard checks: 323 passed plus one opt-in smoke separately passed. Shared new-session horizon now 65536 after measured idle-tail diagnosis; no old budget rewritten. Next Ice Path/HM07/Clair: read review7 NEXT_ICE_CLAIR_PLAN and NEXT_FIELD_PROOF_PLAN, plus review6 NEXT_BATTLE_PLAN. Current route deliberately stages after Radio rescue; do not blindly resume a plateau. Preserve prior route/baseline/checkpoints/sources. Fixed deadline unchanged.\n')
print(json.dumps(dict(review=7,completed_reviews=w['completed_reviews'],radio_means=means,report=str(report/'RESULTS.txt')),indent=2))
