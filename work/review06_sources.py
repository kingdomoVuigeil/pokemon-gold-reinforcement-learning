"""Verify the live session is using identical frozen sources across all five lanes."""
from pathlib import Path
import json,hashlib
from policy_lab.common import ROOT,HOME,read_json,write_json,LANES
report=HOME/'hourly_reviews/20261105_053654_review06'
session=Path(read_json(HOME/'control.json')['session']);config=read_json(session/'config.json')
assert config['deadline_utc']=='2026-11-05T08:32:08.000Z'
rows=[];source_hashes=None;horizons=set();seeds={}
for lane in LANES:
 p=read_json(session/'lanes'/lane/'generation_0001/policy.json');assert p,p
 if source_hashes is None:source_hashes=p['source_hashes']
 assert p['source_hashes']==source_hashes
 for rel,digest in p['source_hashes'].items():assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==digest,rel
 assert p['start_sha256']==config['start_state_sha256']
 horizons.add(p['horizon']);row=dict(lane=lane,source_count=len(p['source_hashes']),horizon=p['horizon'],params=p['params'],rationale=p['rationale'],inherited=p.get('inherited_from'))
 seeds[lane]=[]
 for n in (1,2):
  f=read_json(session/'lanes'/lane/'generation_0001'/f'run_{n:02d}'/'attempt_01/frozen_inputs.json')
  if f:seeds[lane].append(f['seed']);assert f['params']==p['params'] and f['source_hashes']==source_hashes and f['horizon']==p['horizon']
 rows.append(row)
assert len(horizons)==1
assert rows[0]['params']==dict(temperature=0.0,exploration=0.0,stall_after=128,emergency_hp=0.0,pp_weight=0.0)
for lane in LANES[1:]:assert seeds[lane]==seeds['baseline'] or len(seeds[lane])<2 or len(seeds['baseline'])<2
result=dict(session=str(session),lanes=rows,seeds=seeds,source_count=len(source_hashes),common_horizon=list(horizons)[0],deadline=config['deadline_utc'],source_unchanged=True)
write_json(report/'fresh_source_validation.json',result)
print(json.dumps(dict(source_count=len(source_hashes),common_horizon=list(horizons)[0],seeds=seeds,source_unchanged=True),indent=2))
