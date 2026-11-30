"""Fake-environment Ecruteak restock bounds and purchase proof."""
import unittest
from policy_lab.ecruteak_ball_supply import EcruteakBallSupply
from policy_lab.verify_surf_acquisition import Env


class EcruteakSupplyTests(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.env.state.update(map_name='ECRUTEAK_CITY',x=27,y=16)
        self.env.memory.update(wMoney=list((5400).to_bytes(3,'big')),wBalls=[5,0],
            wCurItem=5,wItemQuantityChange=12,wPlayerDirection=4)
        self.paths=[]
        def path(env,targets,button):self.paths.append((targets,button));return button
        self.shop=EcruteakBallSupply(pathfinder=path)

    def mart(self):
        self.env.state.update(map_name='ECRUTEAK_MART',x=3,y=3)
        self.env.memory['wScriptMode']=1
        self.shop.activate()

    def test_explicit_activation_correct_entrance_and_no_battle_interference(self):
        self.assertIsNone(self.shop(self.env))
        self.assertEqual(self.shop(self.env,enabled=True),3)
        self.assertEqual(self.paths[-1],(((29,21),),3))
        self.env.state['battle']=1
        self.assertIsNone(self.shop(self.env))

    def test_binary_money_strict_reserve_affordable_quantity_and_stack_cap(self):
        self.env.memory['wMoney']=list((3400).to_bytes(3,'big'))
        self.shop(self.env,enabled=True)
        self.assertEqual(self.shop.planned_quantity,2)
        self.env.memory['wMoney']=list((3199).to_bytes(3,'big'))
        other=EcruteakBallSupply()
        self.assertIsNone(other(self.env,enabled=True));self.assertIn('reserve',other.failure)
        self.env.memory.update(wMoney=list((12000).to_bytes(3,'big')),wBalls=[5,98])
        other=EcruteakBallSupply(pathfinder=lambda *args:3)
        other(self.env,enabled=True);self.assertEqual(other.planned_quantity,1)

    def test_clerk_and_menu_priority(self):
        self.mart();self.env.memory['wScriptMode']=0
        self.env.memory['wPlayerDirection']=0
        self.assertEqual(self.shop(self.env),1)
        self.env.memory['wPlayerDirection']=8
        self.assertEqual(self.shop(self.env),4)
        self.env.memory['wScriptMode']=1
        self.env.screen([(1,' BUY'),(3,'>SELL'),(5,' QUIT')])
        self.assertEqual(self.shop(self.env),3)

    def test_actual_item_quantity_and_money_proof_then_correct_return(self):
        self.mart();self.env.screen([(8,'>YES'),(10,' NO')])
        self.assertEqual(self.shop(self.env),4)
        self.env.memory.update(wBalls=[5,12],wMoney=list((3000).to_bytes(3,'big')))
        self.assertEqual(self.shop(self.env),5)
        self.assertEqual(self.shop.bought,12)
        self.env.screen();self.env.memory['wScriptMode']=0
        self.assertEqual(self.shop(self.env),0)
        self.env.state.update(map_name='ECRUTEAK_CITY',x=29,y=22)
        self.shop(self.env)
        self.assertEqual(self.paths[-1],(((27,16),),3))
        self.env.state.update(x=27,y=16);self.env.memory['wPlayerDirection']=0
        self.assertEqual(self.shop(self.env),3)
        self.env.memory['wPlayerDirection']=4
        self.assertIsNone(self.shop(self.env));self.assertTrue(self.shop.completed)
        self.assertFalse(self.shop.activate())

    def test_inventory_without_exact_debit_is_not_success(self):
        self.mart();self.env.screen([(8,'>YES'),(10,' NO')]);self.shop(self.env)
        self.env.memory['wBalls']=[5,12]
        self.assertIsNone(self.shop(self.env));self.assertIn('unexpected',self.shop.failure)
        self.assertFalse(self.shop.completed)

    def test_wrong_item_quantity_confirmation_rejected(self):
        self.mart();self.env.screen([(8,'>YES'),(10,' NO')])
        self.env.memory['wCurItem']=18
        self.assertEqual(self.shop(self.env),0)
        self.env.memory.update(wCurItem=5,wItemQuantityChange=13)
        self.assertEqual(self.shop(self.env),0)

    def test_budget_and_mart_rejection_are_terminal(self):
        self.mart();self.env.screen([(14,'NOT ENOUGH MONEY')])
        self.assertIsNone(self.shop(self.env));self.assertFalse(self.shop.activate())
        other=EcruteakBallSupply(max_actions=0)
        self.assertIsNone(other(self.env,enabled=True));self.assertIn('budget',other.failure)


if __name__=='__main__':unittest.main()
