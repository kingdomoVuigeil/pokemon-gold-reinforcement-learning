"""Dashboard/CLI entry points for the persistent local policy-search fleet."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import uuid
from policy_lab.common import (ROOT, HOME, PYTHON, LANES, FileLock, read_json, write_json,
    process_identity, alive, append_event, read_journal, resources, evidence_index, freeze_prior_knowledge)
from policy_lab.supervisor import deadline_timestamp, deadline_pause_reason


def _current():
    value = read_json(HOME / 'control.json')
    path = Path(value.get('session', HOME / 'not_started')).resolve()
    if not path.is_relative_to(HOME.resolve()):
        raise ValueError('Invalid local policy-search session')
    return path


def _active(session):
    state = read_json(Path(session) / 'supervisor_state.json')
    return state.get('phase') in ('starting', 'running', 'stopping') and alive(state)


def _gold_locked():
    try:
        with FileLock(ROOT / 'campaigns/20261102_reliability/experiment.lock', timeout=0):
            return False
    except RuntimeError:
        return True


def _validate_source(path):
    path = Path(path).resolve()
    if not path.is_relative_to(ROOT.resolve()) or not path.is_file():
        raise RuntimeError('A selected Gold checkpoint is missing or outside this project')
    return str(path)


def review_window_config(window, now=None):
    """Freeze only a currently active, future review window into a new session."""
    if window.get('active') is not True:
        return {}
    frozen = {'deadline_utc': window.get('deadline_utc')}
    if deadline_timestamp(frozen) <= (time.time() if now is None else now):
        return {}
    frozen['deadline_source'] = 'hourly_review_window.json'
    frozen['review_automation_id'] = window.get('automation_id')
    if 'review_base_seed' in window:
        seed = window['review_base_seed']
        if type(seed) is not int or not 0 <= seed <= 2147483642:
            raise ValueError('Review base seed must be an integer from 0 to 2147483642')
        reason = window.get('review_seed_reason', 'Explicit paired regression seed schedule')
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
            raise ValueError('Review seed reason must be nonempty text of at most 1000 characters')
        frozen.update(base_seed=seed, review_seed_reason=reason)
    if 'shared_horizon_actions' in window:
        horizon = window['shared_horizon_actions']
        if type(horizon) is not int or not 8192 <= horizon <= 262144:
            raise ValueError('Review shared_horizon_actions must be an integer from 8192 to 262144')
        reason = window.get('shared_horizon_reason', 'Explicit bounded review-window evaluation budget')
        if not isinstance(reason, str) or not reason.strip() or len(reason) > 1000:
            raise ValueError('Review shared_horizon_reason must be nonempty text of at most 1000 characters')
        frozen.update(shared_horizon_actions=horizon, shared_horizon_reason=reason,
                      horizon_policy=f'Frozen review-window target {horizon} actions, shared by all five lanes; existing frozen budgets and larger previous maxima remain unchanged.')
    return frozen


def _new_config(request):
    selected = read_json(ROOT / 'dashboard/combat_selection.json')
    models = dict(early=_validate_source(selected.get('early_model', '')),
                  **{'return': _validate_source(selected.get('return_model', ''))},
                  battle=_validate_source(selected.get('model', '')))
    # The return specialist was trained to stop at Elm. A separate experimental
    # Violet checkpoint gives the nonbaseline lanes a candidate after delivery.
    # Its 0/8 Violet result is NOT accepted as a reliable model or promoted.
    later = ROOT / 'dashboard/jobs/20261102_213949_d80e8b/stages/violet_city/model.zip'
    models['later'] = _validate_source(later)
    config = dict(version=2, created=time.time(), goal='hall_of_fame', lanes=list(LANES),
        runs_per_generation=5, horizon=8192,
        horizon_policy='Shared per-generation budget, advanced by verified prior game milestones, up to 262144 actions.',
        base_seed=4110400, selected_models=models,
        experimental_later_model='Only nonbaseline lanes may use this candidate after egg delivery. Prior Violet check: 0/8. It is not the selected reference model.',
        model_hashes={k: hashlib.sha256(Path(v).read_bytes()).hexdigest() for k, v in models.items()},
        shared_log_path=str(HOME / 'SHARED_LOG.txt'), start_state='new_bark.state',
        start_state_sha256=hashlib.sha256((ROOT / 'assets/new_bark.state').read_bytes()).hexdigest(),
        min_free_disk_gb=5, min_available_memory_mb=1536, max_session_disk_gb=10,
        stop_grace_seconds=120, max_generations=0, plateau_batches=20,
        description='Five local policy parameter-search workers. Neural weights remain frozen; hybrid decisions are labeled. Runs until Stop, a frozen review deadline, or a resource/failure pause.')
    config.update(review_window_config(read_json(HOME / 'hourly_review_window.json')))
    return config


def start(request=None):
    request = request or {}
    if not isinstance(request, dict) or any(k not in ('new_session',) for k in request):
        raise ValueError('Use an empty request to start/resume, or new_session=true for a separate search')
    if 'new_session' in request and type(request['new_session']) is not bool:
        raise ValueError('new_session must be true or false')
    HOME.mkdir(parents=True, exist_ok=True)
    with FileLock(HOME / 'control.lock'):
        session = _current()
        if _active(session):
            raise RuntimeError('The policy search is already running; no duplicate workers started')
        if _gold_locked():
            raise RuntimeError('Another Gold training or evaluation job owns the laptop experiment lock')
        old = read_json(session / 'supervisor_state.json')
        if any(alive(row) for row in old.get('lanes', {}).values()):
            raise RuntimeError('The previous workers are still saving; wait before starting again')
        for lane in LANES:
            if alive(read_json(session / 'lanes' / lane / 'status.json')):
                raise RuntimeError('A previous local policy worker is still alive; wait for its safe exit')
        if not (session / 'config.json').exists() or request.get('new_session'):
            previous_session = session
            session = HOME / 'sessions' / (time.strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:6])
            session.mkdir(parents=True)
            write_json(session / 'config.json', _new_config(request))
            inherited = freeze_prior_knowledge(session, previous_session)
            append_event(session, 'prior_knowledge_inherited', dict(source_session=str(previous_session),
                batches=len(inherited['summaries']), knowledge_path=str(session/'prior_knowledge.json'),
                note='Bounded best/recent completed batches; historical evidence and source versions are retained, not promoted.'))
        config = read_json(session / 'config.json')
        if deadline_pause_reason(config):
            raise RuntimeError('This session reached its frozen review deadline. Its evidence is preserved; choose New search for a separately authorized continuation.')
        if not request.get('new_session') and str(old.get('reason', '')).startswith('Progress plateau:'):
            raise RuntimeError('The search paused after repeated batches without new game progress. Review the policies and choose New search to preserve the old evidence.')
        for policy_path in session.glob('lanes/*/generation_*/policy.json'):
            if read_json(policy_path.parent/'generation_summary.json').get('completed'):
                continue
            for relative, digest in read_json(policy_path).get('source_hashes', {}).items():
                source=(ROOT/relative).resolve()
                if (not source.is_relative_to(ROOT.resolve()) or not source.is_file()
                        or hashlib.sha256(source.read_bytes()).hexdigest()!=digest):
                    raise RuntimeError('This unfinished generation used older code. Choose New search to preserve it and start with the repaired policies.')
        for key, path in config['selected_models'].items():
            _validate_source(path)
            if hashlib.sha256(Path(path).read_bytes()).hexdigest() != config['model_hashes'][key]:
                raise RuntimeError('A frozen source checkpoint changed; preserve it before resuming')
        if hashlib.sha256((ROOT / 'assets' / config['start_state']).read_bytes()).hexdigest() != config['start_state_sha256']:
            raise RuntimeError('The frozen fresh-game start changed')
        status = resources()
        if status['free_disk_gb'] < config['min_free_disk_gb'] or status['available_memory_mb'] < config['min_available_memory_mb']:
            raise RuntimeError('Not enough free disk or memory to safely start five local workers')
        from policy_lab.supervisor import session_size_gb
        if session_size_gb(session) >= config['max_session_disk_gb']:
            raise RuntimeError('This search reached its storage cap. Preserve its evidence and start a new session with room available.')
        # Explicit Start authorizes resuming. Archive stop markers, preserving
        # the user's previous stop requests rather than silently erasing them.
        for marker in (session / 'STOP.flag', ROOT / 'STOP.flag', ROOT / 'campaigns/20261102_reliability/STOP.flag'):
            if marker.exists():
                marker.rename(marker.with_name('STOP.resumed_' + uuid.uuid4().hex[:8] + '.txt'))
        write_json(HOME / 'control.json', dict(session=str(session), updated=time.time()))
        append_event(session, 'start_requested', dict(session=str(session), config=config))
        log = (session / 'supervisor.log').open('a', encoding='utf-8')
        try:
            process = subprocess.Popen([str(PYTHON), '-u', '-m', 'policy_lab.supervisor', '--session', str(session)],
                cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        finally:
            log.close()
        write_json(session / 'supervisor_state.json', dict(phase='starting', pid=process.pid,
            process_identity=process_identity(process.pid), created=time.time(), updated=time.time(),
            session=str(session), lanes={}))
    return snapshot()


def stop():
    HOME.mkdir(parents=True, exist_ok=True)
    with FileLock(HOME / 'control.lock'):
        session = _current()
        if not (session / 'config.json').is_file():
            return dict(active=False, phase='not_started')
        (session / 'STOP.flag').write_text('User requested Stop. Preserve all completed games and current end states.', encoding='utf-8')
        append_event(session, 'stop_requested', {'reason': 'User/dashboard requested Stop'})
    return snapshot()


def snapshot():
    session = _current()
    config = read_json(session / 'config.json')
    state = read_json(session / 'supervisor_state.json')
    active = _active(session)
    phase = state.get('phase', 'not_started')
    interrupted_reason = None
    if phase in ('starting', 'running', 'stopping') and not active:
        phase = 'interrupted'
        interrupted_reason = ('The saved coordinator process is no longer running. '
            'The last saved status was not a clean shutdown; its cause is not recorded. Existing results are preserved.')
    if active and (session / 'STOP.flag').exists():
        phase = 'stopping'
    index = evidence_index(session) if config else {'runs': {}, 'summaries': {}}
    runs = list(index['runs'].values())
    runs.sort(key=lambda r: r.get('updated', 0), reverse=True)
    lanes = []
    for lane in LANES:
        row = dict(state.get('lanes', {}).get(lane, {}))
        live = read_json(session / 'lanes' / lane / 'status.json')
        lane_runs = [r for r in runs if r.get('lane') == lane]
        live_frame = session / 'lanes' / lane / 'live_frame.png'
        row.update(lane=lane, name=lane, status=live, completed_runs=len(lane_runs),
                   live_frame_path=str(live_frame) if live_frame.is_file() else None)
        row['generation'] = live.get('generation', row.get('generation', 1))
        if not active:
            row['phase'] = 'idle' if phase == 'not_started' else phase
        elif live.get('phase'):
            row['phase'] = live['phase']
        lanes.append(row)
    best = max(runs, key=lambda r: tuple(r.get('rank', []))) if runs else None
    external = not active and _gold_locked()
    return dict(active=active, phase=phase, session=str(session) if config else None,
        external_job=external,
        external_message='Another Gold training or evaluation job owns the experiment lock.' if external else None,
        config=config, pid=state.get('pid'), updated=state.get('updated'),
        reason=interrupted_reason or state.get('reason'), error=state.get('error'), lanes=lanes,
        alive_workers=state.get('alive_workers', 0) if active else 0,
        active_workers=state.get('alive_workers', 0) if active else 0,
        successes=sum(bool(r.get('success')) for r in runs),
        completed_runs=len(runs), completed_generations=len(index['summaries']),
        recent_runs=runs[:20], best=best, bestgame=best,
        shared_log_path=config.get('shared_log_path', str(HOME / 'SHARED_LOG.txt')),
        journal_tail=read_journal(session if config else HOME)[-12000:],
        resources=state.get('resources', {}),
        plateau=state.get('plateau'),
        supervisor_log=str(session / 'supervisor.log') if config else None,
        warning='Search results guide policy parameters; they are not independent confirmation or a claim of an optimal full-game policy.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('start', 'stop', 'status'))
    parser.add_argument('--new-session', action='store_true')
    args = parser.parse_args()
    result = start({'new_session': True} if args.new_session else {}) if args.action == 'start' else stop() if args.action == 'stop' else snapshot()
    print(json.dumps(result, indent=2))
