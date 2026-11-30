"""Read-only fake-environment capture regressions; no emulator."""
import unittest
from policy_lab.red_gyarados_capture import RedGyaradosCapture, red_encounter
from policy_lab.verify_surf_acquisition import Env, main


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.env.state.update(map_name='LAKE_OF_RAGE', battle=1, enemy_hp=100, enemy_max_hp=100)
        self.env.memory.update(wEnemyMonSpecies=130, wBattleType=7)
        self.info = main(enemy_hp=1, ids=[70, 15, 108, 172], pp=[15, 30, 20, 25],
                         power=[80, 50, 0, 90], effect=[1, 1, 1, .5])
        self.helper = RedGyaradosCapture()

    def test_exact_scripted_encounter_only(self):
        for field, value in [('wBattleType', 0), ('wEnemyMonSpecies', 98)]:
            old = self.env.memory[field]; self.env.memory[field] = value
            self.assertFalse(red_encounter(self.env)); self.assertIsNone(self.helper(self.env, self.info))
            self.env.memory[field] = old
        self.env.state['battle'] = 2
        self.assertIsNone(self.helper(self.env, self.info))
        self.env.state.update(battle=1, map_name='ROUTE_43')
        self.assertIsNone(self.helper(self.env, self.info))
        self.assertFalse(self.helper._engaged)

    def test_missing_damage_stats_captures_full_hp_and_never_run(self):
        self.assertEqual(self.helper(self.env, self.info), 0)
        self.info.update(x=2, y=2)
        self.assertEqual(self.helper(self.env, self.info), 1)
        self.info['x'] = 1
        self.assertEqual(self.helper(self.env, self.info), 4)

    def test_graphics_pack_and_great_ball_preference(self):
        self.env.memory.update(wNumBalls=3, wBalls=[2, 2, 4, 3, 5, 5], wCurPocket=1)
        self.env.screen([(3, '>ULTRA BALL'), (5, 'GREAT BALL'), (7, 'POKE BALL')], pack=True)
        self.assertEqual(self.helper(self.env, main(main=False, hp=1)), 0)
        self.env.screen([(3, 'ULTRA BALL'), (5, '>GREAT BALL'), (7, 'POKE BALL')], pack=True)
        self.assertEqual(self.helper(self.env, main(main=False)), 4)

    def test_submenu_requires_ball_identity_and_visible_use(self):
        self.env.screen([(6, '>USE'), (8, 'QUIT')])
        self.env.memory['wCurItem'] = 59
        self.assertEqual(self.helper(self.env, main(main=False)), 5)
        self.env.memory['wCurItem'] = 4
        self.assertEqual(self.helper(self.env, main(main=False)), 4)

    def test_six_actual_debits_stop_optional_capture(self):
        self.env.memory['wBalls'] = [4, 10]
        self.helper(self.env, self.info)
        for remaining in (9, 8, 7, 6, 5):
            self.env.memory['wBalls'] = [4, remaining]
            self.helper(self.env, self.info)
        self.assertEqual(self.helper.total_ball_uses, 5)
        self.env.memory['wBalls'] = [4, 4]
        self.assertIsNone(self.helper(self.env, self.info))
        self.assertEqual(self.helper.total_ball_uses, 6)
        self.assertEqual(self.helper.failure, 'optional_capture_ball_budget_exhausted')
        self.assertFalse(self.helper.owns_menu)

    def test_clicks_without_inventory_debit_are_not_ball_uses(self):
        for _ in range(10): self.helper(self.env, self.info)
        self.assertEqual(self.helper.total_ball_uses, 0)

    def test_new_party_member_proves_catch_and_delayed_debit(self):
        self.helper(self.env, self.info)
        self.env.state['battle'] = 0
        self.env.memory.update(wBalls=[4, 4], wPartyCount=3)
        self.env.memory['wPartySpecies'][2] = 130
        self.env.screen([(10, 'NICKNAME'), (12, '>YES'), (13, 'NO')])
        self.assertEqual(self.helper(self.env, self.info), 0)
        self.assertTrue(self.helper.caught)
        self.assertEqual(self.helper.total_ball_uses, 1)
        self.env.screen()
        for _ in range(3): self.helper(self.env, self.info)
        self.assertEqual(self.helper.phase, 'complete')

    def test_preexisting_gyarados_or_red_scale_is_not_catch(self):
        self.env.memory['wPartySpecies'][0] = 130
        self.helper(self.env, self.info)
        self.env.state['battle'] = 0
        self.env.memory['wWildMon'] = 130
        self.assertIsNone(self.helper(self.env, self.info))
        self.assertFalse(self.helper.caught)
        self.assertEqual(self.helper.failure, 'encounter_ended_without_new_party_gyarados')

    def test_final_ball_party_addition_on_first_inactive_frame_is_recognized(self):
        self.env.memory['wBalls'] = [4, 6]
        self.helper(self.env, self.info)
        for remaining in range(5, -1, -1):
            self.env.memory['wBalls'] = [4, remaining]
            self.helper(self.env, self.info)
        self.assertEqual(self.helper.total_ball_uses, 6)
        self.assertEqual(self.helper.phase, 'yield_combat')
        # Actual party update can trail the ball debit and battle-mode change.
        self.env.state['battle'] = 0
        self.env.memory['wPartyCount'] = 3
        self.env.memory['wPartySpecies'][2] = 130
        self.env.screen([(10, 'NICKNAME'), (12, '>YES'), (13, 'NO')])
        self.assertEqual(self.helper(self.env, self.info), 0)
        self.assertTrue(self.helper.caught)
        self.assertEqual(self.helper.phase, 'cleanup')
        self.env.screen()
        for _ in range(3): self.helper(self.env, self.info)
        self.assertEqual(self.helper.phase, 'complete')

    def test_closed_failed_encounter_ignores_later_unrelated_capture(self):
        self.helper(self.env, self.info)
        self.env.state['battle'] = 0
        self.assertIsNone(self.helper(self.env, self.info))
        self.assertFalse(self.helper.caught)
        self.env.state.update(map_name='ROUTE_42', battle=1)
        self.env.memory.update(wBattleType=4, wPartyCount=3)
        self.env.memory['wPartySpecies'][2] = 130
        self.env.screen([(10, 'NICKNAME'), (12, '>YES'), (13, 'NO')])
        self.assertIsNone(self.helper(self.env, self.info))
        self.assertFalse(self.helper.caught)
        self.assertFalse(self.helper.owns_menu)
        self.env.state['battle'] = 0
        self.assertIsNone(self.helper(self.env, self.info))
        self.assertFalse(self.helper.caught)

    def test_budget_failure_closes_after_first_inactive_noncapture(self):
        self.env.memory['wBalls'] = [4, 6]
        self.helper(self.env, self.info)
        self.env.memory['wBalls'] = [4, 0]
        self.helper(self.env, self.info)
        self.env.state['battle'] = 0
        self.assertIsNone(self.helper(self.env, self.info))
        self.env.memory['wPartyCount'] = 3
        self.env.memory['wPartySpecies'][2] = 130
        self.assertIsNone(self.helper(self.env, self.info))
        self.assertFalse(self.helper.caught)

    def test_party_full_no_stock_and_button_bounds_yield(self):
        self.env.memory['wPartyCount'] = 6
        self.assertIsNone(self.helper(self.env, self.info))
        self.assertIn('party_full', self.helper.failure)
        self.env.memory.update(wPartyCount=2, wNumBalls=0)
        helper = RedGyaradosCapture()
        self.assertIsNone(helper(self.env, self.info)); self.assertIn('balls_exhausted', helper.failure)
        self.env.memory.update(wNumBalls=1)
        helper = RedGyaradosCapture(max_actions=1)
        helper(self.env, self.info)
        self.assertIsNone(helper(self.env, self.info)); self.assertIn('button_budget', helper.failure)

    def test_forced_switch_yields_without_selecting_run(self):
        self.info['forced_party_slot'] = 3
        self.assertIsNone(self.helper(self.env, self.info))
        self.assertFalse(self.helper.owns_menu)

    def safe_stats(self):
        self.env.memory.update(wBattleMonLevel=15, wBattleMonAttack=[0, 20],
            wBattleMonSpclAtk=[0, 20], wEnemyMonDefense=[0, 100], wEnemyMonSpclDef=[0, 100])

    def test_one_pp_consuming_weakening_turn_then_capture_even_if_missed(self):
        self.safe_stats()
        self.assertIsNone(self.helper(self.env, self.info))
        self.assertEqual(self.helper.phase, 'weaken')
        self.info['pp'][0] -= 1
        self.assertEqual(self.helper(self.env, self.info), 0)
        self.assertEqual(self.helper.phase, 'capture')

    def test_hp_drop_or_battler_change_ends_weakening(self):
        self.safe_stats(); self.helper(self.env, self.info)
        self.env.state['enemy_hp'] = 90
        self.assertEqual(self.helper(self.env, self.info), 0)
        self.assertEqual(self.helper.phase, 'capture')
        helper = RedGyaradosCapture(); helper(self.env, self.info)
        self.env.memory['wCurBattleMon'] = 1
        self.assertEqual(helper(self.env, self.info), 0)

    def test_likely_ko_and_unknown_moves_skip_weakening(self):
        self.safe_stats(); self.env.memory['wBattleMonAttack'] = [0, 250]
        self.assertEqual(self.helper(self.env, self.info), 0)
        self.assertEqual(self.helper.phase, 'capture')
        self.safe_stats(); self.info['ids'][0] = 999
        helper = RedGyaradosCapture()
        self.assertEqual(helper(self.env, self.info), 0)


if __name__ == '__main__': unittest.main()
