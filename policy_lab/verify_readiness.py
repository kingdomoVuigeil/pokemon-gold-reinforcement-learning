"""Focused fake-environment readiness tests; no emulator."""
import unittest
from copy import deepcopy
from policy_lab.verify_surf_acquisition import Env, main
from policy_lab.waterfall_carrier import WaterfallCarrierAcquisition, compatible_party_slot
from policy_lab.whirlpool_teaching import WhirlpoolTeaching, party_whirlpool, replacement_slot


class CarrierTests(unittest.TestCase):
    def setUp(self):
        self.env = Env(); self.helper = WaterfallCarrierAcquisition()
        self.env.state.update(map_name='ECRUTEAK_CITY', x=27, y=16)
        self.env.memory.update(wPlayerDirection=4, wPlayerState=0)

    def engage(self):
        self.assertEqual(self.helper(self.env, enabled=True), 6)

    def wild(self, species=60, start=100):
        self.env.state['battle'] = 1
        self.env.memory.update(wEnemyMonSpecies=species, wBattleType=4)
        self.env.current_battle = {'start_action':start}

    def test_explicit_enable_and_real_existing_carrier(self):
        self.assertIsNone(self.helper(self.env))
        self.env.captured(); self.env.memory['wPartySpecies'][2] = 120
        self.assertIsNone(self.helper(self.env)); self.assertTrue(self.helper.complete)
        self.assertEqual(self.helper.compatible_slot, 3)

    def test_krabby_magikarp_corsola_and_egg_are_not_waterfall_candidates(self):
        self.env.memory.update(wPartyCount=5, wPartySpecies=[98, 129, 222, 253, 157, 0])
        self.env.memory['wPartyMon4Moves'] = [127, 0, 0, 0]
        self.assertIsNone(compatible_party_slot(self.env))

    def test_only_correct_city_shore_and_land_can_open_rod(self):
        for state in [dict(map_name='OLIVINE_CITY'), dict(x=26)]:
            old=deepcopy(self.env.state); self.env.state.update(state)
            self.assertIsNone(self.helper(self.env, enabled=True)); self.env.state=old
        self.env.memory['wPlayerState']=4
        self.assertIsNone(self.helper(self.env, enabled=True))
        self.assertEqual(self.helper.phase,'waiting_land')

    def test_start_menu_and_blank_transition_precede_generic_script(self):
        self.env.memory['wScriptMode']=1
        self.env.screen([(2,'>POKEDEX'),(6,'PACK'),(10,'SAVE'),(12,'OPTION')])
        self.assertEqual(self.helper(self.env,enabled=True),0)
        self.env.screen();self.assertEqual(self.helper(self.env),0)

    def test_graphic_pack_uses_actual_key_and_cast_not_double_counted(self):
        self.env.memory.update(wCurPocket=2,wCurItem=59)
        self.env.screen([(3,'>GOOD ROD')],pack=True)
        self.assertEqual(self.helper(self.env,enabled=True),4)
        self.env.screen([(6,'>USE'),(8,'QUIT')],pack=True)
        self.assertEqual(self.helper(self.env),4)
        self.assertEqual(self.helper(self.env),4)
        self.assertEqual(self.helper.casts,1)

    def test_target_only_fishing_capture_never_selects_run(self):
        self.engage();self.wild(129)
        self.assertIsNone(self.helper(self.env,main()))
        self.wild();self.assertEqual(self.helper(self.env,main()),0)
        self.assertEqual(self.helper(self.env,main(x=2,y=2)),1)
        self.assertEqual(self.helper(self.env,main(x=1,y=2)),4)
        self.assertEqual(self.helper.target_encounters,1)

    def test_capture_uses_actual_debits_and_new_party_for_completion(self):
        self.engage();self.wild();self.helper(self.env,main())
        self.env.memory.update(wBalls=[4,4],wPartyCount=3)
        self.env.memory['wPartySpecies'][2]=60
        self.env.state['battle']=0
        self.env.screen([(10,'NICKNAME'),(12,'>YES'),(13,'NO')])
        self.assertEqual(self.helper(self.env),0)
        self.assertEqual(self.helper.total_ball_uses,1)
        self.env.screen()
        for _ in range(3):self.helper(self.env)
        self.assertTrue(self.helper.complete);self.assertEqual(self.helper.compatible_slot,3)

    def test_no_balls_and_full_party_fail_explicitly(self):
        self.env.memory['wNumBalls']=0
        self.assertIsNone(self.helper(self.env,enabled=True));self.assertTrue(self.helper.needs_balls)
        self.env.memory.update(wNumBalls=1,wPartyCount=6)
        helper=WaterfallCarrierAcquisition()
        self.assertIsNone(helper(self.env,enabled=True));self.assertIn('party_full',helper.failure)

    def test_six_actual_balls_and_two_encounter_bounds(self):
        # Explicit smaller caller cap remains supported after default becomes12.
        self.helper=WaterfallCarrierAcquisition(max_balls=6)
        self.env.memory['wBalls']=[4,10]
        self.engage();self.wild();self.helper(self.env,main())
        self.env.memory['wBalls']=[4,4]
        self.assertIsNone(self.helper(self.env,main()));self.assertEqual(self.helper.total_ball_uses,6)
        self.assertIn('ball_budget',self.helper.failure)
        self.setUp();self.engage()
        for start in (100,200):
            self.wild(start=start);self.helper(self.env,main())
            self.env.state['battle']=0;self.helper(self.env)
        self.assertEqual(self.helper.target_encounters,2)
        self.assertIn('encounter_budget',self.helper.failure)

    def test_twenty_cast_and_action_caps(self):
        self.helper.casts=20
        self.assertIsNone(self.helper(self.env,enabled=True));self.assertIn('cast_budget',self.helper.failure)
        helper=WaterfallCarrierAcquisition(max_actions=0)
        self.assertIsNone(helper(self.env,enabled=True));self.assertIn('button_budget',helper.failure)


class WhirlpoolTests(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.helper=WhirlpoolTeaching()
        self.env.captured((57,70,11,106))
        self.env.memory['wTMsHMs'][55]=1
        self.env.memory.update(wPutativeTMHMMove=250,wCurPartyMon=2)

    def test_actual_hm06_and_move250_not_badges_or_event(self):
        self.env.memory['wTMsHMs'][55]=0
        self.assertIsNone(self.helper(self.env));self.assertFalse(self.helper.complete)
        self.env.memory['wPartyMon3Moves']=[57,70,250,106]
        self.assertIsNone(self.helper(self.env));self.assertTrue(self.helper.complete)
        self.assertEqual(self.helper.learned_slot,3)

    def test_source_compatible_carriers_and_protected_moves(self):
        self.assertEqual(party_whirlpool(self.env),(None,3))
        for species in (120,60,130,222):
            self.env.memory['wPartySpecies'][2]=species
            self.assertEqual(party_whirlpool(self.env),(None,3))
        self.assertEqual(replacement_slot([57,70,11,106]),3)
        self.assertIsNone(replacement_slot([15,57,70,127]))
        self.assertIsNone(replacement_slot([52,53,172,108]))

    def test_visible_hm06_select_and_wrong_submenu_rejected(self):
        self.env.memory['wCurPocket']=3
        self.env.screen([(2,'>H4 STRENGTH'),(4,'H6 WHIRLPOOL')],pack=True)
        self.assertEqual(self.helper(self.env),0)
        self.env.screen([(6,'>USE'),(8,'QUIT')],pack=True)
        self.env.memory['wCurItem']=0xf6;self.assertEqual(self.helper(self.env),5)
        self.env.memory['wCurItem']=0xf8;self.assertEqual(self.helper(self.env),4)

    def test_forget_requires_pending250_and_exact_target_slot(self):
        self.helper(self.env)
        self.env.screen([(12,'WHICH MOVE'),(13,'FORGOTTEN')])
        self.env.memory['wMenuCursorY']=4
        self.assertEqual(self.helper(self.env),4)
        self.env.memory['wPutativeTMHMMove']=70
        self.assertIsNone(self.helper(self.env));self.assertIn('pending_move',self.helper.failure)

    def test_battle_and_actual_party_change_do_not_delete(self):
        self.env.state['battle']=1
        self.assertIsNone(self.helper(self.env))
        self.env.state['battle']=0;self.helper(self.env)
        self.env.memory['wPartySpecies'][2]=129
        self.assertIsNone(self.helper(self.env));self.assertIn('identity_changed',self.helper.failure)

    def test_no_memory_writes(self):
        before=deepcopy(self.env.memory)
        self.helper(self.env)
        self.assertEqual(before,self.env.memory)


if __name__=='__main__':unittest.main()
