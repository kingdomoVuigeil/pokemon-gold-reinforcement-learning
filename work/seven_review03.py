"""Read-only extended confirmation review; never interrupts a healthy winning fleet."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json,shutil
from policy_lab.common import ROOT,HOME,LANES,read_json,write_json,append_event,FileLock
from policy_lab.control import snapshot

FOLDER=HOME/'windows/20261105_093428_seven_hours';REPORT=FOLDER/'reviews/20261105_123428_review03';SLOT='2026-11-05T12:34:28Z'

def prepare():
    with FileLock(HOME/'review_window.lock'):
        w=read_json(HOME/'hourly_review_window.json');assert w['active'] and w['completed_reviews']==2 and w['window_id']==FOLDER.name
        assert not any(x.get('scheduled_slot')==SLOT and x.get('status')=='completed' for x in w['reviews'])
        if w.get('current_review',{}).get('status')=='in_progress':
            assert w['current_review']['scheduled_slot']==SLOT;return
        REPORT.mkdir(parents=True,exist_ok=True);s=snapshot();write_json(REPORT/'state_at_start.json',s)
        hashes={}
        for p in sorted((ROOT/'policy_lab').glob('*.py')):
            target=REPORT/'source_snapshot'/p.name;target.parent.mkdir(exist_ok=True);shutil.copy2(p,target);hashes[str(p.relative_to(ROOT))]=hashlib.sha256(p.read_bytes()).hexdigest()
        write_json(REPORT/'source_hashes.json',hashes)
        review=dict(number=3,scheduled_slot=SLOT,heartbeat_delivered_at='2026-11-05T12:35:27.366Z',started_at=datetime.now(timezone.utc).isoformat(),status='in_progress',phase='read_only_extended_winning_source_confirmation',source_before=s['session'],source_after=s['session'],report=str(REPORT/'RESULTS.txt'),notes=str(REPORT/'notes.txt'))
        w['current_review']=review;write_json(HOME/'hourly_review_window.json',w)
        (REPORT/'notes.txt').write_text('REVIEW3: Preserve the first proven canonical Hall source and inspect fullfive-game generations plus successors. No stop, runtime edit or diagnostic emulator unless a real defect demands it. Prior review verified three Hall wins in the paired firsttwo sample. Compare actual new videos, strict milestones and complete-game frames, not rewards/partial budgets. A no-change decision is valid and must retain its video and rationale. Deadline16:34:28UTC remains fixed.\n',encoding='utf-8')
        append_event(Path(s['session']),'hourly_review_started',review);print(json.dumps(review,indent=2))

def collect():
    s=snapshot();session=Path(s['session']);rows=[];partial=[];summary={};generations={}
    for lane in LANES:
        ds=[]
        for p in sorted((session/'lanes'/lane).glob('generation_*/run_*/attempt_*/evaluation.json')):
            d=read_json(p)
            if not d:continue
            if not d.get('completed'):
                partial.append(dict(lane=lane,evaluation=str(p),phase=d.get('phase'),steps=d.get('steps'),video=d.get('video'),notes=d.get('notes')));continue
            assert d.get('start_verified') and not d.get('proof_errors') and d.get('video_verified') and not d.get('error'),str(p)
            note=Path(d['notes']).read_text(encoding='utf-8');assert note.strip() and Path(d['video']).is_file()
            if d['success']:assert d['final_goal_proven'] and d['hall_of_fame'] and d['champion_defeated'] and d['completion_frames'] is not None
            ds.append(d);rows.append({**d,'evaluation':str(p),'notes_read':True,'notes_sha256':hashlib.sha256(note.encode()).hexdigest()})
        wins=[d for d in ds if d['success']]
        summary[lane]=dict(completed=len(ds),hall=len(wins),eight_badges=sum(d['johto_badges']==8 for d in ds),waterfall=sum(bool(d.get('waterfall_used')) for d in ds),elite_four=sum(d['elite_four_defeated']==4 for d in ds),winning_frames=sorted(d['completion_frames'] for d in wins),losses=[d['battles_lost'] for d in ds])
        for g in sorted({d['generation'] for d in ds}):
            group=[d for d in ds if d['generation']==g];gw=[d for d in group if d['success']]
            generations[f'{lane}/generation{g}']=dict(lane=lane,generation=g,completed=len(group),full_five=len(group)==5,hall=len(gw),frames=[d['completion_frames'] for d in gw],seeds=[d['seed'] for d in group],params=group[0]['params'])
    wins=sorted([d for d in rows if d['success']],key=lambda d:d['completion_frames'])
    out=dict(at=datetime.now(timezone.utc).isoformat(),session=str(session),summary=summary,generations=generations,runs=rows,partial_attempts=partial,best_evaluation=wins[0]['evaluation'] if wins else None,gen1_ready=all(generations.get(f'{lane}/generation1',{}).get('full_five') for lane in LANES),evidence_kind='Completed canonical development games, grouped by generation; interrupted attempts separate')
    write_json(REPORT/'comparison.json',out);print(json.dumps(dict(summary=summary,generations=generations,best_evaluation=out['best_evaluation'],gen1_ready=out['gen1_ready']),indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','collect']);a=p.parse_args();globals()[a.action]()
