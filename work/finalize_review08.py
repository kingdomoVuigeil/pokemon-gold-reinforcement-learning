"""Record review8 only after completed paired fresh evidence and video review."""
from pathlib import Path
from datetime import datetime,timezone
import json
from policy_lab.common import HOME,read_json,write_json,append_event
from policy_lab.control import snapshot

r=HOME/'hourly_reviews/20261105_073654_review08';slot='2026-11-05T06:36:54.751Z'
w=read_json(HOME/'hourly_review_window.json');a=read_json(r/'after_summary.json')
v=read_json(r/'video_selection.json');tests=read_json(r/'final_test_count.json')
source=read_json(r/'fresh_source_validation.json');state=snapshot();session=Path(state['session'])
assert a['ready'] and a['session']==source['session']==str(session)
assert w['current_review']['scheduled_slot']==slot and w['deadline_utc']=='2026-11-05T08:32:08.000Z'
assert not any(x.get('scheduled_slot')==slot and x.get('status')=='completed' for x in w['reviews'])
assert tests['successful'] and source['source_unchanged'] and state['active_workers']==5
for name in ('VISUAL_REVIEW.txt','CONTROLLER_HANDOFF.txt','REPAIRED_CONTROLLER_HANDOFF.txt','FINAL_FRESH_OBJECTIVE_AUDIT.txt'):
    assert (r/name).is_file(),name
rows=[];candidates=[x for x in a['runs'] if x['lane']!='baseline']
fields=('waterfall_obtained','waterfall_learned','whirlpool_used','clair_defeated','dragon_fang_received','rising_badge_earned')
counts={k:sum(x['field_milestones'][k] for x in candidates) for k in fields}
assert counts['rising_badge_earned']>=2,'Do not call unconfirmed advanced diagnostics a finished review'
assert not a['full_game_success']
for lane,data in a['validation'].items():
    assert data['trials']==2
    times=[next((t['action'] for t in x['milestone_timeline'] if t['milestone']=='rising_badge_earned'),None) for x in a['runs'] if x['lane']==lane]
    data['rising_actions']=times
    data['mean_rising_actions']=sum(times)/2 if all(t is not None for t in times) else None
    rows.append(f"{lane:12} {data['badge8']}/2       {data['fields']['rising_badge_earned']}/2      {data['fields']['waterfall_learned']}/2      {data['fields']['whirlpool_used']}/2       {str(data['losses']):12} {times}")
now=datetime.now(timezone.utc).isoformat();failed=w['current_review']['failed_validation_session']
text=f"""POKEMON GOLD - HOURLY REVIEW 8
Scheduled: {slot}
Completed: {now}

RESULT
Strict eight-badge progress was verified in {counts['rising_badge_earned']}/8 candidate trajectories across four families and two paired seeds. Actual learned Waterfall was verified in {counts['waterfall_learned']}/8, and actual Whirlpool crossing in {counts['whirlpool_used']}/8. Individual results, including failures, are below. Baseline action policy is unchanged. No Elite Four, Lance or Hall of Fame completion occurred; no actual Waterfall ascent is claimed by the eight-badge endpoint. These are adaptive development runs with scripted hybrid helpers and frozen neural weights, not PPO training or proof of an optimal full-game policy.

Family       8badges  StrictRising  Waterfall  WhirlpoolUse  Total losses  First Rising actions
{chr(10).join(rows)}

Selected video: {v['lane']} game{v['run']}, actual Rising Badge at{v['first_verified_rising_action']:,} actions ({v['first_verified_rising_action']*24:,} emulator frames), with actual Waterfall learned and Whirlpool crossing. The route stages at Blackthorn Center. Completed evaluation budgets are not game completion. Losses shown include all earlier sections; time spent in failures is not removed from the timing.

BEFORE
The prior source completed20 candidate games on five paired seeds. All20 cleared Radio Tower and learned Whirlpool;13 acquired a Waterfall-compatible carrier. Baseline0/4 earned badges. Mean Radio-clear actions: temperature42983, exploration43157.2, battle45222.2, hybrid43101. These small paired comparisons are not independent samples or a global optimality claim. Actual MP4 endings and each completed evaluation/notes were inspected.

INITIAL IMPLEMENTATION AND DIAGNOSTICS
{(r/'CONTROLLER_HANDOFF.txt').read_text(encoding='utf-8')}

FAILED INITIAL FRESH VALIDATION
Initial session {failed} preserved five completed first games and interrupted second attempts. Only exploration earned strict Rising Badge (action50283); temperature and battle stalled at Ice Path B2F (12,12), and hybrid reached the six-Clair-loss guard. The source was stopped before modification; those actual MP4s, notes, end states, original51-file source snapshot and proofs remain intact. Prepared-save success was not treated as sufficient. No action budget was raised to hide these failures.
The Ice bug treated four receiving-only fall coordinates as blocked exits. Excluding only those false blockers allowed the two exact failed end states to reach Blackthorn in258 and251 actions without losses or fleeing. The two actual replay videos and static route regressions are preserved.

REPAIR, REJECTED OPTIONS AND FINAL HANDOFF
{(r/'REPAIRED_CONTROLLER_HANDOFF.txt').read_text(encoding='utf-8')}

VALIDATION AND EVIDENCE
{tests['passed']} standard regression checks passed ({tests['skipped']} opt-in real-emulator check skipped in the standard suite). Exclusive canonical reset was separately checked before starting the fleet; the canonical asset and selected neural checkpoint hashes are unchanged. All five families share {source['source_count']} frozen source files, identical seed schedule and {source['common_horizon']:,}-action budget. Fixed baseline parameters and all previously frozen budgets are preserved.
Every counted fresh game has canonical-start proof, no proof errors, a decoded actual MP4 and plaintext notes. New HM07 ownership, non-egg learned Waterfall, actual source-block Whirlpool replacement/traversal, exact Clair trainer win, actual Dragon Fang receipt and Rising bit transition are measured separately. Strict ordered Elite Four/Lance/Hall proof is unchanged. A prepared-state diagnostic or a raw Clair/Fang flag alone cannot earn these canonical milestones.

{(r/'VISUAL_REVIEW.txt').read_text(encoding='utf-8')}

WATCH AND FILES
Selected continuous fresh-game video: {v['review_video']}
Full original video: {v['source_video']}
Source run notes: {v['source_notes']}
All final per-family evaluations, videos and notes: {r/'after_summary.json'}
Actual video/frame matching: {r/'video_selection.json'}
Initial failed fresh audit: {r/'INITIAL_FRESH_AUDIT.txt'}
Final fresh audit: {r/'FINAL_FRESH_OBJECTIVE_AUDIT.txt'}
All original diagnostic variants: {r/'DIAGNOSTIC_SUMMARY.json'}
Exact source/field proof: {r/'OBJECTIVE_EVIDENCE_HANDOFF.txt'}
Original and repaired sources/checkpoints/videos remain preserved. The sibling PokemonRedExperiments project was not changed.

NEXT DECISION
Continue the five local workers with five trials per generation and inherited successful behavior until the next authorized review or fixed deadline. Current implemented frontier is eight badges, not the League. Read NEXT_LEAGUE_ROUTE_PLAN.txt and STAGED_RECOVERY_HANDOFF.txt before expanding. Staged helpers are not automatically adopted or proven by their unit tests. Measure actual PP, HP/status supplies, rival and League battle outcomes; retain failure recordings. Recalibrate the next new-session horizon from measured route needs: the old automatic262144 allowance for eight badges may waste the remaining window. Do not rewrite existing frozen budgets or start an overlong task.
Active session: {session}
Fixed deadline2026-11-05T08:32:08.000Z unchanged. Review8 of10. No extension, new overnight schedule or revived obsolete automation.
"""
(r/'RESULTS.txt').write_text(text,encoding='utf-8');(session/'review_changes.txt').write_text(text,encoding='utf-8')
a.update(at=now,checks=tests['passed'],video_selection=v);write_json(r/'after_summary.json',a)
for row in a['runs']:
    with Path(row['notes']).open('a',encoding='utf-8') as f:f.write('\nREVIEW8 final changes and evidence: '+str(r/'RESULTS.txt')+'\n')
(r/'after_run_notes.txt').write_text(Path(v['source_notes']).read_text(encoding='utf-8'),encoding='utf-8')
review=dict(number=8,scheduled_slot=slot,started_at=w['current_review']['started_at'],completed_at=now,status='completed',source_before=w['current_review']['source_before'],source_after=str(session),failed_validation_session=failed,report=str(r/'RESULTS.txt'),work_log=str(r/'notes.txt'),video=v['review_video'],validation=a['validation'],full_game_success=False,decision='Preserve verified eight-badge behavior; next measured League route, supplies and battle validation within fixed deadline.')
append_event(session,'hourly_review_completed',review)
w['reviews'].append(review);w['completed_reviews']=sum(x.get('status')=='completed' for x in w['reviews']);w['current_review']=review;write_json(HOME/'hourly_review_window.json',w)
active=read_json(HOME/'ACTIVE_SEARCH.json');active.pop('pending_review',None);active.pop('pending_validation',None)
active.update(session=str(session),latest_review=str(r/'RESULTS.txt'),best_verified_video=v['review_video'],revision='Ice Path/HM07/Blackthorn/Clair/Dragon Fang and strict Rising proof; repaired real fresh failures',validation=f"Review8: {counts['rising_badge_earned']}/8 candidate trajectories verified Rising; see paired-family table and failures.",limitations='No Elite Four, Lance or Hall. Scripted hybrid/frozen neural weights; two paired development seeds.')
write_json(HOME/'ACTIVE_SEARCH.json',active)
with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:
    f.write('\nHOURLY REVIEW8 COMPLETE\nReport: '+str(r/'RESULTS.txt')+'\nLatest session: '+str(session)+f"\nStrict Rising Badge in{counts['rising_badge_earned']}/8 candidates on two paired seeds. Actual videos/field proof checked. Initial fresh source failed three families despite saved-state success; Ice receiver masks and Clair were repaired with preserved evidence. Read REPAIRED_CONTROLLER_HANDOFF for final adopted combat changes. No Elite Four/Lance/Hall; frozen weights. Next NEXT_LEAGUE_ROUTE_PLAN, STAGED_RECOVERY_HANDOFF and BUDGET_NOTE_FOR_NEXT_REVIEW. Do not launch old262144 horizon blindly. Preserve all sources/failed runs/baseline. Deadline08:32Z remains fixed.\n")
print(json.dumps(dict(review=8,completed_reviews=w['completed_reviews'],counts=counts,report=str(r/'RESULTS.txt')),indent=2))
