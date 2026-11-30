"""Complete review6; preserve the source and the original final deadline."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib
from policy_lab.common import ROOT,HOME,read_json,write_json,FileLock,append_event
from policy_lab.control import snapshot

WINDOW=HOME/'windows/20261105_093428_seven_hours'
REPORT=WINDOW/'reviews/20261105_153428_review06'
SLOT='2026-11-05T15:34:28Z'

def main():
    with FileLock(HOME/'review_window.lock'):
        w=read_json(HOME/'hourly_review_window.json')
        if any(r['scheduled_slot']==SLOT and r['status']=='completed' for r in w['reviews']):
            print('Review6 already complete; no duplicate event.');return
        assert w['active'] and w['completed_reviews']==5 and w['deadline_utc']=='2026-11-05T16:34:28Z'
        review=dict(w['current_review']);assert review['number']==6 and review['scheduled_slot']==SLOT
        s=snapshot();session=Path(s['session']);assert str(session)==review['source_before']==review['source_after']
        assert s['phase']=='running' and s['active_workers']==5 and not s['error']
        assert s['config']['deadline_utc']==w['deadline_utc']
        for relative,digest in read_json(REPORT/'source_hashes.json').items():
            assert hashlib.sha256((ROOT/relative).read_bytes()).hexdigest()==digest,relative
        index=read_json(REPORT/'evidence_index.json');audit=read_json(REPORT/'CONTINUATION_AUDIT.json')
        assert len(audit['rows'])==66 and not audit['visual_review_pending']
        assert sum(r['success'] for r in audit['rows'])==22
        for r in audit['rows']:
            assert r['start_verified'] and not r['proof_errors'] and r['start_hash_matches'] and r['end_hash_matches'] and not r['source_mismatches']
            if r['success']:assert r['final_goal_proven'] and r['current_league_chain']==['will','koga','bruno','karen','lance'] and r['hall_of_fame_entries']==1
        for generation,expected in [(1,4),(2,4),(3,5)]:
            group=[r for r in index['rows'] if r['lane']=='hybrid' and r['generation']==generation]
            assert len(group)==5 and sum(r['success'] for r in group)==expected
        media=read_json(REPORT/'video_selection.json');selected=read_json(media['evaluation'])
        assert selected['success'] and selected['completion_actions']==56443 and selected['completion_frames']==1354632
        assert selected['battles_lost']==12 and selected['league_attempt_resets']==0
        assert hashlib.sha256(Path(media['video']).read_bytes()).hexdigest()==media['sha256']
        uploaded=read_json(REPORT/'drive_uploads.json');files={f['key']:f for f in uploaded['files']}
        for key,name in [('video','best_repaired_source_rollout.mp4'),('notes','best_repaired_source_changes.txt')]:
            f=files[key];assert f['uploaded']['success'] and f['metadata']['id']==f['uploaded']['id']
            assert int(f['metadata']['size'])==(REPORT/name).stat().st_size
            assert f['metadata']['parent_ids']==['1QnZWDluWqT3TVBpXR6Bznn5jbvaCpO0q']
        video_url,notes_url=(files[k]['metadata']['url'] for k in ['video','notes'])
        now=datetime.now(timezone.utc).isoformat()
        table=[]
        for lane in ['baseline','temperature','exploration','battle','hybrid']:
            cells=[]
            for generation in [1,2,3]:
                group=[r for r in index['rows'] if r['lane']==lane and r['generation']==generation]
                cells.append(f"{sum(r['success'] for r in group)}/{len(group)}"+(' partial' if len(group)!=5 else ''))
            table.append(f'{lane:<14} {cells[0]:<12} {cells[1]:<12} {cells[2]}')
        table_text='\n'.join(table)
        text=f'''POKEMON GOLD - SEVEN-HOUR WINDOW, REVIEW 6
Scheduled slot: {SLOT}
Completed: {now}
Active session: {session}
Fixed final deadline: 2026-11-05T16:34:28Z / 17:34:28 Berlin. No extension.

DECISION FOR THE REMAINING WINDOW
Preserve the repaired source and let the existing five workers continue under the original deadline. The hybrid completed three full five-game generations with4/5,4/5 and5/5 canonical Hall finishes. Its latest complete batch wins all five games and retains the actual ordered Elite Four, Lance and Hall proof. Successful behavior is inherited by the successor. No source edit, new diagnostic emulator, trainer or fleet restart was needed this review.
This is scripted hybrid/controller parameter search over frozen neural weights. There was no neural retraining or model promotion.

FIXED EVIDENCE CUTOFF AND COMPARISON
Cutoff: {index['cutoff_utc']}. Exactly66 completed games in this session,41 new since review5's full25. There are22 strict Hall finishes,15 newly audited. These totals include the prior25; do not add the overlapping audits. Prior source sessions and prepared save-state rescues remain separate.
Family         Gen1 Hall    Gen2 Hall    Gen3 Hall
{table_text}
Hybrid generation4 has one closed failure at the cutoff, outside its three full batches. Thus13/15 refers only to complete hybrid generations, not all16 closed hybrid games. Baseline, temperature, exploration and battle gen3 are incomplete; their unequal denominators are explicit. The first two generations provide two equal five-game comparisons for all five families. Family helpers, numeric inheritance and seeds differ, so these are development comparisons rather than a one-variable causal experiment or a general win-rate guarantee.

FASTEST CURRENT-SOURCE VIDEO
Hybrid generation3/game5, seed4110427:56443actions/1354632emulatorframes. This is the fastest audited repaired-source run in the fixed66-game sample. The earlier source still holds the campaign record56087actions/1346088frames. The gap is356actions/8544frames, about0.63percent; do not replace the campaign record with the slower run.
The selected run includes12 earlier ordinary battle losses andzero League attempt resets. It is not a loss-free game. Actual video shows the canonical zero-progress opening, each final boss defeat and Hall registration; the final five wins are contiguous and strict proof errors are empty. One actual in-battle Full Heal and one Hyper Potion are proved within the existing limits.
Watch: {video_url}
Plain-text changes and rationale: {notes_url}
Local actual MP4: {media['video']}
Original per-run notes: {selected['notes']}
Original evaluation: {media['evaluation']}
Earlier campaign fastest: https://drive.google.com/file/d/1F-uDAO35X2VU7AnpheHFc2cEladPN-P8/view?usp=drivesdk
The video is actual uninterrupted gameplay, silent at24x playback. Timing begins at the first policy action after the unchanged canonical introductory state, excluding seeded pre-action idle. Media duration is not emulator completion time. Prepared continuations are never counted as full fresh games.
Both Drive uploads were read back with matching IDs, sizes and the existing results-folder parent. Prior recordings remain preserved; sharing permissions were unchanged.

RELIABILITY, INHERITANCE AND SPEED
Hybrid generation1/2/3 success-only median completion frames are1451640,1437984,1420296 (60485,59916,59179actions). The first two medians exclude their failures; they are not expected time to success. The third median includes all five wins. New seeds and numeric mutations prevent attributing this change solely to one parameter.
The successor correctly chooses the repaired gen3 five-win parent: its1420296-frame median narrowly outranks the older five-win parent's1423224. Required HP/PAR/five-recovery/ThunderPunch/Clair-readiness flags remain enabled. The fixed baseline dictionary, four neural model files, model-input schema and canonical start remain unchanged. This is parameter/controller adaptation, not newly learned neural weights.
The fastest current batch uses temperature0.5961791438869248, exploration0.24, emergencyHP0.04 andPPweight0.1. Existing ordinary route, acquisition and finite helper rules remain in force. There is no claim of a globally optimal policy.

WHAT STILL FAILS
All66 closed games end outside battle; no repeated persistent graphic-Pack or trapped-RUN loop was found. The41 new games contain20 guided failures: eight League-loss-cap stops, six PP/no-restore stops, four HP/no-item stops, one explicit Full Heal supply-budget shortage and one four-badge Surf-carrier failure. Other new failures are the unchanged baseline. Resource staging/horizon completion remains a failure, not game completion.
Hybrid generation4/game1 reaches a later Lance staging point with182/214HP and no further HP items. Its earlier Lance encounter used two actual HP heals and two paralysis cures; its one refill was already used. This is a finite resource endpoint, not a stuck active battle or a claim of Hall success.
Battle generation2/game5 spends the full13500 lifetime supply allowance (7500initial+6000refill), buys five Hyper Potions on refill, and reports one missing Full Heal. Exact purchase debits are valid; it deliberately stages withready=False. Reordering or reallocating a finite basket is a future measured experiment. No budget or readiness gate was waived now.
Battle generation3/game3 reaches four badges and obtains HM03/GoodRod but catches no compatible carrier. Actual footage shows two full-HP Krabby encounters consuming five initial Poké Balls and five purchased Great Balls. Party stays2; Surf learned/used remain false and it stages on the Olivine shore. This is not a Clair or League failure.
The capture sequence also exposes a smaller self-recovering delay: an Egg-hatch 'Huh?' dialog holds supplier navigation for roughly400actions until its600-button bound yields, then hatching/healing/fishing resume. That delay does not cause the final failed catches. A targeted hatch-dialog ownership/older-helper telemetry repair is a justified future candidate, but disrupting the winning source near this fixed deadline would leave little full-cohort confirmation time. It was documented, not silently treated as fixed. No extra balls, retry caps, healing limits or cash were granted.

VALIDATION
All41 new evaluations and plaintext notes were read. All1893 newly retained checkpoint sets,59 frozen source files per new run, start/end hashes and41 notes hashes pass; no proof errors occur in the fixed66. Previous25 checks are reused. The independent audit inspected210 actual MP4 frames (206 standard plus4 detailed Surf-capture frames); the separate failure review inspected34 frames. Root also viewed the selected win's canonical/boss/Hall contact sheet and the capture sequence. A final white fade alone is not proof.
Strict completion still requires actual boss identities/rooms and battle outcomes, final ordered five-win continuity, Champion event, Hall room/status and increased entry counter. Historical best Elite Four progress, a badge count, shaped reward, a prepared Hall replay or an action-budget endpoint is insufficient. The worker does not serialize every RAM byte at every action; the audit combines the unchanged source gates, battle records, hashed milestones and actual video.
Current runtime hashes match the review-start snapshot and the frozen repaired source. No runtime edits occurred, so duplicate test/emulator runs were unnecessary. Review4's standard regression suite, separate real canonical reset and focused menu/trap checks remain applicable; the new real canonical recorded trials provide further evidence.

OPERATIONS AND FINAL HANDOFF
At close: phase{s['phase']},workers{s['active_workers']},live completed{s['completed_runs']},live reportedHall{s['successes']}. These later live rows can exceed the fixed66-game audit and require the final review's own cutoff. Resources:{s['resources']}. Plateau:{s['plateau']['stagnant_batches']}/{s['plateau']['limit']},reached:{s['plateau']['reached']}. It counts milestones rather than speed; do not silently clear or raise it if it pauses. All original resource/loss guards, shared81920action horizon, five games per worker generation and locked shared findings remain intact.
The local supervisor checks the frozen16:34:28UTC deadline, stops launching work and asks workers to save; workers check at most every64actions, with a120-second graceful output-finalization allowance. At review7 or the first invocation at/after the deadline, do not launch a new session or diagnostic. Gracefully drain any remaining workers, preserve end states/actualMP4s/notes for interrupted attempts, and distinguish these partial attempts from completed trials.
Compile both the fastest verified campaign run and the strongest confirmed repaired-source batch, plus change logs and remaining failures. Keep the window end unchanged, mark it inactive, archive this heartbeat configuration and disable/delete only pok-mon-gold-hourly-policy-review-7-hours using the automation tool as instructed. Do not revive the older schedules or start another night. Next and final scheduled review:16:34:28UTC /17:34:28Berlin.

ARTIFACTS
CONTINUATION_AUDIT.txt/json; CHECKPOINT_HASHES.json; FASTEST_REPAIRED_SESSION.json;
actual_frames/; FAILURE_REVIEW.txt/json; SURF_FAILURE_ACTUAL.png;
CAPTURE_INTERRUPTION_ACTUAL.png; RELIABILITY_REVIEW.txt/json;
source_snapshot/; source_hashes.json; best_repaired_source_rollout.mp4;
best_repaired_source_changes.txt; video_selection.json; drive_uploads.json;
state_at_start.json; state_at_close.json; review_summary.json.
'''
        (REPORT/'RESULTS.txt').write_text(text,encoding='utf-8');(REPORT/'notes.txt').write_text(text,encoding='utf-8')
        write_json(REPORT/'state_at_close.json',s)
        summary=dict(cutoff=index['cutoff_utc'],completed_games=66,new_games=41,hall=22,new_hall=15,comparison=index['summary'],runtime_changed=False,neural_training=False,source=str(session),selected_video=media,video_url=video_url,notes_url=notes_url,campaign_best_frames=1346088,decision='preserve_successful_source_until_fixed_deadline')
        write_json(REPORT/'review_summary.json',summary)
        review.update(status='completed',completed_at=now,runtime_changed=False,full_game_success=True,validation=index['summary'],audit_cutoff=index['cutoff_utc'],audit_completed_games=66,audit_hall=22,best_completion_frames=1346088,best_repaired_source_actions=56443,best_repaired_source_frames=1354632,video=media['video'],drive_video=video_url,drive_notes=notes_url,drive_uploads=str(REPORT/'drive_uploads.json'),decision='Preserve repaired source: hybrid full generations4/5,4/5,5/5; no persistent-loop recurrence. New fastest repaired56443 remains slower than campaign56087. Continue only to original deadline.')
        append_event(session,'hourly_review_completed',review)
        w['reviews'].append(review);w['current_review']=review;w['completed_reviews']=6
        w['latest_verified_video']=media['video'];w['latest_verified_drive_video']=video_url
        w['best_repaired_source_completion_actions']=56443;w['best_repaired_source_completion_frames']=1354632
        w['best_verified_completion_frames']=min(w['best_verified_completion_frames'],1346088)
        write_json(HOME/'hourly_review_window.json',w)
        active=read_json(HOME/'ACTIVE_SEARCH.json')
        active.update(validation='Review6 fixed66closed/22Hall: hybrid full generations4/5,4/5,5/5; gen4 first0/1separate. Best audited repaired56443actions/1354632frames; campaign56087/1346088unchanged.',revision='Review6 source preserved for final confirmation; no persistent-loop recurrence, bounded resource/capture failures documented.',latest_review=str(REPORT/'RESULTS.txt'),review=str(REPORT/'RESULTS.txt'),latest_verified_video=media['video'],latest_verified_drive_video=video_url,latest_verified_drive_notes=notes_url,best_repaired_source_completion_frames=1354632,status='running_final_bounded_confirmation',limitations='Frozen neural weights/scripted hybrid controller search. Fixed66development games and incomplete generations separate;5/5batch not universal reliability. Record remains56087; final deadline16:34:28UTC.')
        write_json(HOME/'ACTIVE_SEARCH.json',active)
        with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as handle:
            handle.write(f'''

SEVEN-HOUR REVIEW6 COMPLETE - HYBRID FULL BATCHES4/5,4/5,5/5; FINAL WINDOW CONTINUES
{REPORT/'RESULTS.txt'}
Same active session:{session}
Fixed15:37:28UTC sample66closed/22Hall,41new/15newHall. Prior25 are included, not added. Hybrid first3completegenerations13/15Hall; fourthfirst0/1 is separate. Current repaired-source best56443actions/1354632frames (12earlierlosses,0League retries),356actions slower than preservedcampaign56087/1346088. Actual fivebosses+Hall video,210decodedframes/1893newcheckpointsets checked;0prooferrors. New5/5parent correctly selected by successor. No source edit, training or diagnostic emulator thisreview.
Failures are bounded PP/HP/loss stops, one finite FullHeal refill shortfall and one four-badge Surf capture failure (10balls,no catch). A self-recovering Egg-hatch supplier delay about400actions merits a later targeted fix, not a silent last-hour source change. Read FAILURE_REVIEW and RELIABILITY_REVIEW. Do not blindly raise caps or waive readiness.
FINAL REVIEW7 AT16:34:28UTC /17:34:28Berlin OR FIRST LATE INVOCATION: do not launch experiments/new sessions. Drain/preserve currentworkers, endstates,MP4s,notes; audit new completed games and distinguish deadlinepartials. Compile fastest verified campaign plus strongest repaired batch and honest failures. Mark windowinactive; archive automation config and disable/delete only thissevenhourheartbeat with automation_update as instructed. No extension, no oldschedule revival. Local frozen deadline guard remains active. Video:{video_url}
''')
        print(dict(review=6,status='completed',workers=s['active_workers'],source_unchanged=True,hybrid_batches=['4/5','4/5','5/5'],video=video_url,report=str(REPORT/'RESULTS.txt')))

if __name__=='__main__':main()
