"""Finish scheduled review 3 using a fixed audited cohort; no runtime mutation."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
from policy_lab.common import HOME, ROOT, FileLock, append_event, read_json, write_json
from policy_lab.control import snapshot

SLOT = '2026-11-05T12:34:28Z'
WINDOW = HOME / 'windows/20261105_093428_seven_hours'
REPORT = WINDOW / 'reviews/20261105_123428_review03'

def main():
    with FileLock(HOME / 'review_window.lock'):
        window = read_json(HOME / 'hourly_review_window.json')
        if any(r.get('scheduled_slot') == SLOT and r.get('status') == 'completed' for r in window['reviews']):
            print('Review already complete; no duplicate event or window update.')
            return
        assert window['active'] and window['completed_reviews'] == 2
        assert window['deadline_utc'] == '2026-11-05T16:34:28Z'
        review = dict(window['current_review'])
        assert review['number'] == 3 and review['scheduled_slot'] == SLOT
        state = snapshot()
        session = Path(state['session'])
        assert str(session) == review['source_before'] == review['source_after']
        assert state['phase'] == 'running' and state['active_workers'] == 5 and not state.get('error')
        assert state['config']['deadline_utc'] == window['deadline_utc']
        assert not state['plateau']['reached']
        for relative, expected in read_json(REPORT / 'source_hashes.json').items():
            assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected, relative
        audit = read_json(REPORT / 'CONTINUATION_AUDIT.json')
        assert len(audit['rows']) == 32 and audit['generation1_all25_completed']
        assert not audit['visual_review_pending'] and not audit['runtime_changed'] and not audit['emulators_launched']
        integrity = audit['integrity_summary']
        assert integrity['proof_error_count'] == 0 and integrity['all_canonical_starts']
        assert integrity['all_start_and_end_hashes_match'] and integrity['all_frozen_source_files_match']
        assert integrity['all_checkpoint_state_hashes_match'] and all(integrity['actual_model_files_match'].values())
        assert integrity['notes_with_plain_text_change_rationale'] == 32
        generation1 = {r['lane']: r for r in audit['summary'] if r['generation'] == 1}
        assert {k: v['hall'] for k, v in generation1.items()} == {'baseline': 0, 'battle': 2, 'exploration': 2, 'hybrid': 5, 'temperature': 0}
        best = audit['fastest']
        assert best['completion_actions'] == 56087 and best['completion_frames'] == 1346088
        evaluation = read_json(Path(best['video']).with_name('evaluation.json'))
        assert evaluation['start_verified'] and evaluation['final_goal_proven'] and evaluation['success']
        assert not evaluation['proof_errors'] and evaluation['hall_of_fame_entries'] == 1
        assert evaluation['current_league_chain'] == ['will', 'koga', 'bruno', 'karen', 'lance']
        assert evaluation['battles_lost'] == 6 and evaluation['league_attempt_resets'] == 0
        exported = REPORT / 'fastest_verified_rollout.mp4'
        assert exported.stat().st_size == 33162753
        assert hashlib.sha256(exported.read_bytes()).hexdigest() == 'ed041732a7f764dc6929e3ac3ae85a02b0dbcd4ed7fa7c848677453f9baf69fc'
        uploaded = read_json(REPORT / 'drive_uploads.json')
        files = {f['key']: f for f in uploaded['files']}
        for key, local in [('video', exported), ('notes', REPORT / 'fastest_verified_changes.txt')]:
            item = files[key]
            assert item['uploaded']['success'] and item['metadata']['id'] == item['uploaded']['id']
            assert int(item['metadata']['size']) == local.stat().st_size
            assert item['metadata']['parent_ids'] == ['1QnZWDluWqT3TVBpXR6Bznn5jbvaCpO0q']
        video_url, notes_url = (files[k]['metadata']['url'] for k in ['video', 'notes'])
        now = datetime.now(timezone.utc).isoformat()
        text = f'''POKEMON GOLD - SEVEN-HOUR WINDOW, HOURLY REVIEW 3
Scheduled slot: {SLOT}; completed: {now}
Fixed authorized end: 2026-11-05T16:34:28Z / 17:34:28 Europe/Berlin. No extension.
Active session: {session}

OUTCOME AND DECISION
Preserve the successful source and keep the same five-worker fleet running. No controller/runtime change, fleet restart, additional emulator diagnostic, or neural training this review. The first complete hybrid generation won all five canonical games. Later successor failures remain real and preserved. Further complete generations are warranted within this existing deadline; no claim of universal reliability or an optimal policy.

COMPLETE FIRST GENERATION: SHARED SEEDS 4110403-4110407
Family          Completed   Eight badges   Waterfall   Ordered E4   Lance+Hall
Baseline        5           0              0           0            0
Temperature     5           5              5           5            0
Exploration     5           5              5           5            2
Battle          5           5              5           5            2
Hybrid          5           5              5           5            5
Total guided Hall: 9/20. These contain review2's earlier paired games; do not add those twice. Baseline remains unchanged. Hybrid first-generation frames: 1454424,1423224,1421304,1478904,1392000; median1423224. Medians include only successes, not expected time to success.

LATER GENERATION: SEPARATE INCOMPLETE COMPARISON
The fixed audit cutoff is {audit['audit_time_utc']}, 32 completed games total, not a moving dashboard count. Later seven games: hybrid2/3, battle1/2, exploration0/1, temperature0/1; no closed baseline generation2 game at that cutoff. Hybrid cumulative7/8 is descriptive, not a fixed-parameter or independent test. Successors inherit winning helper flags but mutate numeric settings and use later seeds. All 32 evaluations and plaintext notes were read. Later jobs continue and belong to the next audit.

FASTEST VERIFIED CANONICAL FULL GOAL
Hybrid generation2 game1 seed4110408: 56087 actions /1346088 emulator frames. This is75432frames,5.31percent fewer than the prior shared59230action/1421520frame run. Strict evidence verifies canonical zero-progress start, all8badges, actualWaterfall, contiguous Will/Koga/Bruno/Karen/Lance wins, Champion event and new Hall counter1 with room/status evidence. Six earlier battle losses are included; zero League resets. Not a deathless run, prepared Hall replay, reward-only result or action-budget success.
Timing starts at first policy action after the established canonical introductory state; seeded pre-action idle excluded. Actual uncut silent MP4 has24x playback, so media duration is not game completion time. The best is observed, not mathematically optimal. New seeds and mutation prevent attributing speed to one scalar or ThunderPunch alone.
Video: {video_url}
Plaintext changes and verification: {notes_url}
Local MP4: {exported}
Original evaluation: {Path(best['video']).with_name('evaluation.json')}
Original notes: {best['notes']}
Video SHA256: ed041732a7f764dc6929e3ac3ae85a02b0dbcd4ed7fa7c848677453f9baf69fc
Hall/end state SHA256: 221cad3a0f736241e234a6e91676a947b1809cb3385790bd2452e10fbccfebae
Drive upload metadata readback verified both file IDs, sizes and existing results folder; no permission changes were made.

ACTUAL VIDEO AND INTEGRITY REVIEW
216 representative frames decoded and inspected across22 newly closed MP4s; review2's10 paired games retain their previous actual video audit. Wins show actual boss portraits, defeat dialogue and Hall registration. Baseline remains at Elm's Lab; failed Karen/Lance/Indigo states are preserved and are not Hall wins. All32 starts and end hashes match, all59 frozen source files and four neural checkpoint files match. All1486 recorded checkpoint state/proof/frame sets exist and hash correctly. No proof errors. Raw every-action trainer IDs/Hall bytes are not separately serialized; audit combines unchanged objective-gated source, battle outcomes and actual video without loading another emulator.

FAILURES AND NEXT MEASURED OPTIONS
Hybrid generation2 game3 fails at Karen/Houndoom with three League losses and only3E4, despite the first5/5. Video diagnosis includes a Curse-depleted second attempt and full-health third attempt with Strength misses and Houndoom healing/Crunch. Do not blindly raise loss or potion limits. If repeated later, a bounded ordinary switch/Curse-accuracy reset could be tested separately.
Exploration generation2 game1 has a concrete initial shop feasibility failure: fiveHyper6000 +twoFullHeal1200 leaves300 under the7500tripcap; mandatoryRevive1500 remains short, cash7570/reserve3000. With no League loss, refill is ineligible. Future narrow option: prioritize a feasible bundle or defer optionalRevive, preserving actual spend/effect gates. No cap/gate waived this review.
Battle generation2 game1 exhausts HP stock/refill at Lance; temperature generation2 game1 loses to Bruno. First-generation11guidedfailures: seven resource-staging, four League-loss-staging. Failed-budget idle is experiment-throughput waste, not slower winning-game timing.
Profiling: battles roughly60percent of winning actions,43Center visits/~4358actions7.3percent; TP acquisition/teaching~344actions0.6percent. Earlier rival/Morty/Whitney losses are larger opportunities than shaving the useful coverage detour. No new grind, PP waiver or Awakening policy adopted.

OPERATIONS AND HANDOFF
Live close snapshot: phase{state['phase']}, {state['active_workers']}workers, {state['completed_runs']}closed games/{state['successes']}reported successes. These newer live rows are not substituted into the frozen32-game audited denominator. Resources: {state['resources']}. Plateau{state['plateau']['stagnant_batches']}/{state['plateau']['limit']}, not reached. This guard counts milestones, not fasterHall times; inspect next review if it pauses. Do not blindly clear/raise it. Source mutation requires graceful drain and a new source-frozen session.
No source change means no duplicate runtime test suite was needed; hash checks plus current real canonical recorded trials validate this no-change decision. Fixed horizon81920, resource guards, finite retry caps and local deadline remain intact. No overlapping supervisor, emulator or trainer started. Neural weights remain frozen: labelled scripted hybrid/controller parameter search.
Next scheduled review13:34:28UTC; final16:34:28UTC unchanged. Leave heartbeat active until the bounded window ends; then preserve/drain workers, report best verified media and archive/delete only this heartbeat as instructed.

SUPPORTING ARTIFACTS
CONTINUATION_AUDIT.txt/json; ALL_CHECKPOINT_INTEGRITY.json; actual_frames/; FASTEST_VERIFIED_CANDIDATE.json; CONTROLLER_SPEED_PROFILE.txt/json; FAILED_RUN_TAILS.json; RELIABILITY_PERFORMANCE_REVIEW.txt; GUARD_HASH_CHECKS.json; GENERATION_NOTES_AUDIT.json; drive_uploads.json; state_at_close.json.
'''
        (REPORT / 'RESULTS.txt').write_text(text, encoding='utf-8')
        (REPORT / 'notes.txt').write_text(text, encoding='utf-8')
        write_json(REPORT / 'state_at_close.json', state)
        write_json(REPORT / 'review_summary.json', dict(audit_cutoff=audit['audit_time_utc'], completed_games=32, generation_comparison=audit['summary'], integrity=integrity, fastest=best, live_only=dict(completed=state['completed_runs'],successes=state['successes']), runtime_changed=False, neural_training=False, decision='continue_same_source', video_url=video_url, notes_url=notes_url))
        review.update(status='completed', completed_at=now, full_game_success=True, best_completion_frames=1346088, best_completion_actions=56087, validation=audit['summary'], audit_cutoff=audit['audit_time_utc'], audit_completed_games=32, runtime_changed=False, video=str(exported), drive_video=video_url, drive_notes=notes_url, drive_uploads=str(REPORT/'drive_uploads.json'), decision='Continue successful frozen source; complete-five hybrid5/5, later2/3; faster strict canonical Hall verified. Fixed deadline unchanged.')
        append_event(session, 'hourly_review_completed', review)
        window['current_review'] = review
        window['reviews'].append(review)
        window['completed_reviews'] = 3
        window['best_verified_completion_frames'] = min(window.get('best_verified_completion_frames', 1346088), 1346088)
        window['best_verified_completion_actions'] = 56087
        window['best_verified_video'] = str(exported)
        window['best_verified_drive_video'] = video_url
        window['best_verified_drive_notes'] = notes_url
        write_json(HOME/'hourly_review_window.json', window)
        active = read_json(HOME/'ACTIVE_SEARCH.json')
        active.update(validation='Review3 fixed first-generation5games/family: hybrid5/5Hall, exploration2/5,battle2/5,temperature0/5,baseline0/5. Later hybrid2/3. Best strict canonical56087actions/1346088frames; successful source continues.', revision='Review3 no runtime change: extend proven source confirmation and measure complete-game speed.', latest_review=str(REPORT/'RESULTS.txt'), review=str(REPORT/'RESULTS.txt'), best_verified_video=str(exported), best_verified_drive_video=video_url, best_verified_drive_notes=notes_url, best_verified_completion_frames=1346088, limitations='Scripted hybrid/controller parameter search with frozen neural weights;32-game audit cutoff separate from later live games;5/5development seeds not universal reliability.', status='running_verified_hall_speed_search')
        write_json(HOME/'ACTIVE_SEARCH.json', active)
        with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:
            f.write(f'\n\nSEVEN-HOUR REVIEW3 COMPLETE - FULL FIVE-GAME HYBRID5/5, FASTER HALL\n{REPORT / "RESULTS.txt"}\nSame session/source preserved. Generation1fivepairedgames: baseline0/5,temperature0/5,exploration2/5,battle2/5,hybrid5/5Hall. Latergeneration frozen32gamecutoff hybrid2/3,battle1/2; no universal reliability. Newbest56087actions/1346088frames5.31percentfaster, actualorderedHallproof and6earlierlosses/0Leagueresets. Drive:{video_url}\nRead actual32-game audit before including latercompletedresults. No runtime/emulator/trainerchange. Documented KarenCurse/accuracy and initialIndigoReviveshortfall remain unmodified hypotheses; plateauignores speedandmaypause, inspectbeforeanyrestart. Next13:34:28UTC; end16:34:28UTC unchanged. Do not stop merelybecauseHallwon orrestartanewwindow.\n')
        print({'review':3,'status':'completed','report':str(REPORT/'RESULTS.txt'),'source_preserved':str(session),'best_frames':1346088,'workers':state['active_workers'],'video':video_url})

if __name__ == '__main__':
    main()
