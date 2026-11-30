import unittest
from types import SimpleNamespace
from unittest.mock import patch
from policy_lab.battle_tactics import sudowoodo_skip_action


class QuestSkipChecks(unittest.TestCase):
    def setUp(self):
        self.env=SimpleNamespace(state={'battle':1,'map_name':'ROUTE_36'},current_battle={'run_attempts':0},read=lambda name:185)
        self.info=dict(main=True,moves=False,party=False,bag=False,naming=False,hp=1,x=1,y=1)

    def call(self, bottle=True, cleared=False):
        with patch('policy_lab.navigation.event_set',side_effect=lambda env,name: bottle if name=='EVENT_GOT_SQUIRTBOTTLE' else cleared):
            return sudowoodo_skip_action(self.env,self.info)

    def test_narrow_ordinary_run_sequence(self):
        self.assertEqual(self.call(),0)
        self.info['y']=2;self.assertEqual(self.call(),2)
        self.info['x']=2;self.assertEqual(self.call(),4)

    def test_no_trainer_or_unrelated_wild_skip(self):
        self.env.state['battle']=2;self.assertIsNone(self.call())
        self.env.state['battle']=1;self.env.state['map_name']='ROUTE_34';self.assertIsNone(self.call())
        self.env.state['map_name']='ROUTE_36';self.env.read=lambda name:54;self.assertIsNone(self.call())

    def test_quest_flags_and_attempt_cap(self):
        self.assertIsNone(self.call(bottle=False));self.assertIsNone(self.call(cleared=True))
        self.env.current_battle['run_attempts']=2;self.assertIsNone(self.call())

    def test_fainted_party_handler_keeps_priority(self):
        self.info['forced_party_slot']=2;self.assertIsNone(self.call())


if __name__=='__main__':unittest.main()
