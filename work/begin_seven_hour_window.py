"""Archive the completed window and establish the user's new bounded request."""
from pathlib import Path
from datetime import datetime,timedelta,timezone
import hashlib,shutil,json
from policy_lab.common import ROOT,HOME,read_json,write_json,append_event
from policy_lab.control import snapshot

start=datetime.fromisoformat('2026-11-05T09:34:28+00:00');end=start+timedelta(hours=7)
window_id='20261105_093428_seven_hours';folder=HOME/'windows'/window_id
s=snapshot();old=read_json(HOME/'hourly_review_window.json')
assert not s['active'] and s['active_workers']==0 and not s['external_job']
assert not old['active'] and old['completed_reviews']==10
assert not folder.exists(),'Do not create duplicate bounded windows'
folder.mkdir(parents=True);previous=folder/'previous_window';previous.mkdir()
for name in ('hourly_review_window.json','HOURLY_REVIEW_BRIEF.txt','ACTIVE_SEARCH.json','control.json'):
    shutil.copy2(HOME/name,previous/name)
write_json(folder/'before_state.json',s)
manifest={}
for p in sorted((ROOT/'policy_lab').glob('*.py')):
    target=folder/'source_before'/p.name;target.parent.mkdir(exist_ok=True);shutil.copy2(p,target)
    manifest[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
write_json(folder/'source_before_manifest.json',manifest)
slots=[(start+timedelta(hours=n)).isoformat().replace('+00:00','Z') for n in range(1,8)]
w=dict(version=3,window_id=window_id,active=True,authorized_request='Okay continue for 7 hours with the system where you check once an hour',started_at_utc=start.isoformat().replace('+00:00','Z'),deadline_utc=end.isoformat().replace('+00:00','Z'),timezone='Europe/Berlin',hours=7,scheduled_slots=slots,completed_reviews=0,reviews=[],current_review=None,stop_at_end=True,objective='Defeat Elite Four and Champion Lance and enter Hall of Fame in fewest emulator frames',window_folder=str(folder),previous_window_archive=str(previous),baseline_session=s['session'],automation_id=None,shared_horizon_actions=81920,shared_horizon_reason='Measured prior canonical Rising47695-53569actions plus League continuation. Keep81920forcontrolled paired comparisons unless actual route timing justifies change; no old frozen budget overwritten.',startup=dict(status='in_progress',started_at=datetime.now(timezone.utc).isoformat(),phase='targeted_controller_repairs',notes=str(folder/'STARTUP_NOTES.txt')))
write_json(HOME/'hourly_review_window.json',w)
brief=f'''POKEMON GOLD - NEW SEVEN-HOUR REVIEW WINDOW
Explicit user request: {w['authorized_request']}
Window ID:{window_id}
Start:{w['started_at_utc']} =10:34:28Berlin5Nov2026.
Fixed end:{w['deadline_utc']} =17:34:28Berlin5Nov2026.
Seven scheduled reviews:{', '.join(slots)}
This is a new explicit authorization. The previous ten-hour window is complete and archived at:{previous}
Read this brief, hourly_review_window.json,control.json,ACTIVE_SEARCH.json,the shared log,current session/worker states and new completed evaluation.json/notes.txt first. Use active control session; do not hard-code old sessions. Dashboard:http://127.0.0.1:8791/policy-search.

GOAL AND KNOWN BLOCKERS
Goal: actual canonical Elite Four+Lance+Hall, speed in emulator frames. Prior final two paired seeds:8/8candidateeightbadges,5/8actualWaterfall,4/8orderedEliteFour,0/8Lance/Hall. Baseline0/2badges. Five interrupted third games are partial, not completed games.
Next evidence-backed work: (1) Goldenrod TM41 purchase at mandatory visit, actual Blackthorn Cut deletion and ThunderPunch teaching toTyphlosion, then measured Lance A/B; (2) exact-deficit bounded retry-aware Indigo supplies, preserve current3loss cap; (3) reliable actualWaterfallcarrier/learning gate and capture diagnosis. Read previous final NEXT_BATTLE_DECISION and audits. Do not treat hypotheses as fixes before actual replay and fresh confirmation.

WORK RULES
Gold only:{ROOT}. Do not touch siblingPokemonRedExperiments. Keep5localpolicyfamilies,5completedgamespergeneration and shared locked findings; successor retains proven behavior. Preserve baseline parameters/checkpoints/canonical start and all old source snapshots/states/MP4/notes. Frozen neural weights plus labelled scripted controllers are not neural retraining. Report actual neural training separately if introduced.
Every evaluation, including failures/no-change, must retain actualMP4 and plaintext explanation of changes,rationale,outcome. Inspect decodedMP4frames and strict game milestones, not reward or finished budgets. Prepared-save diagnostics are distinct from uninterrupted canonical starts. Strict orderedLeague/Lance/Hall proof remains unchanged.
Only oneGoldexperimentlock owner. Do not launch duplicate supervisors/overlapping diagnostics/trainers. Gracefully drain fleet before changing frozen runtime; newsource-frozen sessions inherit prior evidence. Other coding agents may support isolated files; main owns the sole diagnostic emulator until root releases. Respect resourceguards/plateau/losslimits; diagnose pauses before restart. Avoid thousands of identical failures and blindbudgetincreases.
At each due review: compare fivefamilies, identify bottleneck, implement+test justified adjustments, re-evaluate, write timestamped report under {folder/'reviews'}, append through policy_lab.common.append_event and record scheduledslot/status/outcome inwindowJSON. Deduplicate slots; onlycompletedreviews count. Preserve interrupted work and resume it safely.

DEADLINE
Fixed end16:34:28UTC, noextension. Stop launching newlongtasks nearend. Onseventhreview OR first invocation at/afterdeadline, evaluate, gracefullypauseworkers preservingcurrentstates/MP4/notes, compile bestverifiedvideo+changelogs+honestmilestones, markwindowinactive anddisable THIS newheartbeat withautomation_update. Never automatically renew or reviveobsoleteNovember2/oldtenhourautomations. A lateinvocation finalizes safely.

OPERATIONS
Python:.venv/Scripts/python.exe. frompolicy_lab.controlimportsnapshot,stop,start. Inspectprocesses+lock first. start({{'new_session':True}})freezescurrentnewwindowdeadline; neverresumeexpiredoldsession. Window guard enforcesdeadline locally evenifheartbeatlate. Sourcebefore:{folder/'source_before'}.
Sharedjournal:{HOME/'SHARED_LOG.txt'}
Currentstartupnotes:{folder/'STARTUP_NOTES.txt'}
'''
(HOME/'HOURLY_REVIEW_BRIEF.txt').write_text(brief,encoding='utf-8');(folder/'SEVEN_HOUR_REVIEW_BRIEF.txt').write_text(brief,encoding='utf-8')
(folder/'STARTUP_NOTES.txt').write_text('Newsevenhourwindow authorized. Priorwindow/config/brief/activesearch archived; actualoldsession remainsstopped. Initialtargetedchanges underway under explicit file/emulator ownership. No newfleetstarted until meaningful tests, ordinary-menu diagnostics, canonical smoke and frozen sourceverification. Start09:34:28UTC;hardend16:34:28UTC.\n',encoding='utf-8')
active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(status='preparing_new_seven_hour_window',hourly_review_deadline=w['deadline_utc'],review_window=str(folder),pending_window=window_id,validation='Previous results retained; new ThunderPunch/supply/capture work is not yet verified.');write_json(HOME/'ACTIVE_SEARCH.json',active)
append_event(Path(s['session']),'new_bounded_window_authorized',dict(window_id=window_id,start=w['started_at_utc'],deadline=w['deadline_utc'],hours=7,archive=str(previous),notes=w['startup']['notes']))
print(json.dumps(dict(window_folder=str(folder),deadline=w['deadline_utc'],slots=slots),indent=2))
