import unittest
from policy_lab.blackthorn_full_heal_supply import BlackthornFullHealSupply,full_heal_count
from policy_lab.verify_surf_acquisition import Env


class FullHealSupplyChecks(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.env.state.update(map_name='BLACKTHORN_CITY',x=21,y=30)
        self.env.memory.update(wMoney=list((6000).to_bytes(3,'big')),wNumItems=0,wItems=[],wCurItem=0x26,wItemQuantityChange=5)
        self.paths=[]
        def path(env,targets,button):self.paths.append((targets,button));return button
        self.shop=BlackthornFullHealSupply(pathfinder=path)

    def mart(self):
        self.env.state.update(map_name='BLACKTHORN_MART',x=3,y=3)
        self.env.memory['wScriptMode']=1;self.shop.activate()

    def test_explicit_activation_exact_door_and_no_battle_actions(self):
        self.assertIsNone(self.shop(self.env));self.assertEqual(self.shop(self.env,enabled=True),3)
        self.assertEqual(self.paths[-1],(((15,29),),3))
        self.env.state['battle']=2;self.assertIsNone(self.shop(self.env))

    def test_actual_purchase_requires_inventory_and_matching_cash_debit(self):
        self.mart();self.env.screen([(8,'>YES'),(10,' NO')]);self.assertEqual(self.shop(self.env),4)
        self.env.memory.update(wNumItems=1,wItems=[0x26,5],wMoney=list((3000).to_bytes(3,'big')))
        self.assertEqual(self.shop(self.env),5);self.assertEqual(self.shop.bought,5)
        self.env.screen();self.env.memory['wScriptMode']=0;self.assertEqual(self.shop(self.env),0)
        self.env.state['map_name']='BLACKTHORN_CITY';self.assertIsNone(self.shop(self.env))
        self.assertTrue(self.shop.completed);self.assertFalse(self.shop.activate())

    def test_wrong_item_or_quantity_is_not_confirmed(self):
        self.mart();self.env.screen([(8,'>YES'),(10,' NO')])
        self.env.memory['wCurItem']=18;self.assertEqual(self.shop(self.env),0)
        self.env.memory.update(wCurItem=0x26,wItemQuantityChange=6);self.assertEqual(self.shop(self.env),0)

    def test_inventory_without_payment_is_rejected(self):
        self.mart();self.env.screen([(8,'>YES'),(10,' NO')]);self.shop(self.env)
        self.env.memory.update(wNumItems=1,wItems=[0x26,5])
        self.assertIsNone(self.shop(self.env));self.assertIn('unexpected',self.shop.failure)

    def test_reserve_and_existing_stock_bound_purchase(self):
        self.env.memory.update(wNumItems=1,wItems=[0x26,2],wMoney=list((4200).to_bytes(3,'big')))
        self.shop(self.env,enabled=True);self.assertEqual(self.shop.planned_quantity,2)
        self.env.memory.update(wItems=[0x26,5]);other=BlackthornFullHealSupply()
        self.assertIsNone(other(self.env,enabled=True));self.assertEqual(other.phase,'already_stocked')

    def test_invalid_item_pocket_and_finite_budget_stop(self):
        self.env.memory['wNumItems']=21
        self.assertIsNone(full_heal_count(self.env));self.assertIsNone(self.shop(self.env,enabled=True))
        self.assertEqual(self.shop.failure,'invalid_actual_item_pocket')
        other=BlackthornFullHealSupply(max_actions=0)
        self.assertIsNone(other(self.env,enabled=True));self.assertIn('budget',other.failure)

    def test_scrolls_visible_mart_list_before_full_heal_appears(self):
        self.mart();self.env.screen([(1,'>ULTRA BALL'),(3,' HYPER POTION'),(5,' MAX POTION')])
        self.assertEqual(self.shop(self.env),0)
        self.env.screen([(1,' ULTRA BALL'),(3,' HYPER POTION'),(5,'>FULL HEAL')])
        self.assertEqual(self.shop(self.env),4)

    def test_wrong_item_quantity_prompt_is_cancelled_without_confirmation(self):
        self.mart();self.env.screen([(14,'HOW MANY?')]);self.env.memory.update(wCurItem=4,wItemQuantityChange=99)
        self.assertEqual(self.shop(self.env),5)

    def test_unrecognized_script_cannot_auto_purchase(self):
        self.mart();self.env.screen([(14,'UNRECOGNIZED PROMPT')])
        self.assertEqual(self.shop(self.env),5)

    def test_clerk_and_top_menu(self):
        self.mart();self.env.memory.update(wScriptMode=0,wPlayerDirection=0)
        self.assertEqual(self.shop(self.env),1)
        self.env.memory['wPlayerDirection']=8;self.assertEqual(self.shop(self.env),4)
        self.env.memory['wScriptMode']=1;self.env.screen([(1,' BUY'),(3,'>SELL'),(5,' QUIT')])
        self.assertEqual(self.shop(self.env),3)


if __name__=='__main__':unittest.main()
