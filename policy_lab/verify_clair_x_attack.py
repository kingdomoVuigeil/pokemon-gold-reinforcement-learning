"""Staged X Attack safety/proof tests; no emulator or runtime integration."""
import unittest
from copy import deepcopy
from policy_lab.verify_surf_acquisition import Env,main
from policy_lab.clair_x_attack import ClairXAttack
from policy_lab.blackthorn_x_attack_supply import BlackthornXAttackSupply


class XAttackTests(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.helper=ClairXAttack()
        self.env.state.update(battle=2,map_name='BLACKTHORN_GYM_1F')
        self.env.current_battle={'start_action':100}
        self.env.memory.update(wOtherTrainerClass=8,wOtherTrainerID=1,wCurBattleMon=0,
            wBattleMonSpecies=156,wBattleMonHP=[0,100],wBattleMonMaxHP=[0,100],
            wBattleMonStatus=0,wPlayerAtkLevel=7,wCurOTMon=0,wEnemyMonSpecies=148,
            wEnemyMonHP=[0,100],wEnemyMonMaxHP=[0,100],wNumItems=2,wItems=[38,3,49,2],
            wCurItem=49,wBattleMonMoves=[172,15,108,70],wBattleMonPP=[25,30,20,15])

    def begin(self):return self.helper(self.env,main(),enabled=True)
    def confirm(self):
        self.begin();self.env.screen([(6,'>USE'),(8,'QUIT')],pack=True)
        self.assertEqual(self.helper(self.env,main(main=False,party=True)),4)
        self.env.screen()

    def test_explicit_enable_and_exact_clair_scope(self):
        self.assertIsNone(self.helper(self.env,main()))
        for key,value in [('wOtherTrainerClass',7),('wOtherTrainerID',2)]:
            old=self.env.memory[key];self.env.memory[key]=value
            self.assertIsNone(self.begin());self.env.memory[key]=old
        self.env.state['battle']=1;self.assertIsNone(self.begin())

    def test_early_first_healthy_lead_only(self):
        for key,value in [('wCurOTMon',1),('wEnemyMonSpecies',230),('wBattleMonHP',[0,89]),
            ('wBattleMonStatus',64),('wPlayerAtkLevel',8),('wCurBattleMon',1),
            ('wEnemyMonHP',[0,99]),('wPlayerSubStatus3',128),('wPlayerSubStatus5',16)]:
            self.setUp();self.env.memory[key]=value
            self.assertIsNone(self.begin());self.assertEqual(self.helper.phase,'skipped_ineligible_first_command')
            self.assertTrue(self.helper.attempted)

    def test_requires_actual_strength_pp(self):
        self.env.memory['wBattleMonPP'][3]=0
        self.assertIsNone(self.begin());self.assertFalse(self.helper.pending)

    def test_ineligible_first_command_does_not_start_later(self):
        self.env.memory['wBattleMonStatus']=64;self.begin()
        self.env.memory['wBattleMonStatus']=0
        self.assertIsNone(self.begin());self.assertFalse(self.helper.pending)

    def test_pack_not_run_and_graphics_cannot_be_mistaken_for_party(self):
        self.assertEqual(self.begin(),0)
        self.assertEqual(self.helper(self.env,main(x=2,y=2)),1)
        self.assertEqual(self.helper(self.env,main(x=1,y=2)),4)
        self.env.screen([(3,'>FULL HEAL'),(5,'X ATTACK'),(7,'CANCEL')],pack=True)
        self.assertEqual(self.helper(self.env,main(main=False,party=True)),0)

    def test_wrong_item_use_is_cancelled_and_no_party_selection(self):
        self.begin();self.env.screen([(6,'>USE'),(8,'QUIT')],pack=True)
        self.env.memory['wCurItem']=38
        self.assertEqual(self.helper(self.env,main(main=False)),5)
        self.env.screen([(1,'>QUILAVA'),(8,'CANCEL'),(14,'USE ON WHICH')])
        self.assertIsNone(self.helper(self.env,main(main=False,party=True)))
        self.assertIn('unexpected_party',self.helper.failure)

    def test_stale_cancel_during_pack_transition_is_not_party_selector(self):
        self.begin();self.env.screen([(7,'CANCEL')])
        self.assertEqual(self.helper(self.env,main(main=False,party=True)),4)
        self.assertIsNone(self.helper.failure)

    def test_actual_debit_before_raise_stat_is_not_premature_failure(self):
        self.confirm();self.env.memory['wItems']=[38,3,49,1]
        self.assertEqual(self.helper(self.env,main(main=False)),4)
        self.assertTrue(self.helper.spent);self.assertFalse(self.helper.complete)
        self.assertEqual(self.helper.total_spent,1)
        self.env.memory['wPlayerAtkLevel']=8
        self.assertIsNone(self.helper(self.env,main(main=False)))
        self.assertTrue(self.helper.complete);self.assertEqual(self.helper.total_proven,1)

    def test_stage_increase_without_debit_is_not_proof(self):
        self.confirm();self.env.memory['wPlayerAtkLevel']=8
        self.helper(self.env,main(main=False));self.assertFalse(self.helper.complete)
        self.assertEqual(self.helper.total_spent,0)
        self.env.memory['wItems']=[38,3,49,1]
        self.helper(self.env,main(main=False));self.assertTrue(self.helper.complete)

    def test_stage_increase_before_item_use_is_not_attributed_to_candidate(self):
        self.begin();self.env.memory['wPlayerAtkLevel']=8
        self.assertIsNone(self.helper(self.env,main(main=False)))
        self.assertEqual(self.helper.failure,'attack_stage_changed_before_confirmed_use')
        self.assertEqual(self.helper.total_proven,0)

    def test_only_one_confirmed_use_and_no_retry_after_unproved_effect(self):
        self.confirm();self.env.screen([(6,'>USE'),(8,'QUIT')],pack=True)
        self.assertEqual(self.helper(self.env,main(main=False)),5)
        self.env.screen();self.assertIsNone(self.helper(self.env,main()))
        self.assertIn('without_debit',self.helper.failure)
        self.assertIsNone(self.begin())

    def test_wrong_debit_or_stage_jump_rejected(self):
        self.confirm();self.env.memory['wItems']=[38,3,49,0]
        self.assertIsNone(self.helper(self.env,main(main=False)))
        self.assertIsNotNone(self.helper.failure)
        self.setUp();self.confirm();self.env.memory['wPlayerAtkLevel']=9
        self.assertIsNone(self.helper(self.env,main(main=False)))
        self.assertEqual(self.helper.failure,'unexpected_attack_stage_change')

    def test_active_battler_change_blocks_late_proof(self):
        self.confirm();self.env.memory['wCurBattleMon']=2
        self.assertIsNone(self.helper(self.env,main(main=False)))
        self.assertEqual(self.helper.failure,'active_lead_identity_changed')

    def test_second_attempt_has_own_single_use_cap_and_cumulative_proof(self):
        self.confirm();self.env.memory.update(wItems=[38,3,49,1],wPlayerAtkLevel=8)
        self.helper(self.env,main(main=False));self.assertTrue(self.helper.complete)
        self.assertIsNone(self.begin())
        self.env.current_battle={'start_action':200};self.env.memory['wPlayerAtkLevel']=7
        self.assertEqual(self.begin(),0);self.assertEqual(self.helper.total_proven,1)

    def test_no_stock_action_bound_and_no_ram_writes(self):
        self.env.memory.update(wNumItems=1,wItems=[38,3])
        self.assertIsNone(self.begin());self.assertEqual(self.helper.failure,'no_existing_x_attack')
        self.setUp();before=deepcopy(self.env.memory);self.begin();self.assertEqual(before,self.env.memory)
        self.helper.buttons=120
        self.assertIsNone(self.helper(self.env,main(main=False)))
        self.assertEqual(self.helper.failure,'x_attack_action_budget_exhausted')


class XAttackSupplyTests(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.env.state.update(map_name='BLACKTHORN_CITY',x=21,y=30)
        self.env.memory.update(wMoney=list((4000).to_bytes(3,'big')),wNumItems=0,wItems=[],
                               wCurItem=49,wItemQuantityChange=1)
        self.paths=[]
        def path(env,targets,button):self.paths.append((targets,button));return button
        self.helper=BlackthornXAttackSupply(quantity=99,pathfinder=path)

    def mart(self):
        self.env.state.update(map_name='BLACKTHORN_MART',x=3,y=3)
        self.env.memory['wScriptMode']=1;self.helper.activate()

    def test_separate_one_item_trip_door_and_price_cap(self):
        self.assertEqual(self.helper(self.env,enabled=True),3)
        self.assertEqual(self.paths[-1],(((15,29),),3))
        self.assertEqual(self.helper.planned_quantity,1)
        self.assertEqual(self.helper.telemetry()['cost_limit'],500)

    def test_existing_stock_and_reserve_skip_unneeded_or_unaffordable_trip(self):
        self.env.memory.update(wMoney=list((3499).to_bytes(3,'big')))
        self.assertIsNone(self.helper(self.env,enabled=True));self.assertIn('reserve',self.helper.failure)
        self.setUp();self.env.memory.update(wNumItems=1,wItems=[49,1])
        self.assertIsNone(self.helper(self.env,enabled=True));self.assertEqual(self.helper.phase,'already_stocked')

    def test_actual_one_item_and_exact_500_debit_prove_purchase(self):
        self.mart();self.env.screen([(8,'>YES'),(10,' NO')]);self.assertEqual(self.helper(self.env),4)
        self.env.memory.update(wNumItems=1,wItems=[49,1],wMoney=list((3500).to_bytes(3,'big')))
        self.assertEqual(self.helper(self.env),5);self.assertEqual(self.helper.bought,1)

    def test_wrong_item_quantity_or_unpaid_stock_cannot_succeed(self):
        self.mart();self.env.screen([(8,'>YES'),(10,' NO')])
        self.env.memory['wCurItem']=38;self.assertEqual(self.helper(self.env),0)
        self.env.memory.update(wCurItem=49,wItemQuantityChange=2);self.assertEqual(self.helper(self.env),0)
        self.env.memory['wItemQuantityChange']=1;self.helper(self.env)
        self.env.memory.update(wNumItems=1,wItems=[49,1])
        self.assertIsNone(self.helper(self.env));self.assertIn('unexpected',self.helper.failure)

    def test_scrolls_blackthorn_list_to_last_x_attack(self):
        self.mart();self.env.screen([(1,'>HYPER POTION'),(3,'MAX POTION'),(5,'FULL HEAL')])
        self.assertEqual(self.helper(self.env),0)
        self.env.screen([(1,'MAX REPEL'),(3,'X DEFEND'),(5,'>X ATTACK')])
        self.assertEqual(self.helper(self.env),4)

    def test_battle_and_loop_limits_no_ram_writes(self):
        self.env.state['battle']=2;before=deepcopy(self.env.memory)
        self.assertIsNone(self.helper(self.env,enabled=True));self.assertEqual(before,self.env.memory)
        self.env.state['battle']=0;self.helper.buttons=600
        self.assertIsNone(self.helper(self.env));self.assertIn('budget',self.helper.failure)


if __name__=='__main__':unittest.main()
