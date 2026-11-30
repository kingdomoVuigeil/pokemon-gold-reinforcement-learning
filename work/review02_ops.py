"""Bounded verification and paired fresh controls for seven-hour review2."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json,shutil
from policy_lab.common import ROOT,HOME,LANES,read_json,write_json,append_event
from policy_lab.control import snapshot,start
import work.review01_ops as previous

REPORT=HOME/'windows/20261105_093428_seven_hours/reviews/20261105_113428_review02'
previous.REPORT=REPORT;previous.base.FOLDER=REPORT

def tests():return previous.tests()
def smoke():return previous.smoke()
def collect():return previous.collect()

def launch():
    w=read_json(HOME/'hourly_review_window.json');s=snapshot();h=previous.base.hashes()
    assert w['active'] and w['current_review']['number']==2 and w['current_review']['status']=='in_progress'
    assert not s['active'] and not s['active_workers'] and not s['external_job']
    for name in ('startup_tests.json','startup_canonical_smoke.json'):
        d=read_json(REPORT/name);assert d['successful'] and d['source_hashes']==h,name
    assert (REPORT/'CONTROLLER_HANDOFF.txt').is_file()
    target=REPORT/'source_after';assert not target.exists();target.mkdir()
    for p in sorted((ROOT/'policy_lab').glob('*.py')):shutil.copy2(p,target/p.name)
    write_json(REPORT/'source_after_hashes.json',h)
    new=start({'new_session':True});w=read_json(HOME/'hourly_review_window.json')
    w['current_review'].update(phase='fresh_paired_confirmation',source_after=new['session'],frozen_at=datetime.now(timezone.utc).isoformat());write_json(HOME/'hourly_review_window.json',w)
    active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(session=new['session'],status='review2_fresh_confirmation',pending_review=str(REPORT/'RESULTS.txt'),revision='Review2: bounded Lance status cure, distinct supported/coverage cohorts; prepared Hall wins await canonical confirmation');write_json(HOME/'ACTIVE_SEARCH.json',active)
    append_event(Path(new['session']),'hourly_review_new_source_started',dict(number=2,deadline=w['deadline_utc'],changes=str(REPORT/'CONTROLLER_HANDOFF.txt')))
    print(json.dumps({k:new[k] for k in ('session','phase','active_workers','completed_runs')}))

def sources():
    s=snapshot();session=Path(s['session']);c=read_json(session/'config.json');before=Path(read_json(REPORT/'before_state.json')['session']);old=read_json(before/'config.json')
    assert c['deadline_utc']=='2026-11-05T16:34:28Z' and c['base_seed']==4110403
    for k in ('selected_models','model_hashes','start_state_sha256','runs_per_generation','lanes'):assert c[k]==old[k],k
    rows=[];ref=None;numeric=('temperature','exploration','stall_after','emergency_hp','pp_weight')
    for lane in LANES:
        p=read_json(session/'lanes'/lane/'generation_0001/policy.json');prior=read_json(before/'lanes'/lane/'generation_0001/policy.json');assert p and prior
        if ref is None:ref=p['source_hashes']
        assert p['source_hashes']==ref and p['horizon']==81920
        for rel,digest in ref.items():assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==digest,rel
        params=p['params'];supported=lane in ('exploration','battle','hybrid')
        if lane=='baseline':assert params==dict(temperature=0.0,exploration=0.0,stall_after=128,emergency_hp=0.0,pp_weight=0.0)
        else:
            assert params.get('prepare_clair_strength') is True
            assert bool(params.get('lance_battle_healing'))==supported and bool(params.get('lance_status_cure'))==supported
            assert params.get('league_hp_recoveries')==(5 if supported else 4)
            assert bool(params.get('thunderpunch_candidate'))==(lane=='hybrid')
        rows.append(dict(lane=lane,params=params,numeric_matches_previous=all(params[k]==prior['params'][k] for k in numeric),previous_numeric={k:prior['params'][k] for k in numeric},inherited=p.get('inherited_from')))
    out=dict(session=str(session),source_count=len(ref),source_unchanged=True,baseline_and_assets_preserved=True,base_seed=4110403,common_horizon=81920,lanes=rows,deadline=c['deadline_utc']);write_json(REPORT/'fresh_source_validation.json',out)
    print(json.dumps({**{k:v for k,v in out.items() if k!='lanes'},'numeric_matches':{r['lane']:r['numeric_matches_previous'] for r in rows}}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['tests','smoke','launch','sources','collect']);a=p.parse_args();result=globals()[a.action]();raise SystemExit(1 if result is False else 0)
