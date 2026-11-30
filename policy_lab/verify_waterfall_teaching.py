"""HM07 regressions use fake screens only; no emulator."""
import unittest
from copy import deepcopy
from policy_lab.waterfall_teaching import WaterfallTeaching, party_waterfall, replacement_slot
from policy_lab.verify_surf_acquisition import Env


class WaterfallTests(unittest.TestCase):
    def setUp(self):
        self.env = Env(); self.helper = WaterfallTeaching()
        self.env.captured((57, 250, 145, 95))
        self.env.memory['wPartySpecies'][2] = 60
        self.env.memory['wTMsHMs'][56] = 1
        self.env.memory.update(wPutativeTMHMMove=127, wCurPartyMon=2)

    def test_actual_hm07_gate_and_actual_move_proof(self):
        self.env.memory['wTMsHMs'][56] = 0
        self.assertIsNone(self.helper(self.env)); self.assertFalse(self.helper.complete)
        self.env.memory['wPartyMon3Moves'][2] = 127
        self.assertIsNone(self.helper(self.env)); self.assertTrue(self.helper.complete)
        self.assertEqual(self.helper.learned_slot, 3)

    def test_source_compatible_carriers_not_krabby_or_egg(self):
        for species in (60, 61, 62, 186, 120, 121, 130, 118, 119):
            self.env.memory['wPartySpecies'][2] = species
            self.assertEqual(party_waterfall(self.env), (None, 3))
        for species in (98, 99, 222, 129, 253, 255, 0):
            self.env.memory['wPartySpecies'][2] = species
            self.assertEqual(party_waterfall(self.env), (None, None))

    def test_protected_moves_and_safe_replacement(self):
        self.assertEqual(replacement_slot([57, 250, 145, 95]), 2)
        self.assertIsNone(replacement_slot([15, 57, 70, 250]))
        self.assertIsNone(replacement_slot([52, 53, 172, 108]))

    def test_forget_exact_pending_move_and_party_identity(self):
        self.helper(self.env)
        self.env.screen([(12, 'WHICH MOVE'), (13, 'FORGOTTEN')])
        self.env.memory['wMenuCursorY'] = 3
        self.assertEqual(self.helper(self.env), 4)
        self.env.memory['wPutativeTMHMMove'] = 250
        self.assertIsNone(self.helper(self.env)); self.assertIn('pending_move', self.helper.failure)

    def test_forget_wrong_party_rejected(self):
        self.helper(self.env)
        self.env.screen([(12, 'WHICH MOVE'), (13, 'FORGOTTEN')])
        self.env.memory['wCurPartyMon'] = 0
        self.assertIsNone(self.helper(self.env)); self.assertIn('party_slot', self.helper.failure)

    def test_pack_and_correct_item_only(self):
        self.env.memory['wCurPocket'] = 3
        self.env.screen([(2, '>H6 WHIRLPOOL'), (4, 'H7 WATERFALL')], pack=True)
        self.assertEqual(self.helper(self.env), 0)
        self.env.screen([(6, '>USE'), (8, 'QUIT')], pack=True)
        self.env.memory['wCurItem'] = 0xf8
        self.assertEqual(self.helper(self.env), 5)
        self.env.memory['wCurItem'] = 0xf9
        self.assertEqual(self.helper(self.env), 4)

    def test_live_scrolled_prompt_and_right_overlay(self):
        self.env.screen([(3, '>POLIWAG ABLE'), (6, 'H4 STRENG'.ljust(14)+' YES'),
                         (8, 'H7 WATER'.ljust(14)+'>NO'), (14, 'MOVE TO MAKE ROOM'),
                         (16, 'FOR WATERFALL?')], pack=True)
        self.assertEqual(self.helper(self.env), 3)

    def test_cleanup_requires_actual_learned_move_and_closes_menu(self):
        self.helper(self.env)
        self.env.memory['wPartyMon3Moves'][2] = 127
        self.env.screen()
        self.assertEqual(self.helper(self.env), 5)
        self.assertEqual(self.helper(self.env), 5)
        self.assertIsNone(self.helper(self.env)); self.assertTrue(self.helper.complete)

    def test_bounded_and_no_memory_writes(self):
        before = deepcopy(self.env.memory)
        self.assertIsNone(WaterfallTeaching(max_actions=0)(self.env))
        self.helper(self.env)
        self.assertEqual(before, self.env.memory)

    def test_battle_has_other_owner(self):
        self.env.state['battle'] = 1
        self.assertIsNone(self.helper(self.env)); self.assertFalse(self.helper.owns_menu)


if __name__ == '__main__': unittest.main()
