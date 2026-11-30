from pathlib import Path
import json,statistics as st,datetime,hashlib
root=Path.cwd();session=root/'campaigns/20261104_policy_search/sessions/20261105_130000_647f58';out=root/'campaigns/20261104_policy_search/windows/20261105_093428_seven_hours/reviews/20261105_123428_review03';out.mkdir(parents=True,exist_ok=True)
rows=[]
labels=['start_to_badge1','badge1_to_badge2','badge2_to_badge3','badge3_to_badge4','badge4_to_both_western_badges','six_badges_to_badge7','badge7_to_radio_clear','radio_clear_to_rising','rising_to_first_will','first_will_to_hall']
for p in sorted(session.glob('lanes/*/generation_*/run_*/attempt_*/evaluation.json')):
 d=json.loads(p.read_text());
 if not d.get('completed'):continue
 goal=bool(d.get('success') and d.get('final_goal_proven') and d.get('start_verified') and d.get('champion_defeated') and d.get('hall_of_fame') and not d.get('proof_errors'))
 t={m['milestone']:m['action'] for m in d['milestone_timeline']};western=max(t.get('johto_badge_5',0),t.get('johto_badge_6',0)) if t.get('johto_badge_5') and t.get('johto_badge_6') else None
 points=[0,t.get('johto_badge_1'),t.get('johto_badge_2'),t.get('johto_badge_3'),t.get('johto_badge_4'),western,t.get('johto_badge_7'),t.get('radio_tower_cleared'),t.get('rising_badge_earned'),t.get('defeated_will'),t.get('hall_of_fame')]
 phases={label:(points[i+1]-points[i]) if points[i] is not None and points[i+1] is not None else None for i,label in enumerate(labels)}
 losses={label:0 for label in labels};loss_actions={label:0 for label in labels};lost=[]
 for b in d.get('battle_records',[]):
  if b.get('outcome')!='loss':continue
  end=b['end_action'];label=next((label for i,label in enumerate(labels) if points[i] is not None and points[i]<=end and (points[i+1] is None or end<=points[i+1])), 'unknown')
  if label in losses:losses[label]+=1;loss_actions[label]+=b['end_action']-b['start_action']
  lost.append(dict(start=b['start_action'],end=end,duration=end-b['start_action'],phase=label,mode=b['mode']))
 diag=d.get('policy_diagnostics',{});act=d.get('policy_actions',{})
 row=dict(lane=d['lane'],generation=d['generation'],run=d['run'],seed=d['seed'],success=goal,actions=d['steps'],completion_frames=d.get('completion_frames'),emulated_seconds=d.get('emulated_seconds'),wall_seconds=d['wall_seconds'],badges=d['johto_badges'],losses=d['battles_lost'],league_resets=d['league_attempt_resets'],end_map=d['map'],end_subgoal=diag.get('route',{}).get('phase'),resource_failure=diag.get('league_recovery',{}).get('failure'),phase_actions=phases,phase_losses=losses,phase_loss_battle_actions=loss_actions,lost_battles=lost,context=d['context_steps'],healing_detours=act.get('healing_detours',0),healing_actions=act.get('scripted_healing',0),gym_readiness_detours=act.get('gym_readiness_detours',0),tm_supply_actions=act.get('scripted_thunderpunch_supply',0),tm_upgrade_actions=act.get('scripted_thunderpunch_upgrade',0),indigo_refills=diag.get('indigo_supply',{}).get('refills_used'),indigo_spent=diag.get('indigo_supply',{}).get('spent'),status_uses=diag.get('lance_status_cure',{}).get('total_uses'),hp_uses=diag.get('lance_battle_healing',{}).get('total_uses'),params=d['params'],path=str(p),video=d['video'],notes=d['notes'],evaluation_sha256=hashlib.sha256(p.read_bytes()).hexdigest())
 rows.append(row)
def aggregate(group):
 wins=[r for r in group if r['success']]
 return dict(complete=len(group),wins=len(wins),success_actions=[r['actions'] for r in wins],median_success_actions=st.median(r['actions'] for r in wins) if wins else None,mean_losses=st.mean(r['losses'] for r in group) if group else None,total_losses=sum(r['losses'] for r in group),median_phase_actions={label:st.median(values) if (values:=[r['phase_actions'][label] for r in wins if r['phase_actions'][label] is not None]) else None for label in labels},phase_losses={label:sum(r['phase_losses'][label] for r in group) for label in labels},phase_loss_battle_actions={label:sum(r['phase_loss_battle_actions'][label] for r in group) for label in labels},mean_healing_actions=st.mean(r['healing_actions'] for r in wins) if wins else None,mean_healing_detours=st.mean(r['healing_detours'] for r in wins) if wins else None,mean_battle_share=st.mean(r['context']['battle']/r['actions'] for r in wins) if wins else None,mean_tm_actions=st.mean(r['tm_supply_actions']+r['tm_upgrade_actions'] for r in wins) if wins else None)
by_family={lane:aggregate([r for r in rows if r['lane']==lane and r['generation']==1]) for lane in ('baseline','temperature','exploration','battle','hybrid')}
hybrid_all=aggregate([r for r in rows if r['lane']=='hybrid']);wins=[r for r in rows if r['success']];best=min(wins,key=lambda r:r['completion_frames'])
report=dict(created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),read_only=True,no_runtime_changes=True,no_emulators=True,session=str(session),generation1=by_family,hybrid_all_generations=hybrid_all,best=best,rows=rows)
(out/'CONTROLLER_SPEED_PROFILE.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:report[k] for k in ('generation1','hybrid_all_generations')},indent=2));print('BEST',best['lane'],best['generation'],best['run'],best['seed'],best['actions'],best['completion_frames'])
