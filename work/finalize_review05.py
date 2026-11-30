"""Record review five after canonical evaluation and actual-video inspection."""
from pathlib import Path
from datetime import datetime,timezone
import json
from policy_lab.common import HOME,read_json,write_json,append_event
from policy_lab.control import snapshot


def main():
    slot='2026-11-05T03:31:53.729Z';report=HOME/'hourly_reviews/20261105_043153_review05'
    window=read_json(HOME/'hourly_review_window.json');summary=read_json(report/'after_summary.json')
    video=read_json(report/'video_selection.json');s=snapshot();session=Path(s['session'])
    assert summary['ready'] and summary['session']==str(session)
    assert window['deadline_utc']=='2026-11-05T08:32:08.000Z'
    assert window['current_review']['scheduled_slot']==slot
    assert not any(r.get('scheduled_slot')==slot and r.get('status')=='completed' for r in window['reviews'])
    assert s['active'] and s['active_workers']==5
    for artifact in ('VISUAL_REVIEW.txt','fresh_family_endings_actual.png','fresh_milestones_actual.png','CONTROLLER_HANDOFF.txt','NEXT_STAGE_PLAN.txt'):
        assert (report/artifact).exists(),artifact
    assert Path(video['review_video']).is_file()
    validation=summary['validation'];table=[]
    for lane in ('baseline','temperature','exploration','battle','hybrid'):
        v=validation[lane];assert v['trials']==2
        if lane!='baseline':assert v['badge6']==v['storm']==v['mineral']==v['strength']==v['medicine']==v['jasmine_return']==2
        assert v['hall_finishes']==0
        times=[max([t['action'] for t in r['milestone_timeline'] if t['milestone'] in ('johto_badge_5','johto_badge_6')] or [0]) or None
               for r in summary['runs'] if r['lane']==lane]
        v['first_six_badge_actions']=times
        table.append(f"{lane:12} {v['storm']}/2      {v['mineral']}/2      {v['badge6']}/2      {str(v['losses']):13} {times}")
    now=datetime.now(timezone.utc).isoformat();checks=read_json(report/'final_test_count.json')['passed']
    text=f'''POKEMON GOLD - HOURLY REVIEW 5
Scheduled slot: {slot}
Completed: {now}

RESULT
All four revised families earned six badges, including both Chuck's StormBadge and Jasmine's MineralBadge, in both completed fresh-start games: 8/8 trajectories. The unchanged baseline earned no badges in its two games. Every candidate learned actual Strength, obtained SecretPotion, delivered the medicine and retained Surf. The two seeds are paired across families; this is a small adaptive development sample, not eight independent seeds or proof of an optimal full-game policy.

Family       Chuck    Jasmine  Six badges  Total losses  First six-badge action
{chr(10).join(table)}

No seventh badge, Elite Four victory, Lance victory or Hall of Fame entry was achieved. The current route deliberately stages at Olivine Center after the two western badges. Completing the action budget is a completed evaluation, not a game victory. Combat losses still cost time.

BEFORE THIS CHANGE
All 20 completed candidate games reached four badges and real Surf, then stopped advancing at Olivine. The baseline had no badges in four completed games. On the same five seeds, hybrid had the lowest mean first-Surf action count (21,642), followed by temperature (22,136), exploration (22,301) and battle (23,128). That comparison guided preservation of the successful route; it does not establish global superiority.

WHAT CHANGED AND WHY
Extended ordinary-button routing to the free Strength gift, actual compatible-party teaching, Jasmine's lighthouse medicine request, the sea crossing to Cianwood, SecretPotion, Chuck's Strength puzzle, the medicine handoff and Jasmine's gym. The helper reads actual party moves and preserves existing HMs, useful fire moves and Smokescreen. It verifies move 70 in a real non-egg party member. It does not grant items, moves, HP, positions or flags through RAM writes.

Repaired a Cafe target that was a wall, protected lighthouse paths from unintended warps, and used the actual floor hole/inner ladder sequence. The sea route excludes whirlpools and follows a northern corridor after a measured loss to a central swimmer. The boulder puzzle now reads actual map-object IDs and positions. All healing uses real Pokemon Centers. Menu ownership prevents route/exploration actions from interrupting teaching.

Chuck's Poliwrath caused repeated losses. The controller now counts actual trainer losses at Chuck, visits Jasmine first after three, and returns to Chuck after earning MineralBadge. After six cumulative Chuck losses it stages safely for diagnosis instead of retrying without limit. A final diagnostic exercised the entire fallback and then won. No ThunderPunch purchase or neural retraining was implemented in this review; the next-stage plan records that source-backed option separately.

{(report/'COMBAT_REPAIR.txt').read_text(encoding='utf-8')}

TARGETED DIAGNOSTICS
Three uninterrupted continuations from different earned Surf checkpoints reached actual badge mask 0x3F in 7,463 / 6,250 / 6,891 actions, with 3 / 0 / 1 newly observed losses. All retained Krabby's Surf and Strength. The first used the Jasmine-first fallback and returned to win Chuck. These are advanced saved-state demonstrations, separate from the fresh-start results above. Nine completed route diagnostic evaluations retain actual MP4s, notes and checkpoints. Earlier Cafe/puzzle/sea/combat failures remain preserved. One setup error before any action produced no completed evaluation; its failure record and incomplete media were retained and excluded from success counts.

PROOF AND VALIDATION
{checks} regression checks passed. The selected fresh runs have canonical zero-party/zero-badge starts, no proof errors, decoded MP4s and plain-text notes. Actual MP4 frames were inspected for all five families and the selected Strength/request/potion/fifth/sixth-badge milestones. Badge identities use explicit bits: Mineral 0x10 and Storm 0x20; the fifth total badge may be either. SecretPotion receipt requires both the pharmacy event and observed item 0x43 in the validated key-item pocket, including the normal item-before-event sequence. Historical receipt remains recorded after Jasmine consumes it. A lone event without the item is insufficient. Canonical-start, real-water Surf and ordered Elite Four/Lance/Hall proof remain strict.

Neural weights remain frozen. This is explicitly scripted hybrid controller and policy-parameter development. The baseline behavior, prior successful route, old checkpoints and source snapshots are preserved; the sibling PokemonRedExperiments project was not changed. All five policy workers retain their distinct parameters and run five trials per generation with a locked shared journal. The first fresh generation kept the shared 65,536-action budget, rather than increasing it to manufacture progress.

WATCH AND INSPECT
Selected actual MP4: {video['review_video']}
Full original MP4: {video['source_video']}
Original run notes: {video['source_notes']}
Selection/trim/frame proof: {report/'video_selection.json'}
Per-run measurements: {report/'after_summary.json'}
Detailed controller changes and failures: {report/'CONTROLLER_HANDOFF.txt'}
Diagnostic index: {report/'diagnostic_summary.json'}
Working log: {report/'notes.txt'}
Next-stage research: {report/'NEXT_STAGE_PLAN.txt'}
The selected footage is continuous from the first action through six badges, at 24x playback without audio. Full original recordings remain intact.

DECISION
Continue the five workers under existing resource, plateau and deadline guards. Next focus: Mahogany/Lake of Rage, the Rocket Hideout and Pryce, then the Radio Tower and Clair gates. The remaining route, capture and battle plans are source research, not demonstrated success. Important Gold-specific constraints are in the plan: re-talk to defeated password grunts; seven badges open Mahogany's east path but Radio Tower clearance still gates Clair; Gold awards RisingBadge via DragonFang, not Crystal's elder quiz. A future Waterfall-compatible party member remains necessary; catching Red Gyarados is optional and unproven, not automatic.

Active source-frozen session: {session}
Fixed deadline: 2026-11-05T08:32:08.000Z, unchanged. This is review 5 of 10.
'''
    (report/'RESULTS.txt').write_text(text,encoding='utf-8');(session/'review_changes.txt').write_text(text,encoding='utf-8')
    summary.update(at=now,checks=checks,validation=validation,video_selection=video,full_game_success=False)
    write_json(report/'after_summary.json',summary)
    for row in summary['runs']:
        with Path(row['notes']).open('a',encoding='utf-8') as f:f.write('\nREVIEW5: source changes and verified results: '+str(report/'RESULTS.txt')+'\n')
    (report/'after_run_notes.txt').write_text(Path(video['source_notes']).read_text(encoding='utf-8'),encoding='utf-8')
    review=dict(number=5,scheduled_slot=slot,started_at=window['current_review']['started_at'],completed_at=now,status='completed',
        source_before=window['current_review']['source_before'],source_after=str(session),
        interrupted_validation_session=window['current_review'].get('interrupted_validation_session'),report=str(report/'RESULTS.txt'),
        work_log=str(report/'notes.txt'),video=video['review_video'],validation=validation,
        decision='Continue verified six-badge candidates; next Mahogany/Rocket Hideout/Pryce.',full_game_success=False)
    append_event(session,'hourly_review_completed',review)
    window['reviews'].append(review);window['completed_reviews']=sum(r.get('status')=='completed' for r in window['reviews']);window['current_review']=review
    write_json(HOME/'hourly_review_window.json',window)
    active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(session=str(session),latest_review=str(report/'RESULTS.txt'),best_verified_video=video['review_video'],
        revision='Strength, Lighthouse/Cianwood/Jasmine, six badges; guarded lead Strength repair after actual Chuck loss',
        validation='Review5: all four revised families earned both Storm and Mineral badges in both fresh games (8/8 six-badge trajectories); baseline 0/2. Final focused checks passed; actual videos and objective proof inspected.',
        limitations='Six badges only; no Pryce/Clair, Elite Four, Lance or Hall completion. Frozen-weight scripted hybrids; two paired seeds, not optimality or broad reliability.')
    write_json(HOME/'ACTIVE_SEARCH.json',active)
    with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:
        f.write('\nHOURLY REVIEW 5 COMPLETE\nReport: '+str(report/'RESULTS.txt')+'\nLatest session: '+str(session)+'\nFour revised families earned both Storm and Mineral badges in both first fresh games (8/8 six-badge trajectories); baseline 0/2. Final focused checks pass. Strength learned, actual SecretPotion receipt and medicine handoff verified. Actual MP4s inspected. The initial fresh source failed temperature/exploration seed2 at Chuck; its videos and checkpoints remain in the interrupted session. A paired damage-estimator change was rejected. Final code teaches the lead Strength after one actual Chuck loss, replacing only redundant Ember with a stronger Fire move already known; HMs and Smokescreen stay protected. Matched fresh rechecks now pass. Chuck fallback after 3 actual losses visits Jasmine and then returns; after 6 it stages safely. Current frontier is six badges/Olivine Center, not full-game completion. Next Mahogany/Hideout/Pryce; read '+str(report/'NEXT_STAGE_PLAN.txt')+' for remaining Gold-specific story/HM gates and untested options. Preserve prior route, baseline, source snapshots, checkpoints and recordings. Frozen neural weights; no PPO claim. Fixed deadline unchanged.\n')
    print(json.dumps(dict(review=5,completed_reviews=window['completed_reviews'],validation=validation,active_workers=s['active_workers'],report=str(report/'RESULTS.txt')),indent=2))


if __name__=='__main__':main()
