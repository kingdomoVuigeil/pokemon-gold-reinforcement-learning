"""Read-only evidence collection and static tests for the bounded final revision."""
from pathlib import Path
from datetime import datetime, timezone
import argparse, hashlib, json, unittest
from policy_lab.common import ROOT, HOME, LANES, read_json, write_json

REPORT=HOME/'hourly_reviews/20261105_085900_review09'

def tests():
    suite=unittest.defaultTestLoader.discover('policy_lab',pattern='verify_*.py',top_level_dir='.')
    with (REPORT/'regression_tests.txt').open('w',encoding='utf-8') as f:
        result=unittest.TextTestRunner(stream=f,verbosity=2).run(suite)
    data=dict(at=datetime.now(timezone.utc).isoformat(),tests_run=result.testsRun,passed=result.testsRun-len(result.errors)-len(result.failures)-len(result.skipped),failures=len(result.failures),errors=len(result.errors),skipped=len(result.skipped),successful=result.wasSuccessful())
    write_json(REPORT/'final_test_count.json',data);print(json.dumps(data));return result.wasSuccessful()

def collect():
    session=Path(read_json(HOME/'control.json')['session']);rows=[];stats={}
    for lane in LANES:
        ds=[]
        for p in sorted((session/'lanes'/lane).glob('generation_*/run_*/attempt_*/evaluation.json')):
            d=read_json(p)
            if not d:continue
            ds.append(d)
            if d.get('completed'):
                assert d.get('start_verified') and not d.get('proof_errors'),str(p)
                assert d.get('video_verified') and Path(d['video']).is_file() and Path(d['notes']).read_text(encoding='utf-8').strip(),str(p)
            fields=('lane','generation','run','seed','completed','phase','steps','emulator_frames','johto_badges','starter','rising_badge_earned','waterfall_learned','waterfall_used','elite_four_defeated','champion_defeated','hall_of_fame','success','completion_frames','map','battles_lost','battles_fled','start_verified','proof_errors','video','notes','milestone_timeline','policy_diagnostics','battle_records','league_battle_evidence')
            rows.append(dict(evaluation=str(p),**{k:d.get(k) for k in fields}))
        complete=[d for d in ds if d.get('completed')]
        stats[lane]=dict(completed=len(complete),interrupted=len(ds)-len(complete),badges=[d.get('johto_badges') for d in complete],rising=sum(bool(d.get('rising_badge_earned')) for d in complete),waterfall=sum(bool(d.get('waterfall_used')) for d in complete),elite_four=[d.get('elite_four_defeated') for d in complete],hall=sum(bool(d.get('hall_of_fame')) for d in complete))
    result=dict(at=datetime.now(timezone.utc).isoformat(),session=str(session),runs=rows,validation=stats,full_game_success=any(r.get('success') for r in rows),evidence_kind='Adaptive canonical fresh-start development; partial stopped attempts retained and labeled')
    write_json(REPORT/'fresh_summary.json',result);print(json.dumps(dict(session=str(session),validation=stats),indent=2));return True

def sources():
    session=Path(read_json(HOME/'control.json')['session']);config=read_json(session/'config.json');ref=None;rows=[]
    assert config['deadline_utc']=='2026-11-05T08:32:08.000Z'
    old=read_json(REPORT/'before_state.json')['config']
    for k in ('selected_models','model_hashes','start_state_sha256','base_seed','runs_per_generation','lanes','deadline_utc'):assert config[k]==old[k],k
    for lane in LANES:
        p=read_json(session/'lanes'/lane/'generation_0001/policy.json');assert p,lane
        if ref is None:ref=p['source_hashes']
        assert p['source_hashes']==ref
        for rel,digest in ref.items():assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==digest,rel
        assert p['start_sha256']==config['start_state_sha256']
        rows.append(dict(lane=lane,params=p['params'],horizon=p['horizon'],inherited=p.get('inherited_from'),rationale=p['rationale']))
    assert len({r['horizon'] for r in rows})==1
    assert rows[0]['params']==dict(temperature=0.0,exploration=0.0,stall_after=128,emergency_hp=0.0,pp_weight=0.0)
    write_json(REPORT/'fresh_source_validation.json',dict(session=str(session),source_count=len(ref),source_unchanged=True,source_hashes=ref,lanes=rows,common_horizon=rows[0]['horizon'],models_and_baseline_preserved=True));print(json.dumps(dict(source_count=len(ref),horizon=rows[0]['horizon'],models_and_baseline_preserved=True)));return True

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['tests','collect','sources']);a=p.parse_args()
    raise SystemExit(0 if globals()[a.action]() else 1)
