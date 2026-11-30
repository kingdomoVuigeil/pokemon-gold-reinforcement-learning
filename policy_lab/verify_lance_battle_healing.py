"""Fake menu/state regressions only; no emulator or active-source changes."""
import unittest
from copy import deepcopy
from policy_lab.lance_battle_healing import LanceBattleHealing
from policy_lab.verify_surf_acquisition import Env,main


class LanceHealingTests(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.h=LanceBattleHealing()
        self.env.state.update(battle=2,map_name='LANCES_ROOM')
        self.env.current_battle={'start_action':100}
        self.env.memory.update(wOtherTrainerClass=16,wOtherTrainerID=1,wCurBattleMon=0,
            wPartySpecies=[157,253,98,60,0,0],wBattleMonSpecies=157,
            wBattleMonHP=[0,68],wBattleMonMaxHP=[0,200],wPartyMon1HP=[0,68],
            wEnemyMonSpecies=142,wNumItems=2,wItems=[16,3,38,2],
            wCurItem=16,wCurPartyMon=0,wPartyMenuActionText=1)

    def begin(self):return self.h(self.env,main(),enabled=True)
    def select(self):
        self.env.screen([(1,'>TYPHLOSION'),(8,'CANCEL'),(14,'USE ON WHICH')])
        return self.h(self.env,main(main=False,party=True))
    def healed(self):
        self.env.memory.update(wBattleMonHP=[0,200],wPartyMon1HP=[0,200])
        self.env.screen([(14,'HP WAS RESTORED')])
        return self.h(self.env,main(main=False))

    def test_explicit_exact_encounter_gate(self):
        self.assertIsNone(self.h(self.env,main()))
        for key,value in [('wOtherTrainerClass',8),('wOtherTrainerID',2)]:
            old=self.env.memory[key];self.env.memory[key]=value
            self.assertIsNone(self.begin());self.env.memory[key]=old
        self.env.state['map_name']='KARENS_ROOM';self.assertIsNone(self.begin())
        self.env.state['map_name']='LANCES_ROOM';self.env.current_battle=None
        self.assertIsNone(self.begin())

    def test_threshold_is_half_hp_at_actual_command_only(self):
        self.env.memory['wBattleMonHP']=[0,101];self.assertIsNone(self.begin())
        self.env.memory['wBattleMonHP']=[0,100];self.assertEqual(self.begin(),0)
        self.setUp();self.assertIsNone(self.h(self.env,main(main=False),enabled=True))

    def test_pack_is_bottom_left_never_run(self):
        self.assertEqual(self.begin(),0)
        self.assertEqual(self.h(self.env,main(x=2,y=2)),1)
        self.assertEqual(self.h(self.env,main(x=1,y=2)),4)

    def test_active_lead_only_and_no_forced_switch_interference(self):
        self.env.memory['wCurBattleMon']=2;self.assertIsNone(self.begin())
        self.env.memory['wCurBattleMon']=0;self.env.memory['wBattleMonHP']=[0,0]
        self.assertIsNone(self.begin())
        self.env.memory['wBattleMonHP']=[0,68]
        self.assertIsNone(self.h(self.env,main(forced_party_slot=3),enabled=True))

    def test_owned_hyper_potion_and_valid_pocket_required(self):
        self.env.memory.update(wNumItems=1,wItems=[38,2]);self.assertIsNone(self.begin())
        self.assertEqual(self.h.phase,'no_existing_hyper_potion')
        self.env.memory['wNumItems']=21;self.assertIsNone(self.begin())
        self.assertEqual(self.h.failure,'invalid_actual_item_pocket')

    def test_visible_pack_and_exact_item_submenu(self):
        self.begin();self.env.screen([(3,'>FULL HEAL'),(5,'HYPER POTION')],pack=True)
        self.assertEqual(self.h(self.env,main(main=False)),0)
        self.env.screen([(6,'>USE'),(8,'QUIT')],pack=True);self.env.memory['wCurItem']=38
        self.assertEqual(self.h(self.env,main(main=False)),5)
        self.env.memory['wCurItem']=16;self.assertEqual(self.h(self.env,main(main=False)),4)

    def test_correct_party_menu_and_lead_cursor(self):
        self.begin();self.env.memory['wMenuCursorY']=3;self.assertEqual(self.select(),3)
        self.env.memory['wMenuCursorY']=1;self.assertEqual(self.select(),4)
        self.assertTrue(self.h.selected_party)
        self.env.memory['wCurItem']=38;self.assertIsNone(self.select())
        self.assertEqual(self.h.failure,'wrong_item_in_healing_party_menu')

    def test_stale_party_state_without_visible_use_prompt_never_confirms(self):
        self.begin();self.env.screen([(1,'>TYPHLOSION'),(8,'CANCEL')])
        self.assertEqual(self.h(self.env,main(main=False,party=True)),5)
        self.assertFalse(self.h.selected_party)

    def test_observed_hp_gain_before_delayed_debit_is_latched(self):
        self.begin();self.select();self.healed();self.assertEqual(self.h.uses,0)
        self.env.memory.update(wItems=[16,2,38,2],wBattleMonHP=[0,50],wPartyMon1HP=[0,50])
        self.h(self.env,main(main=False));self.assertEqual(self.h.uses,1)
        self.assertEqual(self.h.history[-1]['hp_peak'],200)
        self.assertEqual(self.h.history[-1]['hp_observed_now'],50)

    def test_debit_without_hp_gain_is_never_proof(self):
        self.begin();self.select();self.env.memory['wItems']=[16,2,38,2]
        self.h(self.env,main(main=False));self.assertEqual(self.h.uses,0)
        self.assertTrue(self.h.pending)
        self.h.buttons=180;self.h(self.env,main(main=False))
        self.assertIn('action_budget',self.h.failure)

    def test_unrelated_inventory_change_or_multiple_debits_fails(self):
        self.begin();self.select();self.healed();self.env.memory['wItems']=[16,2,38,1]
        self.h(self.env,main(main=False));self.assertEqual(self.h.failure,'unexpected_inventory_change')
        self.setUp();self.begin();self.select();self.healed();self.env.memory['wItems']=[16,1,38,2]
        self.h(self.env,main(main=False));self.assertEqual(self.h.failure,'unexpected_inventory_change')

    def test_only_two_actual_uses_and_new_encounter_resets_attempt_not_total(self):
        for stock in (2,1):
            self.begin();self.select();self.healed();self.env.memory['wItems']=[16,stock,38,2]
            self.h(self.env,main());self.env.memory.update(wBattleMonHP=[0,60],wPartyMon1HP=[0,60])
            self.env.screen()
        self.assertEqual(self.h.uses,2);self.assertIsNone(self.begin())
        self.assertEqual(self.h.phase,'use_budget_exhausted')
        self.env.current_battle={'start_action':200};self.assertEqual(self.begin(),0)
        self.assertEqual(self.h.uses,0);self.assertEqual(self.h.total_uses,2)

    def test_identity_changes_and_battle_end_fail_without_switching(self):
        self.begin();self.env.memory['wCurBattleMon']=2;self.assertIsNone(self.h(self.env,main()))
        self.assertIn('living_lead_changed',self.h.failure)
        self.setUp();self.begin();self.env.state['battle']=0;self.assertIsNone(self.h(self.env,main()))
        self.assertIn('ended_during',self.h.failure)

    def test_stale_higher_party_hp_is_not_healing_proof(self):
        self.env.memory['wPartyMon1HP']=[0,150]
        self.begin();self.select();self.env.memory['wItems']=[16,2,38,2]
        self.h(self.env,main(main=False));self.assertEqual(self.h.uses,0)
        self.assertTrue(self.h.pending)

    def test_no_item_proof_without_observed_correct_party_selection(self):
        self.begin();self.healed();self.env.memory['wItems']=[16,2,38,2]
        self.h(self.env,main(main=False));self.assertEqual(self.h.uses,0)
        self.assertIn('without_observed_lead',self.h.failure)

    def test_limits_clamped_and_no_ram_writes(self):
        h=LanceBattleHealing(max_actions=999,max_uses=999,hp_fraction=.9)
        self.assertEqual((h.max_actions,h.max_uses,h.hp_fraction),(180,2,.5))
        before=deepcopy(self.env.memory);self.begin();self.assertEqual(before,self.env.memory)


if __name__=='__main__':unittest.main()
