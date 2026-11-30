"""Fake-screen tests for narrow Swift refusal; no emulator."""
import unittest
from policy_lab.levelup_guard import preserve_fire_action
from policy_lab.verify_surf_acquisition import Env


class FireGuardTests(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.env.state['battle'] = 2
        self.env.memory.update(wPutativeTMHMMove=129, wCurPartyMon=0)
        self.env.memory['wPartyMon1Moves'] = [172, 15, 108, 70]
        self.env.screen([(12, 'DELETE AN OLDER'), (13, 'MOVE TO MAKE ROOM?'),
                         (7, '>YES'), (8, 'NO')])

    def test_delete_prompt_chooses_no_with_real_down_zero(self):
        self.assertEqual(preserve_fire_action(self.env), 0)
        self.env.screen([(12, 'DELETE AN OLDER'), (13, 'MOVE TO MAKE ROOM?'),
                         (7, 'YES'), (8, '>NO')])
        self.assertEqual(preserve_fire_action(self.env), 4)

    def test_stop_prompt_chooses_yes(self):
        self.env.screen([(12, 'STOP LEARNING'), (13, 'SWIFT?'), (7, 'YES'), (8, '>NO')])
        self.assertEqual(preserve_fire_action(self.env), 3)
        self.env.screen([(12, 'STOP LEARNING'), (13, 'SWIFT?'), (7, '>YES'), (8, 'NO')])
        self.assertEqual(preserve_fire_action(self.env), 4)

    def test_accidental_forget_selector_cancels(self):
        self.env.screen([(4, '>FLAME WHEEL'), (6, 'CUT'), (12, 'WHICH MOVE SHOULD'), (13, 'BE FORGOTTEN?')])
        self.assertEqual(preserve_fire_action(self.env), 5)

    def test_real_learner_slot_not_lead_is_checked(self):
        self.env.memory['wCurPartyMon'] = 1
        self.env.memory['wPartySpecies'][1] = 98
        self.env.memory['wPartyMon2Moves'] = [11, 106, 57, 70]
        self.assertIsNone(preserve_fire_action(self.env))
        self.env.memory['wPartyMon2Moves'] = [52, 33, 108, 15]
        self.assertEqual(preserve_fire_action(self.env), 0)

    def test_empty_slot_no_fire_and_egg_do_not_intercept(self):
        for moves in ([172, 15, 108, 0], [33, 15, 108, 70]):
            self.env.memory['wPartyMon1Moves'] = moves
            self.assertIsNone(preserve_fire_action(self.env))
        self.env.memory['wPartyMon1Moves'] = [172, 15, 108, 70]
        self.env.memory['wPartySpecies'][0] = 253
        self.assertIsNone(preserve_fire_action(self.env))

    def test_stale_pending_id_does_not_intercept_combat_or_narration(self):
        for rows in ([(3, '>SWIFT'), (12, 'TYPE NORMAL')],
                     [(12, 'TYPHLOSION LEARNED'), (13, 'SWIFT')],
                     [(12, 'DID NOT LEARN'), (13, 'SWIFT')],
                     [(12, 'TYPHLOSION USED'), (13, 'SWIFT')],
                     [(12, 'STOP LEARNING'), (13, 'EMBER?'), (7, '>YES'), (8, 'NO')]):
            self.env.screen(rows)
            self.assertIsNone(preserve_fire_action(self.env))

    def test_other_new_move_and_outside_battle_do_not_intercept(self):
        self.env.memory['wPutativeTMHMMove'] = 53
        self.assertIsNone(preserve_fire_action(self.env))
        self.env.memory['wPutativeTMHMMove'] = 129
        self.env.state['battle'] = 0
        self.assertIsNone(preserve_fire_action(self.env))

    def test_invisible_or_hollow_cursor_does_not_guess(self):
        self.env.screen([(12, 'DELETE AN OLDER'), (13, 'MOVE TO MAKE ROOM?'), (7, 'YES'), (8, 'NO')])
        self.env.memory['wTilemap'][7*20] = 0xec
        self.assertIsNone(preserve_fire_action(self.env))

    def test_no_memory_mutation(self):
        import copy
        before = copy.deepcopy(self.env.memory)
        preserve_fire_action(self.env)
        self.assertEqual(self.env.memory, before)


if __name__ == '__main__': unittest.main()
