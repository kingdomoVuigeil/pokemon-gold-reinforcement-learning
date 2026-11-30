"""STAGED fake-menu checks. Passing does not replace an earned-save replay."""
import unittest
from copy import deepcopy
from policy_lab.league_recovery import LeagueRecovery,lead,move_table
from policy_lab.verify_surf_acquisition import Env


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.helper=LeagueRecovery()
        self.env.state.update(battle=0,map_name='WILLS_ROOM')
        self.env.memory.update(wPartyMon1HP=[0,100],wPartyMon1MaxHP=[0,100],wPartyMon1Status=0,
            wPartyMon1Moves=[172,15,108,70],wPartyMon1PP=[25,30,20,15],
            wNumItems=3,wItems=[16,3,38,3,63,1])

    def begin(self):return self.helper(self.env,enabled=True,checkpoint='after_will')

    def hurt(self):self.env.memory['wPartyMon1HP']=[0,20]

    def party(self):
        self.env.screen([(1,'>QUILAVA'),(8,'CANCEL'),(14,'USE ON WHICH')])
        self.env.memory.update(wPartyMenuActionText=1,wCurItem=self.helper.target_item,wMenuCursorY=1)

    def test_explicit_enable_already_healthy_and_checkpoint_rearm(self):
        self.assertIsNone(self.helper(self.env));self.assertFalse(self.helper.complete)
        self.assertIsNone(self.begin());self.assertTrue(self.helper.complete)
        self.hurt();self.assertIsNone(self.begin())
        self.assertEqual(self.helper(self.env,enabled=True,checkpoint='after_koga'),6)

    def test_actual_hp_missing_chooses_sufficient_existing_potion(self):
        self.hurt();self.assertEqual(self.begin(),6);self.assertEqual(self.helper.target_item,16)
        self.env.memory['wCurPocket']=0
        self.env.screen([(2,'>HYPER POTION'),(4,'FULL HEAL')],pack=True)
        self.assertEqual(self.helper(self.env),4)

    def test_status_selects_specific_or_full_cure(self):
        self.env.memory['wPartyMon1Status']=64
        self.begin();self.assertEqual(self.helper.target_item,38)

    def test_missing_hp_and_status_prefer_actual_full_restore(self):
        self.hurt();self.env.memory.update(wPartyMon1Status=64,wNumItems=1,wItems=[14,1])
        self.begin();self.assertEqual(self.helper.target_item,14)

    def test_fainted_requires_revive_not_full_restore(self):
        self.env.memory.update(wPartyMon1HP=[0,0],wNumItems=1,wItems=[14,1])
        self.assertIsNone(self.begin());self.assertIn('no_revive',self.helper.failure)
        self.setUp();self.env.memory.update(wPartyMon1HP=[0,0],wNumItems=1,wItems=[39,1])
        self.begin();self.assertEqual(self.helper.target_item,39)

    def test_empty_inventory_is_explicit_failure(self):
        self.hurt();self.env.memory['wNumItems']=0
        self.assertIsNone(self.begin());self.assertIn('no_healing_item',self.helper.failure)

    def test_actual_item_submenu_wrong_item_returns_b(self):
        self.hurt();self.begin();self.env.screen([(6,'>USE'),(8,'QUIT')],pack=True)
        self.env.memory['wCurItem']=38
        self.assertEqual(self.helper(self.env),5)
        self.env.memory['wCurItem']=16
        self.assertEqual(self.helper(self.env),4)

    def test_party_menu_targets_actual_lead_and_rejects_wrong_item(self):
        self.hurt();self.begin();self.party();self.env.memory['wMenuCursorY']=3
        self.assertEqual(self.helper(self.env),3)
        self.env.memory['wMenuCursorY']=1;self.assertEqual(self.helper(self.env),4)
        self.env.memory['wCurItem']=38
        self.assertIsNone(self.helper(self.env));self.assertIn('wrong_item',self.helper.failure)

    def test_stale_party_screen_not_confirmed(self):
        self.hurt();self.begin();self.env.memory['wPartyMenuActionText']=1
        self.env.screen([(1,'>QUILAVA'),(8,'CANCEL')])
        self.assertEqual(self.helper(self.env),5);self.assertFalse(self.helper.selected_party)

    def test_inventory_debit_without_lead_effect_is_failure(self):
        self.hurt();self.begin();self.env.memory['wItems']=[16,2,38,3,63,1]
        self.assertIsNone(self.helper(self.env));self.assertIn('without_exact_lead_effect',self.helper.failure)

    def test_real_effect_and_debit_close_old_menus_then_complete(self):
        self.hurt();self.begin();self.party();self.helper(self.env)
        self.env.memory.update(wPartyMon1HP=[0,100],wItems=[16,2,38,3,63,1])
        self.env.screen()
        for _ in range(3):self.helper(self.env)
        self.assertTrue(self.helper.complete);self.assertEqual(self.helper.items_used,1)

    def test_ether_selects_real_low_attack_not_smokescreen(self):
        self.env.memory['wPartyMon1PP']=[0,30,0,15]
        self.begin();self.assertEqual((self.helper.target_item,self.helper.target_move),(63,0))
        self.party();self.helper(self.env)
        self.env.memory.update(wMoveSelectionMenuType=2,wTempRestorePPItem=63,wCurPartyMon=0,
            wListMoves_MoveIndicesBuffer=[172,15,108,70],wMenuCursorY=2)
        self.env.screen([(9,'     >FLAME WHEEL'),(14,'RESTORE THE PP OF'),(16,'WHICH MOVE?')])
        self.assertEqual(self.helper(self.env),3)
        self.env.memory['wMenuCursorY']=1;self.assertEqual(self.helper(self.env),4)

    def test_ether_wrong_party_or_move_list_rejected(self):
        for field,value in [('wCurPartyMon',1),('wListMoves_MoveIndicesBuffer',[15,172,108,70])]:
            self.setUp();self.env.memory['wPartyMon1PP']=[0,30,20,15]
            self.begin();self.party();self.helper(self.env)
            self.env.memory.update(wMoveSelectionMenuType=2,wTempRestorePPItem=63,wCurPartyMon=0,
                wListMoves_MoveIndicesBuffer=[172,15,108,70],wMenuCursorY=1)
            self.env.memory[field]=value
            self.env.screen([(9,'     >FLAME WHEEL'),(14,'RESTORE THE PP OF'),(16,'WHICH MOVE?')])
            self.assertIsNone(self.helper(self.env));self.assertIsNotNone(self.helper.failure)

    def test_elixer_chosen_for_two_empty_attacks_and_actual_pp_proof(self):
        self.env.memory.update(wPartyMon1PP=[0,30,20,0],wNumItems=1,wItems=[65,1])
        self.begin();self.assertEqual((self.helper.target_item,self.helper.target_move),(65,None))
        self.env.memory.update(wPartyMon1PP=[10,30,20,10],wNumItems=0)
        self.env.screen()
        for _ in range(3):self.helper(self.env)
        self.assertTrue(self.helper.complete);self.assertEqual(self.helper.items_used,1)

    def test_unknown_move_menu_type_does_not_authorize_selection(self):
        self.env.memory.update(wPartyMon1PP=[0,30,20,15],wMoveSelectionMenuType=2)
        self.begin();self.env.screen([(8,'CANCEL'),(9,'     >FLAME WHEEL')])
        self.assertEqual(self.helper(self.env),5)

    def test_actual_lead_identity_change_fails(self):
        self.hurt();self.begin();self.env.memory['wPartySpecies'][0]=157
        self.assertIsNone(self.helper(self.env));self.assertIn('identity',self.helper.failure)

    def test_battle_does_not_open_start_and_budgets_do_not_reset(self):
        self.hurt();self.env.state['battle']=2
        self.assertIsNone(self.begin());self.assertEqual(self.helper.buttons,0)
        self.env.state['battle']=0;self.helper(self.env);self.helper.buttons=800
        self.assertIsNone(self.helper(self.env));self.assertIn('action_budget',self.helper.failure)
        self.assertFalse(self.helper.activate('another_room'))

    def test_pending_menu_loop_limit_and_no_ram_writes(self):
        self.hurt();before=deepcopy(self.env.memory);self.begin();self.assertEqual(before,self.env.memory)
        self.helper._pending_buttons=160
        self.assertIsNone(self.helper(self.env));self.assertIn('menu_budget',self.helper.failure)

    def test_source_move_pp_including_pp_up(self):
        self.assertEqual(len(move_table()),251)
        self.env.memory['wPartyMon1PP']=[25+192,30,20,15]
        self.assertEqual(lead(self.env)['max_pp'][0],40)


if __name__=='__main__':unittest.main()

