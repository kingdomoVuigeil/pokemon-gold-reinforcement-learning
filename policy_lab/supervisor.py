"""One Gold lock owner, five local search lanes, fresh workers every five games."""
from __future__ import annotations
import argparse
import ctypes
from datetime import datetime
import os
from pathlib import Path
import subprocess
import time
import traceback
from policy_lab.common import (ROOT, HOME, PYTHON, LANES, FileLock, read_json, write_json,
    append_event, generation_dir, read_summaries, stop_requested, process_identity, alive, resources, evidence_index)


def deadline_timestamp(config):
    """Return a frozen session deadline, rejecting ambiguous or malformed values."""
    if 'deadline_utc' not in config:
        return None
    try:
        deadline = datetime.fromisoformat(config['deadline_utc'].replace('Z', '+00:00'))
        if deadline.utcoffset() is None:
            raise ValueError('Timezone is required')
        return deadline.timestamp()
    except (AttributeError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError('The frozen review deadline must be an ISO timestamp with a timezone') from exc


def deadline_pause_reason(config, now=None):
    deadline = deadline_timestamp(config)
    if deadline is not None and (time.time() if now is None else now) >= deadline:
        return (f'Review window ended: frozen deadline {config["deadline_utc"]}. '
                'Saving current trials and pausing; completed and partial evidence preserved.')
    return None


class ChildJob:
    """Kill only descendants assigned to this Windows job if their owner exits."""
    def __init__(self):
        class Basic(ctypes.Structure):
            _fields_ = [('ProcessTime', ctypes.c_longlong), ('JobTime', ctypes.c_longlong),
                ('Flags', ctypes.c_uint32), ('MinWorking', ctypes.c_size_t), ('MaxWorking', ctypes.c_size_t),
                ('ActiveLimit', ctypes.c_uint32), ('Affinity', ctypes.c_size_t),
                ('Priority', ctypes.c_uint32), ('Scheduling', ctypes.c_uint32)]
        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_ulonglong) for n in ('ReadCount','WriteCount','OtherCount','ReadBytes','WriteBytes','OtherBytes')]
        class Extended(ctypes.Structure):
            _fields_ = [('Basic', Basic), ('IO', IO), ('ProcessMemory', ctypes.c_size_t),
                ('JobMemory', ctypes.c_size_t), ('PeakProcess', ctypes.c_size_t), ('PeakJob', ctypes.c_size_t)]
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.kernel.CreateJobObjectW.restype = ctypes.c_void_p
        self.kernel.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
        self.kernel.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        self.handle = self.kernel.CreateJobObjectW(None, None)
        limits = Extended()
        limits.Basic.Flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.handle or not self.kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            self.close()
            raise OSError(ctypes.get_last_error(), 'Could not create an owned worker process group')

    def assign(self, process):
        if not self.kernel.AssignProcessToJobObject(self.handle, int(process._handle)):
            raise OSError(ctypes.get_last_error(), 'Could not attach policy worker to its process group')

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


def validated_generation(session, lane, generation):
    folder = generation_dir(session, lane, generation)
    result = read_json(folder / 'generation_summary.json')
    if not result.get('completed') or result.get('completed_runs') != 5 or len(result.get('runs', [])) != 5:
        return None
    if result.get('lane') != lane or result.get('generation') != generation:
        return None
    frozen = read_json(folder / 'policy.json')
    if not frozen or result.get('params') != frozen.get('params') or result.get('models') != frozen.get('models'):
        return None
    if {run.get('run') for run in result['runs']} != set(range(1, 6)):
        return None
    videos = set()
    for run in result['runs']:
        if not run.get('completed') or run.get('phase') != 'complete' or not run.get('video_verified'):
            return None
        if (run.get('lane') != lane or run.get('generation') != generation or
            run.get('params') != frozen.get('params') or run.get('models') != frozen.get('models') or
            run.get('source_hashes') != frozen.get('source_hashes') or run.get('horizon') != frozen.get('horizon') or
            run.get('goal') != frozen.get('goal') or
            run.get('seed') != frozen.get('base_seed', 0) + (generation - 1) * 5 + run['run'] - 1):
            return None
        # The worker verifies decoded video frames; supervisor additionally refuses
        # summaries whose promised evidence disappeared or escaped this generation.
        for key in ('video', 'notes'):
            candidate = run.get(key)
            if isinstance(candidate, dict):
                candidate = candidate.get('path')
            if not candidate:
                return None
            path = Path(candidate).resolve()
            if not path.is_relative_to(folder.resolve()) or not path.is_file() or path.stat().st_size == 0:
                return None
            if key == 'video':
                if str(path) in videos:
                    return None
                videos.add(str(path))
        evaluation = Path(run.get('evaluation', '')).resolve()
        if not evaluation.is_relative_to(folder.resolve()) or read_json(evaluation) != run:
            return None
        if run.get('interrupted') or run.get('error'):
            return None
    return result


def session_size_gb(session):
    total = 0
    for path in Path(session).rglob('*'):
        try:
            if path.is_file():
                total += path.stat().st_size
        except OSError:
            pass
    return total / 2**30


def objective_features(run):
    """Real game milestones only; reward, level grinding and timing cannot reset a plateau."""
    if run.get('start_verified') is False or run.get('proof_errors'):
        return set()
    features = {name for name in ('starter', 'egg_received', 'egg_delivered', 'violet_reached',
        'elite_four_complete', 'champion_defeated', 'hall_of_fame') if run.get(name)}
    features.update(f'johto_badges:{n}' for n in range(1, int(run.get('johto_badges', run.get('badges', 0))) + 1))
    features.update(f'elite_four:{n}' for n in range(1, int(run.get('elite_four_defeated', 0)) + 1))
    features.update('story:' + str(name) for name in run.get('story_milestones', []))
    features.update('gym:' + str(name) for name in run.get('gym_leaders_defeated', []))
    return features


def plateau_progress(runs, summaries, *, inherited=(), created=0):
    """Count full batches since the last newly achieved objective across every lane.

    A new milestone in a completed game resets the count immediately, even if
    its five-game generation has not finished yet. Historical imported skills
    form the starting floor and do not masquerade as newly learned progress.
    """
    seen = set()
    for batch in inherited:
        for row in batch.get('runs', []):
            seen.update(objective_features(row))
    last_progress = created
    for row in sorted(runs, key=lambda r: r.get('updated', 0)):
        if not row.get('completed'):
            continue
        features = objective_features(row)
        if features - seen:
            last_progress = max(last_progress, row.get('updated', 0))
            seen.update(features)
    stagnant = sum(1 for s in summaries if s.get('completed') and s.get('completed_runs') == 5
                   and s.get('finished', 0) > last_progress)
    return dict(stagnant_batches=stagnant, last_new_milestone_at=last_progress,
                observed_milestones=sorted(seen), completed_batches=len(summaries))


def plateau_status(session, limit):
    index = evidence_index(session)
    result = plateau_progress(list(index['runs'].values()), list(index['summaries'].values()),
        inherited=read_json(Path(session) / 'prior_knowledge.json').get('summaries', []),
        created=read_json(Path(session) / 'config.json').get('created', 0))
    return dict(result, limit=limit, reached=bool(limit and result['stagnant_batches'] >= limit))


def run(session):
    session = Path(session).resolve()
    if not session.is_relative_to(ROOT.resolve()):
        raise ValueError('Session must stay in the Gold project')
    config = read_json(session / 'config.json')
    if not config or config.get('runs_per_generation') != 5:
        raise ValueError('A frozen five-run session config is required')
    from v2.locking import ExperimentLock
    children = {}
    state = dict(phase='starting', pid=os.getpid(), process_identity=process_identity(os.getpid()),
                 created=time.time(), updated=time.time(), session=str(session), lanes={})
    # Both locks last through the shutdown/drain phase; another trainer cannot
    # overlap active children even while this coordinator is stopping.
    with FileLock(session / 'supervisor.lock', timeout=0), ExperimentLock():
        # Controller holds this mutex until it has persisted the launcher's PID.
        # Waiting here avoids a fast startup overwriting the coordinator identity.
        with FileLock(HOME / 'control.lock'):
            old = read_json(session / 'supervisor_state.json')
            for row in old.get('lanes', {}).values():
                if alive(row):
                    raise RuntimeError('A previous policy worker is still stopping; wait before resuming')
            state['phase'] = 'running'
            write_json(session / 'supervisor_state.json', state)
        append_event(session, 'coordinator_started', dict(pid=os.getpid(), lanes=list(LANES),
            description='Five local policy search processes; five games per generation. Not five LLM agents or PPO weight training.'))
        retries = {lane: 0 for lane in LANES}
        retry_at = {lane: 0 for lane in LANES}
        generations = {lane: 1 for lane in LANES}
        for lane in LANES:
            while validated_generation(session, lane, generations[lane]):
                generations[lane] += 1
        reason = None
        failure = None
        last_resource_check = 0
        stop_at = None
        try:
            while True:
                now = time.time()
                if not reason:
                    reason = deadline_pause_reason(config, now)
                if stop_requested(session) and not reason:
                    reason = 'Stop requested; saving current trials before shutdown.'
                if now - last_resource_check >= 30:
                    measurement = resources()
                    measurement['session_disk_gb'] = round(session_size_gb(session), 3)
                    state['resources'] = measurement
                    last_resource_check = now
                    limits = [('free_disk_gb', 'min_free_disk_gb', 5, 'below'),
                              ('available_memory_mb', 'min_available_memory_mb', 1536, 'below'),
                              ('session_disk_gb', 'max_session_disk_gb', 10, 'above')]
                    for metric, key, default, comparison in limits:
                        value, limit = measurement[metric], config.get(key, default)
                        if (value < limit if comparison == 'below' else value >= limit) and not reason:
                            reason = f'Resource pause: {metric}={value}, limit={limit}. Existing evidence preserved.'
                    plateau = plateau_status(session, config.get('plateau_batches', 20))
                    state['plateau'] = plateau
                    if plateau['reached'] and not reason:
                        reason = (f'Progress plateau: {plateau["stagnant_batches"]} completed five-game batches '
                                  'without a new story, badge or League milestone. Paused for policy review; evidence preserved.')
                if reason and stop_at is None:
                    stop_at = now
                    (session / 'STOP.flag').write_text(reason, encoding='utf-8')
                    state.update(phase='stopping', reason=reason)
                    append_event(session, 'coordinator_stopping', {'reason': reason})
                for lane in LANES:
                    child = children.get(lane)
                    if child and child['process'].poll() is not None:
                        code = child['process'].returncode
                        child['log'].close()
                        child['job'].close()
                        del children[lane]
                        complete = validated_generation(session, lane, generations[lane])
                        if complete:
                            retries[lane] = 0
                            append_event(session, 'worker_finished_five_games', dict(lane=lane,
                                generation=generations[lane], exit_code=code,
                                next_generation=generations[lane] + 1))
                            generations[lane] += 1
                        elif not reason:
                            retries[lane] += 1
                            retry_at[lane] = now + min(60, 5 * retries[lane] ** 2)
                            append_event(session, 'worker_incomplete', dict(lane=lane,
                                generation=generations[lane], exit_code=code, retry=retries[lane],
                                note='Preserved completed games and partial attempts; incomplete generation is not success.'))
                            if retries[lane] >= 3:
                                failure = reason = f'{lane} failed three times in generation {generations[lane]}; paused for repair.'
                        state['lanes'][lane] = dict(generation=generations[lane], phase='waiting' if not reason else 'stopped', pid=None)
                    limit = config.get('max_generations', 0)
                    if not reason and lane not in children and now >= retry_at[lane] and (not limit or generations[lane] <= limit):
                        folder = generation_dir(session, lane, generations[lane])
                        folder.mkdir(parents=True, exist_ok=True)
                        log = (folder / 'worker.log').open('a', encoding='utf-8')
                        owned = ChildJob()
                        process = None
                        try:
                            process = subprocess.Popen([str(PYTHON), '-u', '-m', 'policy_lab.worker',
                                '--session', str(session), '--lane', lane, '--generation', str(generations[lane])],
                                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                env=dict(os.environ, OMP_NUM_THREADS='1', MKL_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1'),
                                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
                            owned.assign(process)
                        except BaseException:
                            owned.close()
                            log.close()
                            if process is not None and process.poll() is None:
                                process.terminate()
                            raise
                        children[lane] = dict(process=process, log=log, job=owned)
                        state['lanes'][lane] = dict(generation=generations[lane], phase='running', pid=process.pid,
                            process_identity=process_identity(process.pid), started=now)
                        append_event(session, 'worker_started', dict(lane=lane, generation=generations[lane], pid=process.pid))
                state['updated'] = now
                state['completed_generations'] = sum(g - 1 for g in generations.values())
                state['alive_workers'] = len(children)
                write_json(session / 'supervisor_state.json', state)
                if reason and not children:
                    break
                if not reason and config.get('max_generations') and all(g > config['max_generations'] for g in generations.values()) and not children:
                    reason = 'Configured generation limit completed.'
                    break
                if stop_at and now - stop_at > config.get('stop_grace_seconds', 120):
                    # Closing each owned job ends exactly its descendants (including
                    # encoder processes), never another project or unrelated Python.
                    for child in children.values():
                        child['job'].close()
                    append_event(session, 'stop_timeout', dict(reason='Owned workers exceeded graceful stop interval; previous checkpoints preserved.'))
                time.sleep(1)
        except BaseException:
            failure = traceback.format_exc()
            reason = 'Coordinator error; stopping owned workers. ' + failure.splitlines()[-1]
            (session / 'STOP.flag').write_text(reason, encoding='utf-8')
            state.update(phase='stopping', reason=reason, updated=time.time())
            write_json(session / 'supervisor_state.json', state)
            append_event(session, 'coordinator_error', {'error': failure})
        finally:
            # Drain with a bounded grace period on exceptional exits as well.
            deadline = time.monotonic() + config.get('stop_grace_seconds', 120)
            while children and time.monotonic() < deadline:
                for lane, child in list(children.items()):
                    if child['process'].poll() is not None:
                        child['job'].close()
                        child['log'].close()
                        del children[lane]
                state['updated'] = time.time()
                write_json(session / 'supervisor_state.json', state)
                if children:
                    time.sleep(.5)
            for child in children.values():
                child['job'].close()
                child['process'].wait(timeout=10)
                child['log'].close()
            phase = 'failed' if failure else ('complete' if reason == 'Configured generation limit completed.' else 'stopped')
            state.update(phase=phase, reason=reason, error=failure, updated=time.time(), finished=time.time(), alive_workers=0)
            for lane in state['lanes'].values():
                lane.update(phase='stopped', pid=None, process_identity=None)
            write_json(session / 'supervisor_state.json', state)
            append_event(session, 'coordinator_finished', dict(phase=phase, reason=reason))
        if failure:
            raise RuntimeError(reason)
    return state


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--session', required=True)
    args = p.parse_args()
    run(args.session)
