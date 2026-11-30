GOLD LAB - LOCAL TRAINING DASHBOARD

Open http://127.0.0.1:8791
After restarting your laptop, double-click "Open Gold dashboard.cmd" in the
PokemonGoldExperiments folder. The server runs locally in the background.
Closing the browser does not stop training. Use the Stop button before exiting
if you want the training job to save and stop. Sleeping or shutting down the
laptop interrupts work; saved checkpoints remain on disk.

OVERVIEW
Choose the skill, training time, checkpoint source and gameplay check size.
Start training continues a saved policy in a separate session directory.
Latest saved checkpoint continues the newest session for that skill, including
a stopped session. The reference option branches from the assessed model.
Weights are continued; optimizer state starts fresh. Existing demonstrations
are rehearsed during learning; initial imitation training is not repeated.
Every session preserves earlier checkpoints. Multiple simultaneous starts are
blocked by the Gold experiment lock.

Live actions, speed, elapsed time, updates and practice success update every
few seconds. Worker 1's game screen refreshes about every six seconds.
Practice success measures short curriculum subtasks, not a full game.
The graph contains recorded measurements, including while looking at a
completed session. It does not invent history before logging began.

STOP
Stop finishes the current step/update and saves model.zip. If you stop while
loading before a policy is created, no new model is promised. Stopping training
skips the automatic gameplay check. During a check, Stop preserves the trained
model and partial videos, without reporting a complete assessment score.
Stop can take a few seconds; it does not forcibly kill emulator processes.

MODEL & RESULTS
The reference model has 13/20 deterministic and 16/20 sampled egg deliveries.
Across those 40 games it acquired 30 starters and 30 Mystery Eggs, delivered
29 eggs, reached Pokemon level 6, and earned zero badges. Each mode has an
uncertainty interval. Videos show both successful and unsuccessful games.
The reference scores remain tied to the reference checkpoints. New candidates
have their own result, or explicitly say Not assessed.

When a training budget finishes normally, a gameplay check starts automatically.
8 games: one canonical outdoor start with four seeds, played in both modes.
40 games: the original 20 varied reference starts, played in both modes.
Quick checks are not comparable to varied-start reliability. Repeated reference
checks are diagnostics, not unseen confirmation. Neither automatically promotes
a model, starts another chunk, or unlocks later gym training.
The selected training time excludes loading and the gameplay check.

SESSIONS
The history contains saved sessions, links to plain-text changes, and videos
for completed checks. Each check produces one MP4 plus notes per game.
Full diagnostics are in dashboard/jobs/<session>/worker.log, config.json,
training_result.json and check_<session>/. Earlier campaign results are linked
through the full experiment report. Do not delete model/data folders while a
training job is using them.

IMPLEMENTATION AND VERIFICATION - 2 NOVEMBER 2026
Local Python HTTP server, no account, no cloud training, no extra packages.
Bound to 127.0.0.1 only. Controls check host, origin and a per-server token.
Model/ROM files are not served by the dashboard. MP4 range requests support
playback and seeking. Existing Gold lock prevents overlapping jobs.
The sibling Pokemon project was not modified.

Verified in the actual browser:
- Start, live counters, worker frames and Stop with checkpoint preservation.
- Duplicate Start is rejected while training is active.
- A separate one-minute return-policy test automatically completed 8 checks,
  producing 8 decoded MP4s and plain-text logs. All 8 reached egg delivery;
  this tiny canonical-start check is not a new reliability claim.
- Playback, failed-run filtering, navigation, narrow and laptop-width layouts.
- Missing token, foreign origin, foreign host and path traversal rejection.
- Nine existing v2 regression checks passed.
Both verification sessions are marked control_test and excluded from default
continuation and candidate selection. Their checkpoints and evidence remain
in history. Training was left idle, with the dashboard server running.

Files: dashboard/verification.json contains the machine-readable check record.


COMBAT & RECOVERY UPDATE (2 November 2026, evening)
The Model & results view now includes a separate prepared-battle check, with wins, escapes, losses and healthy escapes. The latest quest candidate also shows battle counts from its whole playthroughs. A good battle check alone does not promote a navigation model.
Improve combat & recovery trains a neural battle specialist (normally two minutes), then navigation for the selected time, then an 8-game development check. A weak development check stops before the expensive assessment. A passing candidate is frozen before 40 fresh quest games. Two disjoint 20-start cohorts must each reach 90% in deterministic AND sampled mode before Violet City training.
The 65% deterministic / 80% sampled navigation acceptance floors match earlier reference rates; testing on different cohorts is not a paired proof of improvement. Every evaluated candidate preserves MP4s, notes, input hashes and the previous checkpoint.
Stop works throughout nested preparation, training and checks. Training saves its checkpoint; an interrupted assessment is not a complete score. The shared lock prevents simultaneous Gold training/evaluation jobs.
Battle demonstrations now choose Fight and usable attacks. Wild emergency escape is allowed by the demonstrator for critical health or exhausted moves, but reliable emergency handling has not yet been demonstrated. Trainer battles never receive flee labels. No teacher or forced Fight replacement runs during policy evaluation.
Report: campaigns/20261102_combat_recovery/RESULTS.html
