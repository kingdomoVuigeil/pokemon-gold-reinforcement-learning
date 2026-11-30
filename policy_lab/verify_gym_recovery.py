"""Fake-environment checks only: no emulator construction or RAM writes."""
from collections import deque
import unittest
from unittest.mock import patch

from policy_lab.gym_recovery import GymRecovery, GRASS_PAIR, EMBER
from policy_lab.navigation import nav, phase_edges


class Env:
    def __init__(self):
        self.state = dict(map_name='VIOLET_GYM', x=5, y=12, party=1,
                          badges=0, levels=[9], battle=0, story=[1, 1, 1])
        self.steps = 0
        self.battle_records = []
        self.current_battle = None
        self.species = 155
        self.moves = [33, 43, 108, 0]
        self.script = 0

    def read(self, name, count=1):
        if name == 'wPartyMon1Species': return self.species
        if name == 'wPartyMon1Moves': return list(self.moves)
        if name == 'wScriptMode': return self.script
        if name == 'wTilemap': return [0] * 360
        if name == 'wObjectStructs':
            raw = [0] * 520
            raw[0x10:0x12] = [self.state['x'] + 4, self.state['y'] + 4]
            return raw
        raise AssertionError(name)


class GymRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.helper = GymRecovery()

    def finish_battle(self, location='VIOLET_GYM', outcome='loss', mode='trainer'):
        env = self.env
        env.steps += 10
        env.state.update(map_name=location, battle=2 if mode == 'trainer' else 1)
        env.current_battle = dict(mode=mode, start_action=env.steps)
        self.assertIsNone(self.helper(env), 'Recovery overrode the battle policy')
        completed = dict(env.current_battle, outcome=outcome)
        env.current_battle = None
        env.battle_records.append(completed)
        env.steps += 10
        env.state.update(map_name='VIOLET_POKECENTER_1F', battle=0, x=3, y=7)
        return self.helper(env)

    def activate(self):
        self.assertIsNone(self.finish_battle())
        self.assertEqual(self.finish_battle(), 0)
        self.assertTrue(self.helper.active)

    def test_only_two_observed_violet_trainer_losses_trigger(self):
        self.finish_battle('CHERRYGROVE_CITY')  # earlier rival defeat
        self.finish_battle('VIOLET_GYM', outcome='win')
        self.finish_battle('ROUTE_31', mode='wild')
        self.assertEqual(self.helper.gym_losses, 0)
        self.activate()
        for _ in range(5): self.helper(self.env)
        self.assertEqual(self.helper.gym_losses, 2, 'Same record counted twice')
        self.assertEqual(self.helper.activations, 1)

    def test_historical_unattributed_losses_are_not_assumed_to_be_gym(self):
        self.env.battle_records = [dict(mode='trainer', outcome='loss', start_action=i) for i in range(3)]
        self.assertIsNone(self.helper(self.env))
        self.assertEqual(self.helper.gym_losses, 0)

    def test_routes_gym_center_city_and_gate_toward_grass(self):
        self.activate()
        cases = [('VIOLET_GYM', ((4, 15), (5, 15)), 0),
                 ('VIOLET_POKECENTER_1F', ((3, 7), (4, 7)), 0),
                 ('VIOLET_CITY', ((39, 24), (39, 25)), 2),
                 ('ROUTE_31_VIOLET_GATE', ((9, 4), (9, 5)), 2)]
        for name, targets, button in cases:
            with self.subTest(map=name), patch('policy_lab.gym_recovery.live_path', return_value=button) as path:
                self.env.state['map_name'] = name
                self.assertEqual(self.helper(self.env), button)
                path.assert_called_once_with(self.env, targets, button, weighted=True)

    def test_grass_pair_is_reciprocal_and_gate_reachable_in_matching_source(self):
        graph = phase_edges('ROUTE_31', 'violet')
        grid = nav.grid('ROUTE_31')
        a, b = GRASS_PAIR
        self.assertEqual(grid[a[1]][a[0]], nav.constants()['TALL_GRASS'])
        self.assertEqual(grid[b[1]][b[0]], nav.constants()['TALL_GRASS'])
        self.assertIn(b, graph[a])
        self.assertIn(a, graph[b])
        for start, goal in (((4, 6), a), (a, (4, 6)), (b, (4, 7))):
            seen = {start}
            queue = deque(seen)
            while queue:
                for neighbor in graph.get(queue.popleft(), ()):
                    if neighbor not in seen:
                        seen.add(neighbor)
                        queue.append(neighbor)
            self.assertIn(goal, seen, 'Grass route traps the player behind a ledge')

    def test_real_graph_buttons_alternate_two_grass_tiles(self):
        self.activate()
        for point, expected in ((GRASS_PAIR[0], 2), (GRASS_PAIR[1], 1)):
            self.env.state.update(map_name='ROUTE_31', x=point[0], y=point[1])
            self.assertEqual(self.helper(self.env), expected)

    def test_level_ember_badge_and_species_end_recovery(self):
        for change in ('level', 'ember', 'badge', 'species'):
            with self.subTest(change=change):
                self.setUp()
                self.activate()
                if change == 'level': self.env.state['levels'][0] = 12
                elif change == 'ember': self.env.moves[3] = EMBER
                elif change == 'badge': self.env.state['badges'] = 1
                else: self.env.species = 158
                self.assertIsNone(self.helper(self.env))
                self.assertFalse(self.helper.active)

    def test_outside_route_and_battle_yield_without_changing_party(self):
        self.activate()
        before = (self.env.species, list(self.env.moves), list(self.env.state['levels']))
        self.env.state['map_name'] = 'ELMS_LAB'
        self.assertIsNone(self.helper(self.env))
        self.env.state.update(map_name='ROUTE_31', battle=1)
        self.assertIsNone(self.helper(self.env))
        self.assertEqual((self.env.species, self.env.moves, self.env.state['levels']), before)

    def test_episode_reset_clears_loss_history(self):
        self.activate()
        self.env.steps = 0
        self.env.battle_records = []
        self.assertIsNone(self.helper(self.env))
        self.assertEqual(self.helper.gym_losses, 0)
        self.assertFalse(self.helper.active)


if __name__ == '__main__':
    unittest.main()
