"""Adversarial checks for objective proof, plus optional real-start smoke."""
import copy
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from gold_env import EVENTS, ROOT
from policy_lab.objectives import (ObjectiveTracker, LEAGUE, WATER_COLLISIONS,
                                   JOHTO_BADGE_NAMES, MAX_KEY_ITEMS, SECRETPOTION_ITEM,
                                   ELECTRODE_EVENTS, ELECTRODE_MILESTONES, RED_GYARADOS_EVENT,
                                   RADIO_TRAINERS, RIVAL_STARTERS, BASEMENT_KEY_ITEM, CARD_KEY_ITEM,
                                   INITIAL_NON_PROGRESS_FLAGS, TRACKED_EVENTS,
                                   STORY_TRAINERS, _source_terrain,
                                   rank, source_collision_at)


class FakeGame:
    def __init__(self):
        self.action_frames = 24
        self.steps = 0
        self.start_state = "new_bark.state"
        self.pyboy = SimpleNamespace(frame_count=37)
        self.state = dict(map_name="NEW_BARK_TOWN", battle=0, party=0)
        self.ram = {"wEventFlags": [0] * 256, "wJohtoBadges": 0,
                    "wKantoBadges": 0, "wHallOfFameCount": 0, "wStatusFlags": 0,
                    "wPlayerState": 0, "wPlayerTileCollision": 0,
                    "wXCoord": 10, "wYCoord": 10, "wPartySpecies": [0] * 6,
                    "wNumKeyItems": 0, "wKeyItems": [0xff] + [0] * 25,
                    "wTMsHMs": [0] * 57, "wNumItems": 0, "wItems": [0xff] + [0] * 40,
                    "wMapWidth": 0, "wMapHeight": 0, "wOverworldMapBlocks": [0] * 1300,
                    "wEnemyMonSpecies": 0, "wEnemyMonHP": [0, 0], "wBattleType": 0,
                    "wOtherTrainerClass": 0, "wOtherTrainerID": 0,
                    "wBattleResult": 0, "wWildMon": 0, "wPokedexCaught": [0] * 32}
        self.ram.update({f"wPartyMon{i}Moves": [0] * 4 for i in range(1, 7)})

    def read(self, name, count=1):
        return copy.deepcopy(self.ram[name])

    def event(self, name, value=True):
        byte, bit = divmod(EVENTS[name], 8)
        if value:
            self.ram["wEventFlags"][byte] |= 1 << bit
        else:
            self.ram["wEventFlags"][byte] &= ~(1 << bit)

    def tick(self, tracker):
        self.steps += 1
        self.pyboy.frame_count += 24
        return tracker.update(self)

    def league_win(self, tracker, index):
        _, event, room = LEAGUE[index]
        self.state.update(map_name=room, battle=2)
        self.tick(tracker)
        self.state["battle"] = 0
        self.event(event)
        return self.tick(tracker)


class FieldStageProof(unittest.TestCase):
    def test_exact_gold_receipt_badge_and_terrain_sources(self):
        source=ROOT/'vendor/pokegold'
        ice=(source/'maps/IcePath1F.asm').read_text()
        self.assertIn('itemball HM_WATERFALL',ice)
        self.assertRegex(ice,r'object_event 31,\s+7,.*EVENT_GOT_HM07_WATERFALL')
        den=(source/'maps/DragonsDenB1F.asm').read_text()
        self.assertIn('giveitem DRAGON_FANG\n\tiffalse .BagFullDragonFang',den)
        self.assertLess(den.index('giveitem DRAGON_FANG'),den.index('setflag ENGINE_RISINGBADGE'))
        self.assertRegex(den,r'object_event 35, 16,.*EVENT_DRAGONS_DEN_B1F_DRAGON_FANG')
        field=(source/'data/collision/field_move_blocks.asm').read_text().split('WhirlpoolBlockPointers:')[1]
        self.assertIn('dbw TILESET_JOHTO, .johto',field);self.assertIn('db $07, $36, 0',field)
        self.assertEqual(source_collision_at('DRAGONS_DEN_B1F',10,20),0x24)
        self.assertEqual(source_collision_at('DRAGONS_DEN_B1F',10,19),0x29)
        self.assertEqual(source_collision_at('DRAGONS_DEN_B1F',10,21),0x29)
        self.assertEqual(source_collision_at('TOHJO_FALLS',8,11),0x33)
        self.assertEqual(source_collision_at('TOHJO_FALLS',8,8),0x33)
        initial=(source/'engine/events/std_scripts.asm').read_text().split('InitializeEventsScript:')[1]
        for event in ('EVENT_GOT_HM07_WATERFALL','EVENT_DRAGONS_DEN_B1F_DRAGON_FANG'):
            self.assertNotIn('setevent '+event,initial)

    @staticmethod
    def load_map(game, name):
        terrain = _source_terrain(name)
        game.state['map_name'] = name
        width, height = terrain['width'], terrain['height']
        game.ram.update(wMapWidth=width, wMapHeight=height)
        loaded = [0] * 1300
        for y in range(height):
            for x in range(width):
                index = (y + 3) * (width + 6) + x + 3
                if index < len(loaded):
                    loaded[index] = terrain['blocks'][y * width + x]
        game.ram['wOverworldMapBlocks'] = loaded

    @staticmethod
    def field_ready(game, name='DRAGONS_DEN_B1F', x=10, y=19):
        FieldStageProof.load_map(game, name)
        game.state.update(party=1, battle=0)
        game.ram.update(wPartySpecies=[60, 0, 0, 0, 0, 0], wPartyMon1Moves=[57, 250, 127, 0],
                        wJohtoBadges=0xc8, wPlayerState=4, wPlayerTileCollision=0x29,
                        wXCoord=x, wYCoord=y)

    @staticmethod
    def hold_fang(game, quantity=1):
        game.ram.update(wNumItems=1, wItems=[0x90, quantity, 0xff] + [0] * 38)

    @staticmethod
    def clair_win(game, tracker, trainer_class=8, trainer_id=1, outcome=0, room='BLACKTHORN_GYM_1F'):
        game.state.update(map_name=room, battle=2)
        game.ram.update(wOtherTrainerClass=trainer_class, wOtherTrainerID=trainer_id,
                        wEnemyMonHP=[0, 100], wBattleResult=0)
        game.tick(tracker)
        game.state['battle'] = 0
        game.ram.update(wOtherTrainerClass=0, wEnemyMonHP=[0, 0], wBattleResult=outcome)
        game.event('EVENT_BEAT_CLAIR')
        return game.tick(tracker)

    @staticmethod
    def receive_fang(game, tracker):
        game.state.update(map_name='DRAGONS_DEN_B1F', battle=0)
        game.ram.update(wXCoord=35, wYCoord=17)
        game.tick(tracker)
        FieldStageProof.hold_fang(game)
        game.tick(tracker)
        game.event('EVENT_DRAGONS_DEN_B1F_DRAGON_FANG')
        return game.tick(tracker)

    def test_hm07_flag_and_compatibility_without_quantity_are_not_receipt(self):
        game=FakeGame();tracker=ObjectiveTracker(game)
        game.state.update(map_name='ICE_PATH_1F',party=1)
        game.ram['wPartySpecies']=[60,0,0,0,0,0]
        game.event('EVENT_GOT_HM07_WATERFALL')
        result=game.tick(tracker)
        self.assertFalse(result['waterfall_obtained']);self.assertFalse(result['waterfall_learned'])
        self.assertEqual(result['waterfall_status']['compatible_party_slots'],[1])

    def test_hm07_actual_quantity_before_event_is_retained_after_teaching(self):
        game=FakeGame();tracker=ObjectiveTracker(game);game.state['map_name']='ICE_PATH_1F'
        game.ram['wTMsHMs'][56]=1
        self.assertFalse(game.tick(tracker)['waterfall_obtained'])
        game.event('EVENT_GOT_HM07_WATERFALL')
        result=game.tick(tracker);self.assertTrue(result['waterfall_obtained'])
        self.assertEqual(result['waterfall_receipt_evidence']['zero_based_index'],56)
        game.ram['wTMsHMs'][56]=0
        self.assertTrue(game.tick(tracker)['waterfall_obtained'])

    def test_hm06_wrong_slot_or_key_pocket_never_proves_hm07(self):
        game=FakeGame();tracker=ObjectiveTracker(game);game.state['map_name']='ICE_PATH_1F'
        game.ram['wTMsHMs'][55]=1;game.ram.update(wNumKeyItems=1,wKeyItems=[0xf9,0xff]+[0]*24)
        game.event('EVENT_GOT_HM07_WATERFALL')
        self.assertFalse(game.tick(tracker)['waterfall_obtained'])

    def test_hm07_invalid_quantity_or_wrong_map_fails(self):
        for quantity,map_name in ((100,'ICE_PATH_1F'),(255,'ICE_PATH_1F'),(1,'ICE_PATH_B1F')):
            game=FakeGame();tracker=ObjectiveTracker(game);game.state['map_name']=map_name
            game.ram['wTMsHMs'][56]=quantity;game.event('EVENT_GOT_HM07_WATERFALL')
            self.assertFalse(game.tick(tracker)['waterfall_obtained'])

    def test_preloaded_hm07_fang_or_events_reject_canonical_start(self):
        for kind in ('hm','fang','hmevent','fangevent'):
            game=FakeGame()
            if kind=='hm':game.ram['wTMsHMs'][56]=1
            elif kind=='fang':self.hold_fang(game)
            else:game.event('EVENT_GOT_HM07_WATERFALL' if kind=='hmevent' else 'EVENT_DRAGONS_DEN_B1F_DRAGON_FANG')
            with self.assertRaises(ValueError):ObjectiveTracker(game)

    def test_waterfall_learning_requires_non_egg_actual_move(self):
        for species,moves,expected in ((60,[57,250,0,0],False),(253,[127,0,0,0],False),
                                        (0,[127,0,0,0],False),(60,[127,0,0,0],True)):
            game=FakeGame();tracker=ObjectiveTracker(game);game.state['party']=1
            game.ram.update(wPartySpecies=[species,0,0,0,0,0],wPartyMon1Moves=moves)
            self.assertEqual(game.tick(tracker)['waterfall_learned'],expected)

    def test_clair_flag_alone_does_not_claim_actual_win(self):
        game=FakeGame();tracker=ObjectiveTracker(game);game.event('EVENT_BEAT_CLAIR')
        result=game.tick(tracker);self.assertFalse(result['clair_defeated'])
        self.assertNotIn('clair',result['gym_leaders_defeated'])

    def test_matching_clair_win_is_separate_from_rising_badge(self):
        game=FakeGame();tracker=ObjectiveTracker(game);result=self.clair_win(game,tracker)
        self.assertTrue(result['clair_defeated']);self.assertFalse(result['rising_badge_earned'])
        self.assertIn('clair',result['gym_leaders_defeated'])
        self.assertEqual(result['clair_battle_evidence']['trainer_class'],8)
        self.assertNotIn('clair_defeated',result['radio_trainer_evidence'])

    def test_clair_wrong_identity_map_loss_and_draw_fail(self):
        for kwargs in ({'trainer_class':7},{'trainer_id':2},{'room':'BLACKTHORN_GYM_2F'},
                       {'outcome':1},{'outcome':2}):
            game=FakeGame();tracker=ObjectiveTracker(game)
            self.assertFalse(self.clair_win(game,tracker,**kwargs)['clair_defeated'])

    def test_fang_event_or_existing_item_is_not_actual_den_receipt(self):
        game=FakeGame();tracker=ObjectiveTracker(game)
        self.hold_fang(game);game.tick(tracker)
        game.state['map_name']='DRAGONS_DEN_B1F';game.ram.update(wXCoord=35,wYCoord=17)
        game.event('EVENT_DRAGONS_DEN_B1F_DRAGON_FANG')
        self.assertFalse(game.tick(tracker)['dragon_fang_received'])

    def test_fang_quantity_increase_precedes_event_and_receipt_persists(self):
        game=FakeGame();tracker=ObjectiveTracker(game);result=self.receive_fang(game,tracker)
        self.assertTrue(result['dragon_fang_received'])
        self.assertEqual(result['dragon_fang_receipt_evidence']['before_quantity'],0)
        self.assertEqual(result['dragon_fang_receipt_evidence']['after_quantity'],1)
        game.ram.update(wNumItems=0,wItems=[0xff]+[0]*40)
        self.assertTrue(game.tick(tracker)['dragon_fang_received'])

    def test_fang_wrong_location_or_malformed_pocket_fails(self):
        for bad in ('location','terminator','quantity','duplicates'):
            game=FakeGame();tracker=ObjectiveTracker(game)
            game.state['map_name']='DRAGONS_DEN_B1F';game.ram.update(wXCoord=35,wYCoord=17)
            game.tick(tracker);self.hold_fang(game)
            if bad=='location':game.ram['wXCoord']=10
            elif bad=='terminator':game.ram['wItems'][2]=0
            elif bad=='quantity':game.ram['wItems'][1]=0
            else:game.ram.update(wNumItems=2,wItems=[0x90,1,0x90,1,0xff]+[0]*36)
            game.event('EVENT_DRAGONS_DEN_B1F_DRAGON_FANG')
            self.assertFalse(game.tick(tracker)['dragon_fang_received'],bad)

    def test_true_clair_fang_then_rising_bit_earns_badge_no_tm_required(self):
        game=FakeGame();tracker=ObjectiveTracker(game);self.clair_win(game,tracker)
        self.receive_fang(game,tracker);game.ram['wJohtoBadges']=0x80
        result=game.tick(tracker);self.assertTrue(result['rising_badge_earned'])
        self.assertEqual(result['rising_badge_evidence']['badge_bit'],7)
        self.assertFalse(result['success']);self.assertEqual(len(result['progress_rank']),7)

    def test_rising_needs_win_receipt_identity_and_den_transition(self):
        for missing in ('win','fang','bit','map','new_transition'):
            game=FakeGame();tracker=ObjectiveTracker(game)
            if missing!='win':self.clair_win(game,tracker)
            if missing=='new_transition':game.ram['wJohtoBadges']=0x80;game.tick(tracker)
            if missing!='fang':self.receive_fang(game,tracker)
            else:game.state['map_name']='DRAGONS_DEN_B1F'
            game.ram['wJohtoBadges']=0x40 if missing=='bit' else 0x80
            if missing=='map':game.state['map_name']='BLACKTHORN_GYM_1F'
            self.assertFalse(game.tick(tracker)['rising_badge_earned'],missing)

    def whirlpool_start(self, reverse=False):
        game=FakeGame();tracker=ObjectiveTracker(game)
        self.field_ready(game,y=21 if reverse else 19)
        game.tick(tracker);game.tick(tracker)
        return game,tracker

    @staticmethod
    def cross_whirlpool(game,tracker,reverse=False):
        game.ram['wOverworldMapBlocks'][346]=0x36;game.tick(tracker)
        game.ram['wYCoord']=20;game.tick(tracker)
        game.ram['wYCoord']=19 if reverse else 21
        return game.tick(tracker)

    def test_real_source_whirlpool_and_crossing_both_directions(self):
        for reverse in (False,True):
            game,tracker=self.whirlpool_start(reverse)
            result=self.cross_whirlpool(game,tracker,reverse)
            self.assertTrue(result['whirlpool_used'])
            proof=result['whirlpool_usage_evidence']
            self.assertEqual(proof['buffer_index'],346);self.assertEqual(proof['tile'],(10,20))
            self.assertEqual((proof['before_block'],proof['after_block']),(7,0x36))
            self.assertLess(proof['original_action'],proof['replacement_action'])
            self.assertLess(proof['replacement_action'],proof['tile_action'])
            self.assertLess(proof['tile_action'],proof['exit_action'])

    def test_whirlpool_clearing_without_motion_does_not_count(self):
        game,tracker=self.whirlpool_start();game.ram['wOverworldMapBlocks'][346]=0x36
        for _ in range(5):self.assertFalse(game.tick(tracker)['whirlpool_used'])

    def test_whirlpool_motion_without_replacement_does_not_count(self):
        game,tracker=self.whirlpool_start()
        game.ram['wYCoord']=20;game.tick(tracker);game.ram['wYCoord']=21
        self.assertFalse(game.tick(tracker)['whirlpool_used'])

    def test_already_cleared_loaded_block_is_not_a_new_field_use(self):
        game=FakeGame();tracker=ObjectiveTracker(game);self.field_ready(game)
        game.ram['wOverworldMapBlocks'][346]=0x36;game.tick(tracker);game.tick(tracker)
        self.assertFalse(self.cross_whirlpool(game,tracker)['whirlpool_used'])

    def test_whirlpool_needs_move_badge_surf_non_egg_and_water(self):
        for bad in ({'wPartyMon1Moves':[57,0,0,0]},{'wJohtoBadges':8},
                    {'wPlayerState':0},{'wPartySpecies':[253,0,0,0,0,0]},
                    {'wPlayerTileCollision':0},{'wXCoord':9,'wYCoord':20}):
            game,tracker=self.whirlpool_start();game.ram.update(bad);game.tick(tracker)
            self.assertFalse(self.cross_whirlpool(game,tracker)['whirlpool_used'],bad)

    def test_whirlpool_rejects_wrong_dimensions_and_neighbor_buffer_corruption(self):
        for bad in ('width','height','neighbor','short'):
            game,tracker=self.whirlpool_start()
            if bad=='width':game.ram['wMapWidth']=19
            elif bad=='height':game.ram['wMapHeight']=19
            elif bad=='neighbor':game.ram['wOverworldMapBlocks'][345]^=0xff
            else:game.ram['wOverworldMapBlocks']=[0]*350
            self.assertFalse(self.cross_whirlpool(game,tracker)['whirlpool_used'],bad)

    def test_whirlpool_rejects_unobserved_target_bypass(self):
        game,tracker=self.whirlpool_start();game.ram['wOverworldMapBlocks'][346]=0x36
        game.tick(tracker);game.ram['wYCoord']=21
        self.assertFalse(game.tick(tracker)['whirlpool_used'])

    def test_whirlpool_rejects_return_to_same_side(self):
        game,tracker=self.whirlpool_start();game.ram['wOverworldMapBlocks'][346]=0x36
        game.tick(tracker);game.ram['wYCoord']=20;game.tick(tracker);game.ram['wYCoord']=19
        self.assertFalse(game.tick(tracker)['whirlpool_used'])
        game.ram['wYCoord']=21
        self.assertFalse(game.tick(tracker)['whirlpool_used'])

    def test_whirlpool_retry_after_return_requires_new_target_observation(self):
        game,tracker=self.whirlpool_start();game.ram['wOverworldMapBlocks'][346]=0x36
        game.tick(tracker);game.ram['wYCoord']=20;game.tick(tracker)
        game.ram['wYCoord']=19;game.tick(tracker)
        game.ram['wYCoord']=20;game.tick(tracker);game.ram['wYCoord']=21
        self.assertTrue(game.tick(tracker)['whirlpool_used'])

    def test_whirlpool_battle_or_map_change_breaks_pending_proof(self):
        for transition in ('battle','map'):
            game,tracker=self.whirlpool_start()
            if transition=='battle':game.state['battle']=1
            else:game.state['map_name']='DRAGONS_DEN_1F'
            game.tick(tracker);game.state.update(battle=0,map_name='DRAGONS_DEN_B1F')
            self.assertFalse(self.cross_whirlpool(game,tracker)['whirlpool_used'])

    def test_whirlpool_gap_or_preloaded_save_cannot_earn_use(self):
        game,tracker=self.whirlpool_start();game.steps+=1
        self.assertFalse(self.cross_whirlpool(game,tracker)['whirlpool_used'])
        game=FakeGame();self.field_ready(game);tracker=ObjectiveTracker(game,strict_start=False)
        game.tick(tracker)
        self.assertFalse(self.cross_whirlpool(game,tracker)['whirlpool_used'])

    def waterfall_start(self,x=8,y=11):
        game=FakeGame();tracker=ObjectiveTracker(game);self.field_ready(game,'TOHJO_FALLS',x,y)
        game.ram['wPlayerTileCollision']=0x33;game.tick(tracker)
        return game,tracker

    def test_waterfall_actual_upward_motion_and_bounded_fast_steps(self):
        for destination in (10,9,8):
            game,tracker=self.waterfall_start();game.ram['wYCoord']=destination
            result=game.tick(tracker);self.assertTrue(result['waterfall_used'])
            self.assertTrue(all(value==0x33 for value in result['waterfall_usage_evidence']['source_collisions']))
            self.assertFalse(result['success'])

    def test_recorded_tohjo_ascent_at_24_frames_is_proven_without_emulator(self):
        # Real prepared diagnostic; replay its raw observations into a fake
        # canonical tracker. This test does not make that diagnostic canonical.
        trace_path=ROOT/'campaigns/20261104_policy_search/diagnostics/league_20261105_090040/waterfall_trace.json'
        records=[row for row in json.loads(trace_path.read_text()) if 245<=row['action']<=257]
        self.assertEqual(len(records),13)
        game=FakeGame();tracker=ObjectiveTracker(game);self.field_ready(game,'TOHJO_FALLS',11,14)
        game.state['party']=4
        game.ram.update(wJohtoBadges=255,wPartySpecies=[157,175,98,60,0,0],
                        wPartyMon1Moves=[172,15,108,70],wPartyMon4Moves=[127,95,55,3])
        for row in records:
            x,y=row['position'];game.state['battle']=row['battle']
            game.ram.update(wXCoord=x,wYCoord=y,wPlayerState=row['player_state'],
                            wPlayerTileCollision=row['collision'])
            self.assertEqual(source_collision_at('TOHJO_FALLS',x,y),row['source_collision'])
            self.assertEqual(row['waterfall_slots'],[4])
            result=game.tick(tracker)
            self.assertEqual(result['waterfall_used'],row['action']>=256)
        evidence=result['waterfall_usage_evidence']
        self.assertEqual(evidence['from'],(11,12));self.assertEqual(evidence['to'],(11,9))
        self.assertEqual(evidence['party_slots'],[4])
        self.assertEqual(evidence['crossed_waterfall_tiles'],[[11,11],[11,10],[11,9]])
        self.assertEqual(evidence['source_path'],[[11,12,41],[11,11,51],[11,10,51],[11,9,51]])
        self.assertEqual(result['proof_errors'],[]);self.assertFalse(result['success'])

    def test_waterfall_partial_ascent_exit_requires_crossed_tile_not_just_origin(self):
        game,tracker=self.waterfall_start(11,9)
        game.ram.update(wYCoord=7,wPlayerTileCollision=0x29)
        result=game.tick(tracker);self.assertTrue(result['waterfall_used'])
        self.assertEqual(result['waterfall_usage_evidence']['crossed_waterfall_tiles'],[[11,8]])
        game,tracker=self.waterfall_start(11,8)
        game.ram.update(wYCoord=7,wPlayerTileCollision=0x29)
        self.assertFalse(game.tick(tracker)['waterfall_used'])

    def test_waterfall_crossing_rejects_unknown_or_land_intermediate_source_tile(self):
        for collision in (None,0):
            game,tracker=self.waterfall_start(11,12)
            game.ram.update(wYCoord=9,wPlayerTileCollision=0x33)
            def source(name,x,y):
                return collision if (name,x,y)==('TOHJO_FALLS',11,10) else source_collision_at(name,x,y)
            with patch('policy_lab.objectives.source_collision_at',side_effect=source):
                self.assertFalse(game.tick(tracker)['waterfall_used'])

    def test_recorded_east_waterfall_descent_is_not_hm_use(self):
        game,tracker=self.waterfall_start(18,6)
        for y in (7,9):
            game.ram['wYCoord']=y
            self.assertFalse(game.tick(tracker)['waterfall_used'])

    def test_waterfall_downward_current_stationary_and_sideways_do_not_count(self):
        for x,y in ((8,11),(8,12),(9,11)):
            game,tracker=self.waterfall_start();game.ram.update(wXCoord=x,wYCoord=y)
            self.assertFalse(game.tick(tracker)['waterfall_used'])

    def test_waterfall_wrong_badge_move_egg_state_or_collision_fails(self):
        for bad in ({'wJohtoBadges':0x48},{'wPartyMon1Moves':[57,250,0,0]},
                    {'wPartySpecies':[253,0,0,0,0,0]},{'wPlayerState':0},{'wPlayerTileCollision':0}):
            game,tracker=self.waterfall_start();game.ram.update(bad);game.ram['wYCoord']=10
            self.assertFalse(game.tick(tracker)['waterfall_used'],bad)

    def test_waterfall_normal_water_land_and_entire_fall_jump_do_not_count(self):
        for x,y0,y1 in ((12,12,11),(7,11,10),(8,12,7)):
            game,tracker=self.waterfall_start(x,y0);game.ram['wYCoord']=y1
            self.assertFalse(game.tick(tracker)['waterfall_used'])

    def test_waterfall_battle_map_gap_and_advanced_start_do_not_count(self):
        for kind in ('battle','map','gap','advanced'):
            game,tracker=self.waterfall_start()
            if kind=='battle':game.state['battle']=1
            elif kind=='map':game.state['map_name']='ROUTE_45'
            elif kind=='gap':game.steps+=1
            else:tracker=ObjectiveTracker(game,strict_start=False)
            game.ram['wYCoord']=10
            self.assertFalse(game.tick(tracker)['waterfall_used'],kind)


class RadioTowerProof(unittest.TestCase):
    def setUp(self):
        self.game = FakeGame()
        self.tracker = ObjectiveTracker(self.game)

    def hold(self, *items):
        self.game.ram["wNumKeyItems"] = len(items)
        self.game.ram["wKeyItems"] = list(items) + [0xff] + [0] * (25 - len(items))

    def battle(self, milestone, trainer_id=None, trainer_class=None, room=None):
        expected_room, expected_class, expected_id, _ = RADIO_TRAINERS[milestone]
        self.game.state.update(map_name=room or expected_room, battle=2)
        self.game.ram.update(wOtherTrainerClass=expected_class if trainer_class is None else trainer_class,
                             wOtherTrainerID=expected_id if trainer_id is None else trainer_id,
                             wEnemyMonHP=[0, 100], wBattleResult=0)
        return self.game.tick(self.tracker)

    def end_battle(self, milestone, result=0, flag=True, hp=0):
        self.game.state["battle"] = 0
        self.game.ram.update(wOtherTrainerClass=0, wBattleResult=result, wEnemyMonHP=[0, hp])
        if flag:
            self.game.event(RADIO_TRAINERS[milestone][3])
        return self.game.tick(self.tracker)

    def test_flags_and_clear_alone_are_not_wins(self):
        for row in RADIO_TRAINERS.values():
            self.game.event(row[3])
        self.game.event("EVENT_CLEARED_RADIO_TOWER")
        result = self.game.tick(self.tracker)
        for name in tuple(RADIO_TRAINERS) + ("radio_tower_cleared", "basement_key_received"):
            self.assertFalse(result[name], name)

    def test_executives_need_matching_identity_and_map(self):
        name = "radio_tower_fake_director_defeated"
        for wrong in ({"trainer_id": 1}, {"trainer_class": 9}, {"room": "RADIO_TOWER_4F"}):
            with self.subTest(wrong=wrong):
                self.setUp()
                self.battle(name, **wrong)
                self.assertFalse(self.end_battle(name)[name])

    def test_executive_actual_win_before_deferred_script_flag(self):
        name = "radio_tower_fake_director_defeated"
        self.battle(name)
        self.assertFalse(self.end_battle(name, flag=False)[name])
        self.game.tick(self.tracker)
        self.game.event(RADIO_TRAINERS[name][3])
        result = self.game.tick(self.tracker)
        self.assertTrue(result[name])
        self.assertEqual(result["radio_trainer_evidence"][name]["trainer_id"], 3)

    def test_lost_or_drawn_executive_is_not_win(self):
        name = "radio_tower_fake_director_defeated"
        for outcome in (1, 2):
            self.setUp()
            self.battle(name)
            self.assertFalse(self.end_battle(name, result=outcome)[name])

    def test_nonzero_final_enemy_hp_rejects_stale_win(self):
        name = "radio_tower_fake_director_defeated"
        self.battle(name)
        self.assertFalse(self.end_battle(name, hp=10)[name])

    def test_no_live_enemy_observed_rejects_empty_battle(self):
        name = "radio_tower_fake_director_defeated"
        room, cls, ident, _ = RADIO_TRAINERS[name]
        self.game.state.update(map_name=room, battle=2)
        self.game.ram.update(wOtherTrainerClass=cls, wOtherTrainerID=ident)
        self.game.tick(self.tracker)
        self.assertFalse(self.end_battle(name)[name])

    def test_rival_prebattle_flag_does_not_prove_victory(self):
        name = "underground_rival_defeated"
        self.game.event("EVENT_GOT_CYNDAQUIL_FROM_ELM")
        self.game.event(RADIO_TRAINERS[name][3])
        self.assertFalse(self.game.tick(self.tracker)[name])
        self.battle(name, trainer_id=12)
        self.assertFalse(self.end_battle(name, result=1)[name])
        self.assertFalse(self.game.tick(self.tracker)[name])

    def test_rival_all_three_source_selected_teams(self):
        name = "underground_rival_defeated"
        for starter, ident in RIVAL_STARTERS.items():
            with self.subTest(starter=starter):
                self.setUp()
                self.game.event(starter)
                self.game.event(RADIO_TRAINERS[name][3])
                self.battle(name, trainer_id=ident)
                self.assertTrue(self.end_battle(name)[name])

    def test_rival_wrong_team_unknown_and_ambiguous_starter_fail(self):
        name = "underground_rival_defeated"
        for flags in ((), ("EVENT_GOT_TOTODILE_FROM_ELM",), tuple(RIVAL_STARTERS)):
            self.setUp()
            for flag in flags:
                self.game.event(flag)
            self.battle(name, trainer_id=12)
            self.assertFalse(self.end_battle(name)[name])

    def test_basement_gift_flag_without_item_is_not_receipt(self):
        name = "radio_tower_fake_director_defeated"
        self.battle(name)
        result = self.end_battle(name)
        self.assertTrue(result[name])
        self.assertFalse(result["basement_key_received"])

    def test_basement_item_can_precede_flag_and_remains_earned(self):
        name = "radio_tower_fake_director_defeated"
        self.battle(name)
        self.end_battle(name, flag=False)
        self.hold(BASEMENT_KEY_ITEM)
        self.assertFalse(self.game.tick(self.tracker)["basement_key_received"])
        self.game.event(RADIO_TRAINERS[name][3])
        self.assertTrue(self.game.tick(self.tracker)["basement_key_received"])
        self.hold()
        result = self.game.tick(self.tracker)
        self.assertTrue(result["basement_key_received"])
        self.assertEqual(result["radio_key_receipt_evidence"]["basement_key"]["item_id"], 133)

    def test_basement_item_and_flag_without_win_are_not_receipt(self):
        self.game.state["map_name"] = "RADIO_TOWER_5F"
        self.hold(BASEMENT_KEY_ITEM)
        self.game.event("EVENT_BEAT_ROCKET_EXECUTIVEM_3")
        self.assertFalse(self.game.tick(self.tracker)["basement_key_received"])

    def test_card_gift_flag_without_item_and_wrong_location_fail(self):
        self.game.event("EVENT_RECEIVED_CARD_KEY")
        self.assertFalse(self.game.tick(self.tracker)["card_key_received"])
        self.hold(CARD_KEY_ITEM)
        self.assertFalse(self.game.tick(self.tracker)["card_key_received"])

    def test_card_item_before_flag_and_retained_receipt(self):
        self.game.state["map_name"] = "GOLDENROD_UNDERGROUND_WAREHOUSE"
        self.hold(CARD_KEY_ITEM)
        self.assertFalse(self.game.tick(self.tracker)["card_key_received"])
        self.game.event("EVENT_RECEIVED_CARD_KEY")
        self.assertTrue(self.game.tick(self.tracker)["card_key_received"])
        self.hold()
        self.assertTrue(self.game.tick(self.tracker)["card_key_received"])

    def test_preloaded_key_or_executive_win_invalidates_canonical_start(self):
        for item in (CARD_KEY_ITEM, BASEMENT_KEY_ITEM):
            self.hold(item)
            with self.assertRaises(ValueError):
                ObjectiveTracker(self.game)
        self.setUp()
        self.game.event("EVENT_BEAT_ROCKET_EXECUTIVEM_3")
        with self.assertRaises(ValueError):
            ObjectiveTracker(self.game)

    def test_source_initialized_flags_allow_real_zero_progress_start(self):
        # Exact tracked flags read from actual assets/new_bark.state on 2026-11-05.
        for event in INITIAL_NON_PROGRESS_FLAGS:
            self.game.event(event)
        tracker = ObjectiveTracker(self.game)
        result = self.game.tick(tracker)
        self.assertTrue(result["start_verified"])
        self.assertEqual(result["story_milestones"], [])
        self.assertFalse(result["underground_rival_defeated"])
        self.assertFalse(result["radio_tower_card_door_opened"])
        source = (ROOT / "vendor/pokegold/engine/events/std_scripts.asm").read_text()
        initial_script = source[source.index("InitializeEventsScript:"):]
        for event in INITIAL_NON_PROGRESS_FLAGS:
            self.assertIn("setevent " + event, initial_script)

    def test_initial_defaults_do_not_exempt_any_other_progress_event(self):
        for event in set(TRACKED_EVENTS) - INITIAL_NON_PROGRESS_FLAGS:
            with self.subTest(event=event):
                game = FakeGame()
                for initial in INITIAL_NON_PROGRESS_FLAGS:
                    game.event(initial)
                game.event(event)
                with self.assertRaises(ValueError):
                    ObjectiveTracker(game)

    def test_initial_rival_hide_flag_needs_appearance_clear_and_actual_win(self):
        name = "underground_rival_defeated"
        event = RADIO_TRAINERS[name][3]
        for appeared in (False, True):
            self.setUp();self.game.event(event)
            self.tracker = ObjectiveTracker(self.game)
            self.game.event("EVENT_GOT_CYNDAQUIL_FROM_ELM")
            if appeared:
                self.game.event(event, False);self.game.tick(self.tracker)
                self.game.event(event)
            self.battle(name, trainer_id=12)
            self.assertEqual(self.end_battle(name)[name], appeared)

    def test_initial_open_card_door_needs_takeover_clear_before_earned_reopening(self):
        event = "EVENT_USED_THE_CARD_KEY_IN_THE_RADIO_TOWER"
        for takeover in (False, True):
            self.setUp();self.game.event(event)
            self.tracker = ObjectiveTracker(self.game)
            if takeover:
                self.game.event(event, False);self.game.tick(self.tracker)
            self.game.state["map_name"] = "GOLDENROD_UNDERGROUND_WAREHOUSE"
            self.hold(CARD_KEY_ITEM);self.game.event("EVENT_RECEIVED_CARD_KEY")
            self.assertTrue(self.game.tick(self.tracker)["card_key_received"])
            self.game.state["map_name"] = "RADIO_TOWER_3F";self.game.event(event)
            self.assertEqual(self.game.tick(self.tracker)["radio_tower_card_door_opened"], takeover)

    def test_malformed_key_pocket_cannot_prove_receipt(self):
        self.game.state["map_name"] = "GOLDENROD_UNDERGROUND_WAREHOUSE"
        self.game.event("EVENT_RECEIVED_CARD_KEY")
        self.hold(CARD_KEY_ITEM)
        self.game.ram["wKeyItems"][1] = 0
        self.assertFalse(self.game.tick(self.tracker)["card_key_received"])

    def test_door_flags_without_earned_keys_are_not_progress(self):
        for event, room, name in (("EVENT_USED_BASEMENT_KEY", "GOLDENROD_UNDERGROUND", "underground_basement_opened"),
                ("EVENT_USED_THE_CARD_KEY_IN_THE_RADIO_TOWER", "RADIO_TOWER_3F", "radio_tower_card_door_opened")):
            self.game.state["map_name"] = room
            self.game.event(event)
            self.assertFalse(self.game.tick(self.tracker)[name])

    def test_actual_keys_and_source_door_flags_prove_opening(self):
        name = "radio_tower_fake_director_defeated"
        self.battle(name)
        self.hold(BASEMENT_KEY_ITEM)
        self.end_battle(name)
        self.game.state["map_name"] = "GOLDENROD_UNDERGROUND"
        self.game.event("EVENT_USED_BASEMENT_KEY")
        self.assertTrue(self.game.tick(self.tracker)["underground_basement_opened"])
        self.game.state["map_name"] = "GOLDENROD_UNDERGROUND_WAREHOUSE"
        self.hold(BASEMENT_KEY_ITEM, CARD_KEY_ITEM)
        self.game.event("EVENT_RECEIVED_CARD_KEY")
        self.game.tick(self.tracker)
        self.game.state["map_name"] = "RADIO_TOWER_3F"
        self.game.event("EVENT_USED_THE_CARD_KEY_IN_THE_RADIO_TOWER")
        self.assertTrue(self.game.tick(self.tracker)["radio_tower_card_door_opened"])

    def test_final_executive_win_plus_clear_needs_no_wing(self):
        name = "radio_tower_final_executive_defeated"
        self.battle(name)
        self.assertFalse(self.end_battle(name)["radio_tower_cleared"])
        self.game.event("EVENT_CLEARED_RADIO_TOWER")
        result = self.game.tick(self.tracker)
        self.assertTrue(result["radio_tower_cleared"])
        self.assertFalse(result["success"])
        self.assertFalse(result["champion_defeated"])
        self.assertEqual(len(result["progress_rank"]), 7)

    def test_waterfall_actual_party_compatibility_is_status_only(self):
        self.game.state["party"] = 5
        self.game.ram["wPartySpecies"] = [60, 98, 222, 253, 130, 0]
        self.game.ram["wPartyMon1Moves"] = [57, 127, 250, 0]
        self.game.ram["wPartyMon4Moves"] = [127, 0, 0, 0]
        result = self.game.tick(self.tracker)
        self.assertEqual(result["waterfall_status"]["compatible_party_slots"], [1, 5])
        self.assertEqual(result["waterfall_status"]["learned_party_slots"], [1])
        self.assertTrue(result["waterfall_learned"])
        self.assertFalse(result["waterfall_obtained"])
        self.assertFalse(result["waterfall_used"])

    def test_matching_gold_sources_keep_identity_and_gift_proof_assumptions(self):
        source = ROOT / "vendor/pokegold"
        tower = (source / "maps/RadioTower5F.asm").read_text()
        self.assertIn("loadtrainer EXECUTIVEM, EXECUTIVEM_3", tower)
        self.assertIn("loadtrainer EXECUTIVEM, EXECUTIVEM_1", tower)
        self.assertLess(tower.index("setevent EVENT_CLEARED_RADIO_TOWER"),
                        tower.index("verbosegiveitem RAINBOW_WING"))
        rival = (source / "maps/GoldenrodUndergroundSwitchRoomEntrances.asm").read_text()
        script = rival[rival.index("UndergroundRivalBattleScript:"):]
        self.assertLess(script.index("setevent EVENT_RIVAL_GOLDENROD_UNDERGROUND"),
                        script.index("startbattle"))
        for team in ("CHIKORITA", "CYNDAQUIL", "TOTODILE"):
            self.assertIn("loadtrainer RIVAL1, RIVAL1_4_" + team, script)
        items = (source / "constants/item_constants.asm").read_text()
        self.assertRegex(items, r"const CARD_KEY\s+; 7f")
        self.assertRegex(items, r"const BASEMENT_KEY\s+; 85")
        trainers = (source / "constants/trainer_constants.asm").read_text()
        self.assertRegex(trainers, r"trainerclass EXECUTIVEM\s+; 33")
        self.assertRegex(trainers, r"trainerclass RIVAL1\s+; 9")


class ObjectiveProof(unittest.TestCase):
    def test_zero_start_and_read_only(self):
        game = FakeGame()
        before = copy.deepcopy(game.__dict__)
        tracker = ObjectiveTracker(game)
        self.assertFalse(tracker.result()["success"])
        self.assertTrue(tracker.result()["start_verified"])
        self.assertEqual(game.__dict__, before)
        self.assertEqual(game.tick(tracker)["emulator_frames"], 24)

    def test_advanced_start_rejected(self):
        for key in ("wJohtoBadges", "wHallOfFameCount"):
            game = FakeGame()
            game.ram[key] = 1
            with self.assertRaises(ValueError):
                ObjectiveTracker(game)
        game = FakeGame()
        game.event("EVENT_GAVE_MYSTERY_EGG_TO_ELM")
        with self.assertRaises(ValueError):
            ObjectiveTracker(game)

    def test_lone_hall_event_is_not_completion(self):
        game = FakeGame()
        tracker = ObjectiveTracker(game)
        game.event("EVENT_BEAT_ELITE_FOUR")
        game.state["map_name"] = "HALL_OF_FAME"
        game.ram.update(wHallOfFameCount=1, wStatusFlags=64)
        self.assertFalse(game.tick(tracker)["success"])

    def test_togepi_egg_is_intermediate_story_progress(self):
        game = FakeGame()
        tracker = ObjectiveTracker(game)
        prior = rank(tracker.result())
        game.state["map_name"] = "VIOLET_POKECENTER_1F"
        game.event("EVENT_GOT_TOGEPI_EGG_FROM_ELMS_AIDE")
        result = game.tick(tracker)
        self.assertIn("togepi_egg_received", result["story_milestones"])
        self.assertGreater(rank(result), prior)
        self.assertEqual(result["badges"], 0)
        self.assertEqual(result["elite_four_defeated"], 0)
        self.assertFalse(result["success"])
        game.tick(tracker)
        self.assertEqual(sum(m["milestone"] == "togepi_egg_received"
                             for m in tracker.result()["milestone_timeline"]), 1)
        loaded = FakeGame()
        loaded.event("EVENT_GOT_TOGEPI_EGG_FROM_ELMS_AIDE")
        with self.assertRaises(ValueError):
            ObjectiveTracker(loaded)

    def test_flags_without_battles_fail(self):
        game = FakeGame()
        tracker = ObjectiveTracker(game)
        for _, event, room in LEAGUE:
            game.event(event)
            game.state["map_name"] = room
            game.tick(tracker)
        self.assertEqual(tracker.result()["elite_four_defeated"], 0)
        self.assertFalse(tracker.result()["champion_defeated"])
        self.assertTrue(tracker.result()["proof_errors"])

    def test_out_of_order_battle_fails(self):
        game = FakeGame()
        tracker = ObjectiveTracker(game)
        self.assertEqual(game.league_win(tracker, 1)["elite_four_defeated"], 0)

    def test_four_is_not_lance_or_hall(self):
        game = FakeGame()
        tracker = ObjectiveTracker(game)
        for i in range(4):
            game.league_win(tracker, i)
        result = tracker.result()
        self.assertTrue(result["elite_four_complete"])
        self.assertEqual(result["elite_four_defeated"], 4)
        self.assertFalse(result["success"])
        self.assertFalse(result["champion_defeated"])
        self.assertIsNone(result["completion_frames"])

    def test_counter_and_room_required_after_lance(self):
        game = FakeGame()
        tracker = ObjectiveTracker(game)
        for i in range(5):
            game.league_win(tracker, i)
        self.assertTrue(tracker.result()["champion_defeated"])
        game.state["map_name"] = "HALL_OF_FAME"
        game.event("EVENT_BEAT_ELITE_FOUR")
        game.ram["wStatusFlags"] = 64
        self.assertFalse(game.tick(tracker)["success"])
        game.ram["wHallOfFameCount"] = 1
        result = game.tick(tracker)
        self.assertTrue(result["success"])
        self.assertEqual(result["completion_frames"], 12 * 24)
        self.assertEqual(result["milestone_timeline"][-1]["milestone"], "hall_of_fame")

    def test_blackout_does_not_combine_attempts(self):
        game = FakeGame()
        tracker = ObjectiveTracker(game)
        game.league_win(tracker, 0)
        game.event(LEAGUE[0][1], False)
        game.state["map_name"] = "INDIGO_PLATEAU_POKECENTER_1F"
        game.tick(tracker)
        game.league_win(tracker, 1)
        result = tracker.result()
        self.assertEqual(result["elite_four_defeated"], 1)
        self.assertEqual(result["current_league_chain"], [])
        self.assertEqual(result["league_attempt_resets"], 1)
        self.assertFalse(result["success"])

    def test_reset_and_skipped_observations_invalidate(self):
        game = FakeGame()
        tracker = ObjectiveTracker(game)
        game.tick(tracker)
        game.steps = 0
        self.assertFalse(tracker.update(game)["start_verified"])
        game = FakeGame()
        tracker = ObjectiveTracker(game)
        game.steps = 2
        self.assertFalse(tracker.update(game)["start_verified"])

    def test_speed_only_ranks_verified_full_completion(self):
        fast = dict(start_verified=True, success=True, completion_frames=1000)
        slow = dict(start_verified=True, success=True, completion_frames=2000)
        partial = dict(start_verified=True, success=False, champion_defeated=True,
                       elite_four_defeated=4, johto_badges=8)
        self.assertGreater(rank(fast), rank(slow))
        self.assertGreater(rank(slow), rank(partial))
        self.assertGreater(rank(partial), rank(dict(success=True, completion_frames=1)))
        starter = dict(start_verified=True, starter=True, last_milestone_frame=100)
        reward_only = dict(start_verified=True, shaped_reward=1e20, visited_maps=list(range(100)))
        self.assertGreater(rank(starter), rank(reward_only))

    def test_legacy_elite_four_goal(self):
        game = FakeGame()
        tracker = ObjectiveTracker(game, goal="elite_four")
        for i in range(4):
            game.league_win(tracker, i)
        self.assertTrue(tracker.result()["success"])
        self.assertFalse(tracker.result()["hall_of_fame"])


class NextStageProof(unittest.TestCase):
    MEDICINE_EVENTS = (
        ("amphy_medicine_requested", "EVENT_JASMINE_EXPLAINED_AMPHYS_SICKNESS", "OLIVINE_LIGHTHOUSE_6F"),
        ("secretpotion_received", "EVENT_GOT_SECRETPOTION_FROM_PHARMACY", "CIANWOOD_PHARMACY"),
        ("jasmine_returned_to_gym", "EVENT_JASMINE_RETURNED_TO_GYM", "OLIVINE_LIGHTHOUSE_6F"),
    )

    def test_strength_hm_does_not_imply_learned_move(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.event("EVENT_GOT_HM04_STRENGTH")
        result = game.tick(tracker)
        self.assertTrue(result["strength_obtained"])
        self.assertFalse(result["strength_learned"])
        self.assertEqual(result["strength_status"]["party_slots"], [])

    def test_actual_strength_is_independent_of_hm_and_badge_possession(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.state["party"] = 2
        game.ram.update(wPartySpecies=[253, 98, 0, 0, 0, 0],
                        wPartyMon1Moves=[70, 0, 0, 0], wPartyMon2Moves=[57, 70, 0, 0])
        result = game.tick(tracker)
        self.assertTrue(result["strength_learned"])
        self.assertTrue(result["surf_learned"])
        self.assertFalse(result["strength_obtained"])
        self.assertFalse(result["strength_status"]["plain_badge"])
        self.assertEqual(result["strength_status"]["party_slots"], [2])
        self.assertIn("strength_learned", result["story_milestones"])
        self.assertFalse(result["success"])
        game.ram["wJohtoBadges"] = 4
        self.assertTrue(game.tick(tracker)["strength_status"]["plain_badge"])
        self.assertEqual(sum(x["milestone"] == "strength_learned" for x in tracker.timeline), 1)

    def test_egg_and_unused_slots_do_not_prove_strength(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.state["party"] = 1
        game.ram.update(wPartySpecies=[253, 98, 0, 0, 0, 0],
                        wPartyMon1Moves=[70, 0, 0, 0], wPartyMon2Moves=[70, 0, 0, 0])
        result = game.tick(tracker)
        self.assertFalse(result["strength_learned"])
        self.assertEqual(result["strength_status"]["party_slots"], [])

    def test_strength_waits_for_nonbattle_and_rejects_preloaded_diagnostic(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.state.update(party=1, battle=2)
        game.ram.update(wPartySpecies=[98, 0, 0, 0, 0, 0], wPartyMon1Moves=[70, 0, 0, 0])
        self.assertFalse(game.tick(tracker)["strength_learned"])
        game.state["battle"] = 0
        self.assertTrue(game.tick(tracker)["strength_learned"])
        game.steps = 0
        with self.assertRaises(ValueError):ObjectiveTracker(game)
        diagnostic = ObjectiveTracker(game, strict_start=False)
        result = game.tick(diagnostic)
        self.assertFalse(result["strength_learned"])
        self.assertEqual(result["strength_status"]["party_slots"], [1])

    def test_medicine_map_visits_and_dialogue_events_are_distinct(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        for name, event, map_name in self.MEDICINE_EVENTS:
            game.state["map_name"] = map_name
            self.assertFalse(game.tick(tracker)[name])
            if name == "secretpotion_received":
                game.ram.update(wNumKeyItems=1, wKeyItems=[0x43, 0xff] + [0] * 24)
            game.event(event)
            result = game.tick(tracker)
            self.assertTrue(result[name])
            self.assertIn(name, result["story_milestones"])
            self.assertTrue(next(x["evidence"] for x in tracker.timeline if x["milestone"] == name).startswith(event))
            self.assertFalse(result["success"])
            self.assertEqual(result["badges"], 0)
        self.assertEqual(len(rank(result)), 7)
        self.assertFalse(result["champion_defeated"])

    def test_preloaded_medicine_events_are_not_earned(self):
        for name, event, _ in self.MEDICINE_EVENTS:
            with self.subTest(name=name):
                game = FakeGame(); game.event(event)
                with self.assertRaises(ValueError):ObjectiveTracker(game)
                tracker = ObjectiveTracker(game, strict_start=False)
                result = game.tick(tracker)
                self.assertFalse(result[name])
                self.assertNotIn(name, result["story_milestones"])
                self.assertFalse(result["start_verified"])

    def test_secretpotion_flag_without_actual_item_is_not_a_gift(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.state["map_name"] = "CIANWOOD_PHARMACY"
        game.event("EVENT_GOT_SECRETPOTION_FROM_PHARMACY")
        for _ in range(3):result = game.tick(tracker)
        self.assertFalse(result["secretpotion_received"])
        self.assertNotIn("secretpotion_received", result["story_milestones"])
        self.assertIsNone(result["secretpotion_receipt_evidence"])
        self.assertTrue(result["secretpotion_status"]["gift_event"])
        self.assertFalse(result["secretpotion_status"]["currently_held"])
        self.assertFalse(result["secretpotion_status"]["observed_in_run"])

    def test_secretpotion_item_before_flag_and_later_consumption(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.state["map_name"] = "CIANWOOD_PHARMACY"
        game.ram.update(wNumKeyItems=2, wKeyItems=[7, 0x43, 0xff] + [0] * 23)
        for _ in range(3):
            result = game.tick(tracker)
            self.assertFalse(result["secretpotion_received"])
            self.assertTrue(result["secretpotion_status"]["currently_held"])
        game.event("EVENT_GOT_SECRETPOTION_FROM_PHARMACY")
        result = game.tick(tracker)
        self.assertTrue(result["secretpotion_received"])
        self.assertEqual(result["secretpotion_receipt_evidence"]["action"], 1)
        self.assertEqual(result["secretpotion_receipt_evidence"]["item_id"], 0x43)
        game.state["map_name"] = "OLIVINE_LIGHTHOUSE_6F"
        game.ram.update(wNumKeyItems=1, wKeyItems=[7, 0xff] + [0] * 24)
        game.event("EVENT_JASMINE_RETURNED_TO_GYM")
        result = game.tick(tracker)
        self.assertTrue(result["secretpotion_received"])
        self.assertTrue(result["jasmine_returned_to_gym"])
        self.assertFalse(result["secretpotion_status"]["currently_held"])
        self.assertEqual(sum(x["milestone"] == "secretpotion_received" for x in tracker.timeline), 1)
        self.assertFalse(result["success"])

    def test_secretpotion_ignores_stale_tail_and_malformed_key_pocket(self):
        examples = (
            (0, [0xff, 0x43] + [0] * 24),  # stale byte beyond counted inventory
            (1, [0x43, 0] + [0] * 24),     # missing FF terminator
            (2, [0xff, 0x43, 0xff] + [0] * 23),  # premature terminator
            (26, [0x43] * 26),             # impossible count
        )
        for count, items in examples:
            with self.subTest(count=count, prefix=items[:3]):
                game = FakeGame(); tracker = ObjectiveTracker(game)
                game.ram.update(wNumKeyItems=count, wKeyItems=items)
                game.event("EVENT_GOT_SECRETPOTION_FROM_PHARMACY")
                self.assertFalse(game.tick(tracker)["secretpotion_received"])

    def test_preloaded_secretpotion_item_invalidates_canonical_start(self):
        game = FakeGame()
        game.ram.update(wNumKeyItems=1, wKeyItems=[0x43, 0xff] + [0] * 24)
        with self.assertRaises(ValueError):ObjectiveTracker(game)
        tracker = ObjectiveTracker(game, strict_start=False)
        game.event("EVENT_GOT_SECRETPOTION_FROM_PHARMACY")
        result = game.tick(tracker)
        self.assertTrue(result["secretpotion_status"]["currently_held"])
        self.assertFalse(result["secretpotion_received"])
        self.assertFalse(result["start_verified"])

    def test_secretpotion_id_capacity_and_flat_pocket_match_source(self):
        source = ROOT / "vendor/pokegold"
        item_lines = (source / "constants/item_constants.asm").read_text().splitlines()
        names = [line.split(";", 1)[0].strip().split()[1] for line in item_lines
                 if line.strip().startswith("const ")]
        self.assertEqual(SECRETPOTION_ITEM, names.index("SECRETPOTION"))
        capacity = (source / "constants/item_data_constants.asm").read_text()
        self.assertIn(f"DEF MAX_KEY_ITEMS EQU {MAX_KEY_ITEMS}", capacity)
        ram = (source / "ram/wram.asm").read_text()
        self.assertIn("wKeyItems:: ds MAX_KEY_ITEMS + 1", ram)

    def test_chuck_fifth_total_badge_is_storm_not_mineral(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.ram["wJohtoBadges"] = 0x0f
        game.tick(tracker)
        game.event("EVENT_BEAT_CHUCK"); game.ram["wJohtoBadges"] |= 0x20
        result = game.tick(tracker)
        self.assertEqual(result["johto_badges"], 5)
        self.assertEqual(result["johto_badge_mask"], 0x2f)
        self.assertIn("storm", result["johto_badge_names"])
        self.assertNotIn("mineral", result["johto_badge_names"])
        self.assertIn("chuck", result["gym_leaders_defeated"])
        self.assertNotIn("jasmine", result["gym_leaders_defeated"])
        game.event("EVENT_BEAT_JASMINE"); game.ram["wJohtoBadges"] |= 0x10
        result = game.tick(tracker)
        self.assertEqual(result["johto_badges"], 6)
        self.assertIn("mineral", result["johto_badge_names"])
        self.assertIn("jasmine", result["gym_leaders_defeated"])
        self.assertFalse(result["success"])

    def test_badge_identity_order_matches_gold_source(self):
        source = (ROOT / "vendor/pokegold/constants/ram_constants.asm").read_text()
        block = source.split("; wJohtoBadges::", 1)[1].split("DEF NUM_JOHTO_BADGES", 1)[0]
        names = tuple(line.strip().split()[1].removesuffix("BADGE").lower()
                      for line in block.splitlines() if line.strip().startswith("const "))
        self.assertEqual(JOHTO_BADGE_NAMES, names)


class HideoutProof(unittest.TestCase):
    @staticmethod
    def begin(game, tracker, species=130, kind=7, map_name="LAKE_OF_RAGE"):
        game.state.update(map_name=map_name, battle=1)
        game.ram.update(wEnemyMonSpecies=species, wEnemyMonHP=[0, 80], wBattleType=kind, wBattleResult=0)
        return game.tick(tracker)

    @staticmethod
    def catch_signal(game, species):
        game.ram["wWildMon"] = species
        game.ram["wPokedexCaught"][(species - 1) // 8] |= 1 << ((species - 1) % 8)

    @staticmethod
    def end(game, tracker, event, outcome=0):
        game.state["battle"] = 0; game.ram["wBattleResult"] = outcome
        game.event(event)
        return game.tick(tracker)

    def test_red_gyarados_removed_or_red_scale_alone_not_defeat_or_catch(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.event(RED_GYARADOS_EVENT)
        game.ram.update(wNumKeyItems=1, wKeyItems=[0x42, 0xff] + [0] * 24)
        self.catch_signal(game, 130)
        result = game.tick(tracker)
        self.assertTrue(result["wild_story_status"]["red_gyarados_object_removed"])
        self.assertFalse(result["red_gyarados_resolved"])
        self.assertFalse(result["red_gyarados_caught"])

    def test_red_defeat_is_not_capture(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        self.begin(game, tracker)
        game.ram["wEnemyMonHP"] = [0, 0]; game.tick(tracker)
        result = self.end(game, tracker, RED_GYARADOS_EVENT)
        self.assertTrue(result["red_gyarados_resolved"])
        self.assertFalse(result["red_gyarados_caught"])
        self.assertEqual(result["wild_story_evidence"]["red_gyarados"]["outcome"], "defeated")
        self.assertFalse(result["success"])

    def test_red_catch_requires_fresh_success_and_dex_not_party_increase(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        self.begin(game, tracker)
        self.catch_signal(game, 130); game.tick(tracker)
        self.assertFalse(tracker.result()["red_gyarados_caught"])
        result = self.end(game, tracker, RED_GYARADOS_EVENT)
        self.assertTrue(result["red_gyarados_resolved"])
        self.assertTrue(result["red_gyarados_caught"])
        self.assertEqual(result["wild_story_evidence"]["red_gyarados"]["outcome"], "caught")

    def test_run_win_code_and_failed_ball_are_not_victory(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        self.begin(game, tracker)
        # Gold player RUN returns WIN=0; enemy remains alive and wWildMon=0.
        result = self.end(game, tracker, RED_GYARADOS_EVENT, outcome=0)
        self.assertFalse(result["red_gyarados_resolved"])
        self.assertFalse(result["red_gyarados_caught"])

    def test_stale_capture_signal_or_missing_dex_does_not_prove_capture(self):
        for stale in (True, False):
            with self.subTest(stale=stale):
                game = FakeGame(); tracker = ObjectiveTracker(game)
                if stale:self.catch_signal(game, 130)
                self.begin(game, tracker)
                if not stale:game.ram["wWildMon"] = 130
                result = self.end(game, tracker, RED_GYARADOS_EVENT)
                self.assertFalse(result["red_gyarados_resolved"])
                self.assertFalse(result["red_gyarados_caught"])

    def test_unloaded_zero_hp_encounter_does_not_supply_capture_evidence(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.state.update(map_name="LAKE_OF_RAGE", battle=1)
        game.ram.update(wEnemyMonSpecies=130, wEnemyMonHP=[0, 0], wBattleType=7)
        game.tick(tracker); self.catch_signal(game, 130)
        result = self.end(game, tracker, RED_GYARADOS_EVENT)
        self.assertFalse(result["red_gyarados_resolved"])
        self.assertFalse(result["red_gyarados_caught"])

    def test_actual_electrode_capture_resolves_only_one_object(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        self.begin(game, tracker, species=101, kind=0, map_name="TEAM_ROCKET_BASE_B2F")
        self.catch_signal(game, 101); game.tick(tracker)
        result = self.end(game, tracker, ELECTRODE_EVENTS[1])
        self.assertEqual(result["hideout_electrodes_resolved"], 1)
        self.assertTrue(result["hideout_electrode_2_resolved"])
        self.assertEqual(result["wild_story_evidence"]["hideout_electrode_2_resolved"]["outcome"], "caught")

    def test_wrong_encounter_loss_or_missing_removal_cannot_count_red_resolution(self):
        for changes in ({"kind": 0}, {"map_name": "ROUTE_43"}, {"species": 129}, {}):
            with self.subTest(changes=changes):
                game = FakeGame(); tracker = ObjectiveTracker(game)
                self.begin(game, tracker, **changes)
                game.ram["wEnemyMonHP"] = [0, 0]; game.tick(tracker)
                result = self.end(game, tracker, RED_GYARADOS_EVENT, outcome=1 if not changes else 0)
                self.assertFalse(result["red_gyarados_resolved"])
        game = FakeGame(); tracker = ObjectiveTracker(game)
        self.begin(game, tracker); game.ram["wEnemyMonHP"] = [0, 0]; game.tick(tracker)
        game.state["battle"] = 0
        self.assertFalse(game.tick(tracker)["red_gyarados_resolved"])
        game.event(RED_GYARADOS_EVENT)
        self.assertTrue(game.tick(tracker)["red_gyarados_resolved"])

    def test_preloaded_wild_resolution_flags_rejected(self):
        for event in (RED_GYARADOS_EVENT,) + ELECTRODE_EVENTS:
            game = FakeGame(); game.event(event)
            with self.assertRaises(ValueError):ObjectiveTracker(game)
            tracker = ObjectiveTracker(game, strict_start=False)
            self.begin(game, tracker)
            game.ram["wEnemyMonHP"] = [0, 0]
            result = self.end(game, tracker, RED_GYARADOS_EVENT)
            self.assertFalse(result["red_gyarados_resolved"])

    def test_each_electrode_needs_its_own_battle_then_clear_flag(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        for index, event in enumerate(ELECTRODE_EVENTS):
            self.begin(game, tracker, species=101, kind=0, map_name="TEAM_ROCKET_BASE_B2F")
            game.ram["wEnemyMonHP"] = [0, 0]; game.tick(tracker)
            result = self.end(game, tracker, event)
            self.assertEqual(result["hideout_electrodes_resolved"], index + 1)
            self.assertTrue(result[ELECTRODE_MILESTONES[index]])
            self.assertFalse(result["rocket_hideout_cleared"])
        game.event("EVENT_CLEARED_ROCKET_HIDEOUT")
        result = game.tick(tracker)
        self.assertTrue(result["rocket_hideout_cleared"])
        self.assertFalse(result["success"])

    def test_electrode_flags_and_clear_without_battles_remain_unverified(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        for event in ELECTRODE_EVENTS:game.event(event)
        game.event("EVENT_CLEARED_ROCKET_HIDEOUT")
        result = game.tick(tracker)
        self.assertEqual(result["hideout_electrodes_resolved"], 0)
        self.assertFalse(result["rocket_hideout_cleared"])
        self.assertTrue(result["wild_story_status"]["hideout_cleared_event"])

    def test_one_electrode_battle_cannot_prove_multiple_flags_or_run(self):
        for faint in (False, True):
            game = FakeGame(); tracker = ObjectiveTracker(game)
            self.begin(game, tracker, species=101, kind=0, map_name="TEAM_ROCKET_BASE_B2F")
            if faint:game.ram["wEnemyMonHP"] = [0, 0]
            game.tick(tracker)
            game.state["battle"] = 0
            for event in ELECTRODE_EVENTS:game.event(event)
            self.assertEqual(game.tick(tracker)["hideout_electrodes_resolved"], 0)

    def test_hideout_password_and_door_events_are_distinct(self):
        from policy_lab.objectives import STORY_EVENTS
        game = FakeGame(); tracker = ObjectiveTracker(game)
        names = ("lance_help_agreed", "hideout_password_slowpoketail", "hideout_password_raticate_tail",
                 "hideout_password_hail_giovanni", "hideout_office_opened", "hideout_transmitter_opened")
        for name in names:
            self.assertFalse(tracker.result()[name]); game.event(STORY_EVENTS[name])
            self.assertTrue(game.tick(tracker)[name])
        self.assertFalse(tracker.result()["rocket_hideout_cleared"])
        self.assertFalse(tracker.result()["success"])

    def test_whirlpool_hm_egg_and_actual_learned_move_are_distinct(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.event("EVENT_GOT_HM06_WHIRLPOOL")
        result = game.tick(tracker)
        self.assertTrue(result["whirlpool_obtained"])
        self.assertFalse(result["whirlpool_learned"])
        game.state["party"] = 1
        game.ram.update(wPartySpecies=[253, 98, 0, 0, 0, 0], wPartyMon1Moves=[250, 0, 0, 0],
                        wPartyMon2Moves=[250, 0, 0, 0])
        self.assertFalse(game.tick(tracker)["whirlpool_learned"])
        game.ram["wPartySpecies"][0] = 98
        result = game.tick(tracker)
        self.assertTrue(result["whirlpool_learned"])
        self.assertEqual(result["whirlpool_status"]["party_slots"], [1])
        self.assertFalse(result["whirlpool_status"]["glacier_badge"])

    def test_glacier_seventh_badge_identity_and_learned_whirlpool_not_usage(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.ram["wJohtoBadges"] = 0x3f; game.tick(tracker)
        game.ram["wJohtoBadges"] |= 0x40; game.event("EVENT_BEAT_PRYCE")
        result = game.tick(tracker)
        self.assertEqual(result["johto_badges"], 7)
        self.assertIn("glacier", result["johto_badge_names"])
        self.assertNotIn("rising", result["johto_badge_names"])
        self.assertIn("pryce", result["gym_leaders_defeated"])
        self.assertTrue(result["whirlpool_status"]["glacier_badge"])
        self.assertFalse(result["whirlpool_learned"])
        self.assertFalse(result["success"])


class SurfProof(unittest.TestCase):
    def ready(self):
        game = FakeGame()
        tracker = ObjectiveTracker(game)
        self.configure_surf(game)
        game.tick(tracker)
        return game, tracker

    @staticmethod
    def configure_surf(game):
        game.state.update(map_name="ROUTE_40", party=1)
        game.event("EVENT_GOT_HM03_SURF")
        game.ram.update(wJohtoBadges=8, wPlayerState=4, wPlayerTileCollision=0x29,
                        wPartySpecies=[98, 0, 0, 0, 0, 0], wPartyMon1Moves=[57, 0, 0, 0])

    def test_water_permissions_match_gold_source(self):
        source = ROOT / "vendor/pokegold/data/collision/collision_permissions.asm"
        entries = [line.strip().split(";", 1)[0] for line in source.read_text().splitlines()
                   if line.strip().startswith("db ")]
        self.assertEqual(WATER_COLLISIONS, frozenset(i for i, row in enumerate(entries)
                                                   if "WATER_TILE" in row))

    def test_hm_only_does_not_prove_learning_or_use(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.event("EVENT_GOT_HM03_SURF")
        result = game.tick(tracker)
        self.assertTrue(result["surf_obtained"])
        self.assertFalse(result["surf_learned"])
        self.assertFalse(result["surf_used"])

    def test_egg_and_outside_party_do_not_supply_surf(self):
        for species in (0, 253, 255):
            with self.subTest(species=species):
                game = FakeGame(); tracker = ObjectiveTracker(game)
                self.configure_surf(game)
                game.ram["wPartySpecies"][0] = species
                # A second slot containing Surf is outside the active party.
                game.ram["wPartySpecies"][1] = 98
                game.ram["wPartyMon2Moves"] = [57, 0, 0, 0]
                game.tick(tracker); game.ram["wXCoord"] += 1
                result = game.tick(tracker)
                self.assertFalse(result["surf_learned"])
                self.assertFalse(result["surf_used"])

    def test_second_non_egg_member_can_supply_surf(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        self.configure_surf(game)
        game.state["party"] = 2
        game.ram["wPartySpecies"][:2] = [253, 98]
        game.ram["wPartyMon2Moves"] = [0, 57, 0, 0]
        result = game.tick(tracker)
        self.assertTrue(result["surf_learned"])
        self.assertEqual(result["surf_status"]["party_slots"], [2])

    def test_motionless_or_state_toggle_never_proves_usage(self):
        game, tracker = self.ready()
        self.assertTrue(tracker.result()["surf_learned"])
        for state in (4, 0, 4, 8, 8):
            game.ram["wPlayerState"] = state
            self.assertFalse(game.tick(tracker)["surf_used"])

    def test_real_water_motion_has_independent_milestone_and_evidence(self):
        for player_state, collision in ((4, 0x29), (8, 0x29), (4, 0x33)):
            with self.subTest(player_state=player_state, collision=collision):
                game, tracker = self.ready()
                game.ram.update(wPlayerState=player_state, wPlayerTileCollision=collision)
                game.tick(tracker)
                before = rank(tracker.result())
                game.ram["wXCoord"] += 1
                untouched = copy.deepcopy(game.__dict__)
                game.steps += 1; game.pyboy.frame_count += 24
                untouched["steps"] += 1; untouched["pyboy"].frame_count += 24
                result = tracker.update(game)
                self.assertEqual(game.__dict__, untouched)
                self.assertTrue(result["surf_used"])
                self.assertIn("surf_learned", result["story_milestones"])
                self.assertIn("surf_used", result["story_milestones"])
                self.assertGreater(rank(result), before)
                self.assertEqual(len(rank(result)), 7)
                self.assertFalse(result["success"])
                self.assertEqual(result["surf_usage_evidence"]["from"], [10, 10])
                self.assertEqual(result["surf_usage_evidence"]["to"], [11, 10])
                game.ram["wXCoord"] += 1; game.tick(tracker)
                self.assertEqual(sum(x["milestone"] == "surf_used" for x in tracker.timeline), 1)

    def test_water_entry_land_exit_and_land_motion_do_not_count(self):
        for previous_collision, current_collision in ((0, 0x29), (0x29, 0), (0, 0), (0x23, 0x23)):
            with self.subTest(before=previous_collision, after=current_collision):
                game, tracker = self.ready()
                game.ram["wPlayerTileCollision"] = previous_collision
                game.tick(tracker)
                game.ram.update(wPlayerTileCollision=current_collision, wXCoord=11)
                self.assertFalse(game.tick(tracker)["surf_used"])

    def test_destination_collision_lookahead_cannot_count_shore_entry(self):
        # Real diagnostic edge: Gold has destination WATER collision/state 4
        # while (15,23) still identifies Olivine shore. Require coordinates,
        # not that lookahead byte, to prove BOTH endpoints were water.
        shore = source_collision_at("OLIVINE_CITY", 15, 23)
        self.assertIsNotNone(shore)
        self.assertNotIn(shore, WATER_COLLISIONS)
        self.assertIn(source_collision_at("OLIVINE_CITY", 15, 24), WATER_COLLISIONS)
        self.assertIn(source_collision_at("OLIVINE_CITY", 15, 25), WATER_COLLISIONS)
        game = FakeGame(); tracker = ObjectiveTracker(game)
        self.configure_surf(game)
        game.state["map_name"] = "OLIVINE_CITY"
        game.ram.update(wXCoord=15, wYCoord=23, wPlayerTileCollision=0x29)
        result = game.tick(tracker)
        self.assertTrue(result["surf_status"]["water_tile"])
        self.assertFalse(result["surf_status"]["source_water_tile"])
        game.ram["wYCoord"] = 24
        self.assertFalse(game.tick(tracker)["surf_used"])
        game.ram["wYCoord"] = 25
        result = game.tick(tracker)
        self.assertTrue(result["surf_used"])
        self.assertEqual(result["surf_usage_evidence"]["from"], [15, 24])
        self.assertEqual(result["surf_usage_evidence"]["to"], [15, 25])
        self.assertEqual(result["surf_usage_evidence"]["source_tile_collisions"], [0x29, 0x29])

    def test_missing_source_or_out_of_bounds_coordinates_fail_closed(self):
        self.assertIsNone(source_collision_at("UNRECOGNIZED_MAP", 0, 0))
        self.assertIsNone(source_collision_at("OLIVINE_CITY", -1, 24))
        self.assertIsNone(source_collision_at("OLIVINE_CITY", 400, 24))
        for name, x in (("UNRECOGNIZED_MAP", 10), ("ROUTE_40", 400)):
            with self.subTest(map=name, x=x):
                game, tracker = self.ready()
                game.state["map_name"] = name; game.ram["wXCoord"] = x
                game.tick(tracker); game.ram["wXCoord"] += 1
                result = game.tick(tracker)
                self.assertIsNone(result["surf_status"]["source_tile_collision"])
                self.assertFalse(result["surf_used"])

    def test_runtime_water_on_two_source_land_tiles_does_not_count(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        self.configure_surf(game); game.state["map_name"] = "OLIVINE_CITY"
        game.ram.update(wXCoord=15, wYCoord=22)
        game.tick(tracker); game.ram["wYCoord"] = 23
        result = game.tick(tracker)
        self.assertTrue(result["surf_status"]["water_tile"])
        self.assertFalse(result["surf_status"]["source_water_tile"])
        self.assertFalse(result["surf_used"])

    def test_water_motion_requires_fog_badge_and_known_move_at_both_ends(self):
        for bad in ({"wJohtoBadges": 0}, {"wJohtoBadges": 4},
                    {"wPartyMon1Moves": [0] * 4}, {"wPlayerState": 0}):
            for endpoint in ("previous", "current"):
                with self.subTest(bad=bad, endpoint=endpoint):
                    game, tracker = self.ready()
                    if endpoint == "previous":
                        game.ram.update(bad); game.tick(tracker)
                        self.configure_surf(game)
                    else:
                        game.ram.update(bad)
                    game.ram["wXCoord"] += 1
                    self.assertFalse(game.tick(tracker)["surf_used"])

    def test_battle_or_map_transition_does_not_count(self):
        for previous_battle, current_battle in ((0, 1), (1, 0), (2, 0), (2, 2)):
            with self.subTest(before=previous_battle, after=current_battle):
                game, tracker = self.ready()
                game.state["battle"] = previous_battle; game.tick(tracker)
                game.state["battle"] = current_battle; game.ram["wXCoord"] += 1
                self.assertFalse(game.tick(tracker)["surf_used"])
        game, tracker = self.ready()
        game.state["map_name"] = "ROUTE_41"; game.ram["wXCoord"] += 1
        self.assertFalse(game.tick(tracker)["surf_used"])

    def test_preloaded_diagnostic_exposes_status_without_earned_surf(self):
        game = FakeGame(); self.configure_surf(game)
        with self.assertRaises(ValueError):ObjectiveTracker(game)
        tracker = ObjectiveTracker(game, strict_start=False)
        game.ram["wXCoord"] += 1; result = game.tick(tracker)
        self.assertEqual(result["surf_status"]["party_slots"], [1])
        self.assertFalse(result["surf_learned"])
        self.assertFalse(result["surf_used"])
        self.assertFalse(result["start_verified"])

    def test_duplicate_missing_or_reset_observations_cannot_supply_motion(self):
        for step_change in (0, 2, -1):
            with self.subTest(step_change=step_change):
                game, tracker = self.ready()
                game.steps += step_change; game.ram["wXCoord"] += 1
                self.assertFalse(tracker.update(game)["surf_used"])

    def test_good_rod_is_event_grounded(self):
        game = FakeGame(); tracker = ObjectiveTracker(game)
        game.state["map_name"] = "OLIVINE_GOOD_ROD_HOUSE"
        self.assertFalse(game.tick(tracker)["good_rod_obtained"])
        game.event("EVENT_GOT_GOOD_ROD")
        result = game.tick(tracker)
        self.assertTrue(result["good_rod_obtained"])
        self.assertIn("good_rod_obtained", result["story_milestones"])
        self.assertFalse(result["success"])


@unittest.skipUnless(os.environ.get("GOLD_RUN_CANONICAL_SMOKE") == "1",
                     "Exclusive emulator smoke is opt-in; never overlap an active fleet")
class ActualCanonicalStartProof(unittest.TestCase):
    def test_actual_asset_normal_reset_accepts_only_source_initialized_flags(self):
        import hashlib
        from gold_env import GoldEnv
        from policy_lab.objectives import _read_state
        asset = ROOT / "assets/new_bark.state"
        before_hash = hashlib.sha256(asset.read_bytes()).hexdigest()
        game = GoldEnv(evaluation=True)
        try:
            game.reset(seed=4110400)
            state = _read_state(game)
            self.assertEqual({event for event, value in state["events"].items() if value},
                             INITIAL_NON_PROGRESS_FLAGS)
            result = ObjectiveTracker(game).result()
            self.assertTrue(result["start_verified"])
            self.assertEqual(result["steps"], 0)
            self.assertEqual(result["story_milestones"], [])
            self.assertFalse(result["success"])
        finally:
            game.close()
        self.assertEqual(hashlib.sha256(asset.read_bytes()).hexdigest(), before_hash)


if __name__ == "__main__":
    unittest.main()
