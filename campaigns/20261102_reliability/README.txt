POKEMON GOLD — RELIABILITY IMPROVEMENTS

Open index.html for videos, results, and text notes. status.json contains the
current phase; each runs/NNN/training_status.json gives elapsed time and steps.

WHAT CHANGED
1. The early policy is retrained; the original return checkpoint is preserved.
   Return-stage failures trigger a separate return candidate instead of further
   early-only training. Starter selection, lab exit, outbound travel and dialogue
   receive separate practice, including varied ordinary-game save states.
2. Added 211 read-only context inputs: map/position, script state, menus, battle
   state, move PP, visible battle-menu labels, the naming keyboard and explicit
   previous START/A indicators. Earlier candidates used208/209; checkpoint
   migration preserves their behavior. Legacy layout and
   checkpoints remain usable. No teacher or planner chooses evaluation actions.
3. Full-network imitation and PPO rehearse prior demonstrations. After poor
   development results, DAgger-style collection labels states visited by the
   current learner; teacher/learner mixtures and perturbations are disclosed.
   Naming-screen A/START labels are balanced separately from ordinary dialogue,
   with25% of rehearsal reserved for the measured naming-screen bottleneck.
4. Assessments use 20 prepared starts in EACH mode (40 playthroughs per batch).
   A second disjoint 20-start batch must also reach >=90% separately in both
   deterministic and sampled modes before longer training / next-goal promotion.
   Confidence intervals are reported; 18/20 is a practical gate, not proof of a
   true 90% success rate. Small development tests never qualify for promotion.
5. Violet City and first-badge objectives have explicit prerequisite gates,
   learner-reached curriculum saves, full-route staged evaluation, and their own
   fresh assessments. Later-stage episodes do not terminate at egg delivery.
   These objectives are implemented, not claims that either has been learned.

BOUNDED RUN
Up to three short early-policy trials, initially ten minutes of PPO each, plus
targeted return-stage trials when that is the measured bottleneck, imitation,
correction collection and video assessments. If both full assessment
batches pass, a twenty-minute Violet City trial is allowed; only repeated full
Violet City success unlocks a first-badge trial. Failure does not trigger endless
overnight grinding. There is no recurring automation or overnight deadline.

CONTROLS (in the Gold project folder)
Start improvements.cmd — start/resume the bounded pipeline (single-instance lock)
Stop improvements.cmd — request a checkpoint and orderly stop
Resume improvements.cmd — explicitly clear this campaign's stop marker and resume
Open improvement results.cmd — open this campaign's offline report
The global Gold STOP.flag is always respected and is never automatically removed.

EVIDENCE AND REPLAY
Every neural assessment has per-game MP4, plain-text notes, exact model hashes,
starting-state provenance, milestone timestamps, action counts and stall counts.
All MP4 frames are decoded before an assessment is accepted. Training teacher
videos are explicitly labeled and never treated as learned-policy results.
Models are saved in runs/NNN/model.zip; warm_start.zip preserves imitation output.
The selected early and return model paths are in selection_frozen.json. Include
an after_delivery_model only for later objectives. The original overnight runs,
best_agent and sibling PokemonRedExperiments are not overwritten.

Run a new evaluation from the Gold directory, with unused output folder:
.venv\Scripts\python.exe -m v2.evaluate --folder campaigns\20261102_reliability\manual_check --early campaigns\20261102_reliability\runs\001\model.zip --return-model best_agent\return_policy.zip
Do not reuse an assessment for model selection and then call it held-out again.
The pipeline freezes model selection before its held-out assessment; a failed
test is preserved and cannot be silently replaced by a better checkpoint.

LIMITATIONS
This remains a small feed-forward neural policy with frame/action history, not
a general Pokemon player. It uses privileged RAM observations and explicit
training teachers. Corrective labels may be imperfect; label fit and curriculum
success are not gameplay reliability. A first-badge trial can still fail.
