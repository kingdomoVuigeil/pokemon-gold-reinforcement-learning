"""Read-only comparison and durable review-slot bookkeeping for review1."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json,shutil
from policy_lab.common import ROOT,HOME,LANES,read_json,write_json,append_event,FileLock
from policy_lab.control import snapshot

FOLDER=HOME/'windows/20261105_093428_seven_hours'
REPORT=FOLDER/'reviews/20261105_103428_review01'
SLOT='2026-11-05T10:34:28Z'

def prepare():
    with FileLock(HOME/'review_window.lock'):
        w=read_json(HOME/'hourly_review_window.json');assert w['window_id']==FOLDER.name and w['active']
        assert not any(r.get('scheduled_slot')==SLOT and r.get('status')=='completed' for r in w['reviews'])
        if w.get('current_review') and w['current_review'].get('status')=='in_progress':
            assert w['current_review']['scheduled_slot']==SLOT;print('Resuming existing review1');return
        REPORT.mkdir(parents=True,exist_ok=True);s=snapshot();manifest={}
        write_json(REPORT/'before_state.json',s)
        for p in sorted((ROOT/'policy_lab').glob('*.py')):
            dest=REPORT/'source_before'/p.name;dest.parent.mkdir(exist_ok=True);shutil.copy2(p,dest)
            manifest[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
        write_json(REPORT/'source_before_manifest.json',manifest)
        review=dict(number=1,scheduled_slot=SLOT,heartbeat_delivered_at='2026-11-05T10:30:26.754Z',started_at=datetime.now(timezone.utc).isoformat(),status='in_progress',phase='read_only_comparison_while_fifth_games_finish',source_before=s['session'],report=str(REPORT/'RESULTS.txt'),notes=str(REPORT/'notes.txt'))
        w['current_review']=review;write_json(HOME/'hourly_review_window.json',w)
        (REPORT/'notes.txt').write_text('REVIEW1 - early heartbeat starts read-only comparison; nominal slot10:34:28UTC.\nCurrent generation has4/5 games per family completed. Let fifth games finish before draining; do not interrupt source-frozen runtime. Other agents may stage isolated source candidates, not mutate runtime or run emulator. New hypothesis: bounded actual Lance in-battle healing; PP resource review separate. Preserve baseline, previous evidence and original16:34:28UTC deadline.\n',encoding='utf-8')
        append_event(Path(s['session']),'hourly_review_started',review);print(json.dumps(review,indent=2))

def collect():
    s=snapshot();session=Path(s['session']);rows=[];summary={}
    for lane in LANES:
        ds=[]
        for p in sorted((session/'lanes'/lane/'generation_0001').glob('run_*/attempt_*/evaluation.json')):
            d=read_json(p)
            if not d.get('completed'):continue
            assert d.get('start_verified') and not d.get('proof_errors') and d.get('video_verified'),str(p)
            note=Path(d['notes']).read_text(encoding='utf-8');assert note.strip() and Path(d['video']).is_file()
            ds.append(d)
            keep=('lane','generation','run','seed','steps','johto_badges','map','start_verified','proof_errors','waterfall_learned','waterfall_used','waterfall_status','rising_badge_earned','clair_defeated','elite_four_defeated','league_resets','league_chain','champion_defeated','hall_of_fame','success','battles_won','battles_lost','battles_fled','policy_diagnostics','milestone_timeline','video','notes','battle_records')
            rows.append(dict(evaluation=str(p),notes_sha256=hashlib.sha256(note.encode()).hexdigest(),notes_read=True,note_header=note[:1800],**{k:d.get(k) for k in keep}))
        summary[lane]=dict(trials=len(ds),badges=[d.get('johto_badges') for d in ds],waterfall=sum(bool(d.get('waterfall_used')) for d in ds),carrier_learned=sum(bool(d.get('waterfall_learned')) for d in ds),elite_four=[d.get('elite_four_defeated') for d in ds],hall=sum(bool(d.get('hall_of_fame')) for d in ds),losses=[d.get('battles_lost') for d in ds],end_maps=[d.get('map') for d in ds])
    out=dict(at=datetime.now(timezone.utc).isoformat(),session=str(session),ready=all(x['trials']==5 for x in summary.values()),summary=summary,runs=rows,kind='Five canonical development games per family; all failures retained; paired seeds are correlated')
    write_json(REPORT/'before_comparison.json',out)
    print(json.dumps(dict(ready=out['ready'],summary=summary),indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','collect']);args=p.parse_args();globals()[args.action]()
