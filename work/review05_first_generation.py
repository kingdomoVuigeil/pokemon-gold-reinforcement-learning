"""Freeze a separate complete-first-generation comparison after all five games."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib, statistics
from policy_lab.common import HOME,LANES,read_json,write_json

REPORT=HOME/'windows/20261105_093428_seven_hours/reviews/20261105_143428_review05'

def main():
    if (REPORT/'first_generation_index.json').exists():print('Fixed complete-generation snapshot already exists.');return
    first=read_json(REPORT/'evidence_index.json');session=Path(read_json(HOME/'control.json')['session']);assert str(session)==first['session']
    known={r['evaluation'] for r in first['rows']};rows=[]
    keys=['lane','generation','run','seed','success','completion_actions','completion_frames','start_verified','proof_errors','final_goal_proven','johto_badges','waterfall_used','elite_four_defeated','champion_defeated','hall_of_fame','hall_of_fame_entries','current_league_chain','league_attempt_resets','battles_lost','video','notes','params','termination_reason','error']
    for lane in LANES:
        ds=[]
        for f in sorted((session/'lanes'/lane/'generation_0001').glob('run_*/attempt_*/evaluation.json')):
            d=read_json(f)
            if not d.get('completed'):continue
            assert d['start_verified'] and not d['proof_errors'] and not d.get('error') and d['video_verified']
            note=Path(d['notes']).read_text(encoding='utf-8');assert note.strip() and Path(d['video']).is_file()
            row={k:d.get(k) for k in keys};row.update(evaluation=str(f),new_since_initial_index=str(f) not in known,notes_sha256=hashlib.sha256(note.encode()).hexdigest());ds.append(row)
        if len(ds)!=5:print({'not_ready':lane,'completed':len(ds)});return
        rows.extend(ds)
    summary=[]
    for lane in LANES:
        group=[r for r in rows if r['lane']==lane];wins=[r for r in group if r['success']]
        summary.append(dict(lane=lane,completed=5,hall=len(wins),eight_badges=sum(r['johto_badges']==8 for r in group),waterfall=sum(bool(r['waterfall_used']) for r in group),elite_four=sum(r['elite_four_defeated']==4 for r in group),winning_frames=[r['completion_frames'] for r in wins],success_only_median_frames=statistics.median([r['completion_frames'] for r in wins]) if wins else None))
    out=dict(cutoff_utc=datetime.now(timezone.utc).isoformat(),session=str(session),scope='Exactly25 completed first-generation games; later generations excluded. Separate supplemental4-game extension, not added on top of the overlapping21-game snapshot.',rows=rows,summary=summary,new_evaluations=[r['evaluation'] for r in rows if r['new_since_initial_index']])
    assert len(out['new_evaluations'])==4
    write_json(REPORT/'first_generation_index.json',out);print(dict(cutoff=out['cutoff_utc'],summary=summary,new=len(out['new_evaluations'])))

if __name__=='__main__':main()
