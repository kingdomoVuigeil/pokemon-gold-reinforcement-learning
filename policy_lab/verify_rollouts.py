"""Regression tests and a labelled short real-emulator five-lane smoke."""
import argparse
import json
from pathlib import Path
import tempfile
import unittest
from policy_lab.common import ROOT,HOME,write_json
from policy_lab.policies import BASE_PARAMS,choose_params,resource_battle_action
from policy_lab.worker import aggregate_results,horizon_for,save_milestone_checkpoints


def info(**updates):
    value=dict(naming=False,main=True,moves=False,bag=False,party=False,ids=[1,2,3,0],
        pp=[0,20,20,0],power=[40,40,0,0],effect=[1,1,1,1],hp=.7,enemy_hp=.8,x=1,y=1)
    value.update(updates);return value

class RolloutChecks(unittest.TestCase):
    def test_new_field_and_final_badge_milestones_save_actual_evidence(self):
        from types import SimpleNamespace
        from PIL import Image
        from policy_lab.verify_objectives import FakeGame,FieldStageProof
        from policy_lab.objectives import ObjectiveTracker
        game=FakeGame();tracker=ObjectiveTracker(game)
        FieldStageProof.clair_win(game,tracker)
        FieldStageProof.receive_fang(game,tracker)
        game.ram['wJohtoBadges']=0x80;game.tick(tracker)
        game.state['map_name']='ICE_PATH_1F';game.ram['wTMsHMs'][56]=1
        game.event('EVENT_GOT_HM07_WATERFALL');game.tick(tracker)
        FieldStageProof.field_ready(game);game.tick(tracker);game.tick(tracker)
        FieldStageProof.cross_whirlpool(game,tracker)
        FieldStageProof.field_ready(game,'TOHJO_FALLS',8,11)
        game.ram['wPlayerTileCollision']=0x33;game.tick(tracker)
        game.ram['wYCoord']=10;objective=game.tick(tracker)
        game.pyboy.save_state=lambda handle:handle.write(b'fake-verified-field-proof')
        video=SimpleNamespace(last=Image.new('RGB',(160,144)),add=lambda *args,**kwargs:None)
        root=ROOT/'work/policy_lab_rollout_checks';root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as td:
            recorded=set();proofs=save_milestone_checkpoints(td,game,video,objective,recorded)
            names=('clair_defeated','dragon_fang_received','rising_badge_earned',
                   'waterfall_obtained','waterfall_learned','waterfall_used','whirlpool_used')
            self.assertTrue({'story_'+name for name in names}<={p['milestone'] for p in proofs})
            for name in names:
                stem=Path(td)/'milestones'/('story_'+name)
                self.assertEqual(stem.with_suffix('.state').read_bytes(),b'fake-verified-field-proof')
                self.assertTrue(stem.with_suffix('.png').is_file())
                saved=json.loads(stem.with_suffix('.json').read_text())['objective']
                self.assertTrue(saved[name]);self.assertFalse(saved['success'])
                self.assertEqual(saved['whirlpool_usage_evidence']['tile'],[10,20])
                self.assertEqual(saved['waterfall_usage_evidence']['to'],[8,10])
            self.assertEqual(save_milestone_checkpoints(td,game,video,objective,recorded),[])

    def test_next_stage_flags_without_receipts_or_battle_create_no_artifacts(self):
        from types import SimpleNamespace
        from policy_lab.verify_objectives import FakeGame
        from policy_lab.objectives import ObjectiveTracker
        game=FakeGame();tracker=ObjectiveTracker(game)
        for event in ('EVENT_GOT_HM07_WATERFALL','EVENT_DRAGONS_DEN_B1F_DRAGON_FANG','EVENT_BEAT_CLAIR'):
            game.event(event)
        objective=game.tick(tracker)
        def unexpected(*args,**kwargs):raise AssertionError('Unproven next-stage flag produced artifact')
        game.pyboy.save_state=unexpected
        root=ROOT/'work/policy_lab_rollout_checks';root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as td:
            self.assertEqual(save_milestone_checkpoints(td,game,SimpleNamespace(add=unexpected),objective,set()),[])

    def test_radio_tower_actual_evidence_saves_all_new_checkpoint_kinds(self):
        from types import SimpleNamespace
        from PIL import Image
        from policy_lab.verify_objectives import RadioTowerProof
        from policy_lab.objectives import BASEMENT_KEY_ITEM, CARD_KEY_ITEM
        scenario=RadioTowerProof();scenario.setUp()
        game,tracker=scenario.game,scenario.tracker
        scenario.battle('radio_tower_fake_director_defeated')
        scenario.hold(BASEMENT_KEY_ITEM)
        scenario.end_battle('radio_tower_fake_director_defeated')
        game.state['map_name']='GOLDENROD_UNDERGROUND';game.event('EVENT_USED_BASEMENT_KEY')
        game.tick(tracker)
        game.event('EVENT_GOT_CYNDAQUIL_FROM_ELM')
        game.event('EVENT_RIVAL_GOLDENROD_UNDERGROUND')
        scenario.battle('underground_rival_defeated',trainer_id=12)
        scenario.end_battle('underground_rival_defeated')
        game.state['map_name']='GOLDENROD_UNDERGROUND_WAREHOUSE'
        scenario.hold(BASEMENT_KEY_ITEM,CARD_KEY_ITEM);game.event('EVENT_RECEIVED_CARD_KEY')
        game.tick(tracker)
        game.state['map_name']='RADIO_TOWER_3F'
        game.event('EVENT_USED_THE_CARD_KEY_IN_THE_RADIO_TOWER');game.tick(tracker)
        scenario.battle('radio_tower_final_executive_defeated')
        scenario.end_battle('radio_tower_final_executive_defeated')
        game.event('EVENT_CLEARED_RADIO_TOWER');objective=game.tick(tracker)
        game.pyboy.save_state=lambda handle:handle.write(b'fake-verified-radio-tower')
        video=SimpleNamespace(last=Image.new('RGB',(160,144)),add=lambda *args,**kwargs:None)
        root=ROOT/'work/policy_lab_rollout_checks';root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as td:
            recorded=set();proofs=save_milestone_checkpoints(td,game,video,objective,recorded)
            names=('radio_tower_fake_director_defeated','basement_key_received',
                   'underground_basement_opened','underground_rival_defeated','card_key_received',
                   'radio_tower_card_door_opened','radio_tower_final_executive_defeated','radio_tower_cleared')
            self.assertTrue({'story_'+name for name in names}<={p['milestone'] for p in proofs})
            for name in names:
                stem=Path(td)/'milestones'/('story_'+name)
                self.assertEqual(stem.with_suffix('.state').read_bytes(),b'fake-verified-radio-tower')
                self.assertTrue(stem.with_suffix('.png').is_file())
                saved=json.loads(stem.with_suffix('.json').read_text())['objective']
                self.assertTrue(saved[name]);self.assertFalse(saved['success'])
                self.assertEqual(saved['radio_key_receipt_evidence']['card_key']['item_id'],127)
            self.assertEqual(save_milestone_checkpoints(td,game,video,objective,recorded),[])

    def test_lone_radio_tower_flags_never_save_checkpoint_artifacts(self):
        from types import SimpleNamespace
        from policy_lab.verify_objectives import FakeGame
        from policy_lab.objectives import ObjectiveTracker,RADIO_TRAINERS
        game=FakeGame();tracker=ObjectiveTracker(game)
        for row in RADIO_TRAINERS.values():game.event(row[3])
        for event in ('EVENT_RECEIVED_CARD_KEY','EVENT_USED_BASEMENT_KEY',
                      'EVENT_USED_THE_CARD_KEY_IN_THE_RADIO_TOWER','EVENT_CLEARED_RADIO_TOWER'):
            game.event(event)
        objective=game.tick(tracker)
        def unexpected(*args,**kwargs):raise AssertionError('Unproven Radio Tower produced artifact')
        game.pyboy.save_state=unexpected
        root=ROOT/'work/policy_lab_rollout_checks';root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as td:
            self.assertEqual(save_milestone_checkpoints(td,game,SimpleNamespace(add=unexpected),objective,set()),[])
            self.assertFalse((Path(td)/'milestones').exists())

    def test_earned_surf_checkpoints_retain_state_frame_and_objective(self):
        from types import SimpleNamespace
        from PIL import Image
        from policy_lab.verify_objectives import FakeGame, SurfProof
        from policy_lab.objectives import ObjectiveTracker
        game=FakeGame();tracker=ObjectiveTracker(game);SurfProof.configure_surf(game)
        game.tick(tracker);game.ram['wXCoord']+=1;objective=game.tick(tracker)
        game.pyboy.save_state=lambda handle:handle.write(b'fake-env-state-no-emulator')
        calls=[]
        video=SimpleNamespace(last=Image.new('RGB',(160,144)),
                              add=lambda env,force=False:calls.append(force))
        root=ROOT/'work/policy_lab_rollout_checks';root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as td:
            recorded=set();proofs=save_milestone_checkpoints(td,game,video,objective,recorded)
            names={proof['milestone'] for proof in proofs}
            self.assertTrue({'story_surf_obtained','story_surf_learned','story_surf_used'}<=names)
            for name in ('story_surf_learned','story_surf_used'):
                stem=Path(td)/'milestones'/name
                self.assertEqual(stem.with_suffix('.state').read_bytes(),b'fake-env-state-no-emulator')
                with Image.open(stem.with_suffix('.png')) as frame:self.assertEqual(frame.size,(160,144))
                proof=json.loads(stem.with_suffix('.json').read_text())
                self.assertEqual(proof['objective']['surf_usage_evidence']['to'],[11,10])
                self.assertFalse(proof['objective']['success'])
            self.assertEqual(save_milestone_checkpoints(td,game,video,objective,recorded),[])
            self.assertEqual(len(calls),len(proofs));self.assertTrue(all(calls))

    def test_unearned_surf_status_does_not_create_checkpoint(self):
        from types import SimpleNamespace
        from policy_lab.verify_objectives import FakeGame, SurfProof
        from policy_lab.objectives import ObjectiveTracker
        game=FakeGame();SurfProof.configure_surf(game)
        tracker=ObjectiveTracker(game,strict_start=False)
        game.ram['wXCoord']+=1;objective=game.tick(tracker)
        # Suppress unrelated badge artifact; the test concerns Surf evidence.
        objective['johto_badges']=0
        def unexpected(*args,**kwargs):raise AssertionError('Unearned Surf produced an artifact')
        game.pyboy.save_state=unexpected
        root=ROOT/'work/policy_lab_rollout_checks';root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as td:
            self.assertEqual(save_milestone_checkpoints(td,game,SimpleNamespace(add=unexpected),objective,set()),[])
            self.assertFalse((Path(td)/'milestones').exists())

    def test_strength_and_medicine_milestones_save_without_worker_special_cases(self):
        from types import SimpleNamespace
        from PIL import Image
        from policy_lab.verify_objectives import FakeGame,NextStageProof
        from policy_lab.objectives import ObjectiveTracker
        game=FakeGame();tracker=ObjectiveTracker(game)
        game.state['party']=1
        game.ram.update(wPartySpecies=[98,0,0,0,0,0],wPartyMon1Moves=[57,70,0,0])
        game.ram.update(wNumKeyItems=1,wKeyItems=[0x43,0xff]+[0]*24)
        game.event('EVENT_GOT_HM04_STRENGTH')
        for _,event,_ in NextStageProof.MEDICINE_EVENTS:game.event(event)
        objective=game.tick(tracker)
        game.pyboy.save_state=lambda handle:handle.write(b'fake-next-stage-state')
        video=SimpleNamespace(last=Image.new('RGB',(160,144)),add=lambda *args,**kwargs:None)
        root=ROOT/'work/policy_lab_rollout_checks';root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as td:
            proofs=save_milestone_checkpoints(td,game,video,objective,set())
            wanted={'story_strength_obtained','story_strength_learned',
                    'story_amphy_medicine_requested','story_secretpotion_received',
                    'story_jasmine_returned_to_gym'}
            self.assertTrue(wanted<={proof['milestone'] for proof in proofs})
            for name in wanted:
                stem=Path(td)/'milestones'/name
                self.assertEqual(stem.with_suffix('.state').read_bytes(),b'fake-next-stage-state')
                self.assertTrue(stem.with_suffix('.png').is_file())
                saved=json.loads(stem.with_suffix('.json').read_text())
                self.assertTrue(saved['objective'][name.removeprefix('story_')])
                self.assertFalse(saved['objective']['success'])

    def test_pharmacy_flag_without_item_creates_no_receipt_checkpoint(self):
        from types import SimpleNamespace
        from policy_lab.verify_objectives import FakeGame
        from policy_lab.objectives import ObjectiveTracker
        game=FakeGame();tracker=ObjectiveTracker(game)
        game.event('EVENT_GOT_SECRETPOTION_FROM_PHARMACY')
        objective=game.tick(tracker)
        def unexpected(*args,**kwargs):raise AssertionError('Flag-only gift created an artifact')
        game.pyboy.save_state=unexpected
        root=ROOT/'work/policy_lab_rollout_checks';root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as td:
            self.assertEqual(save_milestone_checkpoints(td,game,SimpleNamespace(add=unexpected),objective,set()),[])
            self.assertFalse((Path(td)/'milestones').exists())

    def test_verified_hideout_and_whirlpool_milestones_save_evidence(self):
        from types import SimpleNamespace
        from PIL import Image
        from policy_lab.verify_objectives import FakeGame,HideoutProof
        from policy_lab.objectives import ObjectiveTracker,ELECTRODE_EVENTS,RED_GYARADOS_EVENT
        game=FakeGame();tracker=ObjectiveTracker(game)
        HideoutProof.begin(game,tracker)
        game.ram['wEnemyMonHP']=[0,0];game.tick(tracker)
        HideoutProof.end(game,tracker,RED_GYARADOS_EVENT)
        for event in ELECTRODE_EVENTS:
            HideoutProof.begin(game,tracker,species=101,kind=0,map_name='TEAM_ROCKET_BASE_B2F')
            game.ram['wEnemyMonHP']=[0,0];game.tick(tracker)
            HideoutProof.end(game,tracker,event)
        game.event('EVENT_CLEARED_ROCKET_HIDEOUT');game.event('EVENT_GOT_HM06_WHIRLPOOL')
        game.state['party']=1
        game.ram.update(wPartySpecies=[98,0,0,0,0,0],wPartyMon1Moves=[57,70,250,0])
        objective=game.tick(tracker)
        game.pyboy.save_state=lambda handle:handle.write(b'fake-verified-hideout')
        video=SimpleNamespace(last=Image.new('RGB',(160,144)),add=lambda *args,**kwargs:None)
        root=ROOT/'work/policy_lab_rollout_checks';root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as td:
            proofs=save_milestone_checkpoints(td,game,video,objective,set())
            wanted={'story_red_gyarados_resolved','story_rocket_hideout_cleared',
                    'story_whirlpool_obtained','story_whirlpool_learned',
                    'story_hideout_electrode_1_resolved','story_hideout_electrode_2_resolved',
                    'story_hideout_electrode_3_resolved'}
            self.assertTrue(wanted<={proof['milestone'] for proof in proofs})
            self.assertFalse((Path(td)/'milestones/story_red_gyarados_caught.state').exists())
            for name in wanted:
                stem=Path(td)/'milestones'/name
                self.assertTrue(stem.with_suffix('.state').is_file())
                self.assertTrue(stem.with_suffix('.png').is_file())
                saved=json.loads(stem.with_suffix('.json').read_text())
                self.assertEqual(saved['objective']['hideout_electrodes_resolved'],3)
                self.assertFalse(saved['objective']['success'])

    def test_fixed_baseline_does_not_inherit_or_mutate(self):
        peers=[dict(lane='baseline',generation=1,completed=True,completed_runs=5,aggregate_rank=[10],params={'temperature':9})]
        self.assertEqual(choose_params('baseline',10,peers)[0],BASE_PARAMS['baseline'])
    def test_incomplete_future_and_foreign_family_not_parent(self):
        peers=[dict(lane='temperature',generation=2,completed=True,completed_runs=5,aggregate_rank=[10],params={'temperature':9}),
               dict(lane='temperature',generation=1,completed=False,completed_runs=4,aggregate_rank=[10],params={'temperature':9}),
               dict(lane='hybrid',generation=1,completed=True,completed_runs=5,aggregate_rank=[10],params={'temperature':9})]
        params,_,sources=choose_params('temperature',2,peers)
        self.assertFalse(sources);self.assertLessEqual(params['temperature'],1.6)
    def test_cross_lane_completed_evidence_inherited(self):
        peer=dict(lane='battle',generation=1,completed=True,completed_runs=5,aggregate_rank=[1],params={'temperature':.4})
        _,_,sources=choose_params('exploration',2,[peer]);self.assertEqual(sources[0]['lane'],'battle')
    def test_zero_pp_attack_skipped(self):
        self.assertEqual(resource_battle_action(info(main=False,moves=True,y=1),1),0)
        self.assertEqual(resource_battle_action(info(main=False,moves=True,y=2),1),4)
    def test_trainers_never_choose_run(self):
        b=info(pp=[0,0,0,0],hp=.01,x=2,y=2)
        self.assertEqual(resource_battle_action(b,2),3)
        self.assertEqual(resource_battle_action(b,1),4)
    def test_healthy_wild_does_not_flee(self):
        self.assertEqual(resource_battle_action(info(),1),4)
    def test_dialogue_advances_and_bag_exits(self):
        self.assertEqual(resource_battle_action(info(main=False),1),4)
        self.assertEqual(resource_battle_action(info(main=False,bag=True),1),5)
    def test_hybrid_can_start_healing_after_first_badge(self):
        import numpy as np
        from policy_lab.policies import SearchPolicy
        class Env:
            state=dict(map_name='VIOLET_CITY',x=31,y=25,party=1,hp=[1],max_hp=[30],badges=1,battle=0,story=[1,1,1])
            steps=10;actions=np.zeros(3)
            def read(self,name,count=1):
                if name=='wPartyMon1Moves':return [1,0,0,0]
                if name=='wPartyMon1PP':return [20,0,0,0]
                return 0 if count==1 else [0]*count
        policy=SearchPolicy('hybrid',BASE_PARAMS['hybrid'],None,3)
        self.assertEqual(policy.action(Env(),{}),3)
        self.assertTrue(policy.healing)
        self.assertEqual(policy.counts['scripted_healing'],1)
    def test_hybrid_lab_door_uses_correct_story_phase(self):
        import numpy as np
        from policy_lab.policies import SearchPolicy
        class Env:
            steps=10;actions=np.zeros(3)
            def __init__(self,story):
                self.state=dict(map_name='ELMS_LAB',x=5,y=11,party=1,hp=[20],max_hp=[20],badges=0,battle=0,story=story)
            def read(self,name,count=1):
                if name=='wPartyMon1Moves':return [1,0,0,0]
                if name=='wPartyMon1PP':return [20,0,0,0]
                return 0 if count==1 else [0]*count
        outbound=SearchPolicy('hybrid',BASE_PARAMS['hybrid'],None,3)
        self.assertEqual(outbound.action(Env([1,0,0]),{}),0)
        self.assertEqual(outbound.teacher.target,'egg_exit')
        returning=SearchPolicy('hybrid',BASE_PARAMS['hybrid'],None,3)
        self.assertNotEqual(returning.action(Env([1,1,0]),{}),0)
        self.assertEqual(returning.teacher.target,'egg_delivery')
        delivered=SearchPolicy('hybrid',BASE_PARAMS['hybrid'],None,3)
        self.assertEqual(delivered.action(Env([1,1,1]),{}),0)
        self.assertEqual(delivered.teacher.target,'first_badge')
    def test_later_candidate_handoff_preserves_fixed_baseline(self):
        import numpy as np
        from policy_lab.policies import SearchPolicy
        class Bundle:
            models={k:object() for k in ('early','return','battle','later')}
            def probabilities(self,role,obs):
                self.last_role=role;return np.array([1.,0,0,0,0,0,0])
        class Env:
            state=dict(story=[1,1,1],map_name='ELMS_LAB',battle=0)
            def begin_return_observations(self):return {}
            def begin_next_observations(self):return {}
        baseline_bundle=Bundle();baseline=SearchPolicy('baseline',BASE_PARAMS['baseline'],baseline_bundle,3)
        baseline._neural(Env(),{})
        self.assertEqual(baseline_bundle.last_role,'return');self.assertFalse(baseline.later_active)
        candidate_bundle=Bundle();candidate=SearchPolicy('temperature',BASE_PARAMS['temperature'],candidate_bundle,3)
        candidate._neural(Env(),{})
        self.assertEqual(candidate_bundle.last_role,'later');self.assertTrue(candidate.later_active)
    def test_generation_requires_exactly_five_completed(self):
        with self.assertRaises(ValueError):aggregate_results([dict(completed=True)]*4)
        with self.assertRaises(ValueError):aggregate_results([dict(completed=False)]*5)
    def test_completed_game_speed_ranks_before_partial_reward(self):
        base=dict(completed=True,success=False,badges=0,steps=8192,shaped_return=999999)
        slow=[dict(base) for _ in range(5)];slow[0].update(success=True,completion_frames=5000)
        fast=[dict(base) for _ in range(5)];fast[0].update(success=True,completion_frames=4000)
        self.assertGreater(aggregate_results(fast),aggregate_results(slow))
    def test_shared_budget_is_frozen_and_progress_required(self):
        # Exercise the same Gold-only evidence boundary and completion-index
        # notification as a real worker, while keeping the fixture isolated.
        from policy_lab.common import update_evidence_index
        temporary_root=ROOT/'work/policy_lab_budget_checks';temporary_root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temporary_root) as td:
            session=Path(td);config={'horizon':8192}
            self.assertEqual(horizon_for(config,2,session),8192)
            folder=session/'lanes/hybrid/generation_0001'
            write_json(folder/'generation_summary.json',dict(completed=True,completed_runs=5,generation=1,lane='hybrid',
                runs=[dict(run=i,completed=True,phase='complete',video_verified=True,badges=2,johto_badges=2) for i in range(1,6)]))
            update_evidence_index(session,summary=folder/'generation_summary.json')
            self.assertEqual(horizon_for(config,2,session),8192)
            self.assertEqual(horizon_for(config,3,session),65536)

    def test_review_horizon_override_preserves_frozen_and_legacy_budgets(self):
        from policy_lab.common import update_evidence_index
        temporary_root=ROOT/'work/policy_lab_budget_checks';temporary_root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temporary_root) as td:
            session=Path(td);folder=session/'lanes/hybrid/generation_0001'
            write_json(folder/'generation_summary.json',dict(completed=True,completed_runs=5,generation=1,lane='hybrid',
                runs=[dict(run=i,completed=True,phase='complete',video_verified=True,badges=8,johto_badges=8) for i in range(1,6)]))
            update_evidence_index(session,summary=folder/'generation_summary.json')
            config=dict(horizon=8192,shared_horizon_actions=81920,shared_horizon_reason='Measured bounded final review')
            self.assertEqual(horizon_for(config,2,session),81920)
            original=(session/'generation_budgets/0002.json').read_bytes()
            self.assertEqual(horizon_for(dict(config,shared_horizon_actions=98304),2,session),81920)
            self.assertEqual((session/'generation_budgets/0002.json').read_bytes(),original)
            self.assertEqual(horizon_for(dict(config,shared_horizon_actions=65536),3,session),81920)
            # Legacy config still obtains its old eight-badge allowance.
            self.assertEqual(horizon_for({'horizon':8192},4,session),262144)
            self.assertEqual(horizon_for(config,5,session),262144)
            # Frozen higher maxima win; no old file or baseline parameters change.
            self.assertEqual((session/'generation_budgets/0002.json').read_bytes(),original)

    def test_review_horizon_is_shared_without_progress_and_rejects_invalid_new_budget(self):
        temporary_root=ROOT/'work/policy_lab_budget_checks';temporary_root.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temporary_root) as td:
            session=Path(td)
            for invalid in (True,None,'81920',81920.0,8191,262145):
                with self.assertRaises(ValueError):horizon_for({'shared_horizon_actions':invalid},1,session)
            config={'horizon':8192,'shared_horizon_actions':81920}
            for lane in ('baseline','temperature','exploration','battle','hybrid'):
                self.assertEqual(horizon_for(config,1,session),81920,lane)
            self.assertEqual(horizon_for(dict(config,purpose='control_test',horizon=64),1,session),64)


def smoke(session,horizon=64,lanes=None):
    """Five real short trials per lane; control-test evidence, never gameplay success."""
    from policy_lab.worker import generation
    from policy_lab.policies import LANES
    selected=json.loads((ROOT/'dashboard/combat_selection.json').read_text())
    session=Path(session);session.mkdir(parents=True,exist_ok=True)
    write_json(session/'config.json',dict(purpose='control_test',goal='hall_of_fame',horizon=horizon,
        runs_per_generation=5,base_seed=710000,shared_log_path=str(session/'SHARED_LOG.txt'),
        selected_models=dict(early=selected['early_model'],return_=selected['return_model'],battle=selected['model'])))
    config=json.loads((session/'config.json').read_text());config['selected_models']['return']=config['selected_models'].pop('return_')
    write_json(session/'config.json',config)
    if not (session/'SHARED_LOG.txt').exists():
        (session/'SHARED_LOG.txt').write_text('CONTROL TEST ONLY: verify worker lifecycle, recordings and files. Short horizons cannot establish gameplay success.\n',encoding='utf-8')
    for lane in lanes or LANES:
        result=generation(session,lane,1)
        print(json.dumps(dict(lane=lane,completed_runs=result.get('completed_runs'),successes=result.get('successes'))),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--smoke-session');parser.add_argument('--horizon',type=int,default=64);parser.add_argument('--lane');args=parser.parse_args()
    if args.smoke_session:smoke(args.smoke_session,args.horizon,[args.lane] if args.lane else None)
    else:unittest.main(argv=['verify_rollouts'])
