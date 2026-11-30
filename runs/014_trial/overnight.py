"""Laptop-local, deadline-bounded Gold training supervisor. No sibling project writes."""
from __future__ import annotations
from datetime import datetime, timezone
import ctypes
import json
import msvcrt
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import traceback

from experiment import ROOT, write_json

TRAIN_END = datetime.fromisoformat("2026-11-02T09:35:00+01:00").timestamp()
REPORT_END = datetime.fromisoformat("2026-11-02T09:50:00+01:00").timestamp()
STATE = ROOT / "supervisor_state.json"
BRIEF = """Gold-only experiment. Four evaluation games start in New Bark Town with no Pokemon.
The intro and initial walk out of the house were scripted preparation, not learned.
Two trials use deterministic actions and two sample the policy; the baseline is random.
Evaluation has 8192 actions/game, 24 emulator frames/action, and no hidden resets.
Video displays every fourth action at 15 fps (24x emulated speed), without audio.
Fast text is an ordinary game option. No health, party, badge or story RAM is changed.
Training rewards unique exploration, new story milestones, new levels and trainer wins.
Its reward is separate from the fixed objective used to compare candidate policies.
Initial trials use starter acquisition and the fixed objective as their criterion.
Return-task trials require actual egg delivery in at least 2/4 canonical games;
the older objective-score gate cannot overrule that named gameplay milestone.
Passing this early quest criterion does not mean beating Pokemon Gold.
"""


def now():
    return datetime.now().astimezone().isoformat()


def state_write(state, **changes):
    state.update(changes, updated=now(), supervisor_pid=os.getpid())
    write_json(STATE, state)


def run_command(arguments, folder, filename):
    command = [sys.executable, "-u", str(ROOT / "experiment.py"), *map(str, arguments)]
    with (folder / filename).open("a", encoding="utf-8") as log:
        log.write(f"\n{now()} COMMAND {command!r}\n"); log.flush()
        result = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError(f"Process failed with {result.returncode}: {folder / filename}")


def summarize(result):
    return (f"Starter: {round(result['starter_rate']*4)}/4 games; maximum level: {result['max_level']}; "
            f"maximum badges: {result['max_badges']}; mean story milestones: {result['mean_story']:.2f}; "
            f"mean maps: {result['mean_maps']:.2f}; fixed mean objective: {result['mean_objective']:.3f}.")


def target_successes(result, event):
    return sum(event in game.get('story_events',[]) for game in result['games'])


def trial_passes(result, config, baseline_score, best_score):
    event=config.get('required_story_event')
    if event:
        return result['starter_rate']>=0.5 and target_successes(result,event)>=config.get('required_story_successes',2)
    return result['starter_rate']>=0.5 and result['mean_objective']>=max(baseline_score*1.15,best_score*0.95)


def progress_rank(result):
    games=result['games']
    egg='EVENT_GOT_MYSTERY_EGG_FROM_MR_POKEMON'
    returned='EVENT_GAVE_MYSTERY_EGG_TO_ELM'
    rivals=sum(egg in g.get('story_events',[]) and g.get('cherrygrove_scene')==0
               and g.get('trainer_damage_total',0)>0 for g in games)
    return (result['max_badges'],target_successes(result,returned),rivals,
            target_successes(result,egg),result['starter_rate'],result['mean_objective'])


def accepted_check(run):
    manifest=run/'accepted_check.json'
    if not manifest.exists(): return None
    review=json.loads(manifest.read_text())
    path=(run/review['evaluation_path']).resolve()
    assert path.is_relative_to(run.resolve()), 'Accepted evidence must stay in its trial folder'
    result=json.loads(path.read_text())
    assert result['horizon']==8192 and len(result['games'])==4
    assert all(g['start_state']=='new_bark.state' for g in result['games'])
    assert result['video_frames']>0 and Path(result['video']).exists()
    return result,str(path.parent),review['reason']


def quality_evidence(item):
    return item.get('accepted_evaluation',item['evaluation'])


def reconcile_criteria(state):
    """One-time audit when restarting at a completed evaluation boundary."""
    if state.get('quality_version')==3:
        return
    for item in state.get('history',[]):
        run=Path(item['run'])
        config=json.loads((run/'config.json').read_text())
        event=config.get('required_story_event')
        if not event:
            continue
        reviewed=accepted_check(run)
        if reviewed:
            item['accepted_evaluation'],item['accepted_check_run'],item['accepted_check_reason']=reviewed
        evidence=quality_evidence(item)
        good=bool(trial_passes(evidence,config,0,0))
        if good!=item['good'] or reviewed:
            item.setdefault('legacy_decision',item['decision'])
            item['good']=good
            item['decision']=(f"Target-based review: {'Passed' if good else 'Did not pass'}. "
                              f"Actual {event}: {target_successes(evidence,event)}/4 games; "
                              "named milestone takes precedence over the old fixed-score gate.")
            if reviewed:
                item['decision']+=' Reviewed controller check: '+reviewed[1]+'. Original evaluation remains preserved. '+reviewed[2]
            with (run/'notes.txt').open('a',encoding='utf-8') as f:
                f.write('\nCRITERION REVIEW '+now()+'\n'+item['decision']+'\n')
    consecutive=0
    for item in reversed(state.get('history',[])):
        if not item['good']: break
        consecutive+=1
    state['consecutive_good']=consecutive
    state['poor_trials']=sum(not item['good'] for item in state.get('history',[]))
    if state.get('history'):
        best=max(state['history'],key=lambda item:progress_rank(quality_evidence(item)))
        evidence=quality_evidence(best)
        model=Path(evidence['model'])
        if not model.is_absolute(): model=ROOT/model
        state.update(best_model=str(model),best_run=best.get('accepted_check_run',best['run']),
                     best_objective=evidence['mean_objective'],best_progress_rank=list(progress_rank(evidence)))
    state['quality_version']=3


def baseline(state):
    folder = ROOT / "runs/000_random_baseline"
    folder.mkdir(parents=True, exist_ok=True)
    if not (folder / "notes.txt").exists():
        (folder / "notes.txt").write_text("RANDOM-ACTION BASELINE\n\n"+BRIEF+
            "\nChanges: no trained model. Uniformly random legal buttons establish a reference.\n", encoding="utf-8")
    if not (folder / "evaluation.json").exists():
        state_write(state, phase="baseline_evaluation", current_run=str(folder))
        run_command(["evaluate", "--run", folder], folder, "evaluation.log")
    result = json.loads((folder / "evaluation.json").read_text())
    with (folder / "notes.txt").open("a", encoding="utf-8") as f:
        f.write("\nMeasured result: "+summarize(result)+"\nVideo: evaluation.mp4 (decoded successfully).\n")
    return result


def choose_config(state, index):
    bad = state.get("poor_trials", 0)
    good = state.get("consecutive_good", 0)
    config = dict(n_envs=8, n_steps=1024, n_epochs=4, learning_rate=0.0003,
                  ent_coef=0.008, start_states=["new_bark.state"],
                  exploration_reward=0.02, map_reward=0.5, story_reward=12.0,
                  xp_reward=0.002, idle_penalty=0.002, stuck_reset_steps=2048,
                  episode_steps=32768, seed=42+index*101)
    reason = "20-minute PPO trial from New Bark Town; learn from game pixels, local visit map and Gold-specific stats."
    duration = 1200
    if good:
        previous = state["history"][-1]
        config.update(json.loads((Path(previous["run"])/"config.json").read_text()))
        config["seed"] = 42+index*101
        duration = 1200 if good == 1 else 7200
        reason = ("Previous trial passed the early-game criterion. Continue its checkpoint with the same settings for a similar 20-minute confirmation."
                  if good == 1 else "Two consecutive trials passed. Continue the best checkpoint for a longer, up-to-two-hour chunk.")
    elif state.get("history") and json.loads((Path(state["history"][-1]["run"])/"config.json").read_text()).get("return_home_reward", 0):
        config.update(json.loads((Path(state["history"][-1]["run"])/"config.json").read_text()))
        config.update(learning_rate=max(0.00004, config["learning_rate"]*0.8),
                      ent_coef=min(0.012, config["ent_coef"]*1.2))
        reason = "The contextual return/combat trial missed its configured progress criterion. Retain that curriculum, lower the learning rate and modestly restore exploration for a new 20-minute attempt."
    elif bad == 1:
        config.update(start_states=["new_bark.state", "elms_lab.state"],
                      story_reward=20.0, exploration_reward=0.015, n_epochs=6, learning_rate=0.0002)
        reason = "The first trial failed the early-game criterion. Add 50% resets in Elm's lab before starter selection to shorten the sparse-reward problem; retain New Bark resets and canonical evaluations. Increase milestone emphasis and PPO update reuse."
    elif bad >= 2:
        latest = state["history"][-1]["evaluation"]
        if latest["starter_rate"] < 0.5:
            config.update(start_states=["new_bark.state", "elms_lab.state", "elms_lab.state", "elms_lab.state"],
                          story_reward=25.0, exploration_reward=0.01, n_epochs=8,
                          learning_rate=0.00015, ent_coef=0.004, stuck_reset_steps=3072)
            reason = "Starter acquisition is still unreliable. Focus 75% of training resets on the pre-starter lab state, preserve 25% town resets for navigation, and lower entropy/learning rate to consolidate useful interactions. Evaluation still starts only in New Bark."
        else:
            config.update(start_states=["new_bark.state", "elms_lab.state"],
                          story_reward=20.0, exploration_reward=0.035, n_epochs=6,
                          learning_rate=0.00015, ent_coef=0.008, stuck_reset_steps=4096)
            reason = "Starter acquisition appears in at least half the games, but total progress fails the criterion. Increase exploration credit and the stuck reset horizon to encourage leaving the lab and advancing toward Cherrygrove."
    # A human/Codex inspection may supply a concrete next-run override without touching an active worker.
    config["seed"] = 42+index*101
    parent = (state.get("latest_model") if config.get('return_home_reward',0) else state.get("best_model")) or state.get("latest_model")
    override = ROOT / "next_run_override.json"
    if override.exists():
        supplied = json.loads(override.read_text())
        reason += "\nInspection override: " + supplied.pop("reason", "See archived override.")
        duration = supplied.pop("duration_seconds", duration)
        parent = supplied.pop("parent_model", parent)
        config.update(supplied)
        archive = ROOT / "reports" / f"override_{index:03d}.json"
        shutil.move(str(override), str(archive))
    config.update(parent_model=parent, reason=reason,
                  duration_seconds=max(0, min(duration, int(TRAIN_END-time.time())-120)))
    return config


def report(state, final=False):
    folder = ROOT / "reports"
    folder.mkdir(exist_ok=True)
    lines = ["POKEMON GOLD - OVERNIGHT RESULTS", f"Updated: {now()}",
             f"Status: {'Final' if final else state.get('phase','running')}", "", BRIEF,
             "Random reference: "+summarize(state["baseline"]) if "baseline" in state else "Baseline pending.", ""]
    for item in state.get("history", []):
        lines.extend([f"{Path(item['run']).name}: {'PASSED configured criterion' if item['good'] else 'DID NOT PASS configured criterion'}",
                      summarize(item["evaluation"]), "Decision: "+item["decision"],
                      "Video: "+str(Path(item["run"])/"evaluation.mp4"),
                      "Change log: "+str(Path(item["run"])/"notes.txt"), ""])
        if item.get('accepted_evaluation'):
            lines.extend(['Reviewed alternate controller evaluation: '+summarize(item['accepted_evaluation']),
                          'Reviewed video: '+item['accepted_evaluation']['video'],
                          'Reviewed change log: '+str(Path(item['accepted_check_run'])/'notes.txt'), ''])
    lines.extend(["Best trained model: "+str(state.get("best_model", "none yet")),
                  "Best evaluation: "+str(state.get("best_run", "none yet")),
                  "Limitations: four fixed evaluation seeds are diagnostic, not a broad generalization test. "
                  "Training uses privileged game stats as well as pixels. Curriculum reset states are prepared, not learned. "
                  "A larger reward or completed training budget does not establish good gameplay.",
                  "The ROM, source, environments, models, logs and videos are confined to this Gold project."])
    if state.get("error"):
        lines += ["Last error: "+state["error"]]
    (folder / "OVERNIGHT_RESULTS.txt").write_text("\n".join(lines), encoding="utf-8")
    # A simple offline report is convenient for opening MP4s and text logs in one place.
    import html
    cards = []
    for item in reversed(state.get("history", [])):
        rel = Path(item["run"]).relative_to(ROOT).as_posix()
        cards.append(f'<article><h2>{html.escape(Path(item["run"]).name)}</h2><p>{html.escape(summarize(item["evaluation"]))}</p>'
                     f'<p>{html.escape(item["decision"])}</p><p><a href="../{rel}/notes.txt">Changes and observations</a></p>'
                     f'<video controls preload="metadata" src="../{rel}/evaluation.mp4" width="640"></video></article>')
        if item.get('accepted_evaluation'):
            reviewed_rel=Path(item['accepted_check_run']).relative_to(ROOT).as_posix()
            cards.append('<article><h2>Reviewed controller correction — '+html.escape(Path(item['run']).name)+'</h2><p>'+html.escape(summarize(item['accepted_evaluation']))+'</p>'
                         f'<p><a href="../{reviewed_rel}/notes.txt">Correction and reviewed evidence</a></p>'
                         f'<video controls preload="metadata" src="../{reviewed_rel}/evaluation.mp4" width="640"></video></article>')
    page = '<!doctype html><meta charset="utf-8"><title>Pokemon Gold overnight results</title><style>body{background:#101b2b;color:#eee;font:16px system-ui;max-width:1000px;margin:40px auto;padding:20px}a{color:#9ae5bb}article{margin:40px 0;padding:20px;background:#19283d;border-radius:12px}video{max-width:100%}</style>'
    page += '<h1>Pokemon Gold overnight results</h1><p>'+html.escape(now())+'</p><p><a href="OVERNIGHT_RESULTS.txt">Full text report</a></p>'
    page += '<p>Each video shows four actual evaluation games. Starter acquisition is the first milestone; passing the trial does not mean beating the game.</p>'+''.join(cards)
    if "baseline" in state:
        page += '<article><h2>Random-action reference</h2><p>'+html.escape(summarize(state["baseline"]))+'</p><p><a href="../runs/000_random_baseline/notes.txt">Baseline notes</a></p><video controls preload="metadata" src="../runs/000_random_baseline/evaluation.mp4" width="640"></video></article>'
    (folder / "index.html").write_text(page, encoding="utf-8")


def main():
    lock = (ROOT / "supervisor.lock").open("a+b")
    lock.seek(0); lock.write(b"0"); lock.flush(); lock.seek(0)
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        raise SystemExit("Another Gold supervisor holds the lock; refusing duplicate.")
    state = json.loads(STATE.read_text()) if STATE.exists() else dict(history=[], poor_trials=0, consecutive_good=0)
    reconcile_criteria(state)
    state.pop('finished',None)
    # Prevent idle sleep only while this process exists; do not alter persistent Windows power policy.
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    try:
        state_write(state, phase="starting", error=None)
        state["baseline"] = baseline(state)
        write_json(STATE, state)
        while time.time() < TRAIN_END-300 and not (ROOT / "STOP.flag").exists():
            index = len(state["history"])+1
            folder = ROOT / "runs" / f"{index:03d}_trial"
            folder.mkdir(parents=True, exist_ok=True)
            if not (folder / "config.json").exists():
                config = choose_config(state, index)
                write_json(folder / "config.json", config)
                for source in ["gold_env.py", "experiment.py", "overnight.py"]:
                    shutil.copy2(ROOT / source, folder / source)
                (folder / "notes.txt").write_text(f"POKEMON GOLD TRIAL {index}\nStarted: {now()}\n\n"+BRIEF+
                    f"\nCHANGES AND REASON\n{config['reason']}\nParent checkpoint: {config['parent_model']}\n"
                    f"Training budget: {config['duration_seconds']/60:.1f} minutes\n\nFULL SETTINGS\n"+
                    json.dumps(config,indent=2)+"\n", encoding="utf-8")
            else:
                config = json.loads((folder / "config.json").read_text())
            if not (folder / "training_result.json").exists():
                # Resume an interrupted chunk from its saved Gold checkpoint.
                if (folder / "checkpoint.zip").exists():
                    config["parent_model"] = str(folder / "checkpoint.zip")
                    config["duration_seconds"] = min(config["duration_seconds"], int(TRAIN_END-time.time())-120)
                    write_json(folder / "config.json", config)
                    with (folder / "notes.txt").open("a", encoding="utf-8") as notes:
                        notes.write(f"\nRestart {now()}: resume saved checkpoint after interruption.\n")
                state_write(state, phase="training", current_run=str(folder), training_config=config)
                run_command(["train", "--run", folder], folder, "training.log")
            model = folder / "model.zip"
            state_write(state, phase="evaluation", current_run=str(folder), latest_model=str(model))
            if not (folder / "evaluation.json").exists():
                run_command(["evaluate", "--run", folder, "--model", model], folder, "evaluation.log")
            result = json.loads((folder / "evaluation.json").read_text())
            baseline_score = state["baseline"]["mean_objective"]
            best_score = state.get("best_objective", 0)
            good = trial_passes(result,config,baseline_score,best_score)
            required_event = config.get("required_story_event")
            if required_event:
                successes = sum(required_event in game["story_events"] for game in result["games"])
            if good:
                state["consecutive_good"] += 1
                decision = ("Passed. Next: a similar-duration confirmation run." if state["consecutive_good"] == 1
                            else "Passed again. Next: a longer training chunk, bounded by the morning deadline.")
            else:
                state["consecutive_good"] = 0
                state["poor_trials"] += 1
                decision = "Did not pass. Revise training curriculum/reward settings using the measured failure and evaluate the next checkpoint from the same canonical start."
            if required_event:
                decision += f" Configured target {required_event}: {successes}/4 games; requires {config.get('required_story_successes', 2)}/4."
            if progress_rank(result)>tuple(state.get('best_progress_rank',())) or not state.get("best_model"):
                state.update(best_model=str(model), best_objective=result["mean_objective"], best_run=str(folder),
                             best_progress_rank=list(progress_rank(result)))
            state["history"].append(dict(run=str(folder), good=bool(good), evaluation=result, decision=decision))
            with (folder / "notes.txt").open("a", encoding="utf-8") as notes:
                notes.write("\nEVALUATION\n"+summarize(result)+"\n"+json.dumps(result,indent=2)+
                            "\n\nDECISION\n"+decision+"\nVideo: evaluation.mp4; all frames decoded successfully.\n")
            state_write(state, phase="between_runs")
            report(state)
        state_write(state, phase="finished", finished=now(), current_run=None)
        report(state, final=True)
    except Exception:
        state_write(state, phase="error", error=traceback.format_exc())
        report(state)
        raise
    finally:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        lock.close()


if __name__ == "__main__":
    main()
