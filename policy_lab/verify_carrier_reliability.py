"""Staged fake-environment tests; no emulator or runtime source changes."""
import unittest
from pathlib import Path
from copy import deepcopy
from policy_lab.waterfall_carrier import WaterfallCarrierAcquisition, compatible_party_slot
from policy_lab.ecruteak_ball_supply import EcruteakBallSupply
from policy_lab.verify_surf_acquisition import Env, main

class CarrierReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.e=Env();self.e.state.update(battle=1,map_name='ECRUTEAK_CITY')
        self.e.memory.update(wBattleType=4,wEnemyMonSpecies=60,wBalls=[5,12])
        self.e.current_battle={'start_action':100}
        self.h=WaterfallCarrierAcquisition();self.h.enabled=self.h._engaged=True

    def test_twelve_real_debits_are_a_hard_limit_not_button_count(self):
        self.h(self.e,main());self.h(self.e,main())
        self.assertEqual(self.h.total_ball_uses,0)
        for left in range(11,-1,-1):
            self.e.memory['wBalls']=[5,left];self.h(self.e,main())
        self.assertEqual(self.h.total_ball_uses,12)
        self.assertEqual(self.h.failure,'carrier_ball_budget_exhausted')
        self.assertFalse(self.h.complete)
        self.e.memory['wBalls']=[5,12]
        self.assertIsNone(self.h(self.e,main()))
        self.assertEqual(self.h.total_ball_uses,12)

    def test_constructor_cannot_remove_capture_or_target_caps(self):
        h=WaterfallCarrierAcquisition(max_balls=999,max_targets=99,max_casts=99)
        self.assertEqual((h.max_balls,h.max_targets,h.max_casts),(12,2,20))

    def test_poke_ball_preferred_for_actual_poliwag_when_both_owned(self):
        self.h(self.e,main())
        self.e.memory.update(wNumBalls=2,wBalls=[4,5,5,12],wCurPocket=1)
        self.e.screen([(3,'>GREAT BALL'),(5,'POKE BALL')],pack=True)
        self.assertEqual(self.h(self.e,main(main=False)),0)

    def test_no_menu_or_success_for_trainer_wrong_species_or_map(self):
        for changes,memory in [({'battle':2},{}),({}, {'wEnemyMonSpecies':130}),({'map_name':'OLIVINE_CITY'}, {})]:
            self.setUp();self.e.state.update(changes);self.e.memory.update(memory)
            before=deepcopy(self.e.memory);self.assertIsNone(self.h(self.e,main()))
            self.assertFalse(self.h.complete);self.assertEqual(before,self.e.memory)

    def test_egg_hidden_move_and_capture_animation_do_not_prove_carrier(self):
        self.e.memory.update(wPartyCount=2,wPartySpecies=[157,253,0,0,0,0],wPartyMon2Moves=[127,0,0,0],wWildMon=60)
        self.assertIsNone(compatible_party_slot(self.e));self.h(self.e,main())
        self.assertFalse(self.h.complete)

    def test_real_non_egg_carrier_then_ui_cleanup_required(self):
        self.e.memory.update(wPartyCount=3,wPartySpecies=[157,253,60,0,0,0])
        self.assertEqual(compatible_party_slot(self.e),3)
        self.h(self.e,main());self.assertFalse(self.h.complete)
        self.e.state['battle']=0;self.e.memory['wScriptMode']=0;self.e.screen()
        for _ in range(3):self.h(self.e,{})
        self.assertTrue(self.h.complete)

    def test_source_shows_rate255_saturation_and_ecruteak_poke_stock(self):
        root=Path(__file__).resolve().parent
        # Find actual project root without guessing the work folder depth.
        while not (root/'vendor/pokegold').exists():
            if root.parent == root:raise RuntimeError('Gold vendor root missing')
            root=root.parent
        base=(root/'vendor/pokegold/data/pokemon/base_stats/poliwag.asm').read_text()
        self.assertIn('db 255 ; catch rate',base)
        marts=(root/'vendor/pokegold/data/items/marts.asm').read_text().split('MartEcruteak:',1)[1].split('MartMahogany1:',1)[0]
        self.assertIn('db POKE_BALL',marts)
        engine=(root/'vendor/pokegold/engine/items/item_effects.asm').read_text()
        great=engine.split('GreatBallMultiplier:',1)[1].split('HeavyBallMultiplier:',1)[0]
        self.assertIn('ld b, $ff',great)
        # Accepted RNG values0..85 at fullHP =>86/256; high-price saturation same.
        self.assertEqual(min(255,255*3//2),255)
        self.assertLess((170/256)**12,.008)
        self.assertLess(12*200,5*600)

    def test_one_purchase_remains_bounded_and_preserves_reserve(self):
        e=Env();e.state.update(battle=0,map_name='ECRUTEAK_CITY',x=27,y=16)
        e.memory.update(wMoney=list((5400).to_bytes(3,'big')),wBalls=[5,0])
        shop=EcruteakBallSupply(quantity=999,pathfinder=lambda *a:3)
        shop(e,enabled=True);self.assertEqual(shop.planned_quantity,12)
        self.assertEqual(shop.before_money-shop.planned_quantity*200,3000)
        shop.completed=True;self.assertFalse(shop.activate())

if __name__=='__main__':unittest.main()
