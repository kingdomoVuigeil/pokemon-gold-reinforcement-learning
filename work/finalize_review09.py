"""Record the late due hourly review without counting unfinished games as wins."""
from pathlib import Path
from datetime import datetime,timezone
import json
from policy_lab.common import HOME,read_json,write_json,append_event

r=HOME/'hourly_reviews/20261105_085900_review09';w=read_json(HOME/'hourly_review_window.json')
a=read_json(r/'fresh_summary.json');src=read_json(r/'fresh_source_validation.json');tests=read_json(r/'final_test_count.json')
assert w['current_review']['number']==9 and w['current_review']['status']=='in_progress'
assert a['session']==src['session'] and src['source_unchanged'] and tests['successful']
assert all(v['completed']>=1 for v in a['validation'].values())
for name in ('CONTROLLER_HANDOFF.txt','VISUAL_REVIEW.txt','WATERFALL_SAMPLING_REPAIR.txt'):assert (r/name).is_file(),name
complete=[x for x in a['runs'] if x['completed']];candidates=[x for x in complete if x['lane']!='baseline']
lines=[]
for lane,v in a['validation'].items():
    lines.append(f"{lane}: {v['completed']} completed, {v['interrupted']} interrupted; badges {v['badges']}; Rising {v['rising']}; Waterfall ascent {v['waterfall']}; Elite Four wins {v['elite_four']}; Hall {v['hall']}")
now=datetime.now(timezone.utc).isoformat()
text=f'''POKEMON GOLD - HOURLY REVIEW9
Scheduled interval: {w['current_review']['scheduled_slot']}
Actual start: {w['current_review']['started_at']}
Completed: {now}
Trigger: {w['current_review']['trigger']}
Fixed deadline: {w['deadline_utc']} unchanged.

CANONICAL FRESH RESULTS
{chr(10).join(lines)}
Full-game wins in completed candidate games: {sum(bool(x['success']) for x in candidates)}/{len(candidates)}. Only actual canonical ordered Elite Four/Lance/Hall proof counts. Interrupted trials remain separately recorded. These are adaptive development seeds and scripted hybrid policy/controller changes over frozen neural weights, not neural retraining or a globally optimal policy.

CHANGES, OBSERVED FAILURES AND EARNED-STATE DIAGNOSTICS
{(r/'CONTROLLER_HANDOFF.txt').read_text(encoding='utf-8')}

MEASUREMENT REPAIR
{(r/'WATERFALL_SAMPLING_REPAIR.txt').read_text(encoding='utf-8')}

BOUNDED BUDGET
{(r/'HORIZON_DECISION.txt').read_text(encoding='utf-8')}
Shared frozen final budget: {src['common_horizon']}. Model files, canonical start, paired seeds, five lanes/five trials per generation, baseline action parameters and previous frozen budgets preserved. The fixed deadline takes precedence over completing all five trials.

REGRESSIONS
{tests['passed']} passed, {tests['skipped']} opt-in emulator checks skipped in the standard suite; exclusive canonical smoke passed separately before the fleet started. {src['source_count']} identical frozen source files in every lane. Original failed diagnostic videos, notes, sources and actual states remain preserved. Gold project only.

VISUAL INSPECTION
{(r/'VISUAL_REVIEW.txt').read_text(encoding='utf-8')}

FULL EVIDENCE
Every canonical evaluation/MP4/plaintext note and family metrics: {r/'fresh_summary.json'}
Previous additional third-seed failures: {r/'THIRD_GAME_OBJECTIVE_AUDIT.json'}
Source verification: {r/'fresh_source_validation.json'}
Current session: {a['session']}

DECISION
Preserve the verified behavior and remaining failures. Continue only until the already fixed08:32:08UTC cutoff, then save current states and pause. No new night, deadline extension or obsolete automation revival. At the cutoff assess all available completed and partial evidence separately; do not equate a budget ending, saved-game Hall replay or eight badges with canonical full-game completion.
'''
(r/'RESULTS.txt').write_text(text,encoding='utf-8');(Path(a['session'])/'review_changes.txt').write_text(text,encoding='utf-8')
review={**w['current_review'],'status':'completed','completed_at':now,'report':str(r/'RESULTS.txt'),'validation':a['validation'],'full_game_success':a['full_game_success'],'decision':'Complete final evaluation at fixed cutoff; preserve all evidence and pause workers.'}
append_event(Path(a['session']),'hourly_review_completed',review)
w['reviews'].append(review);w['completed_reviews']=sum(x.get('status')=='completed' for x in w['reviews']);w['current_review']=review;write_json(HOME/'hourly_review_window.json',w)
active=read_json(HOME/'ACTIVE_SEARCH.json');active.update(latest_review=str(r/'RESULTS.txt'),session=a['session'],validation=f"Review9 complete; canonical results in report, full-game-success={a['full_game_success']}");active.pop('pending_review',None);write_json(HOME/'ACTIVE_SEARCH.json',active)
with (HOME/'HOURLY_REVIEW_BRIEF.txt').open('a',encoding='utf-8') as f:f.write('\nHOURLY REVIEW9 COMPLETE\n'+str(r/'RESULTS.txt')+'\nFixed08:32:08UTC deadline unchanged. Read exact fresh metrics and remaining failures before any claim. Next review is the final pause/report, no extension.\n')
print(json.dumps(dict(completed_reviews=w['completed_reviews'],report=str(r/'RESULTS.txt'),validation=a['validation']),indent=2))
