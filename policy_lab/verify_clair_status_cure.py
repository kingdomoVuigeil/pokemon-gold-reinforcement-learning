"""Staged Clair Full Heal fake-menu tests; no emulator."""
import unittest
from copy import deepcopy
from policy_lab.clair_status_cure import ClairStatusCure
from policy_lab.verify_surf_acquisition import Env,main


class ClairCureTests(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.helper=ClairStatusCure()
        self.env.state.update(battle=2,map_name='BLACKTHORN_GYM_1F')
        self.env.current_battle={'start_action':100}
        self.env.memory.update(wOtherTrainerClass=8,wOtherTrainerID=1,wCurBattleMon=0,
            wBattleMonSpecies=156,wBattleMonStatus=64,wPartyMon1Status=64,wBattleMonHP=[0,90],
            wNumItems=2,wItems=[16,3,38,3],wCurItem=38,wPartyMenuActionText=1)

    def begin(self):return self.helper(self.env,main(),enabled=True)

    def test_explicit_enable_and_exact_clair_gate(self):
        self.assertIsNone(self.helper(self.env,main()))
        for key,value in [('wOtherTrainerClass',7),('wOtherTrainerID',2)]:
            old=self.env.memory[key];self.env.memory[key]=value
            self.assertIsNone(self.begin());self.env.memory[key]=old
        self.env.state['map_name']='CIANWOOD_GYM';self.assertIsNone(self.begin())

    def test_pack_never_run_and_paralysis_only(self):
        self.assertEqual(self.begin(),0)
        self.assertEqual(self.helper(self.env,main(x=2,y=2)),1)
        self.assertEqual(self.helper(self.env,main(x=1,y=2)),4)
        self.setUp();self.env.memory['wBattleMonStatus']=8
        self.assertIsNone(self.begin())

    def test_graphic_pack_correct_pocket_and_item(self):
        self.begin();self.env.screen([(3,'>HYPER POTION'),(5,'FULL HEAL')],pack=True)
        self.assertEqual(self.helper(self.env,main(main=False)),0)
        self.env.screen([(6,'>USE'),(8,'QUIT')],pack=True)
        self.env.memory['wCurItem']=16
        self.assertEqual(self.helper(self.env,main(main=False)),5)
        self.env.memory['wCurItem']=38
        self.assertEqual(self.helper(self.env,main(main=False)),4)

    def test_party_cursor_selects_lead_and_wrong_item_fails(self):
        self.begin();self.env.screen([(1,'>QUILAVA'),(8,'CANCEL'),(14,'USE ON WHICH')])
        self.env.memory['wMenuCursorY']=3
        self.assertEqual(self.helper(self.env,main(main=False,party=True)),3)
        self.env.memory['wMenuCursorY']=1
        self.assertEqual(self.helper(self.env,main(main=False,party=True)),4)
        self.env.memory['wCurItem']=16
        self.assertIsNone(self.helper(self.env,main(main=False,party=True)))
        self.assertIn('wrong_item',self.helper.failure)

    def test_stale_party_ram_without_visible_prompt_never_confirms_party(self):
        self.begin();self.env.screen([(1,'>QUILAVA'),(8,'CANCEL')])
        self.assertEqual(self.helper(self.env,main(main=False,party=True)),5)
        self.assertFalse(self.helper.selected_party)

    def test_actual_debit_plus_status_clear_required(self):
        self.begin();self.env.memory['wItems']=[16,3,38,2]
        self.assertIsNone(self.helper(self.env,main(main=False)))
        self.assertIn('without_status_clear',self.helper.failure);self.assertEqual(self.helper.uses,0)

    def test_observed_clear_can_precede_delayed_debit_and_reparalysis(self):
        self.begin();self.env.memory.update(wBattleMonStatus=0,wPartyMon1Status=0)
        self.helper(self.env,main(main=False))
        self.assertEqual(self.helper.uses,0)
        self.env.memory.update(wBattleMonStatus=64,wPartyMon1Status=64,wItems=[16,3,38,2])
        self.helper(self.env,main(main=False))
        self.assertEqual(self.helper.uses,1);self.assertFalse(self.helper.pending)

    def test_two_actual_uses_max_and_new_attempt_resets_only_attempt_budget(self):
        for remaining in (2,1):
            self.begin();self.env.memory.update(wBattleMonStatus=0,wPartyMon1Status=0,wItems=[16,3,38,remaining])
            self.helper(self.env,main(main=False))
            self.env.memory.update(wBattleMonStatus=64,wPartyMon1Status=64)
        self.assertEqual(self.helper.uses,2)
        self.assertIsNone(self.begin());self.assertIn('use_budget',self.helper.failure)
        self.env.current_battle={'start_action':200}
        self.assertEqual(self.begin(),0);self.assertEqual(self.helper.uses,0)
        self.assertEqual(self.helper.total_uses,2)

    def test_wrong_active_or_selected_party_never_cures(self):
        self.env.memory['wCurBattleMon']=1;self.assertIsNone(self.begin())
        self.env.memory['wCurBattleMon']=0;self.begin()
        self.helper.selected_party=True;self.env.memory['wCurPartyMon']=1
        self.assertIsNone(self.helper(self.env,main(main=False)))
        self.assertIn('wrong_actual_party',self.helper.failure)

    def test_no_stock_faint_and_loop_bound(self):
        self.env.memory['wItems']=[16,3,38,0]
        self.assertIsNone(self.begin());self.assertEqual(self.helper.failure,'no_existing_full_heal')
        self.setUp();self.env.memory['wBattleMonHP']=[0,0];self.assertIsNone(self.begin())
        self.setUp();self.begin();self.helper.buttons=200
        self.assertIsNone(self.helper(self.env,main()));self.assertIn('action_budget',self.helper.failure)

    def test_no_ram_writes_and_telemetry(self):
        before=deepcopy(self.env.memory);self.begin();self.assertEqual(before,self.env.memory)
        self.assertEqual(self.helper.telemetry()['uses_remaining'],2)
        self.assertEqual(self.helper.telemetry()['buttons_remaining'],199)


if __name__=='__main__':unittest.main()
