from pathlib import Path
import hashlib,json,shutil
from policy_lab.common import HOME,read_json,write_json

r=HOME/'windows/20261105_093428_seven_hours/reviews/20261105_123428_review03'
verified=read_json(r/'FASTEST_VERIFIED_CANDIDATE.json');assert verified['visually_verified']
row=verified['row'];video=Path(row['video']);d=read_json(video.parent/'evaluation.json')
assert d['completed'] and d['success'] and d['start_verified'] and not d['proof_errors'] and d['final_goal_proven'] and d['hall_of_fame']
assert d['completion_frames']==1346088 and d['completion_actions']==56087
assert hashlib.sha256(video.read_bytes()).hexdigest()=='ed041732a7f764dc6929e3ac3ae85a02b0dbcd4ed7fa7c848677453f9baf69fc'
out=r/'fastest_verified_rollout.mp4';assert not out.exists();shutil.copy2(video,out)
notes=r/'fastest_verified_changes.txt'
text=f'''POKEMON GOLD - FASTEST VERIFIED RUN AT REVIEW3
Full goal: all eight badges, ordered Elite Four, Champion Lance and Hall of Fame from the canonical zero-progress introductory save. No prepared-save restart was used during this run. Normal battle losses are included.

Result:56,087actions /1,346,088emulatorframes. This is5.31percent fewer frames than the previously shared59,230-action /1,421,520-frame run. It is the current audited best, not proof of a global optimum. Video is actual uninterrupted gameplay at24x playback, no audio. Timing starts at the first policy action after the established introductory state; reset's seeded idle is excluded.
Family:hybrid; generation2; game1; seed4110408. Total battle losses:{d['battles_lost']}; ordinary League resets:{d.get('league_attempt_resets',d.get('league_resets'))}. Strict proof_errors is empty; Hall counter increased to1 with event/status/room evidence and all five actual ordered trainer wins.

WHY NO SOURCE CHANGE THIS HOUR
The current hybrid's first complete generation won5/5. Its successor retained the successful route, ThunderPunch, bounded healing and paralysis cures. A later successor failed Karen, so this is not universal reliability. Continue the existing frozen source for a longer confirmation batch rather than interrupt a strategy that is winning. Other policy families remain useful comparisons and still have failures.
Generation2 mutates policy parameters (temperature and emergency HP threshold), and uses later seeds. The speed difference cannot be attributed solely to one scalar or to ThunderPunch. Neural model weights remain frozen; this is labelled scripted hybrid/controller parameter search, not neural retraining.

Actual frozen parameters:
{json.dumps(d['params'],indent=2)}

Original video:{video}
Original plaintext detailed notes:{d['notes']}
Original objective/battle evaluation:{video.parent/'evaluation.json'}
Independent actual-frame/hash audit:{r/'FASTEST_VERIFIED_CANDIDATE.json'}
Hourly rationale and comparison:{r/'RESULTS.txt'}

Prior videos, failed runs, checkpoints and source snapshots remain preserved. The current seven-hour window still ends16:34:28UTC /17:34:28Berlin5November2026. Five workers continue under that deadline.
'''
notes.write_text(text,encoding='utf-8')
selection=dict(video=str(out),notes=str(notes),source_video=str(video),source_notes=d['notes'],source_evaluation=str(video.parent/'evaluation.json'),completion_frames=d['completion_frames'],completion_actions=d['completion_actions'],lane=d['lane'],generation=d['generation'],run=d['run'],seed=d['seed'],sha256=hashlib.sha256(video.read_bytes()).hexdigest())
write_json(r/'video_selection.json',selection);print(json.dumps(selection,indent=2))
