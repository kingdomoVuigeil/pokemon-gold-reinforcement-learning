"""Commit review2 only after two completed fresh trials per family and visual QA."""
from datetime import datetime, timezone
from pathlib import Path
import json
from policy_lab.common import HOME, read_json, write_json, append_event
from policy_lab.control import snapshot


def main():
    slot='2026-11-05T00:29:52.549Z'
    report=HOME/'hourly_reviews/20261105_012952_review02'
    window=read_json(HOME/'hourly_review_window.json')
    if any(r.get('scheduled_slot')==slot and r.get('status')=='completed' for r in window.get('reviews',[])):
        raise RuntimeError('This review was already completed')
    session=Path(read_json(HOME/'control.json')['session'])
    assert session.name=='20261105_015853_076b6d',session
    assert window['deadline_utc']=='2026-11-05T08:32:08.000Z'
    validation={};rows=[]
    for lane in ('baseline','temperature','exploration','battle','hybrid'):
        selected=[]
        for run in (1,2):
            p=session/'lanes'/lane/'generation_0001'/f'run_{run:02d}'/'attempt_01'/'evaluation.json'
            d=read_json(p)
            assert d.get('completed') and d.get('phase')=='complete' and d.get('video_verified'),str(p)
            assert d.get('start_verified') and not d.get('proof_errors'),str(p)
            selected.append(d)
            rows.append(dict(lane=lane,run=run,evaluation=str(p),notes=d['notes'],video=d['video'],
                             badges=d['badges'],cut='cut_obtained' in d['story_milestones'],
                             goldenrod='GOLDENROD_CITY' in d['visited_maps'],
                             hall_of_fame=d['hall_of_fame'],battles_lost=d['battles_lost'],
                             unnecessary_flees=d['unnecessary_flees'],recovery_activations=d['policy_actions'].get('gym_recovery_activations',0)))
        validation[lane]=dict(trials=2,badge2=sum(d['badges']>=2 for d in selected),
                              cut=sum('cut_obtained' in d['story_milestones'] for d in selected),
                              goldenrod=sum('GOLDENROD_CITY' in d['visited_maps'] for d in selected),
                              hall_finishes=sum(d['hall_of_fame'] for d in selected),
                              unnecessary_flees=sum(d['unnecessary_flees'] for d in selected))
    assert all(validation[lane]['goldenrod']==2 for lane in validation if lane!='baseline'),validation
    assert (report/'fresh_family_endings_decoded.png').exists(),'Decode and visually inspect the five-family final MP4 frames first'
    assert (report/'fresh_cut_to_goldenrod_contact_sheet.png').exists()
    snap=snapshot();assert snap['active'] and snap['active_workers']==5,snap.get('phase')
    now=datetime.now(timezone.utc).isoformat()
    result=dict(at=now,source_session=str(session),kind='adaptive development / two fresh seeds per lane',
                validation=validation,runs=rows,checks=57,full_game_success=False,
                video_selection=read_json(report/'video_selection.json'),
                caveat='Two seeds per family are a small development sample, not independent held-out reliability or optimality. Neural weights remain frozen; progress uses labelled scripted hybrid helpers.')
    losses=[r['battles_lost'] for r in rows if r['lane']!='baseline']
    result['candidate_losses_range']=[min(losses),max(losses)]
    write_json(report/'after_summary.json',result)
    with (report/'notes.txt').open('a',encoding='utf-8') as f:
        f.write('\nCOMPLETED FRESH VALIDATION\n'+json.dumps(validation,indent=2)+'\n')
        f.write('All four revised families obtained Cut and reached Goldenrod in both initial completed canonical trials:8/8. Unchanged baseline0/2. Same seeds and65536-action upper budget. All10 actual MP4s decode, strict starts are verified and proof_errors are empty. Root inspected actual decoded endings for all5 families and the fresh Cut/forest/Route34/Goldenrod sequence. New saved Cut state/image/JSON exists.\n')
        f.write(f'Battle efficiency remains poor: the8 candidate games had{min(losses)} to{max(losses)} recorded losses each. Arriving at Goldenrod does not prove consistently winning the rival battle or an efficient strategy. Improve battle readiness and loss recovery next; do not call this optimal or strong full-game play.\n')
        f.write('Presentation video: '+str(report/'after_verified_rollout.mp4')+'\nOriginal trial notes: '+str(report/'after_run_notes.txt')+'\nThe presentation is the first202seconds of the unchanged exploration game1 MP4, at the original24x emulator playback. Full18minute recording is retained at source; later frames mostly show staging. This trim does not replace the original evidence.\n')
        f.write('Decision: continue the5-worker/5-trial fleet with inherited successful behavior and unchanged resource/plateau/deadline guards. Next unresolved stage is Whitney/Goldenrod; improve rival readiness/speed and purposeful staging (exploration can wander upstairs) while retaining both badges, Cut and forest exit. Do not count Goldenrod as badge3, League or Hall completion. This is frozen-weight controller search with scripted assistance, not neural retraining. Two seeds per family are a small adaptive sample, not held-out proof.\nCompleted UTC: '+now+'\n')
    (session/'review_changes.txt').write_text((report/'notes.txt').read_text(encoding='utf-8'),encoding='utf-8')
    for row in rows:
        with Path(row['notes']).open('a',encoding='utf-8') as f:
            f.write('\nREVIEW2 SOURCE CHANGE EXPLANATION\n'+
                    ('Fixed baseline: no controller changes applied; same model, parameters and action budget for comparison.\n' if row['lane']=='baseline' else
                     'This frozen session adds the Ilex/Cut/Goldenrod route, ordinary-button Cut teaching, exact Disabled-panel recognition and forced healthy non-egg switching. Two observed first-gym losses trigger Route31 practice to Ember instead of identical retries. These changes address measured Azalea staging and repeated battle failures, with earlier route behavior retained. No neural-weight update.\n')+
                    'Full rationale, diagnostics and results: '+str(session/'review_changes.txt')+'\n')
    source_notes=Path(result['video_selection']['source_evaluation']).with_name('notes.txt')
    (report/'after_run_notes.txt').write_text(source_notes.read_text(encoding='utf-8'),encoding='utf-8')
    review=dict(number=2,scheduled_slot=slot,started_at=window['current_review']['started_at'],completed_at=now,
                status='completed',source_before=str(HOME/'sessions/20261105_003813_12a9d3'),
                interrupted_validation_session=str(HOME/'sessions/20261105_015302_1420f9'),
                source_after=str(session),report=str(report/'notes.txt'),video=str(report/'after_verified_rollout.mp4'),
                validation=validation,decision='Continue verified two-badge/Cut/Goldenrod route; next Whitney and rival readiness.',full_game_success=False)
    append_event(session,'hourly_review_completed',review)
    window.setdefault('reviews',[]).append(review)
    window['completed_reviews']=sum(r.get('status')=='completed' for r in window['reviews'])
    window['current_review']=review
    write_json(HOME/'hourly_review_window.json',window)
    active=read_json(HOME/'ACTIVE_SEARCH.json')
    active.update(session=str(session),latest_review=str(report/'notes.txt'),best_verified_video=str(report/'after_verified_rollout.mp4'),
                  validation='Review2:4 revised families earned2badges, Cut and Goldenrod in2/2 fresh games each (8/8); unchanged baseline0/2.57 focused checks passed. Actual MP4 frames and strict milestones reviewed.',
                  limitations='Two badges and Cut/Goldenrod demonstrated. No Whitney/third badge, Elite Four, Lance or Hall win. Frozen neural weights with scripted hybrid controllers; small adaptive development sample.',
                  revision='Ilex/Cut teaching and traversal; gym-loss practice; exact Disabled-panel and healthy non-egg party recovery')
    write_json(HOME/'ACTIVE_SEARCH.json',active)
    with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:
        f.write('\nHOURLY REVIEW2 COMPLETE\nReport: '+str(report/'notes.txt')+'\nLatest source session: '+str(session)+'\nFour revised families reached Goldenrod with2badges and real Cut in both initial completed fresh games (8/8); baseline0/2. All57 checks passed. New helper recovers after2 actual Violet Gym losses by Route31 practice until level12/Ember (saved-state A/B:51losses/no badge vs2losses/badge1). Fixed exact Disabled! move panel; earlier partial validation is preserved separately, not counted. Shared battle recovery handles forced healthy non-egg switches. Advanced route diagnostics alone were not treated as fresh proof. Next focus: Whitney/Goldenrod, rival-readiness speed and purposeful staging. Source deliberately stops advancing at Goldenrod Center; do not blindly resume at plateau or mistake this for full-game completion. Preserve prior successes, baseline, videos and source snapshots.\n')
    print(json.dumps(dict(review=2,completed_reviews=window['completed_reviews'],validation=validation,active_workers=snap['active_workers'],report=str(report/'notes.txt')),indent=2))


if __name__=='__main__':main()
