"""Finish the user-facing report without changing the frozen experiment code."""
import sys,json,html,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v2.common import CAMPAIGN,sha256,write_json
from gold_env import ROOT

state=json.loads((CAMPAIGN/'status.json').read_text())
records=[];seen=set()
for path in sorted(CAMPAIGN.rglob('evaluation.json')):
    data=json.loads(path.read_text())
    if 'quality' not in data:continue
    signature=tuple(g['video'] for g in data['games'])
    if signature in seen:continue
    seen.add(signature);records.append((path,data))
gate=json.loads((CAMPAIGN/'next_stage_gate.json').read_text()) if (CAMPAIGN/'next_stage_gate.json').exists() else None
preserved=json.loads((CAMPAIGN/'preserved_original_files.json').read_text())
preservation={p:sha256(ROOT/p)==expected for p,expected in preserved.items()}
assert all(preservation.values()),'An original file changed unexpectedly'
selected=json.loads((CAMPAIGN/'selection_frozen.json').read_text())
assert sha256(selected['model'])==selected['sha256']
assert sha256(selected['return_model'])==selected['return_sha256']
write_json(CAMPAIGN/'verification.json',dict(original_files_unchanged=preservation,selected_model_hashes_verified=True,
        regression_checks=9,protocol='Two disjoint 20-start batches, tested separately in both modes; >=18/20 per mode per batch.'))

text=['POKEMON GOLD — IMPLEMENTATION AND RESULTS',f'Current status: {state["phase"]}','',
'Implemented in the Gold project only. Original overnight checkpoints and source files remain unchanged.',
'Changes: targeted early-game practice; 211 read-only context features; corrective labels on learner-visited states; full-network imitation plus PPO rehearsal; separate return-policy refinement; balanced naming confirmation examples; strict held-out gates; gated Violet City and first-badge objectives.',
'All evaluation actions come from neural policies. Training teachers are explicit, separate, and do not act during evaluation.',
'Legacy checkpoints and the earlier candidates with 208 or 209 context inputs remain replayable. Nine regression checks passed, including checkpoint migration, read-only observations, naming confirmation, promotion gates and resuming saved partial checkpoints.',
'', 'ASSESSMENT RESULTS']

def rel(path):return Path(path).relative_to(CAMPAIGN).as_posix()
sections=[]
for path,data in records:
    label=str(path.parent.relative_to(CAMPAIGN));q=data['quality']['groups']
    rejected='development_return_001/' in str(path).replace('\\','/')
    qualifier='REJECTED OBSOLETE-DATA CHECKPOINT' if rejected else data['label']
    counts=f'Deterministic {q["deterministic"]["successes"]}/{q["deterministic"]["n"]}; sampled {q["sampled"]["successes"]}/{q["sampled"]["n"]}; badges {data["max_badges"]}.'
    text.extend([label+' — '+qualifier,counts,'Target: '+data['target'],f'Change notes: {path.parent/"notes.txt"}',''])
    rows=[]
    for game in data['games']:
        result='Reached target' if game['success'] else 'Did not reach target'
        rows.append(f'<tr><td>{html.escape(game["mode"])}</td><td>{html.escape(game["case"]["id"])}</td><td>{result}</td><td>{game["steps"]}</td><td><a href="{rel(game["video"])}">Video</a> · <a href="{rel(Path(game["video"]).with_name("notes.txt"))}">Text notes</a></td></tr>')
    sections.append(f'<details><summary><strong>{html.escape(label)}</strong> — {html.escape(qualifier)}<br>{counts}</summary><p>Target: {html.escape(data["target"])}. <a href="{rel(path.parent/"notes.txt")}">Changes and assessment notes</a></p><table><tr><th>Mode</th><th>Case</th><th>Outcome</th><th>Actions</th><th>Evidence</th></tr>'+''.join(rows)+'</table></details>')

if gate:
    text.extend(['PROMOTION DECISION',gate['decision'],'The observed 90% gate is an operational threshold, not proof of a true 90% success rate. Intervals are in evaluation.json.',''])
    decision='Opening-quest reliability gate passed. Later-stage outcomes appear below.' if gate['passed'] else 'Opening-quest reliability gate did not pass. Violet City and badge training remain locked.'
else:decision='Assessment is still in progress. No reliability claim yet.'
text.extend(['HOW TO WATCH','Open index.html for every completed evaluation video and its text notes.',
             'Use Open improvement results.cmd in the Gold project folder.',
             'Start/Stop/Resume improvements.cmd control the bounded local experiment; no recurring overnight automation was created.','',
             'HONEST LIMITS','Tests begin from prepared New Bark situations with no Pokemon or badges, after the scripted initial introduction. This is not a from-title-screen or full-game benchmark.',
             'Batch1 contains15 outdoor New Bark starts and5 starts inside the player house, reached by ordinary preparation buttons. This broader start distribution exposed weak house/menu recovery.',
             'Development samples were used for diagnosis and model selection; held-out candidate models were frozen before their assessment. Teacher success and imitation accuracy are not gameplay success.',
             'Failed teachers and interrupted checkpoints are preserved and explicitly rejected. The old baseline assessment was restarted after maintenance; partial recordings remain on disk but are not counted twice.'])
(CAMPAIGN/'IMPLEMENTATION_AND_RESULTS.txt').write_text('\n'.join(text),encoding='utf-8')

finals=[(p,d) for p,d in records if d['label']=='heldout']
preferred=max(finals,key=lambda r:({'egg_delivery':1,'violet_city':2,'first_badge':3}.get(r[1]['target'],0),str(r[0]))) if finals else next((r for r in reversed(records) if '64d96653' in str(r[0])),records[-1])
example=next((g for g in preferred[1]['games'] if g['success']),preferred[1]['games'][0])
page='''<!doctype html><html><head><meta charset="utf-8"><title>Pokémon Gold — reliability improvements</title><style>
body{font:17px/1.5 system-ui;background:#101b2b;color:#eaf2ff;max-width:1100px;margin:32px auto;padding:24px}a{color:#83d8ff}h1{margin-bottom:6px}details{border:1px solid #40516b;border-radius:10px;padding:16px;margin:16px 0}summary{cursor:pointer}table{border-collapse:collapse;width:100%;font-size:15px}td,th{border-bottom:1px solid #40516b;padding:9px;text-align:left}video{max-height:650px;max-width:100%;background:black}.note{background:#1d3048;padding:16px;border-radius:8px}</style></head><body><h1>Pokémon Gold: reliability improvements</h1>'''
page+=f'<p>Status: <strong>{html.escape(state["phase"])}</strong></p><p class="note">{html.escape(decision)}</p>'
page+='<p>The comparison uses 20 distinct prepared starts per batch, each tested in deterministic and sampled modes. Promotion requires at least 18/20 completions in each mode, repeated on a second disjoint batch. All videos are actual neural-policy gameplay at 24× speed, without audio.</p>'
page+=f'<p><a href="IMPLEMENTATION_AND_RESULTS.txt">Implementation and results (text)</a> · <a href="README.txt">Controls and technical details</a></p><h2>Example from the latest candidate assessment</h2><p>{html.escape(str(preferred[0].parent.relative_to(CAMPAIGN)))} — {html.escape(example["mode"])}, {html.escape(example["case"]["id"])}</p><video controls preload="metadata" src="{rel(example["video"])}"></video>'
page+='<h2>All completed assessments</h2><p>Expand a row to watch every game, including failures. Development runs and rejected variants are labeled separately from held-out results.</p>'+''.join(sections)+'</body></html>'
(CAMPAIGN/'index.html').write_text(page,encoding='utf-8')
write_json(CAMPAIGN/'watch_example.json',dict(video=example['video'],notes=str(Path(example['video']).with_name('notes.txt')),assessment=str(preferred[0]),mode=example['mode'],success=example['success']))
# Validate every relative media/document link in the final report.
import re
links=re.findall(r'(?:href|src)="([^"]+)"',page)
assert all((CAMPAIGN/link).exists() for link in links),[l for l in links if not (CAMPAIGN/l).exists()]
print(json.dumps(dict(status=state['phase'],assessments=len(records),links_verified=len(links),example=example['video'],gate=decision)))
