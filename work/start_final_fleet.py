"""Start only after root has reviewed handoff and exclusive smoke results."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,shutil,json
from policy_lab.common import ROOT,HOME,read_json,write_json,append_event
from policy_lab.control import snapshot,start

r=HOME/'hourly_reviews/20261105_085900_review09';s=snapshot();w=read_json(HOME/'hourly_review_window.json')
assert not s['active'] and not s['external_job'] and s['active_workers']==0
assert w['current_review']['number']==9 and w['current_review']['status']=='in_progress'
assert read_json(r/'final_test_count.json')['successful']
assert read_json(r/'canonical_smoke.json')['successful']
assert datetime.now(timezone.utc)<datetime.fromisoformat('2026-11-05T08:18:00+00:00'),'Too late for a new bounded canonical batch'
assert (r/'SOURCE_RELEASE.txt').is_file()
w['shared_horizon_actions']=81920
w['shared_horizon_reason']='Latest canonical Rising took47695-53569 actions. A bounded81920 leaves at least28351 actions for measured Tohjo/VictoryRoad/League continuation, roughly7-8min per complete development game at measured172-193actions/sec. The fixed08:32:08UTC guard preserves partial games; this is not a promise of five completed games per lane. Existing budgets and baseline actions are unchanged.'
write_json(HOME/'hourly_review_window.json',w)
manifest={}
for p in sorted((ROOT/'policy_lab').glob('*.py')):
    dest=r/'final_source_snapshot'/p.name;dest.parent.mkdir(exist_ok=True);shutil.copy2(p,dest)
    manifest[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
write_json(r/'final_source_manifest.json',manifest)
new=start({'new_session':True})
w=read_json(HOME/'hourly_review_window.json');w['current_review'].update(phase='canonical_five_family_confirmation',source_after=new['session'],source_frozen_at=datetime.now(timezone.utc).isoformat(),shared_budget=81920)
write_json(HOME/'hourly_review_window.json',w)
active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(session=new['session'],pending_review=str(r/'RESULTS.txt'),revision='Bounded League route and ordinary recovery/supply continuation undergoing canonical confirmation',limitations='Saved-game diagnostics are not canonical completion. Fixed deadline08:32:08UTC; no extension.')
write_json(HOME/'ACTIVE_SEARCH.json',active)
append_event(Path(new['session']),'final_canonical_confirmation_started',dict(review=9,source_count=len(manifest),budget=81920,deadline=w['deadline_utc'],changes=str(r/'CONTROLLER_HANDOFF.txt')))
print(json.dumps({k:new[k] for k in ('phase','session','active_workers','completed_runs')},indent=2))
