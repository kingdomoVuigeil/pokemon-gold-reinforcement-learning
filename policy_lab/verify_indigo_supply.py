"""Staged Indigo shop planning and menu proof, no emulator."""
import unittest
from copy import deepcopy
from policy_lab.verify_surf_acquisition import Env
from policy_lab.indigo_supply import IndigoSupply,supply_plan
from policy_lab.league_recovery import LeagueRecovery


class IndigoTests(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.env.state.update(map_name='INDIGO_PLATEAU_POKECENTER_1F',x=10,y=8)
        self.env.memory.update(wMoney=list((20000).to_bytes(3,'big')),wNumItems=0,wItems=[],
            wPartyMon1MaxHP=[0,180],wCurItem=16,wItemQuantityChange=4)
        self.paths=[]
        def path(env,targets,button):self.paths.append((targets,button));return button
        self.helper=IndigoSupply(pathfinder=path)

    def start(self):return self.helper(self.env,enabled=True)
    def yes(self,item,quantity):
        self.env.memory.update(wCurItem=item,wItemQuantityChange=quantity,wScriptMode=1)
        self.env.screen([(8,'>YES'),(10,' NO')])
        return self.helper(self.env)

    def test_modest_target_caps_credit_existing_stock_and_never_buy_pp(self):
        plan,missing=supply_plan({},20000,180)
        self.assertEqual([(x['item'],x['quantity']) for x in plan],[(16,4),(38,2),(39,1)])
        self.assertEqual(sum(x['price']*x['quantity'] for x in plan),7500)
        plan,missing=supply_plan({16:3,38:3,40:1,63:1},20000,180)
        self.assertEqual(plan,[dict(item=16,quantity=1,price=1200)]);self.assertFalse(missing)

    def test_small_existing_heals_offset_overbuy_and_budget_preserves_reserve(self):
        plan,_=supply_plan({17:8,14:2,39:1},20000,180)
        self.assertEqual(plan,[])
        plan,missing=supply_plan({},4200,180)
        self.assertEqual(plan,[dict(item=16,quantity=1,price=1200)])
        self.assertEqual(missing,{16:3,38:2,39:1})

    def test_three_twenty_hp_potions_are_not_three_boss_heals(self):
        plan,missing=supply_plan({18:3,38:2,39:1},20000,170)
        self.assertEqual(plan,[dict(item=16,quantity=4,price=1200)])
        self.assertFalse(missing)

    def test_explicit_enable_exact_map_clerk_and_up(self):
        self.assertIsNone(self.helper(self.env));self.assertEqual(self.start(),3)
        self.assertEqual(self.paths[-1],(((11,9),),3))
        self.env.state.update(x=11,y=9);self.env.memory['wPlayerDirection']=4
        self.assertEqual(self.helper(self.env),4)
        self.env.state['battle']=2;self.assertIsNone(self.helper(self.env))

    def test_one_complete_transaction_then_next_item_from_buy_menu(self):
        self.start();self.assertEqual(self.yes(16,4),4)
        self.env.memory.update(wNumItems=1,wItems=[16,4],wMoney=list((15200).to_bytes(3,'big')))
        self.assertEqual(self.helper(self.env),5)
        self.assertEqual(self.helper.spent,4800);self.assertEqual(self.helper.index,1)
        self.env.screen([(2,'>BUY'),(4,'SELL'),(6,'QUIT')])
        self.assertEqual(self.helper(self.env),4)
        self.assertEqual(self.helper.plan[self.helper.index]['item'],38)

    def test_wrong_item_or_quantity_no_confirmation(self):
        self.start();self.assertEqual(self.yes(38,4),0)
        self.assertEqual(self.yes(16,5),0)
        self.assertFalse(self.helper.confirmed)

    def test_inventory_and_cash_must_both_match_exact_transaction(self):
        self.start();self.yes(16,4)
        self.env.memory.update(wNumItems=1,wItems=[16,4])
        self.assertIsNone(self.helper(self.env));self.assertIn('unexpected',self.helper.failure)

    def test_other_item_change_also_rejects_purchase_proof(self):
        self.env.memory.update(wNumItems=1,wItems=[38,1])
        self.start();self.yes(16,4)
        self.env.memory.update(wNumItems=2,wItems=[38,2,16,4],wMoney=list((15200).to_bytes(3,'big')))
        self.assertIsNone(self.helper(self.env));self.assertIn('unexpected',self.helper.failure)

    def test_three_transactions_finish_cleanly_and_cannot_reactivate(self):
        self.start();money=20000;stock=[]
        for item,qty,cost in ((16,4,4800),(38,2,1200),(39,1,1500)):
            self.yes(item,qty);stock += [item,qty];money-=cost
            self.env.memory.update(wNumItems=len(stock)//2,wItems=list(stock),wMoney=list(money.to_bytes(3,'big')))
            self.helper(self.env)
            self.env.screen([(2,'>BUY'),(4,'SELL'),(6,'QUIT')]);self.helper(self.env)
        self.env.screen();self.env.memory['wScriptMode']=0
        self.helper(self.env);self.helper(self.env)
        self.assertTrue(self.helper.completed);self.assertTrue(self.helper.ready)
        self.assertFalse(self.helper.activate());self.assertEqual(self.helper.spent,7500)

    def test_already_stocked_does_not_open_shop(self):
        self.env.memory.update(wNumItems=3,wItems=[16,4,38,2,39,1])
        self.assertIsNone(self.start());self.assertTrue(self.helper.ready)
        self.assertEqual(self.helper.buttons,0)

    def test_partial_affordable_trip_reports_shortfall_not_ready(self):
        self.env.memory['wMoney']=list((4200).to_bytes(3,'big'))
        self.start();self.yes(16,1)
        self.env.memory.update(wNumItems=1,wItems=[16,1],wMoney=list((3000).to_bytes(3,'big')))
        self.helper(self.env);self.env.screen();self.env.memory['wScriptMode']=0
        self.helper(self.env);self.helper(self.env)
        self.assertTrue(self.helper.completed);self.assertFalse(self.helper.ready)
        self.assertEqual(self.helper.shortfalls[16],3)

    def test_invalid_inventory_bag_capacity_action_budget_and_no_writes(self):
        self.env.memory['wNumItems']=21
        self.assertIsNone(self.start());self.assertEqual(self.helper.failure,'invalid_actual_item_pocket')
        self.setUp();before=deepcopy(self.env.memory);self.start();self.assertEqual(before,self.env.memory)
        self.helper.buttons=700;self.assertIsNone(self.helper(self.env));self.assertIn('budget',self.helper.failure)
        plan,missing=supply_plan({i:1 for i in range(80,100)},20000,180)
        self.assertFalse(plan);self.assertTrue(missing)

    def test_recovery_assess_is_readonly_and_rejects_malformed_pocket(self):
        helper=LeagueRecovery();self.env.memory.update(wPartyMon1HP=[0,180],wPartyMon1Status=0,
            wPartyMon1Moves=[172,15,108,70],wPartyMon1PP=[25,30,20,15])
        before=deepcopy(self.env.memory);self.assertTrue(helper.assess(self.env)['ready'])
        self.assertEqual(before,self.env.memory)
        self.env.memory['wNumItems']=21
        self.assertFalse(helper.assess(self.env)['ready'])
        self.assertIsNone(helper.action(self.env,{},enabled=True,checkpoint='rival'))
        self.assertEqual(helper.failure,'invalid_actual_item_pocket')

    def restore_lead(self):
        self.env.memory.update(wPartyMon1HP=[0,180],wPartyMon1MaxHP=[0,180],
            wPartyMon1Status=0,wPartyMon1Moves=[53,15,108,70],wPartyMon1PP=[15,30,20,15])

    def stock(self,values):
        self.env.memory.update(wNumItems=len(values),wItems=[v for pair in values.items() for v in pair])

    def stocked_initial(self):
        self.restore_lead();self.helper.observe_retry(self.env,0,False)
        self.stock({16:4,38:2,39:1});self.start()
        self.assertTrue(self.helper.completed)

    def finish_trip(self):
        if not self.helper.active:self.start()
        self.helper(self.env)
        while self.helper.index<len(self.helper.plan or []):
            p=self.helper.plan[self.helper.index]
            self.assertEqual(self.yes(p['item'],p['quantity']),4)
            raw=self.env.memory['wItems'];stock=dict(zip(raw[::2],raw[1::2]))
            stock[p['item']]=stock.get(p['item'],0)+p['quantity'];self.stock(stock)
            money=int.from_bytes(bytes(self.env.memory['wMoney']),'big')-p['quantity']*p['price']
            self.env.memory['wMoney']=list(money.to_bytes(3,'big'));self.helper(self.env)
            self.env.screen([(2,'>BUY'),(4,'SELL'),(6,'QUIT')]);self.helper(self.env)
        self.env.screen();self.env.memory['wScriptMode']=0
        self.helper(self.env);self.helper(self.env)
        self.assertTrue(self.helper.completed)

    def test_refill_requires_a_new_observed_loss_not_historical_counter(self):
        self.stocked_initial();self.stock({38:2,39:1})
        self.assertFalse(self.helper.observe_retry(self.env,0,True))
        self.helper=IndigoSupply(pathfinder=lambda *args:3);self.start()
        self.helper.completed=self.helper.ready=True;self.helper.active=False
        self.assertFalse(self.helper.observe_retry(self.env,1,True))
        self.assertFalse(self.helper.observe_retry(self.env,1,False))
        self.assertFalse(self.helper.observe_retry(self.env,1,True))
        self.assertEqual(self.helper.refills_used,0)

    def test_stale_healed_flag_and_return_map_do_not_authorize_refill(self):
        self.stocked_initial();self.stock({38:2,39:1})
        self.assertFalse(self.helper.observe_retry(self.env,1,True))
        self.assertFalse(self.helper.observe_retry(self.env,1,True))
        self.assertEqual(self.helper.retry_reason,'awaiting_new_center_heal')
        self.helper.observe_retry(self.env,1,False)
        self.env.state['map_name']='WILLS_ROOM'
        self.assertFalse(self.helper.observe_retry(self.env,1,True))
        self.env.state.update(map_name='INDIGO_PLATEAU_POKECENTER_1F',battle=2)
        self.assertFalse(self.helper.observe_retry(self.env,1,True))
        self.env.state['battle']=0
        self.assertTrue(self.helper.observe_retry(self.env,1,True))

    def test_actual_full_hp_status_and_all_pp_required_after_nurse_signal(self):
        for field,value in (('wPartyMon1HP',[0,179]),('wPartyMon1Status',64),
                            ('wPartyMon1PP',[14,30,20,15])):
            self.setUp();self.stocked_initial();self.stock({38:2,39:1})
            self.helper.observe_retry(self.env,1,False);self.env.memory[field]=value
            self.assertFalse(self.helper.observe_retry(self.env,1,True))
            self.assertEqual(self.helper.retry_reason,'actual_lead_not_fully_restored')
            self.restore_lead();self.assertTrue(self.helper.observe_retry(self.env,1,True))

    def test_already_stocked_loss_does_not_consume_only_refill(self):
        self.stocked_initial();self.helper.observe_retry(self.env,1,False)
        self.assertFalse(self.helper.observe_retry(self.env,1,True))
        self.assertEqual(self.helper.refills_used,0)
        self.assertEqual(self.helper.retry_reason,'already_stocked_after_loss')
        self.stock({16:1,38:2,39:1});self.helper.observe_retry(self.env,2,False)
        self.assertTrue(self.helper.observe_retry(self.env,2,True));self.helper(self.env)
        self.assertEqual(self.helper.plan,[dict(item=16,quantity=3,price=1200)])

    def test_three_loss_limit_and_regressed_or_invalid_count_never_refill(self):
        self.stocked_initial();self.stock({38:2,39:1})
        for n in (-1,True,1.0):self.assertFalse(self.helper.observe_retry(self.env,n,False))
        self.helper.observe_retry(self.env,3,False)
        self.assertFalse(self.helper.observe_retry(self.env,3,True))
        self.assertEqual(self.helper.retry_reason,'league_loss_cap_reached')
        self.assertFalse(self.helper.observe_retry(self.env,2,False))
        self.assertFalse(self.helper.observe_retry(self.env,2,True))
        self.assertEqual(self.helper.refills_used,0)

    def test_exact_initial_and_refill_transactions_preserve_lifetime_proof(self):
        self.restore_lead();self.helper.observe_retry(self.env,0,False)
        self.finish_trip();self.assertEqual(self.helper.spent,7500)
        initial_buttons=self.helper.buttons;self.stock({39:1})
        self.helper.observe_retry(self.env,1,False)
        self.assertTrue(self.helper.observe_retry(self.env,1,True))
        self.assertEqual(self.helper.buttons,initial_buttons)
        self.finish_trip();self.assertTrue(self.helper.ready)
        self.assertEqual(self.helper.spent,13500);self.assertEqual(self.helper.trip_spent,6000)
        self.assertEqual(self.helper.telemetry()['total_spending_remaining'],0)
        self.assertEqual([r['trip'] for r in self.helper.history],['initial']*3+['refill']*2)
        self.assertEqual(self.helper.refill_loss,1)
        self.stock({});self.helper.observe_retry(self.env,2,False)
        self.assertFalse(self.helper.observe_retry(self.env,2,True))
        self.assertFalse(self.helper.activate());self.assertEqual(self.helper.refills_used,1)

    def test_refill_budget_shortfall_and_reserve_are_explicit(self):
        self.stocked_initial();self.stock({});self.helper.observe_retry(self.env,1,False)
        self.assertTrue(self.helper.observe_retry(self.env,1,True));self.helper(self.env)
        self.assertEqual(sum(p['quantity']*p['price'] for p in self.helper.plan),6000)
        self.assertEqual(self.helper.shortfalls,{39:1})
        self.finish_trip();self.assertFalse(self.helper.ready)
        self.assertEqual(self.helper.trip_spent,6000)
        self.setUp();self.stocked_initial();self.stock({38:2,39:1})
        self.env.memory['wMoney']=list((4200).to_bytes(3,'big'))
        self.helper.observe_retry(self.env,1,False);self.helper.observe_retry(self.env,1,True)
        self.finish_trip();self.assertFalse(self.helper.ready)
        self.assertEqual(int.from_bytes(bytes(self.env.memory['wMoney']),'big'),3000)

    def test_refill_has_own_button_cap_but_no_lifetime_budget_reset(self):
        self.stocked_initial();self.helper.buttons=600;self.helper.trip_buttons=600
        self.stock({38:2,39:1});self.helper.observe_retry(self.env,1,False)
        self.helper.observe_retry(self.env,1,True)
        self.assertEqual(self.helper.buttons,600);self.assertEqual(self.helper.trip_buttons,0)
        self.helper.trip_buttons=700;self.helper.buttons=1300
        self.assertIsNone(self.helper(self.env));self.assertIn('action_budget',self.helper.failure)
        self.assertFalse(self.helper.activate())

    def test_five_initial_potions_is_explicit_separate_option_with_same_cap(self):
        plan,missing=supply_plan({38:2},20000,197,hp_recoveries=5)
        self.assertFalse(missing)
        self.assertEqual([(p['item'],p['quantity']) for p in plan],[(16,5),(39,1)])
        self.assertEqual(sum(p['quantity']*p['price'] for p in plan),7500)
        plan,missing=supply_plan({},20000,197,hp_recoveries=5)
        self.assertEqual(missing,{39:1})
        for n in (True,3,6,4.0):
            with self.assertRaises(ValueError):IndigoSupply(initial_hp_recoveries=n)
        limited=IndigoSupply(max_spend=99999,refill_max_spend=99999,reserve=0)
        self.assertEqual((limited.max_spend,limited.refill_max_spend,limited.reserve),(7500,6000,3000))

    def test_retry_observation_does_not_write_game_memory(self):
        self.stocked_initial();self.stock({38:2,39:1})
        before=deepcopy(self.env.memory)
        self.helper.observe_retry(self.env,1,False);self.helper.observe_retry(self.env,1,True)
        self.assertEqual(before,self.env.memory)

    def test_refill_five_target_replenishes_actual_deficit_from_four(self):
        self.helper=IndigoSupply(refill_hp_recoveries=5,pathfinder=lambda *args:3)
        self.stocked_initial();self.helper.observe_retry(self.env,1,False)
        self.assertTrue(self.helper.observe_retry(self.env,1,True))
        self.helper(self.env)
        self.assertEqual(self.helper.plan,[dict(item=16,quantity=1,price=1200)])
        self.finish_trip();self.assertTrue(self.helper.ready)
        self.assertEqual(self.helper.telemetry()['refill_hp_recoveries'],5)

    def test_explicit_five_initial_and_refill_preserve_total_13500(self):
        self.helper=IndigoSupply(initial_hp_recoveries=5,refill_hp_recoveries=5,
                                 pathfinder=lambda *args:3)
        self.restore_lead();self.stock({38:2});self.helper.observe_retry(self.env,0,False)
        self.finish_trip();self.assertEqual(self.helper.spent,7500)
        self.assertEqual(self.helper.history[0]['quantity'],5)
        self.stock({38:2,39:1});self.helper.observe_retry(self.env,1,False)
        self.assertTrue(self.helper.observe_retry(self.env,1,True));self.finish_trip()
        self.assertEqual(self.helper.trip_spent,6000);self.assertEqual(self.helper.spent,13500)
        self.assertEqual(self.helper.history[-1]['quantity'],5);self.assertTrue(self.helper.ready)
        self.assertEqual(self.helper.reserve,3000);self.assertEqual(self.helper.refills_used,1)

    def test_refill_five_target_does_not_expand_cap_to_cover_other_deficits(self):
        self.helper=IndigoSupply(refill_hp_recoveries=5,pathfinder=lambda *args:3)
        self.stocked_initial();self.stock({});self.helper.observe_retry(self.env,1,False)
        self.helper.observe_retry(self.env,1,True);self.helper(self.env)
        self.assertEqual(self.helper.plan,[dict(item=16,quantity=5,price=1200)])
        self.assertEqual(self.helper.shortfalls,{38:2,39:1})
        self.finish_trip();self.assertFalse(self.helper.ready);self.assertEqual(self.helper.trip_spent,6000)

    def test_refill_target_is_strict_and_defaults_remain_four(self):
        self.assertEqual((self.helper.initial_hp_recoveries,self.helper.refill_hp_recoveries),(4,4))
        for n in (True,3,6,4.0,'5',None):
            with self.assertRaises(ValueError):IndigoSupply(refill_hp_recoveries=n)


if __name__=='__main__':unittest.main()
