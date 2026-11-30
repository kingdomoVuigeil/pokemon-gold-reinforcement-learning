import html,json
from pathlib import Path
from v2.common import CAMPAIGN,write_json

def compile_report():
    status=json.loads((CAMPAIGN/'status.json').read_text()) if (CAMPAIGN/'status.json').exists() else {'phase':'setup'}
    summaries=[]
    for path in sorted(CAMPAIGN.rglob('evaluation.json')):
        data=json.loads(path.read_text())
        if 'quality' not in data:continue
        q=data['quality'];best=next((g for g in data['games'] if g['success']),data['games'][0])
        summaries.append(dict(name=str(path.parent.relative_to(CAMPAIGN)),label=data['label'],
            deterministic=q['groups']['deterministic'],sampled=q['groups']['sampled'],passed=q['passed'],
            max_badges=data['max_badges'],video=best['video'],notes=str(path.parent/'notes.txt'),path=str(path)))
    report={'status':status,'assessments':summaries,'warning':'Teacher/mixed data and curriculum episode success are not neural evaluation. Development tests do not qualify for the long-run gate.'}
    write_json(CAMPAIGN/'summary.json',report)
    lines=['POKEMON GOLD — RELIABILITY IMPROVEMENTS',f'Status: {status.get("phase")}',report['warning'],'']
    rows=[]
    for s in summaries:
        d=s['deterministic'];r=s['sampled']
        lines += [s['name'],f'Deterministic: {d["successes"]}/{d["n"]}; sampled: {r["successes"]}/{r["n"]}; badges: {s["max_badges"]}',
                  f'Video: {s["video"]}',f'Change notes: {s["notes"]}','']
        def relative(p):return Path(p).relative_to(CAMPAIGN).as_posix()
        rows.append(f'<tr><td>{html.escape(s["name"])}</td><td>{d["successes"]}/{d["n"]}</td><td>{r["successes"]}/{r["n"]}</td><td>{s["max_badges"]}</td><td><a href="{relative(s["video"])}">Watch</a> · <a href="{relative(s["notes"])}">Notes</a></td></tr>')
    (CAMPAIGN/'RESULTS.txt').write_text('\n'.join(lines),encoding='utf-8')
    page='''<!doctype html><meta charset="utf-8"><title>Gold reliability experiment</title>
<style>body{font:17px system-ui;max-width:1100px;margin:40px auto;background:#101b2b;color:#eaf2ff;padding:20px}a{color:#83d8ff}td,th{padding:12px;border-bottom:1px solid #526075;text-align:left}table{border-collapse:collapse}video{max-width:100%;max-height:650px}</style>
<h1>Pokémon Gold: reliability experiment</h1>'''
    page+=f'<p>Status: <strong>{html.escape(status.get("phase","unknown"))}</strong></p><p>{html.escape(report["warning"])}</p>'
    page+='<p>Pass requirement: at least 18/20 successes separately for deterministic and sampled play, repeated on a disjoint batch. Videos are actual emulator play at 24× speed, without audio.</p>'
    page+='<table><tr><th>Assessment</th><th>Deterministic</th><th>Sampled</th><th>Badges</th><th>Evidence</th></tr>'+''.join(rows)+'</table>'
    if summaries:
        # Prefer the actual held-out candidate evidence, never a flattering
        # reused development sample when a final assessment exists.
        selected=next((s for s in reversed(summaries) if s['label']=='heldout'),summaries[-1])
        page+=f'<h2>Example rollout</h2><p>{html.escape(selected["name"])}</p><video controls src="{Path(selected["video"]).relative_to(CAMPAIGN).as_posix()}"></video>'
    page+='<p><a href="RESULTS.txt">Plain-text results</a> · <a href="README.txt">How this works and controls</a></p>'
    (CAMPAIGN/'index.html').write_text(page,encoding='utf-8')
    return report

if __name__=='__main__':compile_report()
