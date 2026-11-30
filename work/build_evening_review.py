"""Compile preserved first-batch evidence; does not operate any emulator."""
from pathlib import Path
from datetime import datetime
import json
import shutil
import numpy as np
from PIL import Image
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / 'campaigns/20261104_policy_search'
OUT = HOME / 'reviews/20261104_evening'
COMPARISON = HOME / 'sessions/20261104_214915_fc8c9b'
LANES = ('baseline', 'temperature', 'exploration', 'battle', 'hybrid')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def badge_time(row):
    return next((m['action'] for m in row.get('milestone_timeline', [])
                 if m['milestone'] == 'johto_badge_1'), float('inf'))


def main():
    before = read(OUT / 'before_summary.json')
    groups = {}
    for lane in LANES:
        rows = [read(p) for p in COMPARISON.glob(f'lanes/{lane}/generation_0001/run_*/attempt_*/evaluation.json')]
        rows = [r for r in rows if r.get('completed') and r.get('video_verified')]
        if len(rows) != 5 or sorted(r['run'] for r in rows) != [1, 2, 3, 4, 5]:
            raise RuntimeError(f'{lane}: first comparison batch is not complete')
        groups[lane] = rows
    rows = [r for batch in groups.values() for r in batch]
    winners = [r for r in rows if r.get('badges', 0) >= 1]
    best = min(winners, key=badge_time)
    shutil.copy2(best['video'], OUT / 'best_fresh_rollout.mp4')
    shutil.copy2(best['notes'], OUT / 'best_fresh_changes.txt')
    checkpoint = next(c for c in best['milestone_checkpoints'] if c['milestone'] == 'badge_1')
    target = np.asarray(Image.open(checkpoint['frame']).convert('RGB')).astype(float)
    reader = imageio_ffmpeg.read_frames(best['video'])
    meta = next(reader)
    frame_guess = badge_time(best) // 4
    selected = (float('inf'), None, None)
    for number, raw in enumerate(reader):
        if abs(number - frame_guess) <= 12:
            frame = np.frombuffer(raw, dtype=np.uint8).reshape(meta['size'][1], meta['size'][0], 3)
            score = np.mean((frame.astype(float) - target) ** 2)
            if score < selected[0]:
                selected = (score, number, frame.copy())
        if number > frame_guess + 12:
            break
    reader.close()
    Image.fromarray(selected[2]).save(OUT / 'best_fresh_badge.png')
    seconds = selected[1] / meta['fps']
    control = read(HOME / 'control.json')
    now = datetime.now().astimezone().isoformat(timespec='seconds')
    lines = [
        'POKEMON GOLD POLICY SEARCH - EVALUATION AND ADJUSTMENTS', now, '',
        'Objective: defeat the Elite Four and Lance, then enter the Hall of Fame, minimizing emulator frames.',
        'Outcome: first-badge progress improved. No second badge, Elite Four, Lance or Hall of Fame finish has been demonstrated.',
        '', 'BEFORE THE REVIEW',
        f"{before['total_games']} completed trials, 407 full five-game batches, zero badges and zero Hall of Fame finishes.",
        'The hybrid reached Violet City in 180/501 trials; all four other families reached it in 0 trials.',
        'The saved status said running, but its supervisor/workers and dashboard were no longer running. Cause of that earlier exit is unknown.',
        '', 'CONTROLLED FRESH-START COMPARISON',
        'Same five seeds for each policy; 16,384 actions per trial; start outside home after the introduction with no Pokemon or badges.',
        'These are adaptive development tests, not independent confirmation or proof of an optimal policy.',
        'Policy          Trials  Egg delivered  Violet reached  First badge  Hall of Fame',
    ]
    summary = {}
    for lane, batch in groups.items():
        stats = dict(trials=len(batch), egg=sum(bool(r.get('egg_delivered')) for r in batch),
                     violet=sum(bool(r.get('violet_reached')) for r in batch),
                     first_badge=sum(r.get('badges', 0) >= 1 for r in batch),
                     hall=sum(bool(r.get('hall_of_fame')) for r in batch),
                     unnecessary_flees=sum(r.get('unnecessary_flees', 0) for r in batch))
        summary[lane] = stats
        lines.append(f"{lane:15} {stats['trials']:6} {stats['egg']:14} {stats['violet']:15} {stats['first_badge']:12} {stats['hall']:13}")
    lines += [
        '', 'WHAT CHANGED AND WHY',
        '1. Battle UI: a learned-EMBER message was mistaken for the move-selection menu. Policies now distinguish the visible TYPE panel and dismiss dialogue.',
        '2. Routing: the static path repeatedly walked into Joey at Route30 (6,29). Search policies now read live NPC collision positions and plan a complete detour.',
        '3. Gym readiness: guided policies visit a Pokemon Center before gym fights when HP/PP are inadequate, and can leave the gym to heal. Only ordinary buttons are used.',
        '4. Shared knowledge: unsuccessful families adopt successful scripted routes. A later inheritance fix evaluates the selected parent, preventing an older unguided parent from discarding a proven detour.',
        '5. Reliability: dead processes show an interrupted state; cached evidence keeps the dashboard responsive; completed summaries recover missed per-game index entries after a crash.',
        '6. Resource use: pause after 20 completed five-game batches without a new objective milestone. Reward, XP grinding and merely completing a budget do not reset this counter.',
        '7. Evidence: every trial keeps its MP4, plain-text changes, metrics and final state. New objective milestones also get a state, frame and read-only game-state proof.',
        '', 'VALIDATION DETAILS',
        'Before the NPC/readiness fixes, a complete first revision comparison produced 0 badges in all 25 trials; those failed recordings remain preserved.',
        'Separate advanced-state diagnostics: learned-message repair improved first-badge results from 0/3 to 2/3; route plus gym readiness earned a badge in 3/3 saved Route30 cases. These are not fresh starts.',
        'Automated checks covered battle dialogue, live NPC routing, healing, inheritance, process coordination and rollout accounting.',
        '', 'WATCH THE BEST FIRST-BADGE TRIAL IN THIS COMPARISON',
        f"Policy {best['lane']}, generation {best['generation']}, run {best['run']}, seed {best['seed']}.",
        f"First badge at action {badge_time(best)}; badge screen around {int(seconds)//60}:{int(seconds)%60:02d} in the 24x-speed video.",
        str(OUT / 'best_fresh_rollout.mp4'), str(OUT / 'best_fresh_changes.txt'),
        'Original immutable evaluation: ' + best['evaluation'],
        'Original milestone checkpoint: ' + checkpoint['state'],
        '', 'LIMITS AND CURRENT OPERATION',
        'The policies still fail to progress reliably after Falkner. Reaching the Hall of Fame remains unproven; no result here is a full-game victory.',
        'This is policy search over frozen neural checkpoints with labelled scripted navigation/combat helpers. These changes did not retrain the neural weights.',
        'The baseline, legacy v2/v3 code, old model checkpoints and sibling PokemonRedExperiments project were preserved.',
        'Five local workers continue through five attempts each, then exit; successors read shared findings. Stop all five and the plateau/resource limits preserve results.',
        'Active session: ' + control['session'],
        'Dashboard: http://127.0.0.1:8791/policy-search',
        'Shared findings: ' + str(HOME / 'SHARED_LOG.txt'),
        'Detailed change chronology: ' + str(OUT / 'notes.txt'),
    ]
    (OUT / 'RESULTS.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    evidence = dict(created=now, comparison_session=str(COMPARISON), active_session=control['session'],
                    summary=summary, best_evaluation=best['evaluation'], badge_video_seconds=seconds,
                    best_first_badge_actions=badge_time(best), full_game_success=False)
    (OUT / 'after_summary.json').write_text(json.dumps(evidence, indent=2), encoding='utf-8')
    print(json.dumps(evidence, indent=2))


if __name__ == '__main__':
    main()
