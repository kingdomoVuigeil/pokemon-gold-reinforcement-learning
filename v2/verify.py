"""Small meaningful regression checks for observations, checkpoint replay and gates."""
import unittest,hashlib
import numpy as np
import torch
from stable_baselines3 import PPO
from gold_env import ROOT
from v2.environment import ContextGoldEnv,achieved
from v2.model import ContextFeatures,RehearsalPPO,transfer_weights,policy_observation
from v2.evaluate import quality

class Checks(unittest.TestCase):
    def test_quality_separates_modes_and_requires_full_sample(self):
        games=[dict(mode=m,success=i<18) for m in ('deterministic','sampled') for i in range(20)]
        self.assertTrue(quality(games)['passed'])
        games[0]['success']=False
        self.assertFalse(quality(games)['passed'])
        self.assertFalse(quality([dict(mode=m,success=True) for m in ('deterministic','sampled') for _ in range(19)])['passed'])
    def test_readonly_context_and_handoff(self):
        e=ContextGoldEnv();e.reset(seed=992)
        try:
            before=bytes(e.pyboy.memory[0xc000:0xe000]);metrics=e.metrics()
            o=e._observation();self.assertTrue(e.observation_space.contains(o))
            self.assertEqual(before,bytes(e.pyboy.memory[0xc000:0xe000]))
            e.begin_return_observations()
            self.assertEqual(before,bytes(e.pyboy.memory[0xc000:0xe000]));self.assertEqual(metrics,e.metrics())
            self.assertFalse(achieved(e.state,'starter'));self.assertFalse(achieved(e.state,'first_badge'))
            e.begin_next_observations()
            self.assertEqual(before,bytes(e.pyboy.memory[0xc000:0xe000]));self.assertEqual(metrics,e.metrics())
        finally:e.close()
    def test_promotion_requires_disjoint_heldout_batches(self):
        from v2.pipeline import gate_next_stage
        def batch(prefix,mode='heldout'):
            games=[dict(mode=m,success=True,case={'sha256':prefix+str(i)}) for m in ('deterministic','sampled') for i in range(20)]
            return dict(games=games,quality=quality(games),target='egg_delivery',label=mode,early_sha256='frozen-model')
        self.assertTrue(gate_next_stage([batch('a'),batch('b')],'egg_delivery'))
        self.assertFalse(gate_next_stage([batch('a'),batch('a')],'egg_delivery'))
        self.assertFalse(gate_next_stage([batch('a','development'),batch('b')],'egg_delivery'))
        self.assertFalse(gate_next_stage([batch('a')],'egg_delivery'))
        changed=batch('b');changed['battle_sha256']='different-battle-model'
        self.assertFalse(gate_next_stage([batch('a'),changed],'egg_delivery'))
        duplicate=batch('b')
        for g in duplicate['games']:g['case']['sha256']='same-start'
        self.assertFalse(gate_next_stage([batch('a'),duplicate],'egg_delivery'))
    def test_incomplete_prerequisite_cannot_launch_next_stage(self):
        from unittest.mock import patch
        from v2.advance import advance
        with patch('v2.advance.CAMPAIGN',ROOT/'work/nonexistent_gate_test'):
            with self.assertRaisesRegex(RuntimeError,'locked'):advance('violet_city',seconds=1)
    def test_teacher_naming_confirms_after_start(self):
        from unittest.mock import patch
        from v2.teacher import EarlyTeacher
        class Keyboard:
            state={'map_name':'ELMS_LAB','x':4,'y':2};actions=np.asarray([1.,0,0])
            def read(self,name):return 1
        with patch('v2.environment.ui_flags',return_value=(False,False,True)):
            self.assertEqual(EarlyTeacher().action(Keyboard()),4)
            Keyboard.actions=np.asarray([4/6,0,0])
            self.assertEqual(EarlyTeacher().action(Keyboard()),6)
    def test_teacher_import_does_not_mutate_legacy_navigation(self):
        import navigation
        self.assertNotIn('MR_POKEMONS_HOUSE',navigation.SPECS)
    def test_resume_keeps_partial_checkpoint_and_continues_its_weights(self):
        import tempfile
        from pathlib import Path
        from v2.common import resume_run_directory,write_json,sha256
        with tempfile.TemporaryDirectory(dir=ROOT/'work') as temp:
            base=Path(temp)/'trial';base.mkdir();saved=base/'model.zip';saved.write_bytes(b'checkpoint fixture')
            write_json(base/'training_result.json',dict(new_steps=8,seconds=1,stopped=True,sha256=sha256(saved)))
            folder,parent=resume_run_directory(base,600,ROOT/'best_agent/early_policy.zip')
            self.assertNotEqual(folder,base);self.assertEqual(parent,saved)
            self.assertEqual(saved.read_bytes(),b'checkpoint fixture')
    def test_legacy_transfer_exact_before_context_learning(self):
        torch.set_num_threads(1);e=ContextGoldEnv();obs,_=e.reset(seed=993)
        try:
            parent=ROOT/'best_agent/early_policy.zip';old=PPO.load(parent,device='cpu')
            new=RehearsalPPO('MultiInputPolicy',e,device='cpu',n_steps=16,batch_size=16,
                             policy_kwargs=dict(features_extractor_class=ContextFeatures,net_arch=dict(pi=[128],vf=[128])))
            transfer_weights(new,parent)
            with torch.no_grad():
                a=old.policy.get_distribution(old.policy.obs_to_tensor(policy_observation(old,obs))[0]).distribution.probs
                b=new.policy.get_distribution(new.policy.obs_to_tensor(obs)[0]).distribution.probs
            torch.testing.assert_close(a,b,rtol=1e-5,atol=1e-6)
        finally:e.close()
    def test_v2_context_extension_preserves_existing_policy(self):
        torch.set_num_threads(1);e=ContextGoldEnv();obs,_=e.reset(seed=994)
        try:
            parent=ROOT/'campaigns/20261102_reliability/runs/001/model.zip'
            if not parent.exists():self.skipTest('First context checkpoint not yet trained')
            old=PPO.load(parent,device='cpu')
            new=RehearsalPPO('MultiInputPolicy',e,device='cpu',n_steps=16,batch_size=16,
                     policy_kwargs=dict(features_extractor_class=ContextFeatures,net_arch=dict(pi=[128],vf=[128])))
            transfer_weights(new,parent)
            with torch.no_grad():
                a=old.policy.get_distribution(old.policy.obs_to_tensor(policy_observation(old,obs))[0]).distribution.probs
                b=new.policy.get_distribution(new.policy.obs_to_tensor(obs)[0]).distribution.probs
            torch.testing.assert_close(a,b,rtol=1e-5,atol=1e-6)
        finally:e.close()

if __name__=='__main__':unittest.main()
