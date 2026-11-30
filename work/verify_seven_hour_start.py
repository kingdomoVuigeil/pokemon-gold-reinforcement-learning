from pathlib import Path
import hashlib,json,tomllib
from policy_lab.common import ROOT,HOME,LANES,read_json,write_json
from policy_lab.control import snapshot

folder=HOME/'windows/20261105_093428_seven_hours';w=read_json(HOME/'hourly_review_window.json');s=snapshot()
assert w['active'] and w['automation_id']=='pok-mon-gold-hourly-policy-review-7-hours'
assert s['active'] and s['active_workers']==5 and not s['error']
session=Path(s['session']);c=read_json(session/'config.json');old=read_json(folder/'before_state.json')['config']
assert c['deadline_utc']=='2026-11-05T16:34:28Z' and c['review_automation_id']==w['automation_id']
for key in ('selected_models','model_hashes','start_state_sha256','base_seed','runs_per_generation','lanes'):assert c[key]==old[key],key
assert c['runs_per_generation']==5
rows=[];source=None
for lane in LANES:
    p=read_json(session/'lanes'/lane/'generation_0001/policy.json');assert p,lane
    if source is None:source=p['source_hashes']
    assert p['source_hashes']==source
    assert p['horizon']==81920 and p['start_sha256']==c['start_state_sha256']
    for rel,digest in source.items():assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==digest,rel
    rows.append(dict(lane=lane,horizon=p['horizon'],params=p['params'],inherited=p.get('inherited_from'),thunderpunch_candidate=bool(p['params'].get('thunderpunch_candidate',False))))
assert rows[0]['params']==dict(temperature=0.0,exploration=0.0,stall_after=128,emergency_hp=0.0,pp_weight=0.0)
assert not any(x['thunderpunch_candidate'] for x in rows)
auto=tomllib.loads((Path(r'C:\Users\USER\.codex\automations')/w['automation_id']/'automation.toml').read_text(encoding='utf-8'));assert auto['status']=='ACTIVE'
result=dict(session=str(session),active_workers=5,source_count=len(source),source_unchanged=True,deadline=c['deadline_utc'],automation=w['automation_id'],automation_active=True,baseline_models_and_assets_preserved=True,common_horizon=81920,lanes=rows)
write_json(folder/'startup_source_validation.json',result)
print(json.dumps({k:v for k,v in result.items() if k!='lanes'},indent=2))
