"""Open the persistent local dashboard without a console window."""
import json,subprocess,time,urllib.request,webbrowser
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
URL='http://127.0.0.1:8791'
def healthy():
    try:
        with urllib.request.urlopen(URL+'/api/health',timeout=2) as r:
            return json.load(r).get('app')=='pokemon-gold-dashboard'
    except Exception:return False
if not healthy():
    with (ROOT/'dashboard/server.log').open('a') as log:
        subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-m','dashboard.server'],cwd=ROOT,
                         stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(40):
        if healthy():break
        time.sleep(.25)
if healthy():webbrowser.open(URL)
else:raise RuntimeError('Dashboard did not start. See dashboard/server.log; port 8791 may already be in use.')
