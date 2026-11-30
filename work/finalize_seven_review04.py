"""Complete review4 after measured repairs and an audited fresh canonical win."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
from policy_lab.common import ROOT, HOME, FileLock, read_json, write_json, append_event
from policy_lab.control import snapshot

WINDOW=HOME/'windows/20261105_093428_seven_hours'
REPORT=WINDOW/'reviews/20261105_133428_review04'
SLOT='2026-11-05T13:34:28Z'

def main():
    with FileLock(HOME/'review_window.lock'):
        window=read_json(HOME/'hourly_review_window.json')
        if any(r.get('scheduled_slot')==SLOT and r.get('status')=='completed' for r in window['reviews']):
            print('Review4 already complete; preserved without duplicate append.');return
        assert window['active'] and window['completed_reviews']==3 and window['deadline_utc']=='2026-11-05T16:34:28Z'
        review=dict(window['current_review']);assert review['number']==4 and review['scheduled_slot']==SLOT
        state=snapshot();session=Path(state['session']);assert str(session)==review['source_after']
        assert state['phase']=='running' and state['active_workers']==5 and not state['error']
        assert state['config']['deadline_utc']==window['deadline_utc']
        for name,digest in read_json(REPORT/'final_source_hashes.json').items():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
        old=read_json(REPORT/'CONTINUATION_AUDIT.json');assert len(old['rows'])==67 and not old['visual_review_pending']
        assert sum(r['success'] for r in old['rows'])==22 and old['integrity']['all67_proof_errors']==0
        fresh=read_json(REPORT/'FRESH_REPAIR_CONFIRMATION.json');assert not fresh['visual_review_pending'] and fresh['session']==str(session)
        assert len(fresh['rows'])==1
        win=fresh['rows'][0];assert win['success'] and win['final_goal_proven'] and win['start_verified']
        assert win['completion_actions']==61985 and win['completion_frames']==1487640
        assert win['current_league_chain']==['will','koga','bruno','karen','lance'] and not win['proof_errors']
        assert not win['source_mismatches'] and win['start_hash_matches'] and win['end_hash_matches']
        uploads=read_json(REPORT/'drive_uploads.json');files={f['key']:f for f in uploads['files']}
        for key,name in [('video','repaired_source_fresh_rollout.mp4'),('notes','repaired_source_changes.txt')]:
            u=files[key];assert u['uploaded']['success'] and u['metadata']['id']==u['uploaded']['id']
            assert int(u['metadata']['size'])==(REPORT/name).stat().st_size
            assert u['metadata']['parent_ids']==['1QnZWDluWqT3TVBpXR6Bznn5jbvaCpO0q']
        video_url,notes_url=(files[k]['metadata']['url'] for k in ['video','notes'])
        selected=read_json(REPORT/'repaired_source_selection.json')
        assert hashlib.sha256(Path(selected['video']).read_bytes()).hexdigest()==win['video_sha256']
        now=datetime.now(timezone.utc).isoformat()
        text=f'''POKEMON GOLD - SEVEN-HOUR WINDOW, HOURLY REVIEW 4
Scheduled slot:{SLOT}; completed:{now}.
Fixed end:2026-11-05T16:34:28Z /17:34:28Europe/Berlin. No extension.
Old source session:{review['source_before']}
Repaired source session:{session}

OUTCOME
Two real stalls were diagnosed and repaired with ordinary buttons/read-only state. The repaired source then completed a fresh canonical Elite Four+Lance+Hall game in61985actions/1487640frames. It used two actual in-battle paralysis cures and one HP heal without the old item-menu stall. This is one successful confirmation, not a full-five batch or a reliability guarantee. Five workers continue under the same fixed deadline. Previous fastest56087actions/1346088frames remains faster and preserved.
This is labelled scripted hybrid/controller parameter search over frozen neural weights. No PPO or other neural retraining occurred.

FIXED OLD-SOURCE COMPARISON
Cutoff:{old['cutoff_utc']};67completed games,35new since review3;22total strictHall,10new. The prior32 are included, not additional. Each evaluation and plaintext note was read; actual159decodedframes from all35newMP4s inspected. All1522newcheckpoint sets, new start/end and frozen-source hashes match; zero proof errors. Previous32 audits reused.
                 generation1   generation2   generation3 at cutoff
Baseline Hall    0/5           0/5           0/2 incomplete
Temperature      0/5           0/5           0/2 incomplete
Exploration      2/5           1/5           0/3 incomplete
Battle           2/5           2/5           3/4 incomplete
Hybrid           5/5           4/5           2/5 complete
Hybrid generation4 has1/1 at cutoff, incomplete. Complete generation2 guided families all earned8badges/actualWaterfall; hybrid/exploration/battle4/5orderedE4, temperature4/5. Generation1 guided all20earned8badges/Waterfall/E4. Hybrid generation2 success-only median1409496frames versus1423224gen1; excluding failures from medians does not make them expected time to success. Seeds and numeric mutation differ by generation.
The best complete5-game hybrid parent remains generation1's5/5; successful flags were not forgotten. Gen3's2/5 includes two actual six-loss Clair stops plus one active Lance menu stall. Other new guided failures: fiveHP/no-item, fivePP/no-restore, fourLeague-loss caps, and one Route26 trapped-RUN stall. Guarded staging/horizon completion is failure, never Hall.

MEASURED REPAIR 1 - GRAPHIC PACK AND COMMAND REDRAW
Actual hybridg3r1/seed4110413 is alive in an active Lance encounter, not a completed Lance win. The original run spends at least22720sampledactions after a real PAR cure cycling FullHeal/party menus. Its exact81920-action endstate and originalMP4 remain intact.
Original control replay:2048actions, no combat progress. A graphic-Pack-only candidate also failed2048: it exited Pack but immediately reopened it. The second actual trace showed battle labels drawn before the cursor initializes; RAMx/y still described the prior item submenu.
Fix: exact Gold graphicPack header+active cursor sets bag; during the exact battle command-grid redraw wait withB (disabled by that menu), then derive the live commandx/y from its visible cursor. The wait happens before any candidate item helper, preserving pending cleanup. Baseline and neural observation schema are unchanged.
Combined exact-state candidate:main menu at4actions, combat progress at8, actual Lance/Hall induction after753, no loss. Full earnedpre-Lance replay independently reached Hall after1140, using two real in-battle FullHeals and two HyperPotions within existing helper limits. Ordinary prebattle recovery used one additionalFullHeal and oneHyper; total inventories5->2 and3->0. All replay MP4s/notes, including failed intermediate candidates and diagnostic cursor/probe cases, remain preserved. Prepared rescues have canonical=false/full_game_success=false and are not added to fresh win rates.

MEASURED REPAIR 2 - IMPOSSIBLE WILD RUN
Actual battleg2r3/seed4110410 is stuck atRoute26,Ponyta32,PARlead28/167HP. Both original and menu-only replays made no progress in2048actions. ActualwPlayerWrapCount=4; matching Gold TryToRunAwayFromBattle rejects escape while partially trapped/MeanLook before turn progression. RepeatingRUN cannot expire FireSpin.
Fix: search-only read-only escape_blocked from actual wild wrap count or enemyCantRun bit; normal combat while blocked, existing emergency escape allowed after it clears. TrainerRUN remains forbidden. Exact-state candidate wins the wildfight in40actions, zero flee/loss,HPstill28,StrengthPP5->4,wrap4->0. No item, HP, party, RNG or progress memory writes.

FRESH REPAIRED-SOURCE CONFIRMATION
Independent fixed cutoff:{fresh['cutoff_utc']}; onlyone closed game, hybridgeneration1game1seed4110413. Other families still pending at that audit cutoff. Newstart verified at zero-progress canonicalNewBark; all8badges,actualWaterfall,one contiguous finalWill/Koga/Bruno/Karen/Lance chain,Champion event,Hall room/status/newcounter1 andzero proof errors. Seven normal battle losses andone League retry included; no save-state restart. All59frozen source files and55checkpoint sets match; eightactualMP4frames inspect opening, fiveboss defeats andHallregistration. Root also viewed this contact sheet.
Fresh61985actions/1487640frames is NOT a speed record. Two actual in-battlePARcures (stock3->2->1) andoneHyperPotion (57->206HP,stock3->2) prove the old vulnerable path completed. At Lance defeat,actualleadPAR79/209HP; this is still a close win.
Same old failingseed is deliberate, but inherited parent temperature(.634119->.635148),exploration(.36->.30),emergencyHP(.04->.08) differ. Prepared identical-state replays isolate the repair; fresh game confirms viability, not one-variable causal gain or universal reliability. The next completefive-game cohort is still required.
Repaired-source MP4:{video_url}
Plaintext changes:{notes_url}
Local MP4:{selected['video']}
Original full evaluation:{win['evaluation']}
Original per-run notes:{win['notes']}
Fastest prior canonical MP4:https://drive.google.com/file/d/1F-uDAO35X2VU7AnpheHFc2cEladPN-P8/view?usp=drivesdk
Uploads read back with correct IDs,sizes andexisting results-folder parent. No sharing permissions changed. Media is actual uncut24x,silent; game timing is emulatorframes after first policy action at the established introductory save, seeded pre-action idle excluded.

VALIDATION AND SOURCE PRESERVATION
Changed onlypolicy_lab/policies.py runtime plusnewverify_command_redraw.py regression module. Full578checks:577passed,oneopt-in canonical smoke skipped. A separate fresh-process real canonical-reset smoke passed;27finalfocused menu/trap/cohort tests passed after adding only explanatory per-run rationale. An initial same-process smoke remained skipped because its decorator was already imported; archived and corrected with the fresh process. No unresolved test failures.
Routes, selectedmodel files/modelinputlayout, startstate, source objective gates, itemacquisition, HP/PAR budgets, initial7500/refill6000/reserve3000, one refill, threeLeague/sixClairlosses,horizon81920 andresourceguards remain unchanged. Baseline skips these candidate actions and its parameterdictionary remains exact. All newguided eval notes include the repair explanation.
Oldfleet gracefullydrained to71closed,0workers; fourclosures after the67-game audit are retained separately (one reportedhybridHall), not silently folded into this reviewed denominator. Five interrupted games retain actualMP4/notes/endstates and are not completed trials. See drained_tail_and_partials.json. No overlapping diagnostic/trainer/supervisor launched. Newsource session froze successful completed parent evidence and the originaldeadline before fiveworkers restarted; oldsource/checkpoints/videos/failures are preserved.

WHAT REMAINS AND NEXT REVIEW
Keep this repaired source for fresh five-game confirmation. EarlierClairlosses andfiniteHP/PPfailures remain unsolved; do not raise caps blindly. The infeasible initialIndigo5Hyper+2FullHeal+Revive basket is exactlyONEoldcase among67, not repeatednewfailures. A feasible fourHyper+twoFullHeal+Revive7500allocation is only a separate future hypothesis; no supply readiness or budget was waived now.
Plateau counts milestones rather than speed; inspect explicitly if it pauses, never silently clear/raise it or label a fasterHall as a newbadge. This newsource session has its own inherited evidence andnormal finiteguard, not another timewindow.
Liveclose phase:{state['phase']},workers:{state['active_workers']},completed:{state['completed_runs']},reportedHall:{state['successes']},resources:{state['resources']}. Later live closures are outside the fixedone-game new-source visual audit and belong to the next comparison.
Nextreview14:34:28UTC; final16:34:28UTC unchanged. Leave this heartbeat active for remaining authorizedreviews. At finaldeadline preserve/drainworkers, compile bestvideos and logs, markwindowinactive andarchive/delete onlythisheartbeat as instructed. Never extend or revive old schedules.

ARTIFACT INDEX
CONTINUATION_AUDIT.txt/json,NEW_ARTIFACT_INTEGRITY.json,actual_frames/;
FAILURE_ANALYSIS.txt,INHERITANCE_RELIABILITY_REVIEW.txt;
diagnostics/*/rollout.mp4+notes.txt+evaluation.json,PREPARED_REPAIR_AUDIT.txt/json;
FRESH_REPAIR_CONFIRMATION.txt/json,fresh_repair_frames/;
source_snapshot/,final_source/,final_source_hashes.json;
regression_tests.txt/json,canonical_smoke.txt/json,final_focused_tests.txt/json;
drain_state.json,drained_tail_and_partials.json,launch_state.json,state_at_close.json,drive_uploads.json.
'''
        (REPORT/'RESULTS.txt').write_text(text,encoding='utf-8');(REPORT/'notes.txt').write_text(text,encoding='utf-8')
        write_json(REPORT/'state_at_close.json',state)
        summary=dict(old_fixed_cutoff=old['cutoff_utc'],old_completed67=True,old_hall22=True,old_comparison=old['summary'],new_fixed_cutoff=fresh['cutoff_utc'],new_completed=1,new_hall=1,new_completion_actions=61985,new_completion_frames=1487640,prepared_excluded=True,runtime_changed=True,neural_training=False,source_before=review['source_before'],source_after=str(session),best_frames=1346088,video_url=video_url,notes_url=notes_url)
        write_json(REPORT/'review_summary.json',summary)
        review.update(status='completed',completed_at=now,phase='repaired_source_first_canonical_confirmed',full_game_success=True,validation=old['summary'],audit_cutoff=old['cutoff_utc'],audit_completed_games=67,audit_hall=22,fresh_confirmation=str(REPORT/'FRESH_REPAIR_CONFIRMATION.json'),fresh_completion_actions=61985,fresh_completion_frames=1487640,best_completion_frames=1346088,video=selected['video'],drive_video=video_url,drive_notes=notes_url,drive_uploads=str(REPORT/'drive_uploads.json'),decision='Two measured stalls repaired; prepared A/B and one fresh canonical Hall validated. Continue repaired five-game cohorts, preserve previous fastest56087 and fixed deadline.')
        append_event(session,'hourly_review_completed',review)
        window['reviews'].append(review);window['current_review']=review;window['completed_reviews']=4
        window['latest_verified_source_session']=str(session);window['latest_verified_video']=selected['video'];window['latest_verified_drive_video']=video_url
        window['best_verified_completion_frames']=min(window['best_verified_completion_frames'],1346088)
        write_json(HOME/'hourly_review_window.json',window)
        active=read_json(HOME/'ACTIVE_SEARCH.json')
        active.update(session=str(session),validation='Review4: fixed old67games/22Hall, hybrid full batches5/5 then4/5 then2/5. Two actual menu/trapped-RUN stalls repaired; new source first canonicalhybrid61985actionsHall confirmed, fullfive pending. Previous56087 remains fastest.',revision='Review4 measured graphic Pack/command-redraw and blocked-wild-escape repairs; baseline/model/route/retry/supplylimits unchanged.',latest_review=str(REPORT/'RESULTS.txt'),review=str(REPORT/'RESULTS.txt'),latest_verified_video=selected['video'],latest_verified_drive_video=video_url,latest_verified_drive_notes=notes_url,status='running_repaired_source_canonical_confirmation',limitations='Frozen neural weights/scripted hybrid controller search; one new canonical seed is not batch reliability; prepared rescues excluded. Best prior56087 source preserved.')
        write_json(HOME/'ACTIVE_SEARCH.json',active)
        with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as handle:
            handle.write(f'''

SEVEN-HOUR REVIEW4 COMPLETE - TWO ACTUAL STALLS REPAIRED AND FRESH HALL CONFIRMED
{REPORT/'RESULTS.txt'}
NEW active session:{session}
Old fixed67/22Hall audit kept separate from late4closed/5partials and new fresh confirmation. ExactLanceend2048stuck; graphic-only2048failed; graphic+commandredraw fix753preparedHall, fullpreLance1140preparedHall. WildRUN trap actualWrapCount4; old2048stuck,newguard40actionwin. New canonical hybrid seed4110413:61985actions/1487640frames,2actualPARcures+1Hyper,7losses/1Leagueretry,strict orderedHall. Winning5/5parent retained; numericparams differ, noexact whole-gameA/B or reliabilityclaim. Oldbest56087/1346088stillfastest. No neuraltraining, baseline/routes/caps unchanged. Full578checks577pass+1optinskip; separate canonical smoke pass and27finalfocusedpass.
Read FRESH_REPAIR_CONFIRMATION andPREPARED_REPAIR_AUDIT. Keep repaired source for full five games; do not blindly raise Clair/supply loss limits. InitialIndigo basket shortfall remains one old case, not fixed now. Current deadline16:34:28UTC, next14:34:28UTC unchanged. No overlapping emulators. Watch plateau explicitly, do not reset window. Repaired video:{video_url}
''')
        print(dict(review=4,status='completed',workers=state['active_workers'],session=str(session),best_frames=1346088,repaired_fresh_actions=61985,video=video_url,report=str(REPORT/'RESULTS.txt')))

if __name__=='__main__':main()
