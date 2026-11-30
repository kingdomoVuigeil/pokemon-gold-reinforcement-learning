POKEMON GOLD - SEPARATE LOCAL EXPERIMENT

This project has its own ROM, Python environment, Gold RAM map, training code,
checkpoints, videos and notes. It does not import or change PokemonRedExperiments.
The policy is trained specifically for Gold; a Pokemon Red checkpoint is not used.

WATCH RESULTS
Double-click Open results.cmd. The offline report links to each actual evaluation
video and its notes. reports/OVERNIGHT_RESULTS.txt is the full plain-text summary.
It is created after the first full trial, then updated after each evaluation.
Each trial also has runs/NNN_trial/evaluation.mp4, notes.txt, model.zip,
config.json, training_result.json and evaluation.json.

VIDEO FORMAT
Four games in a grid. Top row uses deterministic model actions; bottom row samples
the model. Each begins outside the player's house in New Bark Town. This starting
point skips the manually prepared introduction; that preparation is not learned.
The video shows every fourth action at 15 fps, equivalent to 24x emulated speed.
The initial random baseline has random buttons in all four games. Its four
per-game results were reproduced exactly in a second fixed-seed verification.
No audio is recorded. Video integrity is checked by decoding every encoded frame.

OVERNIGHT PLAN
Deadline: 2 November 2026, 10:00 Europe/Berlin. End training by 09:35.
First trial: 20 minutes. A good trial gets a similar-duration confirmation.
Two consecutive good trials allow a longer chunk, up to two hours.
Poor trials get changes informed by the results; previous checkpoints are kept.
Good here means reliable early-game progress under the criterion in each notes
file. It does not mean the agent has beaten Gold or even earned its first badge.

LIVE STATUS / STOP
supervisor_state.json identifies the current run and best evaluated checkpoint.
The current run's training_status.json lists speed and per-game progress.
Double-click Stop overnight training.cmd to finish the current training call,
save its checkpoint, evaluate it and stop the local loop. It does not stop Red.
To cancel scheduled Codex check-ins too, disable the two Pokemon Gold automations
in Codex or ask Codex to stop this overnight experiment.

Keep the laptop plugged in, lid open and Codex running for the overnight checks.
The local supervisor prevents ordinary idle sleep while active, then releases
that request. It cannot prevent shutdown, loss of power or a lid-close sleep rule.

TECHNICAL ENTRY POINTS
.venv/Scripts/python.exe experiment.py train --run <folder-with-config.json>
.venv/Scripts/python.exe experiment.py evaluate --run <folder> --model <model.zip>
.venv/Scripts/python.exe overnight.py
The supervisor has a Windows file lock and refuses a second supervisor instance.
The overnight supervisor is date-bounded to this requested night.

Gold ROM SHA1: d8b8a3600a465308c9953dfa04f0081c05bdcb94
Reference RAM symbols and map/event names: https://github.com/pret/pokegold
Gold environment reference cross-check: https://github.com/nobodyPerfecZ/gymboy
Learning: Stable-Baselines3 PPO, PyTorch CUDA, PyBoy emulation.
Exact installed packages: requirements-lock.txt.
