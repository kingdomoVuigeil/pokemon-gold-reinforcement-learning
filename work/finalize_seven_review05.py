"""Close review5 without disturbing the successfully running repaired source."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
from policy_lab.common import ROOT,HOME,read_json,write_json,FileLock,append_event
from policy_lab.control import snapshot

WINDOW=HOME/'windows/20261105_093428_seven_hours'
REPORT=WINDOW/'reviews/20261105_143428_review05'
SLOT='2026-11-05T14:34:28Z'

def main():
    with FileLock(HOME/'review_window.lock'):
        w=read_json(HOME/'hourly_review_window.json')
        if any(r['scheduled_slot']==SLOT and r['status']=='completed' for r in w['reviews']):
            print('Review5 already complete; no duplicate event.');return
        assert w['active'] and w['completed_reviews']==4 and w['deadline_utc']=='2026-11-05T16:34:28Z'
        review=dict(w['current_review']);assert review['number']==5 and review['scheduled_slot']==SLOT
        s=snapshot();session=Path(s['session']);assert str(session)==review['source_before']==review['source_after']
        assert s['phase']=='running' and s['active_workers']==5 and not s['error']
        assert s['config']['deadline_utc']==w['deadline_utc']
        for relative,digest in read_json(REPORT/'source_hashes.json').items():
            assert hashlib.sha256((ROOT/relative).read_bytes()).hexdigest()==digest,relative
        initial=read_json(REPORT/'CONTINUATION_AUDIT.json');assert len(initial['rows'])==21 and not initial['visual_review_pending']
        assert initial['integrity_summary']['proof_errors_all21']==0
        full=read_json(REPORT/'first_generation_index.json');extra=read_json(REPORT/'FIRST_GENERATION_AUDIT.json')
        assert len(full['rows'])==25 and len(full['new_evaluations'])==4 and not extra['visual_review_pending']
        assert (REPORT/'FIRST_GENERATION_AUDIT.txt').is_file()
        assert {r['lane']:r['hall'] for r in full['summary']}=={'baseline':0,'temperature':0,'exploration':2,'battle':1,'hybrid':4}
        for r in full['rows']:
            assert r['start_verified'] and not r['proof_errors'] and not r['error']
            if r['success']:assert r['final_goal_proven'] and r['current_league_chain']==['will','koga','bruno','karen','lance']
        media=read_json(REPORT/'video_selection.json');d=read_json(media['evaluation'])
        assert d['success'] and d['completion_actions']==58944 and d['completion_frames']==1414656
        assert hashlib.sha256(Path(media['video']).read_bytes()).hexdigest()==media['sha256']
        upload=read_json(REPORT/'drive_uploads.json');files={f['key']:f for f in upload['files']}
        for key,name in [('video','best_repaired_source_rollout.mp4'),('notes','best_repaired_source_changes.txt')]:
            f=files[key];assert f['uploaded']['success'] and f['uploaded']['id']==f['metadata']['id']
            assert int(f['metadata']['size'])==(REPORT/name).stat().st_size
            assert f['metadata']['parent_ids']==['1QnZWDluWqT3TVBpXR6Bznn5jbvaCpO0q']
        video_url,notes_url=(files[k]['metadata']['url'] for k in ['video','notes'])
        now=datetime.now(timezone.utc).isoformat()
        table='\n'.join(f"{r['lane']:<14} {r['completed']:>3} {r['eight_badges']:>12} {r['waterfall']:>11} {r['elite_four']:>10} {r['hall']:>7}" for r in full['summary'])
        text=f'''POKEMON GOLD - SEVEN-HOUR WINDOW, REVIEW 5
Scheduled slot: {SLOT}
Completed: {now}
Active session: {session}
Fixed end: 16:34:28 UTC / 17:34:28 Berlin on 5 November 2026. No extension.

DECISION
Keep the repaired source running for further five-game generations. Its first complete hybrid generation reached the Hall of Fame in four of five fresh games. Actual failures show ordinary combat losses and finite resource stops; the previously repaired long item-menu and trapped-RUN loops did not recur in this reviewed cohort. There is no new correctness defect warranting another fleet stop. No runtime code, parameters, checkpoints, resource budgets or retry caps were changed this review, and no diagnostic emulator or neural trainer was started.

COMPLETE FIRST GENERATION
Fixed complete-generation cutoff: {full['cutoff_utc']}. Exactly five completed games per family, shared seeds 4110413-4110417. Later generations are excluded from this matrix.
Family         Games Eight badges   Waterfall  Earned E4    Hall
{table}
The four guided families total 7/20 Hall, all20 earned eight badges and actually used Waterfall, and19 earned an ordered four-member Elite Four chain at some point. Historical partial progress after later losses is not full-game success. The unchanged baseline remains0/5 badges/Hall. Hybrid4/5 is a small development sample, not a general80percent reliability guarantee or an optimal policy claim.

The initial fixed21-game audit at {initial['cutoff_utc']} contains7 Hall,20 newly reviewed games plus the previously audited hybrid game1. Its paired first-four results are hybrid3/4, exploration2/4, battle1/4, temperature0/4 andbaseline0/4. A separate four-game supplement closes all five-game cohorts at25. These overlapping21 and25 snapshots must not be added together. All four extra games fail; later generation closures remain separate and belong to the next scheduled comparison.

TIMING AND VIDEO
First-generation hybrid winning action counts:61985,58985,58944,64304. Best is hybrid game4 seed4110416 at58944actions/1414656frames. Its four-success median is60485actions/1451640frames; that excludes the failure and is not expected time to success.
The historical campaign record remains56087actions/1346088frames in the preserved earlier source. The new upload represents the fastest audited repaired-source game in this fixed first-generation sample, not a new overall record. Later live successes are not silently substituted into this frozen audit.
Watch: {video_url}
Plain-text changes and no-change rationale: {notes_url}
Local actual MP4: {media['video']}
Original per-game notes: {d['notes']}
Original evaluation: {media['evaluation']}
Earlier overall fastest: https://drive.google.com/file/d/1F-uDAO35X2VU7AnpheHFc2cEladPN-P8/view?usp=drivesdk
This selected game includes{d['battles_lost']} ordinary battle losses and{d['league_attempt_resets']} League retry. Actual uninterrupted gameplay uses the unchanged zero-progress introductory save, with strict canonical start and a new ordered final Will/Koga/Bruno/Karen/Lance/Hall sequence. Normal losses are included; prepared save-state rescues are excluded. Video is silent at24x playback. Emulator timing starts at the first policy action after that start, excluding seeded pre-action idle; media duration is not game completion time.
Drive metadata readback verified both file IDs, sizes and the existing results folder. Previous videos remain intact and sharing permissions were not changed.

WHAT THE REMAINING HYBRID FAILURE SHOWED
Game3 seed4110415 loses to Bruno twice, then defeats Bruno/Karen on the third attempt and loses to Lance. Actual footage verifies Flamethrower learning/use; this is not a missing fire-move regression. At the last ready command the paralyzed lead has121/200HP, above the half-HP healing threshold. Dragonite47 uses Hyper Beam; the video explicitly shows a critical hit and HP reaches zero. The71HP image is intermediate damage animation, not a player command. Two actual paralysis cures were already used, with exact stock4->3->2 and status clearance. The HP helper had no eligible living command below half HP; zero uses does not indicate a broken helper.
Increasing a healing threshold might change that outcome but consumes finite supplies sooner and needs its own matched earned-state experiment. This case does not justify raising item, cure or loss caps during a cohort that is already winning.

OTHER FAILURES AND POSSIBLE NEXT EXPERIMENTS
The initial21-game snapshot has eight deliberate League-loss stages and two PP/no-restore stages at Karen. Last-frontier losses include seven Lance endpoints and one Karen endpoint, not a claim that every individual attempt lost there. The first two hybrid attempts actually lost at Bruno. Source helpers restored real PP earlier; stock was exhausted later. No new Indigo purchase failure or shortfall is reported. The previous infeasible initial Indigo basket remains one historical case, not newly repeated evidence.
The four supplemental failures and their actual video/source checks are recorded separately in FIRST_GENERATION_AUDIT. Full-batch terminal categories and checkpoint totals are available there rather than inferred from the earlier partial matrix.
Future candidates include measured earlier Bruno/Karen support, a modestly earlier Lance HP trigger, or a feasible declared Indigo allocation under the same cash cap. These are hypotheses, not adopted changes. Blanket PP waivers remain inappropriate: progress still requires viable actual attacks. Continue meaningful complete-game comparisons rather than increasing budgets or retry limits.

PROOF, VIDEO AND INTEGRITY
All25 evaluations and plain-text notes are retained and were read. The initial20 new games have882 checkpoint sets, all state/proof hashes correct,59 frozen source files per run matching, matching start/end hashes, and zero proof errors in all21. Prior hybrid game1's55-checkpoint audit is reused. The independent four-game supplement validates the remaining games and videos. Canonical proof requires actual boss identities/rooms/results, a contiguous final five-win chain, Champion event and new Hall status/counter. Reward, eight badges, action-budget completion and historical League wins alone do not satisfy it.
The initial audit inspected92 actual decoded MP4 frames across20 new recordings. A separate failure review inspected42 actual frames, including the final critical hit. The four supplemental videos are inspected in the complete-generation audit. Root viewed the selected win's canonical opening, five boss scenes/Hall and the critical-hit sequence. A final white fade alone was never accepted as evidence.
All current runtime hashes still match the review-start snapshot and the review4 source freeze. All four neural checkpoint files and canonical start match. Successful helper flags and same-family parents remain inherited; the hybrid retains the prior5/5 parent, and the comparison baseline remains fixed. Same old failure seeds4110413/4110414/4110417 now reach Hall, but inherited temperature/exploration/emergency parameters differ from the old failed generation, so this is matched-seed development evidence rather than a one-variable causal A/B.

OPERATIONS AND HANDOFF
This remains labelled scripted hybrid/controller parameter search over frozen neural weights. No actual neural retraining or model promotion occurred. With unchanged code, new emulator tests were unnecessary: review4's577 standard passes, separate real canonical-reset smoke and27 final focused passes remain applicable; current hashes plus real fresh recordings validate this no-change decision.
At close: phase{s['phase']}, five workers, {s['completed_runs']} live closed games and{s['successes']} reported Hall finishes. These newer dashboard counts can exceed the fixed25-game audited matrix. Resources:{s['resources']}. Plateau:{s['plateau']['stagnant_batches']}/{s['plateau']['limit']}, reached:{s['plateau']['reached']}. It measures milestones rather than speed; inspect a pause explicitly before any restart. Do not clear or raise it blindly.
No fleet stop, extra supervisor, concurrent trainer or emulator diagnostic was launched. Every generation remains five completed trials, successors keep prior successful behavior and locked shared findings. Preserve all earlier sources/states/videos/failures. Next review15:34:28UTC; final16:34:28UTC unchanged. On the final deadline, drain safely, retain partial states/MP4s/notes, compile honest best verified results, mark the window inactive and archive/delete only this seven-hour heartbeat as instructed. No extension or obsolete automation revival.

ARTIFACTS
CONTINUATION_AUDIT.txt/json; FIRST_GENERATION_AUDIT.txt/json; first_generation_index.json;
actual_frames/; FAILURE_REVIEW.txt/json; LANCE_FINAL_HIT_ACTUAL.png;
RELIABILITY_REVIEW.txt/json; source_snapshot/; source_hashes.json;
video_selection.json; best_repaired_source_rollout.mp4; best_repaired_source_changes.txt;
drive_uploads.json; state_at_start.json; state_at_close.json; review_summary.json.
'''
        (REPORT/'RESULTS.txt').write_text(text,encoding='utf-8');(REPORT/'notes.txt').write_text(text,encoding='utf-8')
        write_json(REPORT/'state_at_close.json',s)
        summary=dict(initial_cutoff=initial['cutoff_utc'],initial_completed=21,complete_generation_cutoff=full['cutoff_utc'],complete_generation_games=25,comparison=full['summary'],runtime_changed=False,neural_training=False,source=str(session),selected_video=media,video_url=video_url,notes_url=notes_url,campaign_best_frames=1346088,decision='continue_same_repaired_source')
        write_json(REPORT/'review_summary.json',summary)
        review.update(status='completed',completed_at=now,runtime_changed=False,full_game_success=True,validation=full['summary'],audit_cutoff=full['cutoff_utc'],audit_completed_games=25,audit_hall=7,best_completion_frames=1346088,best_repaired_source_actions=58944,best_repaired_source_frames=1414656,video=media['video'],drive_video=video_url,drive_notes=notes_url,drive_uploads=str(REPORT/'drive_uploads.json'),decision='Preserve successful source: hybrid4/5, no recurring long control loops; genuine combat/resource failures require separate measured tactics. Continue within original deadline.')
        append_event(session,'hourly_review_completed',review)
        w['reviews'].append(review);w['current_review']=review;w['completed_reviews']=5
        w['latest_verified_video']=media['video'];w['latest_verified_drive_video']=video_url
        w['best_verified_completion_frames']=min(w['best_verified_completion_frames'],1346088)
        write_json(HOME/'hourly_review_window.json',w)
        active=read_json(HOME/'ACTIVE_SEARCH.json')
        active.update(validation='Review5 complete first-generation5games/family: hybrid4/5Hall,exploration2/5,battle1/5,temperature0/5,baseline0/5. All20guided8badges/Waterfall;19earnedE4. Best first-generation repaired58944actions; campaign56087unchanged.',revision='Review5 no source change: repeated canonical Hall and no recurrence of repaired loops; preserve source for further five-game generations.',latest_review=str(REPORT/'RESULTS.txt'),review=str(REPORT/'RESULTS.txt'),latest_verified_video=media['video'],latest_verified_drive_video=video_url,latest_verified_drive_notes=notes_url,status='running_repaired_source_extended_confirmation',limitations='Scripted hybrid/controller search over frozen neural weights. Fixed25-game generation excludes later live results;4/5development games is not general reliability. Earlier campaign record remains56087.')
        write_json(HOME/'ACTIVE_SEARCH.json',active)
        with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as handle:
            handle.write(f'''

SEVEN-HOUR REVIEW5 COMPLETE - REPAIRED HYBRID4/5, SOURCE PRESERVED
{REPORT/'RESULTS.txt'}
Active session remains:{session}
Complete first generation, shared seeds4110413-4110417: hybrid4/5Hall, exploration2/5,battle1/5,temperature0/5,baseline0/5. All20guided eightbadges/actualWaterfall;19earnedE4. Initial21-game audit and supplemental4-game closure overlap, so do not add21+25. Prepared rescues excluded. Source unchanged; no emulator diagnostic, trainer or fleet restart. Current source best audited in this first-generation sample58944actions/1414656frames; earlier campaign56087/1346088 remains faster. Later-generation live results require their own next-review cutoff.
Actual hybrid failure: two Bruno losses then Lance critical HyperBeam from ready121/200HP;71HP was damage animation, not a missed halfHP command. TwoPARcures used; no new menu/trapped-flee loop. Read FIRST_GENERATION_AUDIT, FAILURE_REVIEW and RELIABILITY_REVIEW. No blanket PP/cap/stock increase adopted. Keep successful source for further five-game comparisons. Next15:34:28UTC, end16:34:28UTC unchanged; inspect plateau explicitly if reached, never reset the time window. Video:{video_url}
''')
        print(dict(review=5,status='completed',workers=5,session=str(session),source_unchanged=True,hybrid_hall='4/5',video=video_url,report=str(REPORT/'RESULTS.txt')))

if __name__=='__main__':main()
