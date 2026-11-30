"""Pure fake-screen regressions. Does not create an emulator."""
import unittest
from copy import deepcopy
from policy_lab.hm_teaching import StrengthTeaching, party_strength, replacement_slot
from policy_lab.verify_surf_acquisition import Env


class StrengthTeachingTests(unittest.TestCase):
    def setUp(self):
        self.env = Env(); self.helper = StrengthTeaching()
        self.env.memory['wTMsHMs'][53] = 1
        self.env.memory['wPutativeTMHMMove'] = 70
        self.env.memory['wPartyMon1Moves'] = [15, 52, 108, 98]
        self.env.captured((57, 43, 11, 106))

    def test_waits_for_actual_hm_not_event_or_badge(self):
        self.env.memory['wTMsHMs'][53] = 0
        self.assertIsNone(self.helper(self.env)); self.assertFalse(self.helper.owns_menu)
        self.assertEqual(self.helper.phase, 'waiting_hm04')
        self.assertIsNone(self.helper.failure)

    def test_prefers_actual_water_party_slot_and_skips_egg(self):
        self.env.memory['wPartyMon2Moves'] = [70, 0, 0, 0]
        self.assertEqual(party_strength(self.env), (None, 3))
        self.env.memory['wPartySpecies'][2] = 222
        self.assertEqual(party_strength(self.env), (None, 3))
        self.env.memory['wPartySpecies'][2] = 120  # Staryu is not Strength-compatible.
        self.assertEqual(party_strength(self.env), (None, 1))

    def test_cyndaquil_togepi_staryu_rejected_without_fake_progress(self):
        self.env.memory['wPartySpecies'] = [155, 175, 120, 0, 0, 0]
        self.assertIsNone(self.helper(self.env)); self.assertFalse(self.helper.complete)
        self.assertIn('no_compatible', self.helper.failure)

    def test_preserves_hms_ember_smokescreen_and_all_damage_when_status_available(self):
        self.assertEqual(replacement_slot([57, 43, 11, 106]), 3)
        self.assertEqual(replacement_slot([15, 52, 108, 98]), 3)
        self.assertIsNone(replacement_slot([15, 57, 70, 250]))
        self.assertIsNone(replacement_slot([52, 53, 172, 108]))

    def test_skips_candidate_without_safe_replacement_and_uses_lead(self):
        self.env.memory['wPartyMon3Moves'] = [15, 57, 127, 250]
        self.assertEqual(party_strength(self.env), (None, 1))
        self.env.memory['wPartyMon1Moves'] = [15, 52, 108, 53]
        self.assertIsNone(self.helper(self.env)); self.assertIn('safe_move_space', self.helper.failure)

    def test_actual_known_move_completes_without_claiming_field_use(self):
        self.env.memory['wPartyMon3Moves'] = [57, 70, 11, 106]
        self.assertIsNone(self.helper(self.env))
        self.assertTrue(self.helper.complete); self.assertEqual(self.helper.learned_slot, 3)
        self.assertFalse(self.helper.owns_menu)

    def test_no_battle_interference_even_with_teaching_labels(self):
        self.env.state['battle'] = 2
        self.env.screen([(14, 'WHICH MOVE'), (16, 'FORGOTTEN')])
        self.assertIsNone(self.helper(self.env)); self.assertEqual(self.helper.buttons, 0)

    def test_visible_start_menu_precedes_script_mode(self):
        self.env.memory['wScriptMode'] = 1
        self.env.screen([(2, '>POKEDEX'), (4, 'POKEMON'), (6, 'PACK'), (10, 'SAVE'), (12, 'OPTION')])
        self.assertEqual(self.helper(self.env), 0)
        self.env.screen()
        self.assertEqual(self.helper(self.env), 0)  # Never confirm blank START.

    def test_pack_header_pocket_switch_and_hm_list_selection(self):
        self.env.screen([(2, '>GOOD ROD'), (4, 'CANCEL')], pack=True)
        self.env.memory['wCurPocket'] = 2
        self.assertEqual(self.helper(self.env), 2)
        self.env.memory['wCurPocket'] = 3
        self.env.screen([(2, '>H3 SURF'), (4, 'H4 STRENGTH'), (6, 'CANCEL')], pack=True)
        self.assertEqual(self.helper(self.env), 0)
        self.env.screen([(2, 'H3 SURF'), (4, '>H4 STRENGTH'), (6, 'CANCEL')], pack=True)
        self.assertEqual(self.helper(self.env), 4)

    def test_scroll_offscreen_hm_uses_real_owned_hm_position(self):
        self.env.memory['wTMsHMs'][0:6] = [1]*6
        self.env.memory.update(wCurPocket=3, wMenuCursorY=2, wTMHMPocketScrollPosition=0)
        self.env.screen([(2, '01 DYNAMICPUNCH'), (4, '>02 HEADBUTT')], pack=True)
        self.assertEqual(self.helper(self.env), 0)

    def test_only_hm04_use_and_intended_yes_questions(self):
        self.env.screen([(7, '>USE'), (9, 'QUIT')], pack=True)
        self.env.memory['wCurItem'] = 0xf5
        self.assertEqual(self.helper(self.env), 5)
        self.env.memory['wCurItem'] = 0xf6
        self.assertEqual(self.helper(self.env), 4)
        for text, expected in [('TEACH SURF', 0), ('TEACH STRENGTH', 4), ('STOP LEARNING', 0)]:
            self.env.screen([(8, '>YES'), (10, 'NO'), (14, text)])
            self.assertEqual(self.helper(self.env), expected)
        self.env.screen([(8, '>YES'), (10, 'NO'), (14, 'DELETE AN OLDER'), (16, 'FOR STRENGTH?')])
        self.assertEqual(self.helper(self.env), 4)

    def test_party_cursor_selects_actual_slot_not_stale_able_dialogue(self):
        self.env.memory['wScriptMode'] = 1
        self.env.screen([(1, '>QUILAVA NOT ABLE'), (3, 'EGG'), (5, 'KRABBY ABLE'), (8, 'CANCEL'), (14, 'TEACH WHICH')])
        self.assertEqual(self.helper(self.env), 0)
        self.env.memory['wMenuCursorY'] = 3
        self.assertEqual(self.helper(self.env), 4)
        self.env.screen([(1, 'QUILAVA NOT ABLE'), (5, 'KRABBY ABLE'), (8, 'CANCEL'), (14, 'K')])
        self.assertEqual(self.helper(self.env), 4)

    def test_move_forgetting_checks_party_identity_and_preserves_surf(self):
        self.env.memory['wCurPartyMon'] = 2
        self.env.screen([(14, 'WHICH MOVE SHOULD'), (16, 'BE FORGOTTEN?')])
        self.assertEqual(self.helper(self.env), 0)
        self.env.memory['wMenuCursorY'] = 4
        self.assertEqual(self.helper(self.env), 4)
        self.env.memory['wCurPartyMon'] = 0
        self.assertIsNone(self.helper(self.env)); self.assertIn('unexpected_party', self.helper.failure)

    def test_party_change_blocks_instead_of_teaching_wrong_mon(self):
        self.helper(self.env)
        self.env.memory['wPartySpecies'][2] = 120
        self.assertIsNone(self.helper(self.env)); self.assertIn('identity_changed', self.helper.failure)

    def test_forget_prompt_for_another_move_is_not_hijacked(self):
        self.env.memory.update(wCurPartyMon=2, wPutativeTMHMMove=57)
        self.env.screen([(14, 'WHICH MOVE SHOULD'), (16, 'BE FORGOTTEN?')])
        self.assertIsNone(self.helper(self.env))
        self.assertIn('unexpected_pending_move', self.helper.failure)

    def test_learned_move_and_menu_cleanup_required_for_completion(self):
        self.helper(self.env)
        self.env.memory['wPartyMon3Moves'] = [57, 43, 11, 70]
        self.env.screen([(2, '>H4 STRENGTH'), (6, 'CANCEL')], pack=True)
        self.assertEqual(self.helper(self.env), 5)
        self.assertFalse(self.helper.complete); self.assertEqual(self.helper.learned_slot, 3)
        self.env.screen()
        self.assertEqual(self.helper(self.env), 5)
        self.assertEqual(self.helper(self.env), 5)
        self.assertIsNone(self.helper(self.env)); self.assertTrue(self.helper.complete)

    def test_bound_and_read_only_memory(self):
        self.helper = StrengthTeaching(max_actions=1)
        before = deepcopy(self.env.memory)
        self.assertEqual(self.helper(self.env), 6)
        self.assertEqual(before, self.env.memory)
        self.assertIsNone(self.helper(self.env)); self.assertIn('budget', self.helper.failure)
        self.assertEqual(before, self.env.memory)


if __name__ == '__main__': unittest.main()
