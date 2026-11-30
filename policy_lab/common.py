"""Small, dependency-free persistence and process helpers for local policy search."""
from __future__ import annotations
import ctypes
import json
import os
from pathlib import Path
import threading
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / 'campaigns/20261104_policy_search'
LANES = ('baseline', 'temperature', 'exploration', 'battle', 'hybrid')
PYTHON = ROOT / '.venv/Scripts/python.exe'
INDEX_VERSION = 1
_index_cache = {}
_index_cache_guard = threading.RLock()


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {} if default is None else default


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + f'.{os.getpid()}.{threading.get_ident()}.tmp')
    temp.write_text(json.dumps(data, indent=2, allow_nan=False), encoding='utf-8')
    for attempt in range(40):
        try:
            os.replace(temp, path)
            return
        except PermissionError:
            time.sleep(.025)
    os.replace(temp, path)


class FileLock:
    """A Windows byte lock. The byte is never read while another process owns it."""
    def __init__(self, path, timeout=10):
        self.path, self.timeout, self.handle = Path(path), timeout, None

    def __enter__(self):
        import msvcrt
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open('a+b')
        if os.fstat(self.handle.fileno()).st_size == 0:
            self.handle.write(b'0')
            self.handle.flush()
        end = time.monotonic() + self.timeout
        while True:
            self.handle.seek(0)
            try:
                msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
                return self
            except OSError:
                if time.monotonic() >= end:
                    self.handle.close()
                    self.handle = None
                    raise RuntimeError(f'Another process owns {self.path.name}')
                time.sleep(.025)

    def __exit__(self, *exc):
        import msvcrt
        if self.handle:
            self.handle.seek(0)
            msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            self.handle.close()
            self.handle = None


def process_identity(pid):
    """Creation time of a live Windows process, preventing stale-PID reuse."""
    if not pid:
        return None
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel.OpenProcess.restype = ctypes.c_void_p
    kernel.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    kernel.GetProcessTimes.argtypes = [ctypes.c_void_p] + [ctypes.c_void_p] * 4
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel.OpenProcess(0x1000, False, int(pid))
    if not handle:
        return None
    try:
        code = ctypes.c_ulong()
        times = [ctypes.c_ulonglong() for _ in range(4)]
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:
            return None
        if not kernel.GetProcessTimes(handle, *[ctypes.byref(t) for t in times]):
            return None
        return str(times[0].value)
    finally:
        kernel.CloseHandle(handle)


def alive(record):
    return bool(record.get('process_identity') and
                process_identity(record.get('pid')) == record['process_identity'])


def generation_dir(session, lane, generation):
    if lane not in LANES or not isinstance(generation, int) or generation < 1:
        raise ValueError('Invalid policy lane or generation')
    return Path(session) / 'lanes' / lane / f'generation_{generation:04d}'


def journal_path(session):
    session = Path(session)
    config = read_json(session / 'config.json')
    path = Path(config.get('shared_log_path', session / 'SHARED_LOG.txt')).resolve()
    if not path.is_relative_to(ROOT.resolve()):
        raise ValueError('The shared journal must stay inside the Gold project')
    return path


def append_event(session, event, data=None):
    """Serialize complete records across all five worker processes."""
    path = journal_path(session)
    payload = dict(time=datetime.now(timezone.utc).isoformat(), event=str(event),
                   session=str(Path(session).resolve()), data=data or {})
    encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    with FileLock(path.with_suffix('.lock')):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a', encoding='utf-8') as handle:
            handle.write('\n' + payload['time'] + ' — ' + payload['event'] + '\n')
            handle.write(json.dumps(payload['data'], indent=2, ensure_ascii=False, allow_nan=False) + '\n')
            handle.flush()
            os.fsync(handle.fileno())
        with path.with_name('shared_events.jsonl').open('a', encoding='utf-8') as handle:
            handle.write(encoded + '\n')
            handle.flush()
            os.fsync(handle.fileno())
    # Index only immutable completed evidence. Live status remains in its small
    # per-lane file; dashboard polling never reparses every historical rollout.
    if event == 'trial_finished' and payload['data'].get('evaluation'):
        update_evidence_index(session, evaluation=payload['data']['evaluation'])
    elif event == 'worker_completed_five_games' and payload['data'].get('summary'):
        update_evidence_index(session, summary=payload['data']['summary'])
    return payload


def read_journal(session, head_chars=12000, tail_chars=40000):
    path = journal_path(session)
    with FileLock(path.with_suffix('.lock')):
        try:
            with path.open('r', encoding='utf-8-sig') as handle:
                head = handle.read(head_chars)
                # Bound I/O on long-running experiments; seek byte tail then decode.
            size = path.stat().st_size
            if size <= head_chars:
                return head
            with path.open('rb') as handle:
                handle.seek(max(0, size - tail_chars * 4))
                tail = handle.read().decode('utf-8', errors='replace')[-tail_chars:]
            if size <= head_chars + tail_chars:
                return path.read_text(encoding='utf-8-sig')
            return head + '\n[Older entries omitted from this bounded worker context.]\n' + tail
        except OSError:
            return ''


RUN_FIELDS = ('lane', 'generation', 'run', 'seed', 'completed', 'phase', 'video_verified',
    'success', 'goal', 'starter', 'egg_received', 'egg_delivered', 'violet_reached',
    'badges', 'johto_badges', 'elite_four_defeated', 'elite_four_complete',
    'champion_defeated', 'hall_of_fame', 'gym_leaders_defeated', 'story_milestones',
    'steps', 'emulator_frames', 'completion_frames', 'map', 'x', 'y', 'max_level',
    'battles_won', 'battles_fled', 'battles_lost', 'unnecessary_flees',
    'longest_stationary_streak', 'policy_actions', 'rank', 'progress_rank',
    'termination_reason', 'wall_seconds', 'horizon', 'video', 'notes', 'evaluation',
    'end_state', 'policy_label', 'params', 'start_verified', 'proof_errors')


def compact_run(data, path=None):
    if not (data.get('completed') and data.get('phase') == 'complete'
            and data.get('video_verified') and not data.get('error')):
        return None
    result = {key: data[key] for key in RUN_FIELDS if key in data}
    if path is not None:
        path = Path(path)
        result.update(evaluation_path=str(path), updated=path.stat().st_mtime)
    return result


def compact_summary(data, path):
    if not (data.get('completed') and data.get('completed_runs') == 5
            and len(data.get('runs', [])) == 5):
        return None
    runs = [compact_run(r) for r in data['runs']]
    if not all(runs):
        return None
    if {r.get('run') for r in runs} != set(range(1, 6)):
        return None
    result = {k: data[k] for k in ('completed', 'completed_runs', 'lane', 'generation',
        'params', 'aggregate_rank', 'successes', 'horizon', 'policy_label', 'models',
        'rationale', 'inherited_from', 'finished') if k in data}
    return dict(result, runs=runs, summary_path=str(path))


def _index_file(session):
    session = Path(session).resolve()
    if not session.is_relative_to(ROOT.resolve()):
        raise ValueError('Evidence index must stay inside the Gold project')
    return session / 'evidence_index.json'


def evidence_index(session):
    """One initial migration; subsequent reads are cached by atomic-file mtime.

    Completion journal hooks update this compact index once per game/batch.
    Raw evaluation JSON, source archives and videos remain the source evidence.
    """
    session = Path(session).resolve()
    path = _index_file(session)
    with _index_cache_guard:
        if path.is_file():
            stat = path.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
            cached = _index_cache.get(str(path))
            if cached and cached[0] == stamp:
                return cached[1]
            result = read_json(path)
            if result.get('version') == INDEX_VERSION:
                _index_cache[str(path)] = (stamp, result)
                return result
        with FileLock(session / 'evidence_index.lock'):
            result = read_json(path)
            if result.get('version') != INDEX_VERSION:
                result = dict(version=INDEX_VERSION, runs={}, summaries={}, updated=time.time())
                for source in session.glob('lanes/*/generation_*/run_*/attempt_*/evaluation.json'):
                    row = compact_run(read_json(source), source)
                    if row:
                        result['runs'][str(source.relative_to(session))] = row
                for source in session.glob('lanes/*/generation_*/generation_summary.json'):
                    row = compact_summary(read_json(source), source)
                    if row:
                        result['summaries'][str(source.relative_to(session))] = row
                write_json(path, result)
        stat = path.stat()
        _index_cache[str(path)] = ((stat.st_mtime_ns, stat.st_size), result)
        return result


def update_evidence_index(session, *, evaluation=None, summary=None):
    session = Path(session).resolve()
    # Build any legacy index before entering its mutation lock.
    evidence_index(session)
    path = _index_file(session)
    with FileLock(session / 'evidence_index.lock'):
        data = read_json(path)
        for source, kind in ((evaluation, 'runs'), (summary, 'summaries')):
            if source is None:
                continue
            source = Path(source).resolve()
            if not source.is_relative_to(session) or not source.is_file():
                raise ValueError('Indexed evidence must be an existing file in this session')
            original = read_json(source)
            row = compact_run(original, source) if kind == 'runs' else compact_summary(original, source)
            if row:
                data[kind][str(source.relative_to(session))] = row
                if kind == 'summaries':
                    # A crash can occur after evaluation.json is saved but before
                    # its completion event updates the index. Retries skip that
                    # already-completed game, so the finished batch reconciles
                    # all five immutable evaluations idempotently.
                    for game in original['runs']:
                        if not game.get('evaluation'):
                            continue  # Legacy compact fixtures have no raw path.
                        evidence = Path(game['evaluation']).resolve()
                        if not evidence.is_relative_to(source.parent) or not evidence.is_file():
                            raise ValueError('Batch run evidence must stay inside its generation')
                        saved = read_json(evidence)
                        if saved != game:
                            raise ValueError('Batch run differs from its immutable evaluation')
                        restored = compact_run(saved, evidence)
                        if restored:
                            data['runs'][str(evidence.relative_to(session))] = restored
        data['updated'] = time.time()
        write_json(path, data)


def freeze_prior_knowledge(session, prior_session):
    """Bounded evidence inherited across code revisions, never a promoted model."""
    session, prior_session = Path(session).resolve(), Path(prior_session).resolve()
    path = session / 'prior_knowledge.json'
    if path.exists():
        raise FileExistsError('Prior knowledge is immutable within a search session')
    config = read_json(prior_session / 'config.json')
    candidates = list(evidence_index(prior_session)['summaries'].values()) if config else []
    candidates += read_json(prior_session / 'prior_knowledge.json').get('summaries', [])
    selected = {}
    for lane in LANES:
        rows = [s for s in candidates if s.get('lane') == lane]
        best = sorted(rows, key=lambda s: tuple(s.get('aggregate_rank', [])), reverse=True)[:4]
        recent = sorted(rows, key=lambda s: s.get('finished', 0), reverse=True)[:4]
        for row in best + recent:
            key = row['summary_path']
            # Imported evidence must precede fresh generation 1 without claiming
            # it was produced by the revised source or current seed schedule.
            selected[key] = dict(row, generation=0, inherited=True,
                origin_generation=row.get('origin_generation', row.get('generation')),
                source_session=row.get('source_session', str(prior_session)))
    result = dict(source_session=str(prior_session), created=time.time(),
        summaries=list(selected.values()),
        warning='Historical development evidence only; parameters may transfer, reliability and source provenance do not.')
    write_json(path, result)
    return result


def read_summaries(session):
    current = list(evidence_index(session)['summaries'].values())
    inherited = read_json(Path(session) / 'prior_knowledge.json').get('summaries', [])
    return sorted(inherited + current, key=lambda d: (d.get('generation', 0), d.get('lane', '')))


def stop_requested(session):
    session = Path(session)
    if any(p.exists() for p in (session / 'STOP.flag', ROOT / 'STOP.flag',
                               ROOT / 'campaigns/20261102_reliability/STOP.flag')):
        return True
    state = read_json(session / 'supervisor_state.json')
    if state and state.get('phase') in ('stopping', 'stopped', 'failed', 'complete'):
        return True
    # A crashed coordinator must not leave autonomous orphans consuming the laptop.
    if state.get('pid') and (time.time() - state.get('updated', 0) > 120 or not alive(state)):
        return True
    return False


def resources():
    import shutil
    class MemoryStatus(ctypes.Structure):
        _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in ('total_physical', 'available_physical',
            'total_page', 'available_page', 'total_virtual', 'available_virtual', 'available_extended')]
    info = MemoryStatus()
    info.length = ctypes.sizeof(info)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info))
    return dict(available_memory_mb=round(info.available_physical / 2**20),
                free_disk_gb=round(shutil.disk_usage(ROOT).free / 2**30, 2))
