"""Review7 fixed evidence index; no runtime edits or emulator ownership."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib, shutil, statistics
from policy_lab.common import ROOT,HOME,LANES,read_json,write_json,FileLock,append_event
from policy_lab.control import snapshot

WINDOW=HOME/'windows/20261105_093428_seven_hours'
REPORT=WINDOW/'reviews/20261105_163428_review07'
SLOT='2026-11-05T16:34:28Z'

def main():
    with FileLock(HOME/'review_window.lock'):
        w=read_json(HOME/'hourly_review_window.json')
        assert w['active'] and w['completed_reviews']==6 and w['deadline_utc']=='2026-11-05T16:34:28Z'
        assert datetime.now(timezone.utc)>=datetime.fromisoformat(SLOT.replace('Z','+00:00'))
        assert not any(r['scheduled_slot']==SLOT and r['status']=='completed' for r in w['reviews'])
        REPORT.mkdir(parents=True,exist_ok=True)
        if (REPORT/'evidence_index.json').exists():print('Prepared index retained; no moving cutoff.');return
        state=snapshot();session=Path(state['session']);now=datetime.now(timezone.utc).isoformat()
        write_json(REPORT/'state_at_start.json',state);write_json(REPORT/'window_at_start.json',w)
        hashes={}
        for path in (ROOT/'policy_lab').glob('*.py'):
            copy=REPORT/'source_snapshot'/path.name;copy.parent.mkdir(exist_ok=True);shutil.copy2(path,copy)
            hashes[str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
        write_json(REPORT/'source_hashes.json',hashes)
        previous=read_json(WINDOW/'reviews/20261105_153428_review06/evidence_index.json')
        prior={r['evaluation'] for r in previous['rows']}
        rows=[]
        fields=['lane','generation','run','seed','success','start_verified','proof_errors','final_goal_proven','johto_badges','waterfall_used','elite_four_defeated','champion_defeated','hall_of_fame','hall_of_fame_entries','current_league_chain','league_attempt_resets','completion_actions','completion_frames','steps','battles_lost','termination_reason','video','notes','params','error']
        for lane in LANES:
            for path in sorted((session/'lanes'/lane).glob('generation_*/run_*/attempt_*/evaluation.json')):
                d=read_json(path)
                if not d or not d.get('completed'):continue
                assert d.get('start_verified') and not d.get('proof_errors') and d.get('video_verified') and not d.get('error'),str(path)
                text=Path(d['notes']).read_text(encoding='utf-8');assert text.strip() and Path(d['video']).is_file()
                if d['success']:assert d['final_goal_proven'] and d['current_league_chain']==['will','koga','bruno','karen','lance']
                row={k:d.get(k) for k in fields};row.update(evaluation=str(path),notes_read=True,notes_sha256=hashlib.sha256(text.encode()).hexdigest(),previously_audited=str(path) in prior);rows.append(row)
        summary=[]
        for lane in LANES:
            for generation in sorted({r['generation'] for r in rows if r['lane']==lane}):
                ds=[r for r in rows if r['lane']==lane and r['generation']==generation];wins=[r for r in ds if r['success']]
                summary.append(dict(lane=lane,generation=generation,completed=len(ds),full_five=len(ds)==5,hall=len(wins),eight_badges=sum(r['johto_badges']==8 for r in ds),waterfall=sum(bool(r['waterfall_used']) for r in ds),elite_four=sum(r['elite_four_defeated']==4 for r in ds),winning_frames=[r['completion_frames'] for r in wins],success_only_median_frames=statistics.median([r['completion_frames'] for r in wins]) if wins else None))
        winners=sorted([r for r in rows if r['success']],key=lambda r:r['completion_frames'])
        index=dict(cutoff_utc=now,session=str(session),rows=rows,summary=summary,completed_games=len(rows),new_games=sum(not r['previously_audited'] for r in rows),best=winners[0] if winners else None,prior_audit=str(WINDOW/'reviews/20261105_153428_review06/evidence_index.json'))
        write_json(REPORT/'evidence_index.json',index)
        review=dict(number=7,scheduled_slot=SLOT,heartbeat_delivered_at='2026-11-05T16:34:28.102Z',started_at=now,status='in_progress',phase='final_stopped_evaluation',source_before=str(session),source_after=str(session),report=str(REPORT/'RESULTS.txt'),notes=str(REPORT/'notes.txt'),evidence_cutoff=now)
        w['current_review']=review;write_json(HOME/'hourly_review_window.json',w)
        (REPORT/'notes.txt').write_text('Review7 FINAL: workers have reached the fixed deadline; audit all final completed games and preserved partials. Do not start any emulator, trainer or new session, verify actual videos and strict objectives, diagnose residual failures before any decision. No runtime changes or extra emulators at preparation. Same16:34:28UTC deadline.\n',encoding='utf-8')
        append_event(session,'hourly_review_started',review)
        print(dict(cutoff=now,completed=index['completed_games'],new=index['new_games'],summary=summary,workers=state['active_workers'],phase=state['phase']))

if __name__=='__main__':main()
