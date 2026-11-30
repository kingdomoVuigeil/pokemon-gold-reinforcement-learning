"""Readable experiment evidence; never substitutes training reward for progress."""
import html,json,os
from pathlib import Path
from dashboard.runtime import ROOT,JOBS,read,write
DEST=ROOT/'campaigns/20261102_combat_recovery'

def compile_report():
    DEST.mkdir(parents=True,exist_ok=True);rows=[];text=[]
    def url(p):return os.path.relpath(p,DEST).replace('\\','/')
    jobs=[p for p in JOBS.glob('*/job.json') if read(p).get('plan')=='improve']
    for path in sorted(jobs):
        job=read(path);folder=path.parent
        text += [f'SESSION {job["id"]}: {job["phase"]}',job.get('description',''),f'Changes: {folder/"notes.txt"}']
        for p in sorted(folder.rglob('evaluation.json')):
            data=read(p)
            if not data.get('games') or not data.get('quality'):continue
            games=data['games'];q=data['quality']['groups'];d=q['deterministic'];s=q['sampled']
            example=next((g for g in games if g.get('success')),games[0])
            wins=sum(g.get('battles_won',0) for g in games);flees=sum(g.get('battles_fled',0) for g in games)
            losses=sum(g.get('battles_lost',0) for g in games);healthy=sum(g.get('healthy_flees',0) for g in games)
            name=p.parent.relative_to(folder).as_posix();target=data.get('target','egg_delivery')
            distinct=len({g.get('case',{}).get('sha256') for g in games})
            audit=f'{distinct} distinct saved starts' if data.get('label')=='heldout' else ''
            if data.get('label')=='heldout' and distinct<max(d['n'],s['n']):audit+='; duplicate saves disqualify this cohort from progression gating'
            details=f'Deterministic {d["successes"]}/{d["n"]}; sampled {s["successes"]}/{s["n"]}; battles {wins} won, {flees} fled, {losses} lost, {healthy} healthy escapes; badges {max(g.get("badges",0) for g in games)}'
            text += [name+' ('+data.get('label','check')+')',details,audit,f'Video: {example["video"]}',f'Notes: {p.parent/"notes.txt"}','']
            rows.append(f'<tr><td><b>{html.escape(name)}</b><small>{html.escape(job["id"])}</small><small>{html.escape(target)} · {html.escape(data.get("label","check"))}</small><small>{html.escape(audit)}</small></td><td>{d["successes"]}/{d["n"]}</td><td>{s["successes"]}/{s["n"]}</td><td>{wins} / {flees} / {losses}</td><td><a href="{url(example["video"])}">Video</a> · <a href="{url(p.parent/"notes.txt")}">Changes & notes</a></td></tr>')
        text.append('')
    intro=['COMBAT AND QUEST RECOVERY - POKEMON GOLD','',
        'Cause: the earlier demonstration teacher explicitly selected RUN in wild battles. Rehearsal therefore reinforced fleeing.',
        'Implemented: a separate learned battle policy; read-only HP/PP/menu/move inputs; fight demonstrations and menu corrections; obsolete battle labels excluded from navigation rehearsal; explicit battle win/flee/loss counters; house/menu DAgger; frozen quest checks and gated Violet City/first-badge progression.',
        'All evaluation actions are selected by neural policies. No teacher, action mask, forced Fight button, health edit, teleport or story edit is used in policy playback.',
        'Combat checks use prepared wild encounters, with training and check states separate. Repeated diagnostics are not evidence of gym skill. Quest reliability requires full playthroughs from zero Pokemon, in both modes.',
        'A completed budget, high practice success or large shaped reward is not a successful full game. Each evaluation includes decoded MP4s and plain-text notes. Previous checkpoints are preserved.','']
    selected=read(ROOT/'dashboard/combat_selection.json');assessment=read(selected.get('quest_assessment','__missing__'))
    selected_html=''
    if assessment.get('games'):
        games=assessment['games'];q=assessment['quality']['groups'];d=q['deterministic'];s=q['sampled']
        best=min(games,key=lambda g:(not g.get('success',False),-g.get('badges',0),g.get('battles_lost',0),g.get('steps',0)))
        headline=f'Selected model: {sum(g["success"] for g in games)}/{len(games)} egg deliveries. Deterministic {d["successes"]}/{d["n"]}; sampled {s["successes"]}/{s["n"]}. Badges: {max(g.get("badges",0) for g in games)}.'
        limits='The selected fighting policy still has a known depleted-move stall. Resource-handling replacements were rejected when their gameplay or escape behavior regressed. No gym skill is established.' if not read(Path(selected['model']).with_name('config.json')).get('resource_context') else 'Use the full-cohort results and failure clips to judge reliability. A battle diagnostic does not establish gym skill.'
        intro[2:2]=[headline,limits]
        write(DEST/'SELECTED_MODEL.json',dict(**selected,quality=assessment['quality'],games=len(games),
              egg_deliveries=sum(g['success'] for g in games),best_video=best['video'],limitations=limits))
        selected_html=f'<div class="note"><b>{html.escape(headline)}</b><p>{html.escape(limits)}</p><a href="{url(best["video"])}">Watch a successful full-quest rollout</a> · <a href="{url(Path(best["video"]).with_name("notes.txt"))}">Run notes</a></div>'
    (DEST/'RESULTS.txt').write_text('\n'.join(intro+text),encoding='utf-8')
    page='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Gold combat and recovery results</title><style>body{font:15px/1.6 system-ui;background:#f7f8f5;color:#28362b;max-width:1200px;margin:40px auto;padding:0 24px}h1{letter-spacing:-1px}p{max-width:900px}table{border-collapse:collapse;background:white;width:100%;font-size:13px}th,td{padding:14px;border:1px solid #e1e7dc;text-align:left}small{display:block;color:#79836e}a{color:#8a6d20}.table{overflow:auto}.note{padding:16px;background:#fff7df;border-radius:10px}</style><h1>Combat & quest recovery</h1>'''
    page+=selected_html+''.join('<p>'+html.escape(p)+'</p>' for p in intro[2:-1])
    page+='<p class="note">Battle W / F / L means wins / escapes / losses. Goal success is egg delivery for quest rows and winning the encounter for battle rows.</p><div class="table"><table><tr><th>Evaluation</th><th>Deterministic goal</th><th>Sampled goal</th><th>Battle W / F / L</th><th>Evidence</th></tr>'+''.join(rows)+'</table></div>'
    page+='<p><a href="RESULTS.txt">Plain-text report</a> · <a href="IMPLEMENTATION.txt">Implementation and verification</a> · <a href="http://127.0.0.1:8791/">Live dashboard</a></p>'
    (DEST/'RESULTS.html').write_text(page,encoding='utf-8')
    return DEST/'RESULTS.html'

if __name__=='__main__':print(compile_report())
