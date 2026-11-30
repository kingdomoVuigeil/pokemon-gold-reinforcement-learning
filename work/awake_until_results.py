"""Bounded idle-sleep guard through the requested 10AM result delivery."""
from pathlib import Path
from datetime import datetime
import ctypes,json,msvcrt,os,time
root=Path(__file__).resolve().parents[1]
deadline=datetime.fromisoformat('2026-11-02T10:05:00+01:00').timestamp()
lock=(root/'reports/awake_until_results.lock').open('a+b')
lock.write(b'0'); lock.flush(); lock.seek(0)
try: msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
except OSError: raise SystemExit('An idle-sleep guard is already active')
status=root/'reports/awake_until_results.json'
info=dict(pid=os.getpid(),until='2026-11-02T10:05:00+01:00',started=datetime.now().astimezone().isoformat(),phase='awake')
try:
    if time.time()>=deadline: raise SystemExit('Delivery window has already ended')
    assert ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    status.write_text(json.dumps(info,indent=2))
    while time.time()<deadline and not (root/'FINAL_DELIVERED.flag').exists():
        stop=root/'STOP.flag'
        if stop.exists() and not stop.read_text().startswith('AGENT_MAINTENANCE_'): break
        time.sleep(5)
finally:
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
    info.update(phase='finished',finished=datetime.now().astimezone().isoformat())
    status.write_text(json.dumps(info,indent=2))
    lock.seek(0); msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1); lock.close()
