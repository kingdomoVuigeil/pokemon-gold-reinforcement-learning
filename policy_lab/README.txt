POKEMON GOLD — FIVE LOCAL POLICY SEARCH WORKERS

Open the existing Gold dashboard and choose Policy search, or visit
http://127.0.0.1:8791/policy-search

Start creates or resumes one local coordinator. It holds the Gold experiment
lock while five named worker processes run simultaneously: baseline,
temperature, exploration, battle and hybrid. No other Gold trainer can run
alongside this fleet. These are five local software policy workers, not five
Codex/LLM agents. They optimize policy parameters over frozen learned models;
this search does not update neural-network weights.

Each worker generation performs exactly five fresh-start gameplay trials.
After all five recorded trials finish, the worker exits. Its coordinator then
starts a fresh successor. The successor reads the shared starting prompt and
recent journal entries, plus completed five-game summaries, before choosing
its next parameters. One fixed baseline remains for comparison. All families
share the same generation seed schedule and action budget. The first budget
is 8,192 actions. Subsequent budgets increase only when earlier complete
batches demonstrate the relevant milestones: 16,384 for reaching Violet or
at least four egg deliveries in one batch; 32,768 for one Johto badge; 65,536
for two badges; 131,072 for five badges; and 262,144 for all eight badges.
The budget is frozen once per generation so all five lanes receive the same
limit, even when some workers finish their previous generations sooner.
Budget exhaustion means partial progress, never a completed game.

Objective: defeat Will, Koga, Bruno, Karen and Champion Lance, then reach the
Hall of Fame. Rank actual verified completion first, and emulator frames to
completion second. Before a full completion exists, use objective story,
badge and League milestones to guide search; shaped reward is not success.
The common start is assets/new_bark.state after introductory dialogue, with
zero Pokemon and badges. Seeded idle frames before policy control are excluded
from timing. All gameplay uses ordinary buttons. Hybrid scripted decisions
are labeled in videos and notes. No game-progress, health or position edits.

Every trial saves rollout.mp4, notes.txt, evaluation.json, frozen_inputs.json,
end.state and representative PNGs in its generation/run/attempt directory.
The MP4 is fully decoded to verify it was written correctly. This automated
check is not a claim that a person inspected the gameplay. Failed and stopped
attempts remain on disk and never count toward five completed trials. Search
results guide adaptation; a discovered winner still needs disjoint independent
confirmation before being described as reliable or fastest. No global
optimality is promised.

Shared log, including the starting prompt:
campaigns/20261104_policy_search/SHARED_LOG.txt
Machine events: shared_events.jsonl beside the shared log.
Session files: campaigns/20261104_policy_search/sessions/<session-id>/

Stop asks every worker to preserve its current game state, notes and video,
then exit. The coordinator keeps the Gold lock until children have exited.
A stalled child receives up to 120 seconds before its owned Windows process
group is closed. Previously completed checkpoints and footage stay preserved.
Start resumes the same session's incomplete generation, preserving every old
attempt and source checkpoint. A changed worker implementation cannot silently
resume an old partial generation; start a fresh session instead.

The search continues until Stop, a worker fails three times, available RAM
falls below 1.5 GB, free disk falls below 5 GB, or session artifacts reach
10 GB. It also pauses after 20 completed five-game batches without a new
story, badge, or League milestone across the whole fleet. A faster repeated
egg delivery cannot reset this progress check. A newly earned milestone in
a completed game resets it even before that worker finishes its five games.
These progress and resource pauses preserve all evidence; nothing is automatically
deleted. Fix the cause and Start again, or create a separate session when
needed. The supervisor uses process creation identities, per-session locks,
and owned Windows job objects to prevent duplicate or orphaned workers.

A new session created during an active hourly review window freezes its UTC
deadline from hourly_review_window.json into config.json. At that time the
local coordinator requests the same graceful stop even if a review heartbeat
does not arrive. It saves partial evidence and will not launch another worker.
The deadline stays fixed when that session resumes. An expired timed session
cannot resume; a separate new search ignores expired or inactive windows.

New search preserves the previous session and imports a bounded set of its
best and recent completed batches (up to eight per policy family). Imported
records retain the original session, generation and evidence paths. They
guide parameter choices; they do not count as games or successes in the new
session. The new source revision starts with the old milestone floor and a
fresh plateau counter, so old failed batches cannot immediately stop it.

Completed trial and generation events update evidence_index.json once.
Dashboard snapshots cache this compact index by its file modification time;
they do not parse every historical evaluation on each refresh. The raw videos,
notes, evaluation JSON and source archives remain unchanged. On the first
read of an older session the compact index is built from those source files.
If the saved coordinator process has disappeared, the dashboard reports an
interruption and preserves its last state without guessing why it ended.

CLI from the Gold project, with its own Python:
  .venv\Scripts\python.exe -m policy_lab.control start
  .venv\Scripts\python.exe -m policy_lab.control status
  .venv\Scripts\python.exe -m policy_lab.control stop
  .venv\Scripts\python.exe -m policy_lab.control start --new-session

The sibling PokemonRedExperiments project is outside this system's scope.
