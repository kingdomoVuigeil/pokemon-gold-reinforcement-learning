"""Verification and new-source fleet controls for seven-hour review1."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json,shutil
from policy_lab.common import ROOT,HOME,LANES,read_json,write_json,append_event
from policy_lab.control import snapshot,start
import work.seven_hour_tools as base

REPORT=base.FOLDER/'reviews/20261105_103428_review01'
base.FOLDER=REPORT

def tests():return base.tests()
def smoke():return base.smoke()

def launch():
    w=read_json(HOME/'hourly_review_window.json');s=snapshot();h=base.hashes()
    assert w['active'] and w['current_review']['number']==1 and w['current_review']['status']=='in_progress'
    assert not s['active'] and s['active_workers']==0 and not s['external_job']
    for name in ('startup_tests.json','startup_canonical_smoke.json'):
        d=read_json(REPORT/name);assert d['successful'] and d['source_hashes']==h,name
    assert (REPORT/'CONTROLLER_HANDOFF.txt').is_file()
    target=REPORT/'source_after';assert not target.exists();target.mkdir()
    for p in sorted((ROOT/'policy_lab').glob('*.py')):shutil.copy2(p,target/p.name)
    write_json(REPORT/'source_after_hashes.json',h)
    new=start({'new_session':True})
    w=read_json(HOME/'hourly_review_window.json');w['current_review'].update(phase='fresh_paired_confirmation',source_after=new['session'],frozen_at=datetime.now(timezone.utc).isoformat());write_json(HOME/'hourly_review_window.json',w)
    active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(session=new['session'],status='review1_fresh_confirmation',revision='Seven-hour review1: tested Clair prerequisite and bounded Lance healing candidates; read report for exact adopted flags',pending_review=str(REPORT/'RESULTS.txt'));write_json(HOME/'ACTIVE_SEARCH.json',active)
    append_event(Path(new['session']),'hourly_review_new_source_started',dict(number=1,deadline=w['deadline_utc'],changes=str(REPORT/'CONTROLLER_HANDOFF.txt')))
    print(json.dumps({k:new[k] for k in ('session','phase','active_workers','completed_runs')}))

def sources():
    s=snapshot();session=Path(s['session']);c=read_json(session/'config.json');old=read_json(REPORT/'before_state.json')['config']
    assert c['deadline_utc']=='2026-11-05T16:34:28Z'
    for k in ('selected_models','model_hashes','start_state_sha256','runs_per_generation','lanes'):assert c[k]==old[k],k
    assert c['base_seed']==4110402,'Start with the original third/fourth Clair-failure seeds'
    ref=None;rows=[]
    for lane in LANES:
        p=read_json(session/'lanes'/lane/'generation_0001/policy.json');assert p,lane
        if ref is None:ref=p['source_hashes']
        assert p['source_hashes']==ref and p['horizon']==81920
        for rel,digest in ref.items():assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==digest,rel
        rows.append(dict(lane=lane,params=p['params'],horizon=p['horizon'],inherited=p.get('inherited_from')))
    assert rows[0]['params']==dict(temperature=0.0,exploration=0.0,stall_after=128,emergency_hp=0.0,pp_weight=0.0)
    for row in rows:
        if row['lane']=='baseline':continue
        assert row['params'].get('prepare_clair_strength') is True
        assert bool(row['params'].get('lance_battle_healing',False))==(row['lane']=='battle')
        assert row['params'].get('league_hp_recoveries',4)==(5 if row['lane']=='battle' else 4)
    out=dict(session=str(session),source_count=len(ref),source_unchanged=True,baseline_and_assets_preserved=True,common_horizon=81920,lanes=rows,deadline=c['deadline_utc']);write_json(REPORT/'fresh_source_validation.json',out);print(json.dumps({k:v for k,v in out.items() if k!='lanes'}))

def collect():
    s=snapshot();session=Path(s['session']);rows=[];summary={}
    for lane in LANES:
        ds=[]
        for n in (1,2):
            p=session/'lanes'/lane/'generation_0001'/f'run_{n:02d}'/'attempt_01/evaluation.json';d=read_json(p)
            if not d.get('completed'):continue
            assert d.get('start_verified') and not d.get('proof_errors') and d.get('video_verified')
            assert Path(d['video']).is_file() and Path(d['notes']).read_text(encoding='utf-8').strip()
            ds.append(d);rows.append({**d,'evaluation':str(p)})
        summary[lane]=dict(trials=len(ds),badges=[d['johto_badges'] for d in ds],waterfall=sum(bool(d.get('waterfall_used')) for d in ds),elite_four=[d['elite_four_defeated'] for d in ds],lance=sum(bool(d['champion_defeated']) for d in ds),hall=sum(bool(d['hall_of_fame']) for d in ds),losses=[d['battles_lost'] for d in ds])
    out=dict(at=datetime.now(timezone.utc).isoformat(),session=str(session),ready=all(x['trials']==2 for x in summary.values()),summary=summary,runs=rows,full_game_success=any(d.get('success') for d in rows),kind='Two paired canonical development games per family; saved diagnostics separate')
    write_json(REPORT/'after_comparison.json',out);print(json.dumps(dict(ready=out['ready'],summary=summary),indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['tests','smoke','launch','sources','collect']);a=p.parse_args();result=globals()[a.action]();raise SystemExit(1 if result is False else 0)
