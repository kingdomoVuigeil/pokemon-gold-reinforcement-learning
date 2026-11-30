"""Fake-environment tests; no emulator, no memory writes by the controller."""
import unittest
from policy_lab.ball_supply import BallSupply
from policy_lab.verify_surf_acquisition import Env


class BallSupplyTests(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.env.memory.update(wMoney=[0, 0x17, 0x70], wBalls=[5, 0],
                               wCurItem=4, wItemQuantityChange=1)
        self.paths = []
        def path(env, targets, action):
            self.paths.append((targets, action)); return action
        self.shop = BallSupply(pathfinder=path)

    def mart(self):
        self.env.state.update(map_name='OLIVINE_MART', x=3, y=3)
        self.env.memory['wScriptMode'] = 1
        self.shop.activate()

    def test_explicit_activation_and_no_battle_interference(self):
        self.assertIsNone(self.shop(self.env))
        self.shop.activate(); self.env.state['battle'] = 1
        self.assertIsNone(self.shop(self.env)); self.assertEqual(self.shop.buttons, 0)
        self.env.state['battle'] = 0
        self.assertEqual(self.shop(self.env), 3)
        self.assertEqual(self.paths[-1], (((19, 17),), 3))

    def test_money_is_binary_and_low_money_is_bounded(self):
        self.env.memory['wMoney'] = [0, 0x04, 0xb0]  #1200, not BCD.
        self.shop(self.env, enabled=True)
        self.assertEqual(self.shop.planned_quantity, 2)
        other = BallSupply(); self.env.memory['wMoney'] = [0, 0, 100]
        self.assertIsNone(other(self.env, enabled=True)); self.assertIn('afford', other.failure)

    def test_menu_priority_over_script_and_correct_quantity_directions(self):
        self.mart(); self.env.screen([(1, ' BUY'), (3, '>SELL'), (5, ' QUIT')])
        self.assertEqual(self.shop(self.env), 3)
        self.env.screen([(5, '>GREAT BALL'), (7, ' SUPER POTION')])
        self.assertEqual(self.shop(self.env), 4)
        self.env.screen([(14, 'HOW MANY?')]); self.env.memory['wTilemap'][328] = 0xf1
        self.assertEqual(self.shop(self.env), 3)
        self.env.memory['wItemQuantityChange'] = 7
        self.assertEqual(self.shop(self.env), 0)
        self.env.memory['wItemQuantityChange'] = 5
        self.assertEqual(self.shop(self.env), 4)

    def test_confirm_rejects_wrong_item_or_quantity(self):
        self.mart(); self.env.screen([(8, '>YES'), (10, ' NO')])
        self.assertEqual(self.shop(self.env), 0)
        self.env.memory['wItemQuantityChange'] = 5; self.env.memory['wCurItem'] = 18
        self.assertEqual(self.shop(self.env), 0)
        self.env.memory['wCurItem'] = 4
        self.assertEqual(self.shop(self.env), 4); self.assertEqual(self.shop.phase, 'confirming')

    def test_actual_purchase_requires_ball_and_exact_money_delta_then_returns(self):
        self.mart(); self.env.memory['wItemQuantityChange'] = 5
        self.env.screen([(8, '>YES'), (10, ' NO')]); self.shop(self.env)
        self.assertFalse(self.shop.completed)
        self.env.memory.update(wBalls=[4, 5], wMoney=[0, 0x0b, 0xb8])
        self.assertEqual(self.shop(self.env), 5); self.assertEqual(self.shop.bought, 5)
        self.env.memory['wScriptMode'] = 0; self.env.screen()
        self.assertEqual(self.shop(self.env), 0)
        self.env.state.update(map_name='OLIVINE_CITY', x=19, y=18)
        self.shop(self.env); self.assertEqual(self.paths[-1], (((15, 23),), 0))
        self.env.state.update(x=15, y=23)
        self.assertIsNone(self.shop(self.env)); self.assertTrue(self.shop.completed)
        self.assertFalse(self.shop.activate())

    def test_inventory_alone_is_not_purchase_proof(self):
        self.mart(); self.shop(self.env)
        self.env.memory['wBalls'] = [4, 5]
        self.assertIsNone(self.shop(self.env)); self.assertIn('unexpected', self.shop.failure)

    def test_menu_failure_and_button_budget_do_not_loop(self):
        self.mart(); self.env.screen([(14, 'NOT ENOUGH MONEY')])
        self.assertIsNone(self.shop(self.env)); self.assertIn('rejected', self.shop.failure)
        bounded = BallSupply(max_actions=0); bounded.activate()
        self.assertIsNone(bounded(self.env)); self.assertIn('budget', bounded.failure)


if __name__ == '__main__': unittest.main()
