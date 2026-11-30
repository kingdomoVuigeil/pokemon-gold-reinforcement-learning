"""Finalize the original fixed window after workers have saved and stopped."""
from pathlib import Path
from datetime import datetime,timezone
import json
from policy_lab.common import HOME,read_json,write_json,append_event
from policy_lab.control import snapshot

now=datetime.now(timezone.utc);w=read_json(HOME/'hourly_review_window.json');s=snapshot()
assert now>=datetime.fromisoformat(w['deadline_utc'].replace('Z','+00:00'))
assert w['completed_reviews']==9 and not s['active'] and not s['external_job'] and s['active_workers']==0
r=HOME/'hourly_reviews/20261105_093208_final';r.mkdir(exist_ok=True)
r9=HOME/'hourly_reviews/20261105_085900_review09';a=read_json(r9/'fresh_summary.json');v=read_json(r/'video_selection.json')
assert a['session']==s['session'] and v and (r/'VISUAL_REVIEW.txt').is_file()
rows=a['runs'];done=[x for x in rows if x['completed']];c=[x for x in done if x['lane']!='baseline'];partial=[x for x in rows if not x['completed']]
all_valid=[x for x in rows if x.get('start_verified') and not x.get('proof_errors')]
max_ef=max([x.get('elite_four_defeated') or 0 for x in all_valid]+[0]);halls=sum(bool(x.get('success')) for x in c)
table=[]
for lane,d in a['validation'].items():table.append(f"{lane:12} completed={d['completed']}, interrupted={d['interrupted']}, badges={d['badges']}, actual Waterfall={d['waterfall']}, Elite Four={d['elite_four']}, Hall={d['hall']}")
result='The full-game objective was achieved in at least one verified fresh run.' if halls else 'The full-game objective was NOT achieved in a verified fresh run during this window.'
text=f'''POKEMON GOLD - FINAL TEN-HOUR POLICY REVIEW RESULTS
Original window:2026-11-04T22:32:08UTC to2026-11-05T08:32:08UTC (09:32:08Berlin).
Compiled:{now.isoformat()}
{result}

FINAL CANONICAL COMPARISON
{chr(10).join(table)}
Completed candidate games:{len(c)}. Actual eight badges:{sum((x.get('johto_badges') or 0)>=8 for x in c)}. Verified Hall wins:{halls}. Maximum strict Elite Four wins in completed OR preserved partial fresh evidence:{max_ef}/4. Champion proof in any fresh evidence:{any(x.get('champion_defeated') for x in all_valid)}. Interrupted attempts:{len(partial)}; these are saved partial games, not completed evaluations or wins.

WHAT IMPROVED
The window began with reliable first-badge behavior and a post-Falkner plateau. Explicit scripted route/combat helpers now cover Egg/aide, Bugsy, Cut, Whitney, Morty and actual Surf, Cianwood medicine/Chuck/Jasmine, Rocket Hideout/Pryce, Radio Tower, Ice Path/HM07, Clair/Dragon Fang/Rising, then real Tohjo Waterfall/Victory Road/League preparation. Each stage has retained actual MP4s, plaintext changes, earned states and objective proof. Frozen neural model weights were not retrained. These are adaptive hybrid-controller experiments, not proof of a general learned game-playing policy or optimal speed.
Before the final League revision, first two paired seeds earned strict Rising8/8 but learned Waterfall5/8. A separate third seed exposed2 Clair failures: combined previous-source Rising10/12, Waterfall learned9/12, both requirements7/12. Hybrid satisfied both3/3. These are small dependent development samples; do not claim universal reliability.

SAVED-STATE DIAGNOSTICS (SEPARATE FROM FRESH RESULTS)
The earned eight-badge continuation reached Indigo in4586actions with zero losses. The actual prepared League attempt then lost twice before an ordered Will/Koga/Bruno/Karen chain; the exact-state Lance continuation lost after546actions with Hall count0. These tests guided route/menu/recovery repairs and never counted as full-game wins. All seven diagnostic recordings, including failures, remain linked in LEAGUE_DIAGNOSTIC_AUDIT.

REMAINING LIMITATIONS
Lance combat preparation remains a demonstrated weakness in the diagnostic. The final first-seed temperature/exploration runs also exhausted healing items across retries and staged before Lance at68/197HP despite available cash; buying supplies only once was insufficient. Three earlier fresh runs lacked a Waterfall carrier; additional third-seed Clair failures skipped the XAttack helper's eligibility gate. No loss cap was raised to hide those failures. Canonical results above take precedence over all prepared tests. A completed budget or eight badges is not a Hall completion. The baseline action policy and checkpoint hashes remained unchanged; all five final lanes shared the measured81920-action budget and original deadline.
Next justified experiments, not yet implemented or claimed successful: buy ThunderPunch during the existing Goldenrod visit and teach it after actual Blackthorn Cut deletion; separately compare bounded healing purchases/refills that account for actual failed League attempts. The report includes source-backed coverage and observed HP/item evidence, not a guarantee of beating Lance. The final window was kept bounded instead of starting an unvalidated revision too close to its cutoff.

BEST ACTUAL FRESH VIDEO
Video:{v['video']}
Plaintext run log:{v['notes']}
Original evaluation:{v['source_evaluation']}
Selected:{v['lane']} game{v['run']}, seed{v['seed']}; completed={v['completed']}, badges={v['badges']}, EliteFour={v['elite_four']}, champion={v['champion']}, Hall={v['hall']}, completion_frames={v['completion_frames']}.
Uncut actual canonical recording,24x playback,no audio. Includes losses and staging. No prepared save substituted. Frame inspection:{r/'VISUAL_REVIEW.txt'}

CHANGES AND EVIDENCE
Final controller changes:{r9/'RESULTS.txt'}
Final all-game metrics/MP4/log links:{r9/'fresh_summary.json'}
Final prepared diagnostics:{r9/'LEAGUE_DIAGNOSTIC_AUDIT.txt'}
Earlier stage-by-stage results:{HOME/'hourly_review_window.json'}
Campaign progress:{r9/'CAMPAIGN_PROGRESS_SUMMARY.txt'}
Next battle diagnosis:{r9/'NEXT_BATTLE_DECISION.txt'}
Final checks:486 passed plus separately passed real canonical reset. Source/model/baseline verification:{r9/'fresh_source_validation.json'}

SHUTDOWN
Five workers are paused/stopped and their latest end states, MP4s and notes are saved. No Gold emulator experiment or trainer is active. The original ten-hour deadline is not extended. The hourly heartbeat is being disabled; its final result is recorded in automation_shutdown.json. No obsolete November2 automation was revived. The sibling PokemonRedExperiments project was not modified.
'''
(r/'FINAL_RESULTS.txt').write_text(text,encoding='utf-8')
(HOME/'FINAL_TEN_HOUR_RESULTS.txt').write_text(text,encoding='utf-8')
review=dict(number=10,scheduled_slot=w['deadline_utc'],trigger='Fixed-deadline final evaluation, original window only',started_at=now.isoformat(),completed_at=now.isoformat(),status='completed',report=str(r/'FINAL_RESULTS.txt'),video=v['video'],notes=v['notes'],source_after=s['session'],validation=a['validation'],full_game_success=bool(halls),decision='Workers paused; original bounded window complete. Disable heartbeat. No further training authorized by this window.')
append_event(Path(s['session']),'hourly_review_completed',review)
w['reviews'].append(review);w.update(active=False,completed_reviews=10,current_review=review,finished_at=now.isoformat(),final_report=review['report'],final_video=v['video'],final_goal_achieved=bool(halls));write_json(HOME/'hourly_review_window.json',w)
active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(session=s['session'],workers=0,status='paused_window_complete',latest_review=review['report'],best_verified_video=v['video'],validation=result,limitations='Read final fresh metrics and preserved failures. Frozen neural weights; scripted hybrid development. Fixed window ended.');write_json(HOME/'ACTIVE_SEARCH.json',active)
write_json(r/'final_state.json',s)
with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:f.write('\nBOUNDED WINDOW COMPLETE\n'+review['report']+'\nWorkers paused and current states preserved. Do not restart this window or revive older automations.\n')
print(json.dumps(dict(report=review['report'],video=v['video'],goal_achieved=bool(halls),candidate_games=len(c),max_elite_four=max_ef,completed_reviews=10),indent=2))
