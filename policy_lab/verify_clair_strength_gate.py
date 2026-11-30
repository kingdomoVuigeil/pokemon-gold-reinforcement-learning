"""Fake observations only; no emulator. Guarded readiness is adopted only by guided policies."""
import unittest
from copy import deepcopy
from policy_lab.verify_surf_acquisition import Env
from policy_lab.lead_strength_teaching import LeadStrengthTeaching
from policy_lab.hm_teaching import HM04_INDEX
try:
    from policy_lab.clair_strength_gate import should_prepare_clair_strength
except ImportError:
    from clair_strength_gate import should_prepare_clair_strength

class ClairReadinessGateTests(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.env.state.update(map_name='BLACKTHORN_CITY',battle=0)
        self.env.memory.update(wJohtoBadges=127,wPartyMon1Moves=[172,15,108,52],
            wPartyMon1HP=[0,197],wPartyMon1MaxHP=[0,197],wPartyMon1Status=0,
            wPartyMon1PP=[25,30,20,25],wNumItems=0,wItems=[])
        self.env.memory['wPartySpecies'][0]=157
        self.env.memory['wTMsHMs'][HM04_INDEX]=1

    def test_no_chuck_loss_required_but_only_guided_candidate(self):
        self.assertFalse(should_prepare_clair_strength(self.env))
        self.assertTrue(should_prepare_clair_strength(self.env,guided=True))
        before=deepcopy(self.env.memory)
        teacher=LeadStrengthTeaching();teacher(self.env,enabled=should_prepare_clair_strength(self.env,True))
        self.assertEqual(before,self.env.memory);self.assertTrue(teacher.enabled)

    def test_no_activation_other_location_badge_or_battle(self):
        for field,value in [('map_name','CIANWOOD_CITY'),('battle',2)]:
            self.setUp();self.env.state[field]=value
            self.assertFalse(should_prepare_clair_strength(self.env,True))
        for mask in (63,255,0):
            self.setUp();self.env.memory['wJohtoBadges']=mask
            self.assertFalse(should_prepare_clair_strength(self.env,True))

    def test_actual_hm_species_and_redundancy_required(self):
        for moves in ([172,15,108,70],[52,15,108,33],[172,15,108,33]):
            self.setUp();self.env.memory['wPartyMon1Moves']=moves
            self.assertFalse(should_prepare_clair_strength(self.env,True))
        self.setUp();self.env.memory['wTMsHMs'][HM04_INDEX]=0
        self.assertFalse(should_prepare_clair_strength(self.env,True))
        self.setUp();self.env.memory['wPartySpecies'][0]=253
        self.assertFalse(should_prepare_clair_strength(self.env,True))

    def test_existing_teacher_deletes_only_actual_ember_slot(self):
        helper=LeadStrengthTeaching();helper(self.env,enabled=True)
        self.env.screen([(1,'WHICH MOVE SHOULD'),(3,'BE FORGOTTEN')])
        self.env.memory.update(wPutativeTMHMMove=70,wCurPartyMon=0,wMenuCursorY=4)
        before=deepcopy(self.env.memory)
        self.assertEqual(helper(self.env),4);self.assertEqual(before,self.env.memory)
        self.env.memory['wCurPartyMon']=1
        self.assertIsNone(helper(self.env));self.assertEqual(helper.failure,'unexpected_forget_party_slot')


class ReviewCohortTests(unittest.TestCase):
    def test_fixed_cohorts_override_old_parent_options(self):
        from policy_lab.policies import choose_params,BASE_PARAMS
        for lane in ('temperature','exploration','battle','hybrid'):
            old=dict(BASE_PARAMS[lane],prepare_clair_strength=False,lance_battle_healing=lane=='temperature',lance_status_cure=lane=='temperature',league_hp_recoveries=4 if lane=='battle' else 5,thunderpunch_candidate=True)
            parent=dict(lane=lane,generation=1,completed=True,completed_runs=5,aggregate_rank=[0,8],params=old,runs=[dict(violet_reached=True)]*5)
            params,reasons,_=choose_params(lane,2,[parent])
            self.assertTrue(params['prepare_clair_strength'])
            self.assertEqual(params['lance_battle_healing'],lane!='temperature')
            self.assertEqual(params['lance_status_cure'],lane!='temperature')
            self.assertEqual(params['league_hp_recoveries'],5 if lane!='temperature' else 4)
            self.assertEqual(params['thunderpunch_candidate'],lane=='hybrid')
            self.assertTrue(any('Review02' in reason for reason in reasons))

    def test_first_generation_preserves_selected_parent_temperature(self):
        from policy_lab.policies import choose_params,BASE_PARAMS
        own=dict(lane='battle',generation=0,completed=True,completed_runs=5,aggregate_rank=[0,8],params=dict(BASE_PARAMS['battle'],temperature=.47),runs=[dict(violet_reached=True)]*5)
        peer=dict(lane='exploration',generation=0,completed=True,completed_runs=5,aggregate_rank=[0,9],params=dict(BASE_PARAMS['exploration'],temperature=1.1),runs=[dict(violet_reached=True)]*5)
        params,reasons,sources=choose_params('battle',1,[own,peer])
        self.assertEqual(params['temperature'],.47)
        self.assertEqual(params['emergency_hp'],own['params']['emergency_hp'])
        self.assertEqual(params['pp_weight'],own['params']['pp_weight'])
        self.assertFalse(any(s['kind']=='shared temperature evidence' for s in sources))
        self.assertTrue(any('deferred until generation2' in r for r in reasons))
        later,_,sources=choose_params('battle',2,[own,peer])
        self.assertNotEqual(later['temperature'],.47)
        self.assertTrue(any(s['kind']=='shared temperature evidence' for s in sources))

    def test_baseline_dictionary_exactly_unchanged(self):
        from policy_lab.policies import choose_params,BASE_PARAMS
        self.assertEqual(choose_params('baseline',5,[])[0],BASE_PARAMS['baseline'])

if __name__=='__main__':unittest.main()
