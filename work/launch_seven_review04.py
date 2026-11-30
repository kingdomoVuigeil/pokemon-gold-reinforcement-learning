"""Freeze the measured search-only stall repair and inherit successful evidence."""
import hashlib
import shutil
from datetime import datetime, timezone
from pathlib import Path
from policy_lab.common import ROOT, HOME, FileLock, read_json, write_json, append_event
from policy_lab.control import snapshot, start

WINDOW=HOME/'windows/20261105_093428_seven_hours'
REPORT=WINDOW/'reviews/20261105_133428_review04'

def main():
    s=snapshot();assert not s['active'] and s['active_workers']==0 and s['alive_workers']==0 and not s['external_job']
    previous=Path(s['session']);before=read_json(REPORT/'state_at_start.json')
    assert str(previous)==before['session']
    for name in ['regression_tests','final_focused_tests','canonical_smoke']:
        checks=read_json(REPORT/(name+'.json'));assert checks['successful'] and not checks['failures'] and not checks['errors'],name
    hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'policy_lab').glob('*.py')}
    assert hashes==read_json(REPORT/'final_focused_tests.json')['source_hashes']
    old=read_json(REPORT/'source_hashes.json')
    changes=sorted(k for k,v in hashes.items() if old.get(k)!=v)
    assert [Path(k).as_posix() for k in changes]==['policy_lab/policies.py','policy_lab/verify_command_redraw.py'],changes
    cfg=read_json(previous/'config.json')
    assert all(hashlib.sha256(Path(path).read_bytes()).hexdigest()==cfg['model_hashes'][key] for key,path in cfg['selected_models'].items())
    assert hashlib.sha256((ROOT/'assets'/cfg['start_state']).read_bytes()).hexdigest()==cfg['start_state_sha256']
    for mode in ['control','candidate','candidate_cursor','candidate_v2','wild_control','wild_candidate','wild_probe','wild_candidate_v3']:
        d=read_json(REPORT/'diagnostics'/mode/'evaluation.json');assert d['video_verified'] and not d['canonical'] and not d['full_game_success']
    assert read_json(REPORT/'diagnostics/candidate_v2/evaluation.json')['advanced_hall_induction']
    assert read_json(REPORT/'diagnostics/wild_candidate_v3/evaluation.json')['battle_records'][-1]['outcome']=='win'
    freeze=REPORT/'final_source';freeze.mkdir(exist_ok=False)
    for relative in hashes:shutil.copy2(ROOT/relative,freeze/Path(relative).name)
    write_json(REPORT/'final_source_hashes.json',hashes)
    rationale='Review4: graphic Pack detection, wait for actual command cursor during redraw, normal combat while actual Fire Spin/Mean Look blocks wild RUN. Prepared control/candidate evidence in this review; no neural training, route/retry/spend changes or new full-game claim. Preserve winning parent evidence.'
    with FileLock(HOME/'review_window.lock'):
        w=read_json(HOME/'hourly_review_window.json');assert w['active'] and w['completed_reviews']==3 and w['current_review']['number']==4
        assert datetime.now(timezone.utc)<datetime.fromisoformat(w['deadline_utc'].replace('Z','+00:00'))
        assert w['deadline_utc']=='2026-11-05T16:34:28Z'
        w['review_base_seed']=4110413
        w['review_seed_reason']='Review4 canonical confirmation seeds4110413-4110417 cover the observed Lance menu-stall seed and both Clair counterexamples. Winning complete parent parameters are inherited; this is fresh repaired-source confirmation, not an exact numeric-parameter A/B across old generations.'
        w['current_review'].update(phase='repaired_source_fresh_confirmation',runtime_changed=True,change_summary=rationale,drained_source_session=str(previous))
        write_json(HOME/'hourly_review_window.json',w)
    result=start({'new_session':True});session=Path(result['session'])
    (session/'review_changes.txt').write_text(rationale+'\n\nReport: '+str(REPORT/'RESULTS.txt')+'\nPrepared proof and artifacts: '+str(REPORT/'diagnostics')+'\nOriginal failed recordings, states, old source and partials stay in '+str(previous)+'\nFixed end16:34:28UTC. Five workers/five trials per generation; baseline behavior unchanged.\n',encoding='utf-8')
    append_event(session,'review04_measured_repair_launched',dict(source_before=str(previous),source_after=str(session),rationale=rationale,changed_files=changes,source_hashes=str(REPORT/'final_source_hashes.json'),prepared_results=dict(lance_control_stalled2048=True,lance_candidate_hall_actions753=True,wild_control_stalled2048=True,wild_candidate_win_actions40=True),canonical_success_not_yet_claimed=True))
    with FileLock(HOME/'review_window.lock'):
        w=read_json(HOME/'hourly_review_window.json');w['current_review'].update(source_after=str(session),frozen_at=datetime.now(timezone.utc).isoformat());write_json(HOME/'hourly_review_window.json',w)
    write_json(REPORT/'launch_state.json',result)
    print(dict(session=str(session),previous=str(previous),changed_files=changes,deadline=result['config']['deadline_utc'],phase=result['phase']))

if __name__=='__main__':main()
