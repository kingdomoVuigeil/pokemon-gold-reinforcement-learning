"""A helper's reporting failure must not erase its evaluation evidence."""
import unittest
from types import SimpleNamespace
from policy_lab.worker import policy_diagnostics


class TelemetryEvidenceChecks(unittest.TestCase):
    def test_absent_reporting_does_not_affect_baseline(self):
        self.assertEqual(policy_diagnostics(SimpleNamespace()), {})

    def test_exact_failure_and_remaining_budget_are_retained(self):
        evidence={'capture': {'failure': 'no_existing_balls', 'balls_remaining': 1, 'complete': False}}
        self.assertEqual(policy_diagnostics(SimpleNamespace(telemetry=lambda:evidence)), evidence)

    def test_broken_or_unserializable_reporting_is_recorded_without_raising(self):
        def broken():raise RuntimeError('helper reporting failure')
        for getter in (broken, lambda:{'invalid': object()}, lambda:[], lambda:{'invalid':float('nan')}):
            self.assertIn('telemetry_error', policy_diagnostics(SimpleNamespace(telemetry=getter)))


if __name__=='__main__':unittest.main()
