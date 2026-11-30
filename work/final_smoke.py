"""Exclusive real canonical reset; root must own the emulator slot."""
import os, unittest, json
from datetime import datetime,timezone
from policy_lab.common import HOME,write_json
from policy_lab.control import snapshot

r=HOME/'hourly_reviews/20261105_085900_review09';s=snapshot()
assert not s['active'] and not s['external_job'] and s['active_workers']==0
os.environ['GOLD_RUN_CANONICAL_SMOKE']='1'
suite=unittest.defaultTestLoader.loadTestsFromName('policy_lab.verify_objectives.ActualCanonicalStartProof')
with (r/'canonical_smoke.txt').open('w',encoding='utf-8') as f:
    result=unittest.TextTestRunner(stream=f,verbosity=2).run(suite)
d=dict(at=datetime.now(timezone.utc).isoformat(),tests=result.testsRun,successful=result.wasSuccessful(),skipped=len(result.skipped),failures=len(result.failures),errors=len(result.errors))
assert not result.skipped
write_json(r/'canonical_smoke.json',d);print(json.dumps(d));raise SystemExit(0 if result.wasSuccessful() else 1)
