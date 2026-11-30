"""Meaningful safe-deletion and actual purchase/teaching proof regressions."""
import unittest
from copy import deepcopy
from policy_lab.verify_surf_acquisition import Env
from policy_lab.thunderpunch import ThunderPunchSupply,ThunderPunchUpgrade,yes_no


class ThunderPunchTests(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.env.state.update(map_name='BLACKTHORN_CITY',x=10,y=31)
        self.env.memory.update(wPartyCount=1,wPartySpecies=[157,0,0,0,0,0],
            wPartyMon1Moves=[172,15,108,70],wMoney=list((20000).to_bytes(3,'big')),
            wCurPartyMon=0,wCurItem=0xe9,wItemQuantityChange=1)
        self.env.memory['wTMsHMs'][40]=1
        self.paths=[]
        def path(e,t,b):self.paths.append((t,b));return b
        self.helper=ThunderPunchUpgrade(pathfinder=path);self.path=path

    def test_explicit_enable_and_real_typhlosion(self):
        self.assertIsNone(self.helper(self.env));self.assertEqual(self.helper(self.env,enabled=True),3)
        self.assertEqual(self.paths[-1],(((9,31),),3))
        self.setUp();self.env.memory['wPartySpecies'][0]=156
        self.assertIsNone(self.helper(self.env,enabled=True));self.assertIn('typhlosion',self.helper.failure)

    def test_no_cut_deletion_without_actual_tm(self):
        self.env.memory['wTMsHMs'][40]=0
        self.assertIsNone(self.helper(self.env,enabled=True));self.assertIn('before_deletion',self.helper.failure)
        self.assertEqual(self.helper.buttons,0)

    def test_preserve_required_three_moves_and_other_party(self):
        self.env.memory['wPartyMon1Moves']=[172,15,33,70]
        self.helper(self.env,enabled=True);self.assertIn('loadout',self.helper.failure)
        self.setUp();self.helper(self.env,enabled=True)
        self.env.memory['wPartyCount']=2;self.env.memory['wPartyMon2Moves']=[57,250,127,70]
        self.helper(self.env);self.assertEqual(self.helper.failure,'other_party_moves_changed')

    def test_only_cut_named_final_confirmation_can_be_yes(self):
        self.env.state['map_name']='MOVE_DELETERS_HOUSE';self.env.memory['wScriptMode']=1
        self.env.screen([(8,'              >YES'),(10,'               NO'),(14,'OH MAKE IT FORGET'),(16,'FLAME WHEEL?')])
        self.assertEqual(self.helper(self.env,enabled=True),0);self.assertFalse(self.helper._delete_confirmed)
        self.env.screen([(8,'              >YES'),(10,'               NO'),(14,'OH MAKE IT FORGET'),(16,'CUT?')])
        self.assertEqual(self.helper(self.env),4);self.assertTrue(self.helper._delete_confirmed)

    def test_wrong_party_final_confirmation_rejected(self):
        self.env.state['map_name']='MOVE_DELETERS_HOUSE';self.env.memory['wCurPartyMon']=1
        self.env.screen([(8,'              >YES'),(10,'               NO'),(14,'OH MAKE IT FORGET'),(16,'CUT?')])
        self.assertEqual(self.helper(self.env,enabled=True),0)

    def test_real_deleted_list_and_debited_tm_required(self):
        self.helper(self.env,enabled=True);self.helper._delete_confirmed=True
        self.env.memory['wPartyMon1Moves']=[172,108,70,0];self.helper(self.env)
        self.assertTrue(self.helper.deleted)
        self.env.memory['wPartyMon1Moves']=[172,108,70,9]
        self.assertEqual(self.helper(self.env),4);self.assertFalse(self.helper.learned)
        self.assertEqual(self.helper.phase,'await_actual_tm_debit')

    def test_actual_teaching_preserves_other_moves(self):
        self.helper(self.env,enabled=True);self.helper._delete_confirmed=True
        self.env.memory['wPartyMon1Moves']=[172,108,70,0];self.helper(self.env)
        self.env.memory['wPartyMon1Moves']=[172,108,70,9];self.env.memory['wTMsHMs'][40]=0
        for _ in range(3):self.helper(self.env)
        self.assertTrue(self.helper.complete);self.assertTrue(self.helper.learned)

    def test_budget_and_no_state_writes(self):
        before=deepcopy(self.env.memory);self.helper(self.env,enabled=True);self.assertEqual(before,self.env.memory)
        self.helper.buttons=700;self.helper(self.env);self.assertIn('budget',self.helper.failure)

    def test_tm_purchase_requires_exact_cash_and_inventory(self):
        self.env.state['map_name']='GOLDENROD_CITY';self.env.memory['wTMsHMs'][40]=0
        h=ThunderPunchSupply(pathfinder=self.path);self.assertEqual(h(self.env,enabled=True),3)
        self.assertEqual(self.paths[-1],(((24,27),),3))
        self.env.state['map_name']='GOLDENROD_DEPT_STORE_5F';self.env.screen([(8,'>YES'),(10,' NO')])
        self.assertEqual(h(self.env),4)
        self.env.memory['wTMsHMs'][40]=1;self.env.memory['wMoney']=list((17000).to_bytes(3,'big'))
        h(self.env);self.assertEqual(h.bought,1)
        self.env.state['map_name']='GOLDENROD_CITY';h(self.env);self.assertTrue(h.completed)
        h(self.env,enabled=True);self.assertFalse(h.active)

    def test_cash_reserve_and_wrong_item_confirm(self):
        self.env.memory['wTMsHMs'][40]=0;self.env.memory['wMoney']=list((5999).to_bytes(3,'big'))
        h=ThunderPunchSupply();h(self.env,enabled=True);self.assertEqual(h.failure,'tm41_cash_reserve')
        self.env.memory['wMoney']=list((20000).to_bytes(3,'big'));self.env.state['map_name']='GOLDENROD_DEPT_STORE_5F'
        self.env.memory['wCurItem']=0xea;self.env.screen([(8,'>YES'),(10,' NO')]);h=ThunderPunchSupply()
        self.assertEqual(h(self.env,enabled=True),0);self.assertNotEqual(h.phase,'confirming')

    def test_purchase_inventory_without_cash_is_not_success(self):
        self.env.memory['wTMsHMs'][40]=0;self.env.state['map_name']='GOLDENROD_CITY'
        h=ThunderPunchSupply(pathfinder=self.path);h(self.env,enabled=True)
        h.phase='confirming';self.env.memory['wTMsHMs'][40]=1;h(self.env)
        self.assertEqual(h.failure,'tm41_inventory_cash_mismatch')

    def test_elm_phone_script_precedes_deleter_path(self):
        self.env.memory['wScriptMode']=1
        self.env.screen([(14,'PROF ELM'),(16,'I HAVE SOMETHING')])
        self.assertEqual(self.helper(self.env,enabled=True),4)
        self.assertEqual(self.paths,[])

    def test_actual_shop_approach_is_above_the_counter(self):
        self.env.state.update(map_name='GOLDENROD_DEPT_STORE_5F',x=12,y=7)
        self.env.memory['wTMsHMs'][40]=0
        h=ThunderPunchSupply(pathfinder=self.path);h(self.env,enabled=True)
        self.assertEqual(self.paths[-1],(((8,3),),0))

    def test_pending_carrier_shop_is_allowed_but_exhaustion_stages(self):
        from types import SimpleNamespace as Obj
        from policy_lab.policies import carrier_prerequisite_blocked
        c=Obj(failure='carrier_needs_existing_balls',compatible_slot=None,needs_balls=True)
        shop=Obj(active=False,failure=None,completed=False)
        self.assertFalse(carrier_prerequisite_blocked(c,shop,'ECRUTEAK_CITY'))
        shop.completed=True
        self.assertTrue(carrier_prerequisite_blocked(c,shop,'ECRUTEAK_CITY'))
        shop.active=True
        self.assertFalse(carrier_prerequisite_blocked(c,shop,'ECRUTEAK_CITY'))
        shop.active=False;c.compatible_slot=4
        self.assertFalse(carrier_prerequisite_blocked(c,shop,'ECRUTEAK_CITY'))

    def test_overlay_ignores_underlying_party_cursor(self):
        self.assertEqual(yes_no(['>TYPHLOSION','              YES','             >NO'],True),3)


if __name__=='__main__':unittest.main()
