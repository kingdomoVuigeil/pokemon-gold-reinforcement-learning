"""Complete scheduled review3 after fresh evidence and actual video inspection."""
from pathlib import Path
from datetime import datetime, timezone
import json
from policy_lab.common import HOME, read_json, write_json, append_event
from policy_lab.control import snapshot


def main():
    slot='2026-11-05T01:29:52.968Z'
    report=HOME/'hourly_reviews/20261105_022952_review03'
    window=read_json(HOME/'hourly_review_window.json')
    assert not any(r.get('scheduled_slot')==slot and r.get('status')=='completed' for r in window['reviews'])
    session=Path(read_json(HOME/'control.json')['session'])
    assert session.name=='20261105_025136_65019f'
    assert window['deadline_utc']=='2026-11-05T08:32:08.000Z'
    validation={};rows=[];table=[]
    for lane in ('baseline','temperature','exploration','battle','hybrid'):
        ds=[]
        for run in (1,2):
            p=session/'lanes'/lane/'generation_0001'/f'run_{run:02d}'/'attempt_01'/'evaluation.json'
            d=read_json(p)
            assert d.get('completed') and d.get('video_verified') and d.get('phase')=='complete',p
            assert d.get('start_verified') and not d.get('proof_errors'),p
            ds.append(d)
            rows.append(dict(lane=lane,run=run,evaluation=str(p),notes=d['notes'],video=d['video'],
                             badges=d['badges'],story=d['story_milestones'],ecruteak='ECRUTEAK_CITY' in d['visited_maps'],
                             losses=d['battles_lost'],flees=d['battles_fled'],raw_unnecessary_flees=d['unnecessary_flees'],
                             smoke_pp_uses=d['policy_actions'].get('targeted_smokescreen_pp_uses',0),
                             planned_skip_buttons=d['policy_actions'].get('planned_sudowoodo_skip_buttons',0),
                             hall_of_fame=d['hall_of_fame']))
        validation[lane]=dict(trials=2,badge3=sum(d['badges']>=3 for d in ds),
                              squirtbottle=sum('squirtbottle_obtained' in d['story_milestones'] for d in ds),
                              sudowoodo_roadblock=sum('sudowoodo_fought' in d['story_milestones'] for d in ds),
                              ecruteak=sum('ECRUTEAK_CITY' in d['visited_maps'] for d in ds),
                              hall_finishes=sum(d['hall_of_fame'] for d in ds),
                              losses=[d['battles_lost'] for d in ds],flees=[d['battles_fled'] for d in ds],
                              raw_unnecessary_flees=[d['unnecessary_flees'] for d in ds])
        if lane!='baseline':assert validation[lane]['badge3']==validation[lane]['ecruteak']==validation[lane]['squirtbottle']==validation[lane]['sudowoodo_roadblock']==2
        table.append(f"{lane:12} {validation[lane]['badge3']}/2       {validation[lane]['ecruteak']}/2       {validation[lane]['losses']}       {validation[lane]['flees']}")
    assert (report/'fresh_family_endings_actual.png').exists()
    assert (report/'fresh_progress_actual.png').exists()
    assert (report/'NEXT_STAGE_PLAN.txt').exists()
    video=read_json(report/'video_selection.json');assert Path(video['review_video']).is_file()
    snap=snapshot();assert snap['active'] and snap['active_workers']==5
    now=datetime.now(timezone.utc).isoformat()
    losses=[r['losses'] for r in rows if r['lane']!='baseline']
    summary=dict(at=now,session=str(session),checks=78,validation=validation,runs=rows,
                 candidate_loss_range=[min(losses),max(losses)],video_selection=video,full_game_success=False,
                 evidence_kind='Two canonical fresh seeds per family, adaptive development; not held-out confirmation or optimality.')
    write_json(report/'after_summary.json',summary)
    text=f'''POKEMON GOLD - HOURLY REVIEW 3
Scheduled slot: {slot}
Completed: {now}

RESULT
All four revised policy families earned the actual third badge and reached Ecruteak in both completed fresh-start tests: 8/8 arrivals. The unchanged baseline reached neither milestone (0/2 successful games). This is a small adaptive development sample, not proof of broad reliability or an optimal policy.

Family       Badge 3   Ecruteak  Losses per game   Escapes per game
{chr(10).join(table)}

The best verified progress is three badges, Cut, SquirtBottle and the cleared Sudowoodo roadblock. No fourth badge, Elite Four, Lance or Hall of Fame completion was achieved. Candidate games still lost {min(losses)} to {max(losses)} battles; combat efficiency remains a weakness.

WHAT CHANGED AND WHY
The previous source reached Goldenrod in all 20 completed candidate games but stopped there. Added the real Whitney sequence: win, trigger the crying conversation, return and receive the Plain Badge. Winning alone is not counted as receiving it. The route then gets SquirtBottle, crosses National Park and Route 36, clears the Sudowoodo roadblock, and enters Ecruteak. Ordinary nurse visits and upstairs recovery are preserved; intentional staging no longer triggers random wandering.

Video diagnosis found repeated Azalea-rival losses, especially against Croconaw. Added narrowly bounded Smokescreen setup against that Croconaw and Whitney's Miltank: only above 60% HP, at most two accuracy drops or three PP uses per opponent. It leaves other combat unchanged. Three paired rival-state tests improved from 7,573 actions/15 losses to 5,607 actions/7 losses overall; two improved and one became worse. Two paired Whitney-state tests improved from 3,803 actions/three losses to 2,785 actions/zero losses. These are saved-state diagnostics, separate from the fresh results above.

The hybrid alone also tests one intentional escape from the optional wild Sudowoodo encounter. Matching Gold source clears this roadblock after ordinary RUN. In a paired earned-state test, the skip reached Ecruteak in 2,067 actions with no losses, versus 2,342 actions and one loss with ordinary combat. This is a quest skip, not a Sudowoodo victory. Trainer RUN remains guarded; other encounters keep their existing combat and emergency-escape rules. Raw healthy/unnecessary flee counters remain visible and include this intentional skip. Several non-hybrid escapes occurred at low HP; they are not hidden or relabelled as wins.

VALIDATION AND LIMITS
78 focused checks passed. Every selected fresh trial has a verified canonical zero-party/zero-badge start, no objective proof errors, an actual decodable MP4, and plain-text notes. Actual video frames were inspected for all five families and for badge/route progression. Earlier failed tests, checkpoints, source snapshots and recordings remain intact. The sibling PokemonRedExperiments project was not modified.

Neural weights remain frozen. This is policy/controller search with explicitly scripted hybrid assistance, not PPO retraining. Gold also removes Sudowoodo after losing that encounter; roadblock clearance must never be described automatically as defeating it. The initial advanced route tests lost that fight, while the intentional-skip variant fled it.

WATCH AND INSPECT
Selected actual MP4: {video['review_video']}
Full original MP4: {video['source_video']}
Original run notes: {video['source_notes']}
Video selection and trim details: {report/'video_selection.json'}
Per-run measurements: {report/'after_summary.json'}
Detailed work log: {report/'notes.txt'}
Loss analysis and decoded frames: {report/'loss_diagnosis.txt'}
Route implementation report: {HOME/'reports/whitney_ecruteak_repair_20261105_0243.txt'}
Next-stage source research: {report/'NEXT_STAGE_PLAN.txt'}

DECISION
Continue the five workers, five trials per generation, with successful prior behavior inherited and the comparison baseline unchanged. Next focus: Morty and the Surf/party requirements described in the source-backed plan. Ecruteak is the current deliberate frontier; do not mistake standing there or completing another action budget for further story progress. Stop and improve before resuming any plateau. Keep the existing resource and plateau guards.

Active session: {session}
Fixed review deadline: 2026-11-05T08:32:08.000Z. It was not extended.
'''
    (report/'RESULTS.txt').write_text(text,encoding='utf-8')
    (session/'review_changes.txt').write_text(text,encoding='utf-8')
    for row in rows:
        with Path(row['notes']).open('a',encoding='utf-8') as f:
            f.write('\nREVIEW 3: SOURCE CHANGES AND VERIFIED OUTCOME\n'+str(report/'RESULTS.txt')+'\n')
    (report/'after_run_notes.txt').write_text(Path(video['source_notes']).read_text(encoding='utf-8'),encoding='utf-8')
    review=dict(number=3,scheduled_slot=slot,started_at=window['current_review']['started_at'],completed_at=now,
                status='completed',source_before=window['current_review']['source_before'],source_after=str(session),
                report=str(report/'RESULTS.txt'),work_log=str(report/'notes.txt'),video=video['review_video'],
                validation=validation,decision='Continue third-badge/Ecruteak candidates; next Morty and Surf-compatible party.',full_game_success=False)
    append_event(session,'hourly_review_completed',review)
    window['reviews'].append(review);window['completed_reviews']=sum(r.get('status')=='completed' for r in window['reviews']);window['current_review']=review
    write_json(HOME/'hourly_review_window.json',window)
    active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(session=str(session),latest_review=str(report/'RESULTS.txt'),best_verified_video=video['review_video'],
        revision='Whitney/third badge, SquirtBottle and Ecruteak; bounded accuracy setup; hybrid optional Sudowoodo skip',
        validation='Review3: all4 revised families earned badge3 and reached Ecruteak in both fresh games (8/8); baseline0/2.78 checks passed; actual video frames and objective flags reviewed.',
        limitations='Three badges only. No Morty/fourth badge, Elite Four, Lance or Hall victory. Frozen-weight scripted hybrid controllers; small adaptive sample. Sudowoodo roadblock clearance is not proof of winning that battle.')
    write_json(HOME/'ACTIVE_SEARCH.json',active)
    with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:
        f.write('\nHOURLY REVIEW 3 COMPLETE\nReport: '+str(report/'RESULTS.txt')+'\nLatest session: '+str(session)+'\nAll four revised families earned actual badge 3 and reached Ecruteak in both initial completed fresh games (8/8); baseline 0/2. 78 checks pass. Bounded Smokescreen improves most paired rival/Whitney diagnostics but is not universally better. Hybrid has an intentional, source-verified Sudowoodo RUN skip, with raw flee counters retained; never call it a victory. Other candidates may lose/escape that optional fight and still clear the roadblock. Next focus: Morty plus HM03 and a Surf-compatible party; read '+str(report/'NEXT_STAGE_PLAN.txt')+'. Gold Morty has no Burned Tower prerequisite. Current code deliberately stages at Ecruteak, so diagnose/extend before resuming a plateau. Preserve earlier checkpoints, source snapshots, canonical proof, baseline and all videos.\n')
    print(json.dumps(dict(review=3,completed_reviews=window['completed_reviews'],validation=validation,active_workers=snap['active_workers'],report=str(report/'RESULTS.txt')),indent=2))


if __name__=='__main__':main()
