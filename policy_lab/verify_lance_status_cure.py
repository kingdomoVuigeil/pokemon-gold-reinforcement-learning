import unittest
from copy import deepcopy
from policy_lab.lance_status_cure import LanceStatusCure
from policy_lab import verify_lance_battle_healing as healing_fixtures
from policy_lab.verify_surf_acquisition import main
class StatusTests(unittest.TestCase):
 def setUp(self):
  f=healing_fixtures.LanceHealingTests();f.setUp();self.env=f.env;self.h=LanceStatusCure()
  self.env.memory.update(wBattleMonHP=[0,160],wPartyMon1HP=[0,160],wBattleMonStatus=64,wPartyMon1Status=64,wCurItem=38)
 def begin(self):return self.h(self.env,main(),enabled=True)
 def select(self):
  self.env.screen([(1,'>TYPHLOSION'),(8,'CANCEL'),(14,'USE ON WHICH')]);self.env.memory['wMenuCursorY']=1
  return self.h(self.env,main(main=False,party=True))
 def clear(self):
  self.env.memory.update(wBattleMonStatus=0,wPartyMon1Status=0);self.env.screen([(14,'STATUS WAS HEALED')]);self.h(self.env,main(main=False))
 def test_exact_encounter_enable(self):
  self.assertIsNone(self.h(self.env,main()));self.env.memory['wOtherTrainerClass']=8;self.assertIsNone(self.begin())
  self.env.memory['wOtherTrainerClass']=16;self.env.current_battle=None;self.assertIsNone(self.begin())
 def test_actual_paralysis_and_above_half(self):
  self.env.memory['wBattleMonStatus']=0;self.assertIsNone(self.begin())
  self.env.memory['wBattleMonStatus']=64;self.env.memory['wBattleMonHP']=[0,100];self.assertIsNone(self.begin())
  self.env.memory['wBattleMonHP']=[0,101];self.assertEqual(self.begin(),0)
 def test_correct_existing_item(self):
  self.env.memory.update(wNumItems=1,wItems=[16,3]);self.assertIsNone(self.begin());self.assertEqual(self.h.phase,'no_existing_full_heal')
 def test_normal_pack_never_run_and_party_guard(self):
  self.begin();self.assertEqual(self.h(self.env,main(x=2,y=2)),1);self.env.memory['wCurItem']=16
  self.assertIsNone(self.select());self.assertIn('wrong_item',self.h.failure)
 def test_delayed_exact_debit_clear_and_reparalysis(self):
  self.begin();self.select();self.clear();self.assertEqual(self.h.uses,0)
  self.env.memory.update(wBattleMonStatus=64,wPartyMon1Status=64,wItems=[16,3,38,1]);self.h(self.env,main(main=False))
  self.assertEqual(self.h.uses,1);self.assertTrue(self.h.history[-1]['status_cleared'])
 def test_debit_alone_or_stale_party_clear_never_proves(self):
  self.begin();self.select();self.env.memory.update(wPartyMon1Status=0,wItems=[16,3,38,1]);self.h(self.env,main(main=False))
  self.assertEqual(self.h.uses,0);self.assertTrue(self.h.pending)
 def test_other_inventory_change_fails(self):
  self.begin();self.select();self.clear();self.env.memory.update(wItems=[16,2,38,1]);self.h(self.env,main(main=False))
  self.assertEqual(self.h.failure,'unexpected_inventory_change')
 def test_two_uses_only(self):
  for n in (1,0):
   self.env.memory.update(wBattleMonStatus=64,wPartyMon1Status=64);self.env.screen();self.begin();self.select();self.clear()
   self.env.memory.update(wNumItems=2 if n else 1,wItems=[16,3,38,n] if n else [16,3]);self.h(self.env,main());self.env.screen()
  self.assertEqual(self.h.total_uses,2);self.env.memory.update(wBattleMonStatus=64,wPartyMon1Status=64);self.assertIsNone(self.begin())
 def test_no_forced_switch_or_identity_change(self):
  self.assertIsNone(self.h(self.env,main(forced_party_slot=3),enabled=True));self.begin();self.env.memory['wCurBattleMon']=1
  self.assertIsNone(self.h(self.env,main()));self.assertIn('living_lead_changed',self.h.failure)
 def test_bounds_and_memory_unchanged(self):
  self.assertEqual(LanceStatusCure(999,999,.1).max_actions,160);self.assertEqual(LanceStatusCure(hp_fraction=.1).hp_fraction,.5)
  before=deepcopy(self.env.memory);self.begin();self.assertEqual(before,self.env.memory)
if __name__=='__main__':unittest.main()
