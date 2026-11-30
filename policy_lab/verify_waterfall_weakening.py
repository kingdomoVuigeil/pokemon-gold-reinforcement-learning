"""Read-only fake RAM/menu regressions for the bounded Poliwag detour."""
import unittest
from copy import deepcopy
from policy_lab.waterfall_carrier import _SafeWeakening, conservative_damage_bound, WaterfallCarrierAcquisition
from policy_lab.verify_surf_acquisition import Env, main


class WeakeningTests(unittest.TestCase):
    def setUp(self):
        self.env = Env(); self.helper = _SafeWeakening()
        self.env.captured((145, 57, 70, 250))
        self.env.memory.update(wCurBattleMon=2, wBattleMonSpecies=98, wEnemyMonSpecies=60,
            wBattleMonLevel=20, wBattleMonMoves=[145,57,70,250], wBattleMonPP=[30,15,15,15],
            wPartyMon3PP=[30,15,15,15], wPartyMon3Status=0)
        for name, value in dict(wPartyMon3HP=55,wPartyMon3MaxHP=55,wBattleMonHP=55,
            wBattleMonMaxHP=55,wEnemyMonHP=55,wEnemyMonMaxHP=55,wBattleMonSpclAtk=20,
            wPlayerSpAtk=20,wEnemyMonSpclDef=25,wEnemySpDef=25,wBattleMonAttack=50,
            wPlayerAttack=50,wEnemyMonDefense=25,wEnemyDefense=25).items(): self.word(name,value)

    def word(self, name, value): self.env.memory[name]=list(value.to_bytes(2,'big'))
    def action(self, info=None):
        from policy_lab.surf_acquisition import screen_lines
        return self.helper.action(self.env, info or main(), screen_lines(self.env))

    def test_upper_bound_covers_critical_weather_item_badge_stab(self):
        # Maximum critical Bubble before boosts: floor(10*20*20/25/50)*2+2 =8.
        # All actual integer modifiers are <= the conservative bound of13.
        self.assertGreaterEqual(conservative_damage_bound(self.env,145),11)
        self.assertLess(conservative_damage_bound(self.env,145),20)
        self.assertIsNone(conservative_damage_bound(self.env,250))

    def test_critical_ignoring_lowered_attack_and_raised_defense_is_bounded(self):
        initial=conservative_damage_bound(self.env,145)
        self.word('wBattleMonSpclAtk',5); self.word('wEnemyMonSpclDef',100)
        self.assertEqual(conservative_damage_bound(self.env,145),initial)
        self.word('wBattleMonSpclAtk',60); self.word('wEnemyMonSpclDef',10)
        self.assertGreater(conservative_damage_bound(self.env,145),initial)

    def test_unknown_or_truncated_extreme_stats_forbid_attack(self):
        self.word('wPlayerSpAtk',0)
        self.assertIsNone(conservative_damage_bound(self.env,145))
        self.word('wPlayerSpAtk',300)
        self.assertIsNone(conservative_damage_bound(self.env,145))
        self.env.memory['wBattleMonSpecies']=157
        self.assertIsNone(conservative_damage_bound(self.env,70))

    def test_switch_goes_to_pkmn_not_run(self):
        self.env.memory.update(wCurBattleMon=0,wBattleMonSpecies=157)
        self.assertEqual(self.action(main(x=2,y=2)),3)
        self.assertEqual(self.action(main(x=1,y=1)),2)
        self.assertEqual(self.action(main(x=2,y=1)),4)
        self.assertEqual(self.helper.target_slot,3)
        self.assertEqual(self.helper.switches_observed,0)

    def test_real_party_cursor_and_switch_submenu(self):
        self.env.memory.update(wCurBattleMon=0,wBattleMonSpecies=157,wMenuCursorY=1)
        self.env.screen([(1,'>TYPHLOSION'),(4,'KRABBY'),(8,'CANCEL')])
        self.assertEqual(self.action(main(main=False,party=True)),0)
        self.env.memory['wMenuCursorY']=3
        self.assertEqual(self.action(main(main=False,party=True)),4)
        self.env.screen([(4,'SWITCH'),(6,'>STATS'),(8,'CANCEL')])
        self.assertEqual(self.action(main(main=False,party=True)),3)

    def test_half_hp_stops_before_another_attack(self):
        self.word('wEnemyMonHP',27)
        self.assertIsNone(self.action());self.assertEqual(self.helper.reason,'target_half_hp_reached')

    def test_no_hp_or_unhealthy_candidate_falls_back_to_balls(self):
        self.word('wPartyMon3HP',10)
        self.assertIsNone(self.action()); self.assertEqual(self.helper.reason,'no_healthy_krabby_with_pp')

    def test_status_confusion_encore_or_transform_use_balls(self):
        for name,value in [('wBattleMonStatus',1),('wBattleMonStatus',64),('wEnemyMonStatus',8),
                           ('wPlayerSubStatus3',128),('wPlayerSubStatus5',8),('wPlayerSubStatus5',16)]:
            self.setUp(); self.env.memory[name]=value
            self.assertIsNone(self.action());self.assertEqual(self.helper.reason,'health_or_status_requires_balls')

    def test_disabled_or_no_pp_move_never_selected(self):
        self.env.memory['wBattleMonPP']=[0,15,0,15]
        self.assertIsNone(self.action(main(disabled_move=57)))
        self.assertEqual(self.helper.reason,'no_safe_usable_attack')

    def test_unsafe_strength_is_not_selected_and_critical_margin_is_kept(self):
        self.assertEqual(self.action(),4)
        self.assertNotEqual(self.helper.last_move,70)
        self.assertLess(self.helper.last_bound,53)
        self.word('wEnemyMonHP',self.helper.last_bound+2)
        self.helper.done=False
        self.action()
        if not self.helper.done:self.assertLess(self.helper.last_bound,self.helper.latest_hp-2)

    def test_move_panel_recalculates_safety_and_cursor(self):
        self.action()
        selected=self.env.memory['wBattleMonMoves'].index(self.helper.last_move)
        self.assertEqual(self.action(main(main=False,moves=True,y=selected+1)),4)
        self.assertEqual(self.action(main(main=False,moves=True,y=4)),3)

    def test_pp_counts_consumption_not_button_calls(self):
        self.action();self.action();self.assertEqual(self.helper.pp_uses,0)
        self.env.memory['wBattleMonPP'][0]-=1
        self.action();self.assertEqual(self.helper.pp_uses,1)
        self.action();self.assertEqual(self.helper.pp_uses,1)

    def test_party_switch_or_move_removal_is_not_pp_use(self):
        self.action()
        self.env.memory.update(wCurBattleMon=0,wBattleMonSpecies=157,
                               wBattleMonMoves=[172,15,108,70],wBattleMonPP=[5,5,5,5])
        self.assertIsNone(self.action());self.assertEqual(self.helper.pp_uses,0)
        self.assertEqual(self.helper.reason,'active_battler_changed')

    def test_pp_and_button_budgets_stop_finitely(self):
        self.action();self.env.memory['wBattleMonPP'][0]-=6
        self.assertIsNone(self.action());self.assertEqual(self.helper.reason,'weakening_budget_reached')
        self.setUp();self.helper.buttons=120
        self.assertIsNone(self.action());self.assertEqual(self.helper.reason,'weakening_budget_reached')

    def test_no_memory_writes_and_finite_telemetry(self):
        before=deepcopy(self.env.memory);self.action()
        self.assertEqual(before,self.env.memory)
        data=self.helper.telemetry()
        self.assertEqual(data['switches_observed'],1)
        self.assertEqual(data['buttons_remaining'],119)

    def test_real_carrier_controller_routes_weakening_then_capture(self):
        controller=WaterfallCarrierAcquisition()
        controller.enabled=controller._engaged=True
        self.env.state.update(battle=1,map_name='ECRUTEAK_CITY')
        self.env.memory['wBattleType']=4
        self.env.current_battle={'start_action':100}
        self.assertEqual(controller(self.env,main()),4)
        self.assertEqual(controller.phase,'weakening')
        self.word('wEnemyMonHP',27)
        self.assertEqual(controller(self.env,main()),0)
        self.assertEqual(controller.phase,'capture')
        self.assertEqual(controller.telemetry()['balls_remaining'],12)
        self.assertEqual(controller.telemetry()['weakening']['reason'],'target_half_hp_reached')


if __name__ == '__main__': unittest.main()
