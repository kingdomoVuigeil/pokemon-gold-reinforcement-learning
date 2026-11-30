"""Focused fake-environment checks. Never starts an emulator."""
from copy import deepcopy
import unittest
from policy_lab.battle_tactics import BattleTactics, SMOKESCREEN


class Env:
    def __init__(self):
        self.state = dict(battle=2, map_name='AZALEA_TOWN')
        self.current_battle = dict(mode='trainer', start_action=100)
        self.memory = dict(wCurOTMon=1, wCurBattleMon=0, wEnemyAccLevel=7,
                           wEnemyMonSpecies=159)

    def read(self, name):
        return self.memory[name]


def info(**changes):
    result = dict(ids=[98, 43, SMOKESCREEN, 52], pp=[30, 30, 20, 25], hp=1.,
                  main=True, moves=False, x=1, y=1, disabled_move=0,
                  party=False, bag=False, naming=False)
    result.update(changes)
    return result


class BattleTacticsTests(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.tactic = BattleTactics()

    def test_actual_menu_navigation_and_two_successful_drops(self):
        self.assertEqual(self.tactic(self.env, info(x=2, y=2)), 3)
        self.assertEqual(self.tactic(self.env, info(x=2)), 1)
        self.assertEqual(self.tactic(self.env, info()), 4)
        self.assertEqual(self.tactic(self.env, info(main=False, moves=True, y=1)), 0)
        self.assertEqual(self.tactic(self.env, info(main=False, moves=True, y=3)), 4)
        self.env.memory['wEnemyAccLevel'] = 6
        first = info(pp=[30, 30, 19, 25], main=False, moves=False)
        self.assertIsNone(self.tactic(self.env, first))
        self.assertEqual((self.tactic.attempts, self.tactic.accuracy_drops), (1, 1))
        self.env.memory['wEnemyAccLevel'] = 5
        self.assertIsNone(self.tactic(self.env, info(pp=[30, 30, 18, 25])))
        self.assertEqual((self.tactic.attempts, self.tactic.accuracy_drops), (2, 2))

    def test_three_missed_pp_attempts_stop_but_held_buttons_do_not_count(self):
        for _ in range(20): self.tactic(self.env, info(main=False, moves=True, y=3))
        self.assertEqual(self.tactic.attempts, 0)
        self.assertEqual(self.tactic.total_pp_uses, 0)
        for remaining in (19, 18):
            self.assertEqual(self.tactic(self.env, info(pp=[30, 30, remaining, 25])), 4)
        self.assertIsNone(self.tactic(self.env, info(pp=[30, 30, 17, 25])))
        self.assertEqual(self.tactic.attempts, 3)

    def test_tracks_pp_even_when_low_hp_disabled_or_in_dialogue(self):
        self.tactic(self.env, info())
        self.assertIsNone(self.tactic(self.env, info(pp=[30, 30, 19, 25], hp=.4)))
        self.assertIsNone(self.tactic(self.env, info(pp=[30, 30, 18, 25], disabled_move=SMOKESCREEN)))
        self.assertIsNone(self.tactic(self.env, info(pp=[30, 30, 17, 25], main=False)))
        self.assertEqual(self.tactic.attempts, 3)
        self.assertIsNone(self.tactic(self.env, info(pp=[30, 30, 17, 25])))

    def test_only_croconaw_in_azalea_and_miltank_in_goldenrod_gym(self):
        for location, species, allowed in [('AZALEA_TOWN', 159, True),
                ('GOLDENROD_GYM', 241, True), ('GOLDENROD_GYM', 35, False),
                ('AZALEA_TOWN', 92, False), ('VIOLET_GYM', 159, False),
                ('GOLDENROD_CITY', 241, False)]:
            with self.subTest(location=location, species=species):
                self.env.state['map_name'] = location
                self.env.memory['wEnemyMonSpecies'] = species
                self.assertEqual(self.tactic(self.env, info()), 4 if allowed else None)

    def test_wild_battles_faint_party_naming_missing_disabled_and_empty_moves_yield(self):
        for changes in (dict(hp=.6), dict(hp=0), dict(party=True), dict(bag=True),
                        dict(naming=True), dict(forced_party_slot=2),
                        dict(disabled_move=SMOKESCREEN), dict(pp=[30, 30, 0, 25]),
                        dict(ids=[98, 43, 0, 52]), dict(main=False, moves=False),
                        dict(main=False, moves=True, y=0)):
            with self.subTest(changes=changes):
                self.assertIsNone(BattleTactics()(self.env, info(**changes)))
        self.env.state['battle'] = 1
        self.assertIsNone(self.tactic(self.env, info()))

    def test_budget_resets_for_new_opponent_and_new_battle(self):
        self.tactic(self.env, info())
        self.tactic(self.env, info(pp=[30, 30, 17, 25]))
        self.assertEqual(self.tactic.attempts, 3)
        self.env.memory['wCurOTMon'] = 2
        self.assertEqual(self.tactic(self.env, info(pp=[30, 30, 17, 25])), 4)
        self.assertEqual(self.tactic.attempts, 0)
        self.tactic(self.env, info(pp=[30, 30, 14, 25]))
        self.env.current_battle['start_action'] = 200
        self.assertEqual(self.tactic(self.env, info(pp=[30, 30, 14, 25])), 4)
        self.assertEqual(self.tactic.attempts, 0)
        self.assertEqual(self.tactic.total_pp_uses, 6)

    def test_two_drops_cap_even_if_enemy_started_above_neutral(self):
        self.env.memory['wEnemyAccLevel'] = 9
        self.tactic(self.env, info())
        self.env.memory['wEnemyAccLevel'] = 7
        self.assertIsNone(self.tactic(self.env, info(pp=[30, 30, 18, 25])))
        self.assertEqual(self.tactic.accuracy_drops, 2)

    def test_switch_does_not_count_another_pokemons_pp_as_attempts(self):
        self.tactic(self.env, info())
        self.env.memory['wCurBattleMon'] = 1
        self.tactic(self.env, info(pp=[30, 30, 4, 25]))
        self.assertEqual(self.tactic.attempts, 0)

    def test_removing_or_moving_smokescreen_does_not_fake_a_pp_use(self):
        self.tactic(self.env, info())
        self.tactic(self.env, info(ids=[98, 43, 0, 52], pp=[30, 30, 0, 25]))
        self.tactic(self.env, info(pp=[30, 30, 10, 25]))
        self.tactic(self.env, info(ids=[SMOKESCREEN, 43, 98, 52], pp=[5, 30, 30, 25]))
        self.assertEqual(self.tactic.attempts, 0)
        self.assertEqual(self.tactic.total_pp_uses, 0)

    def test_inputs_and_game_memory_are_unchanged(self):
        observation = info(main=False, moves=True, y=2)
        before = deepcopy((self.env.state, self.env.memory, self.env.current_battle, observation))
        self.assertEqual(self.tactic(self.env, observation), 0)
        self.assertEqual((self.env.state, self.env.memory, self.env.current_battle, observation), before)


if __name__ == '__main__':
    unittest.main()
