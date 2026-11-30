"""Commit review-four findings only after actual fresh-run evidence is reviewed."""
from pathlib import Path
from datetime import datetime,timezone
import json
from policy_lab.common import HOME,read_json,write_json,append_event
from policy_lab.control import snapshot


def main():
    slot='2026-11-05T02:31:53.295Z';report=HOME/'hourly_reviews/20261105_033153_review04'
    window=read_json(HOME/'hourly_review_window.json');summary=read_json(report/'after_summary.json')
    video=read_json(report/'video_selection.json');s=snapshot();session=Path(s['session'])
    assert summary['ready'] and summary['session']==str(session)
    assert window['deadline_utc']=='2026-11-05T08:32:08.000Z'
    assert not any(r.get('scheduled_slot')==slot and r.get('status')=='completed' for r in window['reviews'])
    assert window['current_review']['scheduled_slot']==slot
    assert s['active'] and s['active_workers']==5
    assert (report/'VISUAL_REVIEW.txt').exists(),'Root must inspect decoded frames first'
    assert (report/'fresh_family_endings_actual.png').exists()
    assert (report/'fresh_milestones_actual.png').exists()
    assert Path(video['review_video']).is_file()
    v=summary['validation'];table=[]
    for lane in ('baseline','temperature','exploration','battle','hybrid'):
        d=v[lane];assert d['trials']==2
        if lane!='baseline':assert d['badge4']==d['hm03']==d['rod']==d['surf_learned']==d['surf_used']==2
        assert d['hall_finishes']==0
        timings=[next((t['action'] for t in r['milestone_timeline'] if t['milestone']=='surf_used'),None)
                 for r in summary['runs'] if r['lane']==lane]
        d['first_surf_actions']=timings
        table.append(f"{lane:12} {d['badge4']}/2       {d['surf_used']}/2       {str(d['losses']):13} {timings}")
    now=datetime.now(timezone.utc).isoformat();checks=161
    text=f'''POKEMON GOLD - HOURLY REVIEW 4
Scheduled slot: {slot}
Completed: {now}

RESULT
All four revised policy families earned four badges, obtained HM03 and a Good Rod, caught a compatible Pokemon, learned Surf and actually travelled on water in both completed fresh-start games: 8/8. The unchanged baseline did not earn a badge or use Surf in its two games. Both seeds are shared across the four families for comparison: these are eight trajectories, not eight independent seeds. This is a small adaptive development sample, not independent confirmation of general reliability or optimality.

Family       Badge4    UsedSurf  Battle losses  First actual Surf action
{chr(10).join(table)}

The current verified frontier is Olivine water. No fifth badge, Elite Four victory, Lance victory or Hall of Fame entry was achieved. Completing an action budget is only a completed evaluation. The controller deliberately stages after the new water milestone until the next route extension. Battle losses and speed remain concerns.

WHAT CHANGED AND WHY
The previous source reached Ecruteak with three badges in all 28 completed candidate games, then stopped advancing. The baseline had no such progress in six games. Added ordinary-button victories over all five Kimono trainers, the actual HM03 gift, Morty's Fog Badge, Routes 38/39, Olivine and the free Good Rod. Corrected the invisible-floor planner to avoid real pit tiles while allowing ordinary floor coordinates that also appear in warp metadata. Morty readiness checks useful damaging PP against ghosts.

Added bounded fishing, real ball use, compatible-party selection, HM teaching and actual water traversal. Menu handling now gives visible START/Pack/party selectors priority over stale script or cursor memory. It verifies move 57 in a non-egg party slot and protects existing HM moves. Supplies may trigger one affordable purchase of up to five Great Balls; inventory increase and the exact 600-per-ball money decrease must agree. There is no unlimited purchasing.

A failed replay spent five Poke Balls and five Great Balls on full-health Corsola, then blacked out without acquiring Surf. Matching Gold source gives Corsola a lower catch rate than Krabby/Staryu. The revised helper targets Krabby/Staryu, keeps already-owned compatible Pokemon usable, and heals between casts. Non-target fish receive ordinary combat; trainer RUN stays guarded. Existing intentional Sudowoodo skips and raw flee counts remain visible and are not described as victories.

MEASURED DIAGNOSTICS
Three earned Ecruteak saves reached HM03, badge 4 and Good Rod in 4,803 / 5,849 / 6,318 actions, with 2 / 3 / 3 losses. Final uninterrupted continuations from those earned Rod saves caught Krabby, taught Surf and crossed water in 293 / 937 / 1,032 actions with no new blackout. Two bought five Great Balls once and used one, leaving four. These saved-state diagnostics are separate from the 8/8 canonical results above. Earlier menu failures, failed catches, bad route attempts and recordings remain preserved; rescue-state replays are not counted as independent confirmations.

OBJECTIVE PROOF AND VALIDATION
{checks} focused regression checks passed. Each selected fresh run has a verified canonical zero-party/zero-badge start, no proof errors, an actual decoded MP4 and plain-text run notes. Root inspected actual video frames for all five families and the selected HM03 / badge 4 / Good Rod / learned Surf/water milestones. The Surf proof requires an actual non-egg move 57 user, FogBadge, Surf player state, no battle, consecutive movement within one map, and WATER collision at both runtime and matching source-coordinate endpoints. It rejects shore-entry lookahead at(15,23) -> (15,24), accepting the subsequent water movement(15,24) -> (15,25). Unknown terrain fails closed.

Neural weights remain frozen. These gains come from explicit scripted hybrid controllers and policy-parameter search, not PPO training or a newly learned end-to-end neural policy. All five families retain their parameter differences and successful prior route behavior; the comparison baseline's actions remain unchanged. Raw XP/battle-win counters may include captures, so objective flags and video evidence determine story progress. The sibling PokemonRedExperiments project was not changed.

WATCH AND INSPECT
Selected actual MP4: {video['review_video']}
Full original action-budget MP4: {video['source_video']}
Original run notes: {video['source_notes']}
Video trim/frame-matching details: {report/'video_selection.json'}
Per-run measurements: {report/'after_summary.json'}
Detailed controller changes and failed tests: {report/'CONTROLLER_HANDOFF.txt'}
Working log: {report/'notes.txt'}
Next-stage source research: {report/'NEXT_STAGE_PLAN.txt'}
The selected video plays actual emulator footage at 24x speed with no audio, from the first action through verified water travel. The full recording remains intact.

DECISION
Continue the five workers with five games per generation, inherited findings, baseline and resource/plateau guards. Next focus: collect Strength, trigger Jasmine's lighthouse medicine request, then test the sea route to Cianwood, pharmacy and Chuck/Jasmine progression. The route/puzzle plan is source-backed but not yet gameplay-validated. Do not blindly extend Smokescreen against Poliwrath's Mind Reader. Current party cannot be assumed to Fly, and Chuck-before-Jasmine is optional. If a later sample exhausts the single ball refill, diagnose it rather than blindly increasing budgets.

Active source-frozen session: {session}
Fixed deadline: 2026-11-05T08:32:08.000Z, unchanged. This is review 4 of 10, not a new schedule.
'''
    (report/'RESULTS.txt').write_text(text,encoding='utf-8')
    (session/'review_changes.txt').write_text(text,encoding='utf-8')
    summary.update(at=now,checks=checks,validation=v,video_selection=video,full_game_success=False)
    write_json(report/'after_summary.json',summary)
    for row in summary['runs']:
        with Path(row['notes']).open('a',encoding='utf-8') as f:
            f.write('\nREVIEW4: source changes and verified outcome: '+str(report/'RESULTS.txt')+'\n')
    (report/'after_run_notes.txt').write_text(Path(video['source_notes']).read_text(encoding='utf-8'),encoding='utf-8')
    review=dict(number=4,scheduled_slot=slot,started_at=window['current_review']['started_at'],completed_at=now,
        status='completed',source_before=window['current_review']['source_before'],source_after=str(session),
        report=str(report/'RESULTS.txt'),work_log=str(report/'notes.txt'),video=video['review_video'],
        validation=v,decision='Continue four-badge/real-Surf candidates; next Strength, Lighthouse and Cianwood.',full_game_success=False)
    append_event(session,'hourly_review_completed',review)
    window['reviews'].append(review);window['completed_reviews']=sum(r.get('status')=='completed' for r in window['reviews']);window['current_review']=review
    write_json(HOME/'hourly_review_window.json',window)
    active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(session=str(session),latest_review=str(report/'RESULTS.txt'),best_verified_video=video['review_video'],
        revision='Kimono/HM03, Morty/FogBadge, Olivine/GoodRod, bounded catch/restock/Surf teaching, strict real-water proof',
        validation='Review4: four revised families earned 4 badges and used Surf in both fresh games (8/8); baseline 0/2. 161 checks. Actual MP4s/objectives inspected.',
        limitations='Four badges and Olivine water only. No Elite Four, Lance or Hall completion. Frozen-weight scripted hybrid controllers, small adaptive sample; single ball refill can still fail.')
    write_json(HOME/'ACTIVE_SEARCH.json',active)
    with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:
        f.write('\nHOURLY REVIEW 4 COMPLETE\nReport: '+str(report/'RESULTS.txt')+'\nLatest session: '+str(session)+'\nFour revised families earned 4 badges, HM03, Good Rod, learned Surf and used it in both first fresh games (8/8); baseline 0/2. 161 checks pass. Actual MP4s reviewed. Source-coordinate water corroboration prevents premature shore-entry proof. Corsola capture failures prompted Krabby/Staryu target restriction, healing and one bounded Great Ball restock. Current deliberate frontier is Olivine water; not full-game completion. Next focus: Strength, Lighthouse request and Cianwood: read '+str(report/'NEXT_STAGE_PLAN.txt')+'. Preserve successful prior behavior, baseline, source, checkpoints and videos. Single refill can still fail; diagnose before a budget increase. Neural weights frozen; no PPO claim. Fixed deadline unchanged.\n')
    print(json.dumps(dict(review=4,completed_reviews=window['completed_reviews'],validation=v,active_workers=s['active_workers'],report=str(report/'RESULTS.txt')),indent=2))


if __name__=='__main__':main()
