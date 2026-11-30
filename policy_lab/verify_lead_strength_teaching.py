"""Fake-screen regressions; no emulator execution."""
from copy import deepcopy
import unittest
from policy_lab.lead_strength_teaching import LeadStrengthTeaching
from policy_lab.verify_surf_acquisition import Env


class LeadStrengthTests(unittest.TestCase):
    def setUp(self):
        self.env = Env(); self.helper = LeadStrengthTeaching()
        self.env.memory.update(wPutativeTMHMMove=70, wCurPartyMon=0)
        self.env.memory['wTMsHMs'][53] = 1
        self.env.memory['wPartySpecies'][0] = 157
        self.env.memory['wPartyMon1Moves'] = [172, 15, 108, 52]
        self.env.captured((57, 70, 11, 106))

    def test_explicit_activation_required_and_then_latched(self):
        self.assertIsNone(self.helper(self.env)); self.assertFalse(self.helper.owns_menu)
        self.assertEqual(self.helper(self.env, enabled=True), 6)
        self.assertTrue(self.helper.enabled)
        self.env.screen([(2, '>POKEDEX'), (6, 'PACK'), (10, 'SAVE'), (12, 'OPTION')])
        self.env.memory['wScriptMode'] = 1
        self.assertEqual(self.helper(self.env), 0)

    def test_carrier_strength_does_not_substitute_for_actual_lead_strength(self):
        self.helper(self.env, enabled=True)
        self.assertFalse(self.helper.complete); self.assertIsNone(self.helper.learned_slot)
        self.assertEqual(self.helper.target_slot, 1)

    def test_no_trainer_battle_interference(self):
        self.env.state['battle'] = 2
        self.assertIsNone(self.helper(self.env, enabled=True)); self.assertEqual(self.helper.buttons, 0)

    def test_actual_compatibility_stronger_fire_and_inventory_required(self):
        for species, moves, hm in [(155, [172, 15, 108, 52], 1),
                                   (157, [33, 15, 108, 52], 1),
                                   (157, [172, 15, 108, 98], 1),
                                   (157, [172, 15, 108, 52], 0)]:
            helper = LeadStrengthTeaching()
            self.env.memory['wPartySpecies'][0] = species
            self.env.memory['wPartyMon1Moves'] = moves
            self.env.memory['wTMsHMs'][53] = hm
            self.assertIsNone(helper(self.env, enabled=True)); self.assertIsNotNone(helper.failure)
        self.env.memory['wPartySpecies'][0] = 156
        self.env.memory['wPartyMon1Moves'] = [53, 15, 108, 52]
        self.env.memory['wTMsHMs'][53] = 1
        self.assertEqual(LeadStrengthTeaching()(self.env, enabled=True), 6)

    def test_selects_lead_instead_of_compatible_carrier(self):
        self.env.screen([(1, 'TYPHLOSION ABLE'), (5, '>KRABBY LEARNED'), (8, 'CANCEL'), (14, 'TEACH WHICH')])
        self.env.memory['wMenuCursorY'] = 3
        self.assertEqual(self.helper(self.env, enabled=True), 3)
        self.env.memory['wMenuCursorY'] = 1
        self.assertEqual(self.helper(self.env), 4)

    def test_replaces_only_actual_ember_slot_preserving_every_other_move(self):
        self.env.screen([(14, 'WHICH MOVE SHOULD'), (16, 'BE FORGOTTEN?')])
        before = deepcopy(self.env.memory)
        self.assertEqual(self.helper(self.env, enabled=True), 0)
        self.env.memory['wMenuCursorY'] = 4
        self.assertEqual(self.helper(self.env), 4)
        self.assertEqual(self.env.memory['wPartyMon1Moves'], before['wPartyMon1Moves'])
        self.assertEqual(self.env.memory['wPartyMon3Moves'], before['wPartyMon3Moves'])

    def test_forget_requires_actual_pending_move_and_party(self):
        self.env.screen([(14, 'WHICH MOVE SHOULD'), (16, 'BE FORGOTTEN?')])
        for field, value in [('wPutativeTMHMMove', 57), ('wCurPartyMon', 2)]:
            helper = LeadStrengthTeaching(); previous = self.env.memory[field]
            self.env.memory[field] = value
            self.assertIsNone(helper(self.env, enabled=True)); self.assertIsNotNone(helper.failure)
            self.env.memory[field] = previous

    def test_hm04_menu_and_wrong_confirmation_guards(self):
        self.env.screen([(7, '>USE'), (9, 'QUIT')], pack=True)
        self.env.memory['wCurItem'] = 0xf5
        self.assertEqual(self.helper(self.env, enabled=True), 5)
        self.env.memory['wCurItem'] = 0xf6
        self.assertEqual(self.helper(self.env), 4)
        self.env.screen([(8, '>YES'), (10, 'NO'), (14, 'TEACH SURF')])
        self.assertEqual(self.helper(self.env), 0)

    def test_actual_lead_move_and_cleanup_for_completion(self):
        self.helper(self.env, enabled=True)
        self.env.memory['wPartyMon1Moves'] = [172, 15, 108, 70]
        self.env.screen([(2, '>H4 STRENGTH'), (6, 'CANCEL')], pack=True)
        self.assertEqual(self.helper(self.env), 5); self.assertFalse(self.helper.complete)
        self.env.screen()
        self.assertEqual(self.helper(self.env), 5)
        self.assertEqual(self.helper(self.env), 5)
        self.assertIsNone(self.helper(self.env)); self.assertTrue(self.helper.complete)
        self.assertEqual(self.helper.learned_slot, 1)

    def test_bound_and_blank_start_transition(self):
        self.helper = LeadStrengthTeaching(max_actions=1)
        self.env.memory['wScriptMode'] = 1
        before = deepcopy(self.env.memory)
        self.assertEqual(self.helper(self.env, enabled=True), 0)
        self.assertEqual(self.env.memory, before)
        self.assertIsNone(self.helper(self.env)); self.assertIn('budget', self.helper.failure)


if __name__ == '__main__': unittest.main()
