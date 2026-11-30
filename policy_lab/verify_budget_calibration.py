"""Shared-budget regression checks; no emulator or real worker is launched."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from policy_lab.common import ROOT, read_json, write_json
from policy_lab.worker import horizon_for


def batch(badges):
    return [dict(generation=0, completed=True, completed_runs=5,
                 runs=[dict(completed=True, johto_badges=badges) for _ in range(5)])]


class BudgetCalibrationChecks(unittest.TestCase):
    def setUp(self):
        folder = ROOT / 'work/policy_lab_budget_calibration_checks'
        folder.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=folder)
        self.session = Path(self.temp.name)
        self.config = {'horizon': 8192}

    def tearDown(self):
        self.temp.cleanup()

    def test_all_five_lanes_share_the_calibrated_seven_badge_budget(self):
        with patch('policy_lab.worker.read_summaries', return_value=batch(7)):
            values = [horizon_for(self.config, 1, self.session) for _ in range(5)]
        self.assertEqual(values, [65536] * 5)
        self.assertEqual(read_json(self.session / 'generation_budgets/0001.json')['max_johto_badges'], 7)

    def test_eight_badges_change_only_a_subsequent_generation(self):
        with patch('policy_lab.worker.read_summaries', return_value=batch(7)):
            self.assertEqual(horizon_for(self.config, 1, self.session), 65536)
        with patch('policy_lab.worker.read_summaries', return_value=batch(8)):
            self.assertEqual(horizon_for(self.config, 1, self.session), 65536)
            self.assertEqual(horizon_for(self.config, 2, self.session), 262144)

    def test_old_budget_is_preserved_and_only_new_sessions_can_start_lower(self):
        write_json(self.session / 'generation_budgets/0001.json', {'horizon': 131072})
        with patch('policy_lab.worker.read_summaries', return_value=batch(7)):
            self.assertEqual(horizon_for(self.config, 1, self.session), 131072)
            self.assertEqual(horizon_for(self.config, 2, self.session), 131072)
            self.assertEqual(horizon_for(self.config, 1, self.session / 'new_session'), 65536)

    def test_reward_and_generic_visits_do_not_expand_the_budget(self):
        evidence = batch(0)
        for row in evidence[0]['runs']:
            row.update(shaped_return=999999, unique_maps=100, level_sum=500)
        with patch('policy_lab.worker.read_summaries', return_value=evidence):
            self.assertEqual(horizon_for(self.config, 1, self.session), 8192)


if __name__ == '__main__':
    unittest.main()
