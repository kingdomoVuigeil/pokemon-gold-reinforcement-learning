"""Review4 bounded evidence preparation; never start/stop or modify runtime here."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import shutil
import statistics
from policy_lab.common import ROOT, HOME, LANES, read_json, write_json, append_event, FileLock
from policy_lab.control import snapshot

WINDOW=HOME/'windows/20261105_093428_seven_hours'
REPORT=WINDOW/'reviews/20261105_133428_review04'
SLOT='2026-11-05T13:34:28Z'

def main():
    with FileLock(HOME/'review_window.lock'):
        w=read_json(HOME/'hourly_review_window.json')
        assert w['active'] and w['completed_reviews']==3
        assert not any(x.get('scheduled_slot')==SLOT and x.get('status')=='completed' for x in w['reviews'])
        REPORT.mkdir(parents=True,exist_ok=True)
        if (REPORT/'evidence_index.json').exists():
            print('Existing review04 index retained; use it without moving cutoff.')
            return
        s=snapshot(); session=Path(s['session']); now=datetime.now(timezone.utc).isoformat()
        write_json(REPORT/'state_at_start.json',s)
        write_json(REPORT/'window_at_start.json',w)
        hashes={}
        for path in (ROOT/'policy_lab').glob('*.py'):
            target=REPORT/'source_snapshot'/path.name;target.parent.mkdir(exist_ok=True);shutil.copy2(path,target)
            hashes[str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
        write_json(REPORT/'source_hashes.json',hashes)
        old=read_json(WINDOW/'reviews/20261105_123428_review03/CONTINUATION_AUDIT.json')
        # Previous row paths are normalized for identifying genuinely new completed games.
        prior=set()
        for row in old['rows']:
            for key in ['evaluation','evaluation_path','path','video']:
                value=row.get(key)
                if value: prior.add(str(Path(value).parent).lower())
        if len(prior)<32:
            raise RuntimeError(f'Cannot establish previous32-game evidence set: {len(prior)}')
        keys=['lane','generation','run','seed','success','final_goal_proven','start_verified','proof_errors','completion_frames','completion_actions','steps','johto_badges','waterfall_used','elite_four_defeated','hall_of_fame','hall_of_fame_entries','champion_defeated','current_league_chain','league_attempt_resets','battles_lost','termination_reason','video','notes','params','error']
        rows=[]
        for lane in LANES:
            for p in sorted((session/'lanes'/lane).glob('generation_*/run_*/attempt_*/evaluation.json')):
                d=read_json(p)
                if not d or not d.get('completed'):continue
                assert d.get('start_verified') and not d.get('proof_errors') and d.get('video_verified') and not d.get('error'),str(p)
                note=Path(d['notes']).read_text(encoding='utf-8');assert note.strip() and Path(d['video']).is_file()
                if d['success']:
                    assert d['final_goal_proven'] and d['hall_of_fame'] and d['champion_defeated'] and d['current_league_chain']==['will','koga','bruno','karen','lance']
                row={k:d.get(k) for k in keys};row.update(evaluation=str(p),notes_read=True,notes_sha256=hashlib.sha256(note.encode()).hexdigest(),previously_audited=str(p.parent).lower() in prior)
                rows.append(row)
        summary=[]
        for lane in LANES:
            for gen in sorted({r['generation'] for r in rows if r['lane']==lane}):
                ds=[r for r in rows if r['lane']==lane and r['generation']==gen];wins=[r for r in ds if r['success']]
                summary.append(dict(lane=lane,generation=gen,completed=len(ds),full_five=len(ds)==5,hall=len(wins),eight_badges=sum(r['johto_badges']==8 for r in ds),waterfall=sum(bool(r['waterfall_used']) for r in ds),elite_four=sum(r['elite_four_defeated']==4 for r in ds),winning_frames=[r['completion_frames'] for r in wins],success_only_median_frames=statistics.median([r['completion_frames'] for r in wins]) if wins else None))
        wins=sorted([r for r in rows if r['success']],key=lambda r:r['completion_frames'])
        out=dict(cutoff_utc=now,session=str(session),rows=rows,summary=summary,completed_games=len(rows),new_games=sum(not r['previously_audited'] for r in rows),best=wins[0],prior_audit=str(WINDOW/'reviews/20261105_123428_review03/CONTINUATION_AUDIT.json'))
        write_json(REPORT/'evidence_index.json',out)
        review=dict(number=4,scheduled_slot=SLOT,heartbeat_delivered_at='2026-11-05T13:37:57.439Z',started_at=now,status='in_progress',phase='extended_confirmation_and_failure_review',source_before=str(session),report=str(REPORT/'RESULTS.txt'),notes=str(REPORT/'notes.txt'),evidence_cutoff=now)
        w['current_review']=review;write_json(HOME/'hourly_review_window.json',w)
        (REPORT/'notes.txt').write_text('Review4 in progress. Source preserved pending comparison of completed five-game generations and new recorded failures. No runtime change or extra emulator launched. Fixed16:34:28UTC end.\n',encoding='utf-8')
        append_event(session,'hourly_review_started',review)
        print(dict(cutoff=now,completed=len(rows),new=out['new_games'],best_frames=wins[0]['completion_frames'],summary=summary,phase=s['phase'],workers=s['active_workers'],plateau={k:s['plateau'][k] for k in ['stagnant_batches','limit','reached']}))

if __name__=='__main__':main()
