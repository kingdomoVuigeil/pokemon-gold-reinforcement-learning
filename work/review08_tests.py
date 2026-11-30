"""Run the meaningful policy, proof and process-lock regression checks."""
from pathlib import Path
import unittest,json
from datetime import datetime,timezone
from policy_lab.common import HOME
report=HOME/'hourly_reviews/20261105_073654_review08'
suite=unittest.defaultTestLoader.discover('policy_lab',pattern='verify_*.py',top_level_dir='.')
with (report/'regression_tests.txt').open('w',encoding='utf-8') as f:
    result=unittest.TextTestRunner(stream=f,verbosity=2).run(suite)
data=dict(at=datetime.now(timezone.utc).isoformat(),tests_run=result.testsRun,passed=result.testsRun-len(result.errors)-len(result.failures)-len(result.skipped),failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),successful=result.wasSuccessful())
(report/'final_test_count.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
print(json.dumps(data,indent=2))
raise SystemExit(0 if result.wasSuccessful() else 1)
