from pathlib import Path
from datetime import datetime, timezone
import hashlib, shutil
from policy_lab.common import HOME, ROOT, read_json, write_json, append_event
from policy_lab.control import snapshot

r=HOME/'hourly_reviews/20261105_085900_review09'
w=read_json(HOME/'hourly_review_window.json');s=snapshot()
assert w['completed_reviews']==8 and not s['active'] and s['active_workers']==0 and not s['external_job']
assert w['deadline_utc']=='2026-11-05T08:32:08.000Z'
r.mkdir(parents=True,exist_ok=True)
manifest={}
for p in sorted((ROOT/'policy_lab').glob('*.py')):
    dest=r/'source_before'/p.name;dest.parent.mkdir(exist_ok=True);shutil.copy2(p,dest)
    manifest[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
write_json(r/'source_before_manifest.json',manifest)
write_json(r/'before_state.json',s)
now=datetime.now(timezone.utc).isoformat()
review=dict(number=9,scheduled_slot='2026-11-05T07:36:54.751Z',trigger='in-turn catch-up of the next due hourly interval; no separate heartbeat delivery claimed',started_at=now,status='in_progress',source_before=s['session'],report=str(r/'RESULTS.txt'),phase='exclusive_earned_state_league_diagnostic')
w['current_review']=review;write_json(HOME/'hourly_review_window.json',w)
(r/'notes.txt').write_text('REVIEW 9 - due hourly continuation within the original fixed window.\n'+str(review)+'\nReview8 completed with strict eight badges8/8 but learned Waterfall5/8. All five workers drained cleanly; 15 completed games and interrupted fourth games preserved. No concurrent emulator/trainer. Main coding agent owns the only diagnostic after source-before snapshot. Baseline and model checkpoints unchanged. Test staged League continuation using a genuinely earned ready save, then canonical confirmation only if time permits. Saved-state progression is not full-game completion. Deadline08:32:08UTC unchanged.\n',encoding='utf-8')
append_event(Path(s['session']),'hourly_review_started',review)
print(review)
