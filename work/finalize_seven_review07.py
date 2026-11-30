"""Finalize only the expired seven-hour window; never start an emulator or trainer."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib
from policy_lab.common import ROOT,HOME,read_json,write_json,FileLock,append_event
from policy_lab.control import snapshot

WINDOW=HOME/'windows/20261105_093428_seven_hours'
REPORT=WINDOW/'reviews/20261105_163428_review07'
SLOT='2026-11-05T16:34:28Z'

def manifest(evaluation):
    path=Path(evaluation);d=read_json(path);generation=path.parents[2]
    assert d['success'] and d['start_verified'] and d['final_goal_proven'] and not d['proof_errors']
    assert d['current_league_chain']==['will','koga','bruno','karen','lance']
    assert (generation/'policy.json').is_file() and Path(d['video']).is_file() and Path(d['notes']).is_file()
    assert hashlib.sha256(Path(d['end_state']).read_bytes()).hexdigest()==d['end_state_sha256']
    return dict(evaluation=str(path),lane=d['lane'],generation=d['generation'],run=d['run'],seed=d['seed'],
                actions=d['completion_actions'],frames=d['completion_frames'],params=d['params'],
                models=d['models'],canonical_start=d['start_state'],canonical_start_sha256=d['start_sha256'],
                source_archive=str(generation/'source'),frozen_policy=str(generation/'policy.json'),
                source_hashes=d['source_hashes'],video=d['video'],video_sha256=hashlib.sha256(Path(d['video']).read_bytes()).hexdigest(),
                notes=d['notes'],end_state=d['end_state'],end_state_sha256=d['end_state_sha256'],
                earlier_battle_losses=d['battles_lost'],league_retries=d['league_attempt_resets'],
                canonical=True,prepared_replay=False,neural_training=False)

def main():
    with FileLock(HOME/'review_window.lock'):
        w=read_json(HOME/'hourly_review_window.json')
        if any(r['scheduled_slot']==SLOT and r['status']=='completed' for r in w['reviews']):
            print('Final review already recorded; no duplicate finalization.');return
        assert w['completed_reviews']==6 and w['deadline_utc']=='2026-11-05T16:34:28Z' and not w['active']
        assert datetime.now(timezone.utc)>=datetime.fromisoformat(SLOT.replace('Z','+00:00'))
        review=dict(w['current_review']);assert review['number']==7 and review['scheduled_slot']==SLOT
        state=snapshot();session=Path(state['session'])
        assert str(session)==review['source_before']==review['source_after']
        assert state['phase']=='stopped' and not state['active'] and state['active_workers']==state['alive_workers']==0
        assert not state['external_job'] and not state['error'] and 'Review window ended' in state['reason']
        for relative,digest in read_json(REPORT/'source_hashes.json').items():
            assert hashlib.sha256((ROOT/relative).read_bytes()).hexdigest()==digest,relative
        audit=read_json(REPORT/'FINAL_CURRENT_SESSION_AUDIT.json');ops=read_json(REPORT/'FINAL_OPERATIONS.json')
        failures=read_json(REPORT/'FINAL_FAILURE_REVIEW.json');partials=read_json(REPORT/'deadline_partials.json')
        assert not audit['visual_review_pending'] and len(audit['rows'])==107
        assert sum(r['success'] for r in audit['rows'])==33
        assert ops['total_completed']==228 and ops['total_hall']==56 and ops['total_partial_logical']==19
        assert not ops['integrity']['issues'] and not ops['integrity']['current_source_mismatches']
        assert failures['hybrid_distinct_initial_jitter_values']==22 and len(partials['partial_games'])==4
        for r in audit['rows']:
            assert r['start_verified'] and not r['proof_errors'] and r['start_hash_matches'] and r['end_hash_matches'] and not r['source_mismatches']
            if r['success']:assert r['final_goal_proven'] and r['current_league_chain']==['will','koga','bruno','karen','lance']
        deleted=read_json(REPORT/'automation_delete_result.json')
        assert not deleted.get('isError') and any('"deleteStatus":"deleted"' in c.get('text','') for c in deleted['content'])
        assert (REPORT/'automation_before_close.toml').is_file()
        assert not Path('C:/Users/USER/.codex/automations/pok-mon-gold-hourly-policy-review-7-hours/automation.toml').exists()
        drive=read_json(REPORT/'final_drive_metadata.json')
        fastest=manifest(ROOT/ops['fastest_window_hall']['evaluation'])
        current=manifest(read_json(REPORT/'evidence_index.json')['best']['evaluation'])
        assert fastest['actions']==56087 and fastest['frames']==1346088
        assert current['actions']==56443 and current['frames']==1354632
        assert Path(fastest['video']).stat().st_size==int(drive['campaign_video']['metadata']['size'])
        assert Path(current['video']).stat().st_size==int(drive['repaired_video']['metadata']['size'])
        fastest['drive_video']=drive['campaign_video']['metadata']['url'];fastest['drive_notes']=drive['campaign_notes']['metadata']['url']
        current['drive_video']=drive['repaired_video']['metadata']['url'];current['drive_notes']=drive['repaired_notes']['metadata']['url']
        write_json(WINDOW/'BEST_VERIFIED_RUNS.json',dict(fastest_campaign=fastest,fastest_repaired_source=current,
                   note='Exact preserved development runs, not new model-weight checkpoints; no replay has been started.'))
        by_family=[]
        for lane in ['baseline','temperature','exploration','battle','hybrid']:
            rows=[r for r in audit['rows'] if r['lane']==lane]
            by_family.append(dict(lane=lane,completed=len(rows),eight_badges=sum(r['johto_badges']==8 for r in rows),
                                  elite_four=sum(r['elite_four_defeated']==4 for r in rows),hall=sum(r['success'] for r in rows)))
        assert {r['lane']:r['hall'] for r in by_family}=={'baseline':0,'temperature':0,'exploration':8,'battle':7,'hybrid':18}
        table='\n'.join(f"{r['lane']:<14} {r['completed']:>8} {r['eight_badges']:>12} {r['elite_four']:>10} {r['hall']:>8}" for r in by_family)
        sessions='\n'.join(f"{Path(r['session']).name}: {r['completed']} completed, {r['hall']} Hall, {r['unfinished_logical_trials']} interrupted" for r in ops['sessions'])
        now=datetime.now(timezone.utc).isoformat()
        text=f'''POKEMON GOLD - FINAL SEVEN-HOUR RESULTS
Window: 5 November 2026,09:34:28-16:34:28 UTC /10:34:28-17:34:28 Berlin
Final report compiled: {now}

RESULT
The full requested goal was achieved: all eight Johto badges, the Elite Four in order, Champion Lance and a new Hall of Fame entry from the unchanged zero-progress introductory save. The fastest verified run took56,087 actions /1,346,088 emulator frames. The repaired controller's fastest verified run took56,443 actions /1,354,632 frames,356actions slower. These are best observed runs, not proof of an optimal policy.
All five workers are stopped. The local deadline triggered at16:34:28.502900UTC; output finalization finished at16:34:34.537266UTC. No experiment was started after the deadline. The seven-hour heartbeat was removed through the automation tool after its configuration was archived. The window is inactive. The local dashboard remains available at http://127.0.0.1:8791/policy-search; it is not a training process.

WATCH THE TWO MAIN RESULTS
Fastest verified campaign run:56,087actions,1,346,088frames
{fastest['drive_video']}
Its changes/verification: {fastest['drive_notes']}
This earlier source run includes6 ordinary battle losses and0 League retries. It predates the later menu/trapped-escape repairs.

Fastest repaired-source run:56,443actions,1,354,632frames
{current['drive_video']}
Its changes/verification: {current['drive_notes']}
This run includes12 earlier battle losses and0 League retries. It belongs to the repaired hybrid generation3 batch that won5/5. The lead is alive at Lance defeat, and actual Hall registration follows. All ordinary losses are included; no save-state restart occurs during either canonical game.

All shared best videos and text logs are in your existing Drive folder:
https://drive.google.com/drive/folders/1QnZWDluWqT3TVBpXR6Bznn5jbvaCpO0q
Videos show actual continuous-run footage, sampled for24x silent playback with action/map/badge counters. Media duration is not game completion time. Timing starts with the first policy action after the established introductory save, excluding seeded pre-action idle. Prepared rescue videos are separate and are not counted as fresh full-game wins.

FINAL REPAIRED-SOURCE RESULTS
Exactly107 completed games,33 strict Hall finishes and4 deadline-interrupted games. The incomplete games are preserved and excluded from completed counts. The workers complete five trials per generation; the final deadline leaves some families' last generations incomplete, so the family denominators differ.
Family          Completed Eight badges  Earned E4     Hall
{table}
Elite Four counts can preserve a previously earned chain after a later loss. Only the actual final ordered five-boss sequence plus new Hall proof counts as success.

The hybrid's five complete generations finished4/5,4/5,5/5,3/5 and2/5:18 Hall runs out of25 completed development games. The two weaker final batches matter. This is not a stable100percent agent. Successful parent behavior was retained: generations4,5 and interrupted6 still inherit the generation3 five-win parent; numeric peer blending/mutation and game timing differ. The best five-win batch was not discarded.

These25 hybrid runs contain22 distinct initial reset delays, and two failure pairs have identical recorded battle/milestone/action histories. GoldEnv's seeded reset varies only1-64 initial ticks, so different numeric seeds can repeat the same actual start timing. Therefore18/25 is an observed development-run count, not25 independent trajectories or a generalization estimate. Future validation should freeze parameters and stratify unique start timings.

WHOLE SEVEN-HOUR WINDOW
Four source-frozen sessions reconcile to:
{sessions}
Total:228 completed canonical experiment games,56 Hall finishes and19 interrupted logical games,247 distinct logical trials. Forty-one completed games were the unchanged baseline, with0 Hall; guided candidates account for56/187 completed runs. This pool spans source revisions, repeated seeds and different policies; its aggregate is not one policy's win probability. The current107/33 is already included, not additional. Prepared diagnostics are excluded. No duplicate completed attempts were counted.

WHAT IMPROVED
1. Reliable ordinary route preparation: real carrier capture/Surf/Waterfall teaching, later story progression, Clair Strength readiness, and bounded actual-loss/nurse-heal refill handling.
2. Real Goldenrod TM41 acquisition and Blackthorn Cut deletion/ThunderPunch teaching in the hybrid coverage arm, with protected existing moves and actual inventory proof.
3. Bounded Lance support using existing Hyper Potions and Full Heals, requiring both exact stock debit and observed HP/status effect. All original per-encounter, spending and retry limits stayed in place.
4. Gold's graphic Pack recognition and command redraw/cursor handling. Exact-state controls stalled for2,048actions; the combined repair escaped, resumed combat and reached a prepared Hall in753actions. A separate pre-Lance continuation reached prepared Hall in1,140actions. Those rescues were then followed by fresh canonical wins.
5. Actual partial-trapping/Mean Look blocks impossible wild RUN. The old preserved Fire Spin case stalled for2,048actions; the guard won the fight in40actions without HP loss.
6. Longer five-game generations preserved successful parents and supplied repeated full-game evidence, including the repaired5/5 batch. Rewards and budget completion were never treated as full-game proof.

The experiment used labelled scripted hybrid/controller policies and parameter search over frozen neural checkpoints. No neural weights were retrained or promoted during this window. The unchanged neural baseline earned no badges in the final session; the successful full-game behavior depends on the declared scripted helpers.

WHAT REMAINS WEAK
Ordinary League losses, finite HP/PP stocks and failed carrier catches still stop many games. A critical Hyper Beam can knock out the lead from above the half-HP heal trigger; the previously observed71HP screen was damage animation, not an available command. Expanding healing thresholds or item budgets would need a controlled test, not a blanket waiver.
The final audit found a distinct Surf-menu failure: Egg-hatch dialogue remains open while the acquisition helper consumes its1,800-button budget before any fishing or ball throw. Once the hatch closes, the helper is permanently exhausted and stages at shore. That is a priority diagnosis for a later targeted saved-state test, not a repaired feature. Other Surf failures actually spend their bounded balls without catching a carrier. Identical reset timing can repeat these failures.
The last41 completed games add11 Hall wins and22 guided failures: eight League-loss stops, five PP stops, five HP stops and four four-badge Surf endpoints. Three Surf endpoints involve actual failed captures; the zero-cast/zero-ball case is the distinct menu/budget failure. Two active-battle endings in the final107 belong to the unchanged baseline, not candidate loop recurrences. The old long candidate Pack/trapped-RUN loops did not reappear, but not every menu/control issue is solved.

RECOMMENDED NEXT EXPERIMENTS - NOT STARTED
First, replay the earned good_rod checkpoint for the Egg-hatch/Surf interruption and test explicit dialogue ownership while preserving acquisition bounds. Then measure capture reliability and feasible HP/PP/supply allocation on matched earned states. Finally, evaluate a frozen winning policy on distinct held-out reset timings before promoting it. No new night, schedule, trainer or emulator was started after this window ended.

VERIFICATION AND PRESERVATION
All247 attempt end-state hashes match; all61 frozen generation source records match their archives, model manifests and canonical start. All selected neural checkpoint files remain unchanged. The final41 completed games have1,645 newly checked checkpoint sets; the four deadline partials add77 checked sets. Their actual MP4s and plaintext notes are retained, with184 newly inspected completed-run frames and8 partial frames. Earlier audits and the four older late completions are reconciled separately. No false Hall or proof error was found. Representative video inspection is not a claim that every second was manually watched; strict source-gated objectives, hashed checkpoints, battle records and actual frames support the result.
The earlier source tests remain passed, including the standard regression suite, a separate real canonical-reset check and focused menu/trap/cohort tests. Finalization made no runtime edits and started no emulator. All coordinators/workers/encoders are dead; supervisor and Gold experiment locks are released. Deadline, not plateau, stopped the final session at19/20 stagnant batches. All old checkpoints, failures, videos and source snapshots remain preserved. The sibling PokemonRedExperiments project was not changed.

LOCAL EVIDENCE AND CHANGE LOGS
Exact best-run parameters, seed, model hashes and archived source paths:
{WINDOW/'BEST_VERIFIED_RUNS.json'}
Final current-source audit:
{REPORT/'FINAL_CURRENT_SESSION_AUDIT.txt'}
Whole-window inventory/shutdown audit:
{REPORT/'FINAL_OPERATIONS.txt'}
Remaining failure analysis/reset-diversity evidence:
{REPORT/'FINAL_FAILURE_REVIEW.txt'}
Older late-tail audit:
{REPORT/'FINAL_OLD_TAIL_AUDIT.txt'}
All seven hourly reports:
'''
        for previous in w['reviews']:
            assert Path(previous['report']).is_file() and Path(previous['notes']).is_file()
            text+=f"Review{previous['number']}: {previous['report']}\n"
        text+=f"Review7: {REPORT/'RESULTS.txt'}\n"
        for path in [REPORT/'RESULTS.txt',REPORT/'notes.txt',WINDOW/'FINAL_RESULTS.txt',ROOT/'FINAL_RESULTS_20261105_SEVEN_HOURS.txt']:
            path.write_text(text,encoding='utf-8')
        write_json(REPORT/'state_at_close.json',state)
        summary=dict(window_id=w['window_id'],deadline=w['deadline_utc'],finalized_at=now,workers_running=0,
                     automation_deleted=True,whole_window=dict(completed=228,hall=56,interrupted=19),
                     repaired_source=dict(completed=107,hall=33,interrupted=4,families=by_family,hybrid_generations=[4,4,5,3,2],hybrid_completed=25,hybrid_hall=18,hybrid_distinct_reset_delays=22),
                     fastest_campaign=fastest,fastest_repaired_source=current,neural_training=False,runtime_changed=False,
                     final_report=str(WINDOW/'FINAL_RESULTS.txt'),dashboard='http://127.0.0.1:8791/policy-search')
        write_json(WINDOW/'FINAL_RESULTS.json',summary);write_json(REPORT/'review_summary.json',summary)
        review.update(status='completed',phase='final_complete_workers_stopped',completed_at=now,runtime_changed=False,
                      full_game_success=True,audit_completed_games=107,audit_hall=33,validation=by_family,
                      whole_window_completed=228,whole_window_hall=56,whole_window_partials=19,
                      best_completion_frames=1346088,best_completion_actions=56087,
                      best_repaired_source_frames=1354632,best_repaired_source_actions=56443,
                      video=fastest['video'],drive_video=fastest['drive_video'],drive_notes=fastest['drive_notes'],
                      repaired_video=current['video'],repaired_drive_video=current['drive_video'],
                      automation_deleted=True,automation_archive=str(REPORT/'automation_before_close.toml'),
                      decision='Fixed window ended; all workers stopped and artifacts preserved. Full goal verified; no further experiments or automatic continuation.')
        append_event(session,'hourly_review_completed',review)
        append_event(session,'review_window_completed',dict(deadline=w['deadline_utc'],workers_running=0,
                     completed=228,hall=56,interrupted=19,repaired_hybrid='18/25 development runs',
                     campaign_best_actions=56087,repaired_best_actions=56443,automation_deleted=True,
                     final_report=str(WINDOW/'FINAL_RESULTS.txt'),limitations='Scripted controller search, frozen neural weights; repeated reset timings, capture/menu/resource failures remain.'))
        w['reviews'].append(review);w['current_review']=review;w['completed_reviews']=7
        w.update(active=False,status='complete',finalized_at_utc=now,final_report=str(WINDOW/'FINAL_RESULTS.txt'),
                 final_summary=str(WINDOW/'FINAL_RESULTS.json'),workers_running=0,automation_deleted=True)
        write_json(HOME/'hourly_review_window.json',w)
        active=read_json(HOME/'ACTIVE_SEARCH.json')
        active.update(status='completed_bounded_window',workers_running=0,latest_review=str(REPORT/'RESULTS.txt'),review=str(REPORT/'RESULTS.txt'),
                      final_report=str(WINDOW/'FINAL_RESULTS.txt'),final_summary=str(WINDOW/'FINAL_RESULTS.json'),
                      validation='Complete:228 experiment games/56Hall across4sources; repaired107/33Hall,hybrid18/25 across4/5,4/5,5/5,3/5,2/5. Four final partials excluded. All workers stopped at original deadline.',
                      limitations='Scripted hybrid/controller search; neural weights frozen. Repeated starts and unresolved Egg/Surf/capture/resource failures prevent general reliability or optimality claims.',
                      revision='Seven-hour window finalized; no further experiment or automatic restart.',automation_deleted=True)
        write_json(HOME/'ACTIVE_SEARCH.json',active)
        final_state=read_json(REPORT/'finalization_state.json');final_state.update(stage='complete_local_results_ready',review_complete=True,final_report=str(WINDOW/'FINAL_RESULTS.txt'));write_json(REPORT/'finalization_state.json',final_state)
        with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as handle:
            handle.write(f'''

SEVEN-HOUR WINDOW COMPLETE - FINAL REVIEW7
{WINDOW/'FINAL_RESULTS.txt'}
Window inactive; all7reviews complete. Deadline16:34:28UTC stopped allworkers; no new experiment was started. Automation configuration archived and only thissevenhourheartbeat deleted through tool; no older schedule revived. Whole-window4sources:228completed,56Hall,19partials. Repairedsource107completed33Hall,4deadlinepartials;hybrid18/25 withfullbatches4/5,4/5,5/5,3/5,2/5. Only22distincthybridresetdelays; two duplicate failure histories, not25independenttrajectories. Fastestcampaign56087actions/1346088frames; repaired56443/1354632. ActualfullorderedHallproof and all videos/notes/checkpoints retained. No neural training; scriptedcontrollers over frozenweights.
Highest-priority future candidate is Egg-hatch/Surf dialogue ownership; also capture,HP/PP andheld-out unique start tests. None started afterdeadline. Preserve final states and best5/5parent. Further work requires a separate user request; never resume thisexpired window or automatically schedule another night.
''')
        print(dict(review=7,status='complete',workers=0,automation_deleted=True,completed=228,hall=56,
                   repaired_hybrid='18/25',fastest_actions=56087,report=str(WINDOW/'FINAL_RESULTS.txt')))

if __name__=='__main__':main()
