from pathlib import Path
from datetime import datetime,timezone
import json
from policy_lab.common import HOME,LANES,read_json,write_json,append_event
from policy_lab.control import snapshot

folder=HOME/'windows/20261105_093428_seven_hours';w=read_json(HOME/'hourly_review_window.json');s=snapshot();session=Path(s['session'])
assert w['window_id']==folder.name and w['active'] and s['active'] and s['active_workers']==5
assert (folder/'STARTUP_FRESH_AUDIT.txt').is_file(),'Require actual MP4 visual/objective audit before accepted comparison'
rows=[]
for lane in LANES:
    p=session/'lanes'/lane/'generation_0001/run_01/attempt_01/evaluation.json';d=read_json(p)
    assert d['completed'] and d['start_verified'] and not d['proof_errors'] and d['video_verified']
    assert Path(d['video']).is_file() and Path(d['notes']).is_file()
    rows.append(dict(lane=lane,seed=d['seed'],badges=d['johto_badges'],waterfall=d.get('waterfall_used'),elite_four=d['elite_four_defeated'],champion=d['champion_defeated'],hall=d['hall_of_fame'],success=d['success'],losses=d['battles_lost'],flees=d['battles_fled'],steps=d['steps'],evaluation=str(p),video=d['video'],notes=d['notes']))
tests=read_json(folder/'startup_tests.json');source=read_json(folder/'startup_source_validation.json')
lines=[f"{r['lane']:12} badges={r['badges']}, Waterfall={r['waterfall']}, best ordered Elite Four={r['elite_four']}/4, Lance={r['champion']}, Hall={r['hall']}, losses={r['losses']}, flees={r['flees']}" for r in rows]
text=f'''SEVEN-HOUR CONTINUATION - STARTUP AND FIRST FRESH COMPARISON
Recorded:{datetime.now(timezone.utc).isoformat()}
Explicit authorization: continue seven hours with hourly checks.
Original fixed window:09:34:28UTC to16:34:28UTC5Nov2026, ending17:34:28Europe/Berlin.
First scheduled review10:34:28UTC (11:34Berlin); seven hourly reviews total. Initial preparation/fresh validation is startup, not a counted hourly review. Prior ten-hour window and final results are archived and untouched.

FLEET
Session:{session}
Five live local workers; five completed trials per generation, successor inheritance and locked shared journal. Shared frozen horizon81920. Stop locally at the immutable deadline even if the final heartbeat is delayed. Dashboard:http://127.0.0.1:8791/policy-search.

ADOPTED CHANGES
1. Waterfall Poliwag preparation uses one verified purchase of12PokéBalls for2400 instead of5GreatBalls for3000; source catch mechanics give the target equivalent per-ball odds. The actual throw cap is12 with original1600action/20cast/2target limits. Safe weakening remains. Do not advance beyond an exhausted missing carrier. Exact quantity/cash proof, generic telemetry and actual capture/cleanup remain required. The earned failed-seed replay caught Poliwag after12-ball shopping,2KrabbyBubblePP and actualHP49→36, using1ball. A single replay does not prove future reliability.
2. One exact-deficit Indigo refill may follow a genuinely observed League loss and ordinary nurse restoration. Initial7500 plus one additional6000 maximum,3000reserve, finite1400lifetime shopbuttons. Actual inventory/cash proof, nurse HP/status/PP proof and production3-loss cap retained. Real replay bought one needed HyperPotion for1200 following a Bruno loss. This is supply recovery, not a claim of winning Lance.
3. ThunderPunch ordinary purchase, Cut deletion and actual teaching are implemented as an OPTIONAL default-disabled candidate. Prepared tests failed before reaching Lance, so this fleet does not test that candidate and no battle improvement is claimed. Future review may design a controlled comparison; do not silently turn it on or call the source-proven move an optimized policy.

VALIDATION
{tests['passed']} standard checks passed;{tests['skipped']} opt-in real-emulator test skipped in that suite. Separate actual canonical reset passed. All five lanes share{source['source_count']} frozen source files. Reference model hashes, canonical asset, baseline action parameters and seed schedule match the prior comparison. Neural weights remain frozen; these are labelled scripted hybrid/controller policy experiments.
Prepared diagnostics retained all actual MP4s, plaintext changes/outcomes, failed menus, states and hashes. Actual footage reviewed in STARTUP_DIAGNOSTIC_AUDIT; successful saved-state tests were not substituted for canonical runs.

FIRST FRESH PAIRED SEED4110400
{chr(10).join(lines)}
These are five closed canonical development games, one seed per family, not independent confirmation. Best ordered League progress is separate from final current/reset chain. No goal completion is inferred from budget exhaustion, badge count or historical wins combined across losses. Original videos and notes are retained for every result.
Detailed actual frame/proof audit:{folder/'STARTUP_FRESH_AUDIT.txt'}
All first-game video/evaluation/note links:{folder/'startup_first_comparison.json'}

NEXT
Second games are already running. Leave source frozen while the fleet runs. First hourly review should compare all available five-game batches and second/new paired seeds, diagnose remaining Lance losses and carrier/recovery behavior, then stop/drain before any justified changes. A higher reward or finished budget is not a reason to promote a policy. Preserve current and previous evidence. Final review stops workers and disables only the new seven-hour heartbeat; no automatic renewal.
'''
(folder/'STARTUP_RESULTS.txt').write_text(text,encoding='utf-8');(session/'review_changes.txt').write_text(text,encoding='utf-8')
write_json(folder/'startup_first_comparison.json',dict(at=datetime.now(timezone.utc).isoformat(),session=str(session),runs=rows,kind='first paired development seed',full_game_success=any(x['success'] for x in rows)))
for row in rows:
    with Path(row['notes']).open('a',encoding='utf-8') as f:f.write('\nSEVEN-HOUR STARTUP CHANGES / RATIONALE / FIRST COMPARISON: '+str(folder/'STARTUP_RESULTS.txt')+'\n')
w['startup'].update(status='completed_initial_validation_fleet_running',report=str(folder/'STARTUP_RESULTS.txt'),validated_at=datetime.now(timezone.utc).isoformat(),first_seed=4110400,first_comparison=str(folder/'startup_first_comparison.json'));write_json(HOME/'hourly_review_window.json',w)
active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(latest_review=str(folder/'STARTUP_RESULTS.txt'),validation='First seed:4/4candidates8badges+Waterfall+orderedEliteFour;0Lance/Hall. Initial capture/refill changes tested; ThunderPunch disabled/unproven. More paired games running.');write_json(HOME/'ACTIVE_SEARCH.json',active)
append_event(session,'seven_hour_startup_validation_completed',dict(window_id=w['window_id'],report=str(folder/'STARTUP_RESULTS.txt'),rows=rows,deadline=w['deadline_utc']))
with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:f.write('\nSTARTUP VALIDATED; FLEET RUNNING\n'+str(folder/'STARTUP_RESULTS.txt')+'\nFirst fresh paired seed: four candidates have8badges, actualWaterfall, orderedEliteFour4; noLance/Hall. Baseline0. ThunderPunch candidate is intentionally disabled/unproven. Carrier and refill changes are the active comparison. Second games running. Read actual video audit and all available new data at review1. Startup is not a completed scheduled hourly review. Fixed16:34:28UTC deadline.\n')
print(json.dumps(dict(report=str(folder/'STARTUP_RESULTS.txt'),phase=s['phase'],workers=s['active_workers'],deadline=w['deadline_utc'],completed_hourly_reviews=w['completed_reviews']),indent=2))
