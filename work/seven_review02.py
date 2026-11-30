from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json,shutil
from policy_lab.common import ROOT,HOME,read_json,write_json,append_event,FileLock
from policy_lab.control import snapshot
import work.seven_review01 as base

FOLDER=HOME/'windows/20261105_093428_seven_hours'
REPORT=FOLDER/'reviews/20261105_113428_review02'
SLOT='2026-11-05T11:34:28Z'
base.REPORT=REPORT

def prepare():
    with FileLock(HOME/'review_window.lock'):
        w=read_json(HOME/'hourly_review_window.json');assert w['window_id']==FOLDER.name and w['active'] and w['completed_reviews']==1
        assert not any(r.get('scheduled_slot')==SLOT and r.get('status')=='completed' for r in w['reviews'])
        if w.get('current_review',{}).get('status')=='in_progress':
            assert w['current_review']['scheduled_slot']==SLOT;print('Resuming review2');return
        REPORT.mkdir(parents=True,exist_ok=True);s=snapshot();write_json(REPORT/'before_state.json',s);manifest={}
        for p in sorted((ROOT/'policy_lab').glob('*.py')):
            dest=REPORT/'source_before'/p.name;dest.parent.mkdir(exist_ok=True);shutil.copy2(p,dest);manifest[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
        write_json(REPORT/'source_before_manifest.json',manifest)
        review=dict(number=2,scheduled_slot=SLOT,heartbeat_delivered_at='2026-11-05T11:35:27.077Z',started_at=datetime.now(timezone.utc).isoformat(),status='in_progress',phase='read_only_five_game_comparison',source_before=s['session'],report=str(REPORT/'RESULTS.txt'),notes=str(REPORT/'notes.txt'))
        w['current_review']=review;write_json(HOME/'hourly_review_window.json',w)
        (REPORT/'notes.txt').write_text('REVIEW2 - compare complete five-game cohorts and new Lance/Clair failures. Let baseline fifth game finish before draining; no frozen source edits or emulator overlap. Stage status/PP/coverage candidates, measure each with ordinary earned-state replays. Preserve baseline, all prior evidence and final16:34:28UTC deadline.\n',encoding='utf-8')
        append_event(Path(s['session']),'hourly_review_started',review);print(json.dumps(review,indent=2))

def collect():return base.collect()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','collect']);a=p.parse_args();globals()[a.action]()
