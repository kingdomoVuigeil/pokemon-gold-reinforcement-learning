from pathlib import Path
import hashlib,json,shutil
from policy_lab.common import ROOT,HOME,append_event

cases={
 'whitney_20261105_023248':'First route test. Actual third badge acquired, but four losses and an unnecessary healing trip between winning and claiming badge. That detour was removed in the subsequent candidate.',
 'whitney_20261105_023406':'Lower-level earned Goldenrod save. Finished actual crying-dialogue trigger and returned to Whitney for third badge. No losses.',
 'whitney_20261105_023525':'Third earned Goldenrod save. Actual third badge acquired with one loss. The source save came from the temperature lane but this diagnostic uses the explicitly scripted hybrid controller.',
 'ecruteak_20261105_023550':'Failed intermediate extension: reached Route36 but initial west-side Sudowoodo target was unreachable while the tree blocked the corridor. Repaired approach to south(35,10), facingUP.',
 'ecruteak_20261105_023634':'Focused resumed Route36 continuation won Sudowoodo battle, but stale NPC cache still blocked crossing. Corrected hidden object ID4, since matching Gold object_const_def starts at2.',
 'ecruteak_20261105_023711':'Focused replay after cache repair crossed Route37 and entered Ecruteak Center. This resumes a prior diagnostic and is not an independent full-route test.',
 'ecruteak_20261105_023734':'Full earned-third-badge continuation reached Ecruteak Center in3105 actions, fourteen wins and two losses. Lost to Sudowoodo and a Route37 trainer. Gold removed Sudowoodo after the loss, so this proves roadblock clearance, not Sudowoodo victory.',
 'ecruteak_20261105_023814':'Second full earned-third-badge continuation reached Ecruteak Center in2611 actions, eleven wins and one loss. The loss was Sudowoodo; the roadblock nevertheless cleared through the ordinary game script. No fleeing.',
 'center_recovery_20261105_023949':'First intentional ordinary-button upstairs probe took273 policy actions to return because pushingLEFT from the arrival stair tile did not re-trigger its warp. Preserved failure evidence.',
 'center_recovery_20261105_024012':'Fixed upstairs probe: stepRIGHT off arrival stair, then return onto it. Reached2F ataction7, returned1F ataction12: five policy actions; no random movement required.',
}
report=HOME/'reports/whitney_ecruteak_repair_20261105_0243.txt'
text='''Hourly review3: Whitney, SquirtBottle and the Ecruteak approach

Scope: search-only hybrid navigation and healing through actual Plain Badge, SquirtBottle, National Park, Route36/Sudowoodo, Route37 and Ecruteak Center. All emulator actions are ordinary game buttons; RAM and matching local vendor source were read only. Baseline, v2/v3 and prior models/checkpoints remain unchanged. The user's full objective is Elite Four + Lance / Hall of Fame, which is NOT achieved.

Implemented the real Whitney sequence: enter Gym, win, step onto Bridget's coordinate(8,5) to clear Whitney's crying flag, and return to Whitney(8,4) to claim the actual third badge. Winning alone is not treated as a badge. Claiming proceeds before an unnecessary Center detour. Gym and travel healing use ordinary nurses and real doors. Goldenrod Center now leaves for the next objective. Upstairs recovery deliberately re-enters the stair warp. Ecruteak is the current bounded staging point; random exploration is suppressed there.

After third badge, visit the Flower Shop and receive the actual SquirtBottle, traverse National Park to approach Sudowoodo from the reachable south tile, clear the obstacle through the normal battle/script, and continue via Route37 to Ecruteak Center. Hidden Sudowoodo object is retired from NPC routing using its actual event and ID, never memory modification.

All diagnostics below are earned-state continuations, NOT canonical fresh-start evaluations. Three independent earned Goldenrod saves acquired third badge. Two independent earned-third-badge saves reached Ecruteak. Fresh-start combined-source validation remains pending. Existing resource battle policies still have weaknesses: Whitney losses vary, and both full Ecruteak continuations lost to Sudowoodo before recovering. Do not claim they defeated it. Gold's real post-battle script removed it despite the losses; subsequent actual Route37/Ecruteak arrivals prove the road was traversed.

'''
for name,rationale in cases.items():
 folder=HOME/'diagnostics'/name;e=json.loads((folder/'evaluation.json').read_text(encoding='utf-8'))
 line=f"{name}: {rationale}\nActions={e['steps']}; badges={e['badges']}; map={e['map']}; wins/losses/flees={e['battles_won']}/{e['battles_lost']}/{e['battles_fled']}.\nVideo: {folder/'rollout.mp4'}\nNotes: {folder/'notes.txt'}\n"
 text+=line+'\n'
 with (folder/'notes.txt').open('a',encoding='utf-8') as f:f.write('\n\nReview rationale/outcome:\n'+line+'Saved-state diagnostic only; no fresh-start or full-game completion claim.\n')
text+='''Validation:44 focused regression checks pass. New coverage checks Whitney crying/claim targets, purposeful Center/2F exits, bottle-before-northern-gate ordering, reachable Sudowoodo interaction, correct hidden NPC ID, claim-before-healing, and no random wandering at Ecruteak staging. Actual decoded MP4 contact sheets were reviewed for all three third-badge successes, both full Ecruteak continuations, and the corrected upstairs probe. The videos visibly show PLAINBADGE text, trainer battles, ordinary travel and Center arrival.

This report's source snapshot is the final review candidate, not a claim that every intermediate MP4 used identical source. Intermediate changes are described above; final Ecruteak tests preceded only the subgoal display-label and upstairs-step fix. Final battle tactic work is deliberately left to the root agent's separate measured A/B experiment. No further training fleet was launched by this agent.
'''
report.write_text(text,encoding='utf-8')
snapshot=HOME/'reports/whitney_ecruteak_sources_20261105_0243';snapshot.mkdir(exist_ok=True)
hashes={}
for name in ('navigation.py','policies.py','verify_policy_navigation.py'):
 src=ROOT/'policy_lab'/name;shutil.copyfile(src,snapshot/name);hashes[name]=hashlib.sha256(src.read_bytes()).hexdigest()
(snapshot/'source_hashes.json').write_text(json.dumps(dict(kind='final review candidate; intermediate variants differ',sha256=hashes),indent=2),encoding='utf-8')
append_event(HOME/'sessions/20261105_015853_076b6d','review03_whitney_ecruteak_repair',dict(report=str(report),third_badge_successes=3,earned_third_badge_ecruteak_successes=2,checks=44,fresh_start_validated=False,full_game_success=False,limitation='Both full Ecruteak tests lost to Sudowoodo; game removed roadblock, then recovered and crossed it. No win claim.'))
print(report)
