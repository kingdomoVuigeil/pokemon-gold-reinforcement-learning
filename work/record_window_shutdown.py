from pathlib import Path
from datetime import datetime,timezone
import tomllib
from policy_lab.common import HOME,read_json,write_json
from policy_lab.control import snapshot

path=Path(r'C:\Users\USER\.codex\automations\pok-mon-gold-hourly-policy-review-10-hours\automation.toml')
c=tomllib.loads(path.read_text(encoding='utf-8'));assert c['status']=='PAUSED'
assert c['id']=='pok-mon-gold-hourly-policy-review-10-hours'
s=snapshot();assert not s['active'] and not s['external_job'] and s['active_workers']==0
r=HOME/'hourly_reviews/20261105_093208_final';r9=HOME/'hourly_reviews/20261105_085900_review09'
record=dict(at=datetime.now(timezone.utc).isoformat(),automation_id=c['id'],status=c['status'],method='Codex automation_update tool; local configuration read-back verified',workers=s['active_workers'],phase=s['phase'],deadline_utc='2026-11-05T08:32:08.000Z')
write_json(r/'automation_shutdown.json',record)
for p in (r/'FINAL_RESULTS.txt',HOME/'FINAL_TEN_HOUR_RESULTS.txt'):
    text=p.read_text(encoding='utf-8').replace('The hourly heartbeat is being disabled; its final result is recorded in automation_shutdown.json.','The hourly heartbeat was disabled with automation_update and verified PAUSED; confirmation is in automation_shutdown.json.')
    text+='\nINDEPENDENT FINAL AUDITS\n'+str(r9/'SECOND_CANONICAL_FRESH_AUDIT.txt')+'\n'+str(r9/'DEADLINE_PARTIAL_AUDIT.txt')+'\nFinal combined candidate sample:8/8 eight badges,5/8 actual Waterfall ascents,4/8 strict ordered Elite Four completion,0/8 Lance/Hall; two paired development seeds and correlated controller families. Five deadline-interrupted third games are separate partial evidence, never completed wins.\n'
    p.write_text(text,encoding='utf-8')
w=read_json(HOME/'hourly_review_window.json');assert w['completed_reviews']==10 and not w['active'];w['automation_shutdown']=record;write_json(HOME/'hourly_review_window.json',w)
print(record)
