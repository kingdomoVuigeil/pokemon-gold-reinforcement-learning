"""Operations for this explicitly authorized seven-hour policy-review window."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,hashlib,json,os,shutil,tomllib,unittest
from policy_lab.common import ROOT,HOME,LANES,read_json,write_json,append_event
from policy_lab.control import snapshot,start

WID='20261105_093428_seven_hours'
FOLDER=HOME/'windows'/WID
AUTO='pok-mon-gold-hourly-policy-review-7-hours'
END='2026-11-05T16:34:28Z'

def window():
    w=read_json(HOME/'hourly_review_window.json')
    assert w['window_id']==WID and w['deadline_utc']==END
    return w

def hashes():
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT/'policy_lab').glob('*.py'))}

def bind():
    c=tomllib.loads((Path(r'C:\Users\USER\.codex\automations')/AUTO/'automation.toml').read_text(encoding='utf-8'))
    assert c['id']==AUTO and c['status']=='ACTIVE' and 'COUNT=7' in c['rrule']
    w=window();w['automation_id']=AUTO;write_json(HOME/'hourly_review_window.json',w)
    write_json(FOLDER/'automation_configuration.json',c)
    try:
        from dateutil.rrule import rrulestr
        slots=[d.isoformat().replace('+00:00','Z') for d in rrulestr(c['rrule'],dtstart=datetime.fromtimestamp(c['created_at']/1000,timezone.utc))]
        assert slots==w['scheduled_slots'],slots
    except ImportError:
        slots=w['scheduled_slots']
    write_json(FOLDER/'schedule_verification.json',dict(automation=AUTO,status=c['status'],slots=slots,deadline=END))
    print(json.dumps(dict(automation=AUTO,slots=slots,deadline=END)))

def tests():
    source=hashes();stamp=datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    suite=unittest.defaultTestLoader.discover('policy_lab',pattern='verify_*.py',top_level_dir='.')
    log=FOLDER/f'startup_regression_{stamp}.txt'
    with log.open('w',encoding='utf-8') as f:result=unittest.TextTestRunner(stream=f,verbosity=2).run(suite)
    assert source==hashes(),'Source changed while tests were running; retest after freeze'
    data=dict(at=datetime.now(timezone.utc).isoformat(),tests_run=result.testsRun,passed=result.testsRun-len(result.errors)-len(result.failures)-len(result.skipped),errors=len(result.errors),failures=len(result.failures),skipped=len(result.skipped),successful=result.wasSuccessful(),source_hashes=source,log=str(log))
    write_json(FOLDER/'startup_tests.json',data)
    print(json.dumps({k:v for k,v in data.items() if k!='source_hashes'}));return result.wasSuccessful()

def smoke():
    s=snapshot();assert not s['active'] and not s['external_job'] and s['active_workers']==0
    os.environ['GOLD_RUN_CANONICAL_SMOKE']='1'
    suite=unittest.defaultTestLoader.loadTestsFromName('policy_lab.verify_objectives.ActualCanonicalStartProof')
    with (FOLDER/'startup_canonical_smoke.txt').open('w',encoding='utf-8') as f:r=unittest.TextTestRunner(stream=f,verbosity=2).run(suite)
    data=dict(at=datetime.now(timezone.utc).isoformat(),successful=r.wasSuccessful() and not r.skipped,tests=r.testsRun,skipped=len(r.skipped),errors=len(r.errors),failures=len(r.failures),source_hashes=hashes())
    write_json(FOLDER/'startup_canonical_smoke.json',data);print(json.dumps({k:v for k,v in data.items() if k!='source_hashes'}));return data['successful']

def launch():
    w=window();s=snapshot();assert w['active'] and w['automation_id']==AUTO
    assert datetime.now(timezone.utc)<datetime.fromisoformat(END.replace('Z','+00:00'))
    assert not s['active'] and not s['external_job'] and s['active_workers']==0
    h=hashes()
    for name in ('startup_tests.json','startup_canonical_smoke.json'):
        d=read_json(FOLDER/name);assert d['successful'] and d['source_hashes']==h,name
    assert (FOLDER/'STARTUP_CONTROLLER_HANDOFF.txt').is_file()
    dest=FOLDER/'startup_final_source';assert not dest.exists(),'Preserve existing source freeze'
    dest.mkdir()
    for p in sorted((ROOT/'policy_lab').glob('*.py')):shutil.copy2(p,dest/p.name)
    write_json(FOLDER/'startup_final_source_hashes.json',h)
    new=start({'new_session':True})
    w=window();w['startup'].update(status='canonical_validation_running',session=new['session'],launched_at=datetime.now(timezone.utc).isoformat(),source_hashes=str(FOLDER/'startup_final_source_hashes.json'))
    write_json(HOME/'hourly_review_window.json',w)
    active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(session=new['session'],status='running_new_seven_hour_window',workers=5,review_window=str(FOLDER),hourly_review_deadline=END,revision='Seven-hour continuation: measured ThunderPunch/supplies/capture repairs undergoing fresh validation',limitations='Adaptive scripted hybrid controller search, frozen neural weights; fresh Hall proof required.');active.pop('pending_window',None);write_json(HOME/'ACTIVE_SEARCH.json',active)
    append_event(Path(new['session']),'seven_hour_startup_fleet_started',dict(window_id=WID,deadline=END,changes=str(FOLDER/'STARTUP_CONTROLLER_HANDOFF.txt'),tests=str(FOLDER/'startup_tests.json')))
    print(json.dumps({k:new[k] for k in ('phase','session','active_workers','completed_runs')}))

def status():
    w=window();s=snapshot()
    out={k:s[k] for k in ('phase','session','active_workers','completed_runs','error','reason')}
    out.update(deadline=w['deadline_utc'],completed_reviews=w['completed_reviews'],lanes=[dict(lane=x['lane'],run=x['status'].get('run'),steps=x['status'].get('steps'),map=x['status'].get('map'),badges=x['status'].get('badges'),league=x['status'].get('objective',{}).get('elite_four_defeated'),hall=x['status'].get('objective',{}).get('hall_of_fame')) for x in s['lanes']]);print(json.dumps(out,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['bind','tests','smoke','launch','status']);a=p.parse_args();result=globals()[a.action]();raise SystemExit(1 if result is False else 0)
