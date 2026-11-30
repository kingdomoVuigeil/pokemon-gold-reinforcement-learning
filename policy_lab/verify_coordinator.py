"""Meaningful isolated checks for journal races, process ownership and five-run gates."""
import json
from contextlib import ExitStack, nullcontext
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from policy_lab.common import ROOT, PYTHON, FileLock, append_event, read_json, write_json, process_identity, alive
from policy_lab.common import evidence_index, update_evidence_index, freeze_prior_knowledge, read_summaries
from policy_lab.supervisor import ChildJob, validated_generation, plateau_progress, deadline_timestamp, deadline_pause_reason


class CoordinatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = ROOT / 'work/policy_lab_control_checks'
        base.mkdir(parents=True, exist_ok=True)
        cls.folder = Path(tempfile.mkdtemp(prefix='verify_', dir=base))

    def test_five_concurrent_writers_keep_every_complete_record(self):
        session = self.folder / 'journal'
        session.mkdir()
        (session / 'SHARED_LOG.txt').write_text('OBJECTIVE STARTING PROMPT\n', encoding='utf-8')
        jobs = [subprocess.Popen([str(PYTHON), '-m', 'policy_lab.verify_coordinator', '--writer', str(session), str(i)],
                    cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
                for i in range(5)]
        for job in jobs:
            out, err = job.communicate(timeout=30)
            self.assertEqual(job.returncode, 0, err.decode())
        lines = (session / 'shared_events.jsonl').read_text().splitlines()
        self.assertEqual(len(lines), 100)
        records = [json.loads(line) for line in lines]
        self.assertEqual(len({(r['data']['writer'], r['data']['sequence']) for r in records}), 100)
        self.assertTrue((session / 'SHARED_LOG.txt').read_text().startswith('OBJECTIVE STARTING PROMPT'))

    def test_live_process_identity_cannot_match_stale_creation_time(self):
        identity = process_identity(os.getpid())
        self.assertTrue(identity)
        self.assertTrue(alive(dict(pid=os.getpid(), process_identity=identity)))
        self.assertFalse(alive(dict(pid=os.getpid(), process_identity='not-the-same-process')))

    def test_second_lock_is_rejected(self):
        path = self.folder / 'duplicate.lock'
        with FileLock(path):
            with self.assertRaises(RuntimeError):
                with FileLock(path, timeout=0):
                    pass
        with FileLock(path, timeout=0):
            pass

    def test_owned_job_closes_only_its_child(self):
        sentinel = subprocess.Popen([str(PYTHON), '-c', 'import time;time.sleep(20)'], cwd=ROOT,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
        owned = ChildJob()
        child = subprocess.Popen([str(PYTHON), '-c', 'import time;time.sleep(20)'], cwd=ROOT,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            owned.assign(child)
            owned.close()
            child.wait(timeout=5)
            self.assertIsNone(sentinel.poll(), 'An unrelated process was terminated')
        finally:
            owned.close()
            if child.poll() is None:
                child.terminate()
            sentinel.terminate()
            sentinel.wait(timeout=5)

    def test_five_game_gate_rejects_duplicates_partials_and_changed_provenance(self):
        session = self.folder / 'validation'
        folder = session / 'lanes/baseline/generation_0001'
        frozen = dict(params={'temperature': 0}, models={'early': 'fixture'}, source_hashes={'worker.py': 'abc'},
                      horizon=10, base_seed=100, goal='hall_of_fame')
        write_json(folder / 'policy.json', frozen)
        rows = []
        for number in range(1, 6):
            attempt = folder / f'run_{number:02d}/attempt_01'
            attempt.mkdir(parents=True)
            (attempt / 'rollout.mp4').write_bytes(b'ISOLATED TEST FIXTURE - NOT A GAME VIDEO')
            (attempt / 'notes.txt').write_text('Isolated coordinator test fixture, never a gameplay result.')
            row = dict(completed=True, phase='complete', video_verified=True, lane='baseline', generation=1, run=number,
                seed=99+number, params=frozen['params'], models=frozen['models'], source_hashes=frozen['source_hashes'],
                goal=frozen['goal'], horizon=10, video=str(attempt/'rollout.mp4'), notes=str(attempt/'notes.txt'),
                evaluation=str(attempt/'evaluation.json'))
            write_json(attempt / 'evaluation.json', row)
            rows.append(row)
        result = dict(completed=True, phase='complete', completed_runs=5, lane='baseline', generation=1,
                      runs=rows, params=frozen['params'], models=frozen['models'])
        write_json(folder / 'generation_summary.json', result)
        self.assertTrue(validated_generation(session, 'baseline', 1))
        result['runs'][-1] = rows[0]
        write_json(folder / 'generation_summary.json', result)
        self.assertIsNone(validated_generation(session, 'baseline', 1))
        result['runs'] = list(rows[:4]) + [dict(rows[0], run=5, completed=False)]
        write_json(folder / 'generation_summary.json', result)
        self.assertIsNone(validated_generation(session, 'baseline', 1))


class ReliabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = ROOT / 'work/policy_lab_control_checks'
        base.mkdir(parents=True, exist_ok=True)
        cls.folder = Path(tempfile.mkdtemp(prefix='reliability_', dir=base))

    def trial(self, session, run, **changes):
        path = session / f'lanes/hybrid/generation_0001/run_{run:02d}/attempt_01/evaluation.json'
        data = dict(lane='hybrid', generation=1, run=run, completed=True, phase='complete',
                    video_verified=True, start_verified=True, success=False,
                    egg_delivered=True, violet_reached=True, badges=0, steps=100,
                    longest_stationary_streak=1200, unnecessary_flees=0,
                    params={'temperature': .5}, rank=[0, 0, 0, 0, 1, 3, -100])
        data.update(changes)
        write_json(path, data)
        return path, data

    def test_cached_index_ignores_partial_and_updates_when_a_trial_finishes(self):
        session = self.folder / 'index'
        first, _ = self.trial(session, 1)
        self.trial(session, 2, completed=False, phase='stopped')
        index = evidence_index(session)
        self.assertEqual(len(index['runs']), 1)
        import policy_lab.common as common
        with mock.patch.object(common, 'read_json', side_effect=AssertionError('Cached snapshot reparsed JSON')):
            self.assertEqual(len(evidence_index(session)['runs']), 1)
        third, _ = self.trial(session, 3)
        update_evidence_index(session, evaluation=third)
        self.assertEqual(len(evidence_index(session)['runs']), 2)
        self.assertEqual(read_json(first)['steps'], 100, 'Original evidence was modified')

    def test_completed_batch_backfills_a_missed_trial_event_without_double_counting(self):
        session = self.folder / 'missed_trial_event'
        self.assertFalse(evidence_index(session)['runs'])
        rows = []
        for number in range(1, 6):
            path, row = self.trial(session, number)
            row['evaluation'] = str(path)
            write_json(path, row)
            rows.append(row)
            if number != 3:
                update_evidence_index(session, evaluation=path)
        self.assertEqual(len(evidence_index(session)['runs']), 4)
        summary = session / 'lanes/hybrid/generation_0001/generation_summary.json'
        write_json(summary, dict(completed=True, completed_runs=5, lane='hybrid', generation=1,
            params={'temperature': .5}, aggregate_rank=[0, 1], finished=20, runs=rows))
        originals = {row['evaluation']: Path(row['evaluation']).read_bytes() for row in rows}
        update_evidence_index(session, summary=summary)
        restored = evidence_index(session)['runs'].copy()
        self.assertEqual(len(restored), 5)
        update_evidence_index(session, summary=summary)
        self.assertEqual(evidence_index(session)['runs'], restored)
        self.assertTrue(all(Path(path).read_bytes() == raw for path, raw in originals.items()))

    def test_new_session_inherits_compact_prior_batches_with_original_provenance(self):
        old, new = self.folder / 'old', self.folder / 'new'
        write_json(old / 'config.json', {'version': 1})
        rows = [self.trial(old, i)[1] for i in range(1, 6)]
        summary = old / 'lanes/hybrid/generation_0001/generation_summary.json'
        write_json(summary, dict(completed=True, completed_runs=5, lane='hybrid', generation=1,
            params={'temperature': .5}, aggregate_rank=[0, 1], finished=20, runs=rows))
        inherited = freeze_prior_knowledge(new, old)
        self.assertEqual(len(inherited['summaries']), 1)
        row = read_summaries(new)[0]
        self.assertEqual((row['generation'], row['origin_generation']), (0, 1))
        self.assertEqual(row['source_session'], str(old))
        self.assertTrue(all(r['violet_reached'] for r in row['runs']))
        self.assertEqual(row['runs'][0]['longest_stationary_streak'], 1200)
        with self.assertRaises(FileExistsError):
            freeze_prior_knowledge(new, old)

    def test_speed_only_changes_do_not_reset_global_plateau(self):
        rows = [dict(completed=True, start_verified=True, egg_delivered=True,
                     updated=10, steps=1000),
                dict(completed=True, start_verified=True, egg_delivered=True,
                     updated=150, steps=500)]
        batches = [dict(completed=True, completed_runs=5, finished=t) for t in range(20, 220, 10)]
        result = plateau_progress(rows, batches)
        self.assertEqual(result['stagnant_batches'], 20)
        self.assertEqual(result['last_new_milestone_at'], 10)
        # A fresh badge in a completed trial resets even before its batch ends.
        rows.append(dict(completed=True, start_verified=True, johto_badges=1, updated=205))
        self.assertEqual(plateau_progress(rows, batches)['stagnant_batches'], 1)

    def test_inherited_progress_sets_floor_without_hiding_new_badge(self):
        historical = [dict(runs=[dict(egg_delivered=True, violet_reached=True, badges=0)])]
        batches = [dict(completed=True, completed_runs=5, finished=20)]
        rows = [dict(completed=True, start_verified=True, egg_delivered=True, violet_reached=True, updated=19)]
        self.assertEqual(plateau_progress(rows, batches, inherited=historical, created=10)['stagnant_batches'], 1)
        rows.append(dict(completed=True, start_verified=True, badges=1, updated=21))
        self.assertEqual(plateau_progress(rows, batches, inherited=historical, created=10)['stagnant_batches'], 0)


class ReviewDeadlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = ROOT / 'work/policy_lab_control_checks'
        base.mkdir(parents=True, exist_ok=True)
        cls.folder = Path(tempfile.mkdtemp(prefix='deadline_', dir=base))
        cls.deadline = '2026-11-05T08:32:08.000Z'
        cls.epoch = deadline_timestamp({'deadline_utc': cls.deadline})

    def test_new_search_freezes_only_an_active_future_window(self):
        from policy_lab.control import review_window_config
        window = dict(active=True, deadline_utc=self.deadline, automation_id='fixture')
        frozen = review_window_config(window, self.epoch - 1)
        self.assertEqual(frozen['deadline_utc'], self.deadline)
        self.assertEqual(frozen['review_automation_id'], 'fixture')
        self.assertEqual(review_window_config(window, self.epoch), {})
        self.assertEqual(review_window_config(window, self.epoch + 1), {})
        window.update(active=False, deadline_utc='2099-01-01T00:00:00Z')
        self.assertEqual(review_window_config(window, self.epoch), {})
        self.assertIsNone(deadline_pause_reason(frozen, self.epoch - .001))
        self.assertTrue(deadline_pause_reason(frozen, self.epoch), 'Changing the window extended an old session')
        self.assertIsNone(deadline_pause_reason({}, self.epoch))
        with self.assertRaises(ValueError):
            review_window_config(dict(active=True, deadline_utc='2026-11-05T08:32:08'), self.epoch - 1)

    def test_review_horizon_override_is_validated_scoped_and_frozen(self):
        from policy_lab.control import review_window_config
        window=dict(active=True,deadline_utc=self.deadline,shared_horizon_actions=81920,
                    shared_horizon_reason='Measured Rising at 47.7k-53.6k actions')
        frozen=review_window_config(window,self.epoch-1)
        self.assertEqual(frozen['shared_horizon_actions'],81920)
        self.assertIn('81920',frozen['horizon_policy'])
        window['shared_horizon_actions']=98304
        self.assertEqual(frozen['shared_horizon_actions'],81920)
        for invalid in (True,False,None,'81920',81920.0,0,8191,262145):
            window['shared_horizon_actions']=invalid
            with self.assertRaises(ValueError):review_window_config(window,self.epoch-1)
            self.assertEqual(review_window_config(window,self.epoch),{})
            self.assertEqual(review_window_config(dict(window,active=False),self.epoch-1),{})
        for invalid in ('',[], 'x'*1001):
            with self.assertRaises(ValueError):
                review_window_config(dict(window,shared_horizon_actions=81920,shared_horizon_reason=invalid),self.epoch-1)
        plain=review_window_config(dict(active=True,deadline_utc=self.deadline),self.epoch-1)
        self.assertNotIn('shared_horizon_actions',plain)

    def test_paired_regression_seed_is_frozen_only_in_new_future_windows(self):
        from policy_lab.control import review_window_config
        window=dict(active=True,deadline_utc=self.deadline,review_base_seed=4110402,
                    review_seed_reason='Replay the prior third and fourth failed canonical seeds')
        frozen=review_window_config(window,self.epoch-1)
        self.assertEqual(frozen['base_seed'],4110402)
        window['review_base_seed']=4110404
        self.assertEqual(frozen['base_seed'],4110402)
        for invalid in (True,False,None,'4110402',4110402.0,-1,2147483643):
            window['review_base_seed']=invalid
            with self.assertRaises(ValueError):review_window_config(window,self.epoch-1)
            self.assertEqual(review_window_config(window,self.epoch),{})
            self.assertEqual(review_window_config(dict(window,active=False),self.epoch-1),{})
        self.assertNotIn('base_seed',review_window_config(dict(active=True,deadline_utc=self.deadline),self.epoch-1))

    def test_expired_frozen_session_cannot_resume_or_clear_stop(self):
        import policy_lab.control as control
        session = self.folder / 'resume'
        original = dict(runs_per_generation=5, deadline_utc=self.deadline)
        write_json(session / 'config.json', original)
        (session / 'STOP.flag').write_text('Preserved previous stop', encoding='utf-8')
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(control, 'HOME', self.folder))
            stack.enter_context(mock.patch.object(control, '_current', return_value=session))
            stack.enter_context(mock.patch.object(control, '_active', return_value=False))
            stack.enter_context(mock.patch.object(control, '_gold_locked', return_value=False))
            stack.enter_context(mock.patch.object(control, 'FileLock', side_effect=lambda *a, **k: nullcontext()))
            stack.enter_context(mock.patch.object(control.time, 'time', return_value=self.epoch))
            launch = stack.enter_context(mock.patch.object(control.subprocess, 'Popen'))
            with self.assertRaisesRegex(RuntimeError, 'frozen review deadline'):
                control.start()
            launch.assert_not_called()
        self.assertEqual(read_json(session / 'config.json'), original)
        self.assertEqual((session / 'STOP.flag').read_text(encoding='utf-8'), 'Preserved previous stop')

    def check_supervisor_deadline(self, starts_before_deadline):
        import policy_lab.supervisor as supervisor
        session = self.folder / ('running' if starts_before_deadline else 'expired')
        write_json(session / 'config.json', dict(runs_per_generation=5, deadline_utc=self.deadline))
        preserved = session / 'partial_evidence_fixture.txt'
        preserved.write_text('Existing partial evidence must survive', encoding='utf-8')
        clock = [self.epoch - 1 if starts_before_deadline else self.epoch]
        child = mock.Mock(pid=12345, returncode=0)
        child.poll.side_effect = lambda: 0 if (session / 'STOP.flag').exists() else None
        job = mock.Mock()
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(supervisor, 'HOME', self.folder))
            stack.enter_context(mock.patch.object(supervisor, 'LANES', ('baseline',)))
            stack.enter_context(mock.patch.object(supervisor, 'FileLock', side_effect=lambda *a, **k: nullcontext()))
            stack.enter_context(mock.patch('v2.locking.ExperimentLock', side_effect=lambda: nullcontext()))
            stack.enter_context(mock.patch.object(supervisor, 'validated_generation', return_value=False))
            stack.enter_context(mock.patch.object(supervisor, 'stop_requested', return_value=False))
            stack.enter_context(mock.patch.object(supervisor, 'resources', return_value=dict(free_disk_gb=100, available_memory_mb=4096)))
            stack.enter_context(mock.patch.object(supervisor, 'plateau_status', return_value={'reached': False}))
            stack.enter_context(mock.patch.object(supervisor, 'process_identity', return_value='mock-process'))
            stack.enter_context(mock.patch.object(supervisor, 'append_event'))
            stack.enter_context(mock.patch.object(supervisor.time, 'time', side_effect=lambda: clock[0]))
            stack.enter_context(mock.patch.object(supervisor.time, 'sleep', side_effect=lambda _: clock.__setitem__(0, self.epoch)))
            stack.enter_context(mock.patch.object(supervisor, 'ChildJob', return_value=job))
            launch = stack.enter_context(mock.patch.object(supervisor.subprocess, 'Popen', return_value=child))
            result = supervisor.run(session)
            self.assertEqual(launch.call_count, int(starts_before_deadline), 'A worker launched after the deadline')
        self.assertEqual(result['phase'], 'stopped')
        self.assertEqual(result['alive_workers'], 0)
        self.assertTrue(result['reason'].startswith('Review window ended:'))
        self.assertEqual((session / 'STOP.flag').read_text(encoding='utf-8'), result['reason'])
        self.assertEqual(preserved.read_text(encoding='utf-8'), 'Existing partial evidence must survive')
        child.terminate.assert_not_called()
        if starts_before_deadline:
            job.assign.assert_called_once_with(child)
            job.close.assert_called_once()

    def test_supervisor_at_deadline_never_launches_a_worker(self):
        self.check_supervisor_deadline(False)

    def test_supervisor_deadline_drains_current_worker_without_replacement(self):
        self.check_supervisor_deadline(True)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--writer':
        for sequence in range(20):
            append_event(sys.argv[2], 'test_record', dict(writer=int(sys.argv[3]), sequence=sequence, message='test-only journal concurrency'))
    else:
        unittest.main()
