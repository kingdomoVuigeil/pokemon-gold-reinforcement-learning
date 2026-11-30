import unittest
from unittest.mock import patch
from v3.combat import CombatGoldEnv,combat_observation,teacher_action

class CombatChecks(unittest.TestCase):
    def test_focused_rehearsal_retains_other_maps_and_excludes_old_battles(self):
        import tempfile,numpy as np
        from pathlib import Path
        from v2.model import Demonstrations
        from v2.environment import CONTEXT_MAPS
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)/'data.npz';context=np.zeros((6,211),np.float32)
            context[:2,CONTEXT_MAPS.index('MR_POKEMONS_HOUSE')]=1
            stats=np.zeros((6,50),np.float32);stats[-1,2]=1
            np.savez(p,context=context,stats=stats,actions=np.array([0,5,0,4,6,4]))
            d=Demonstrations([p],'cpu',42,exclude_battles=True,focus_map='MR_POKEMONS_HOUSE',focus_fraction=.4)
            self.assertEqual(len(d.prob),5)
            self.assertAlmostEqual(float(d.prob[:2].sum()),.4)
            self.assertAlmostEqual(float(d.prob[2:].sum()),.6)
    def test_stop_request_reaches_nested_stages_only(self):
        import tempfile
        from pathlib import Path
        from v2.common import ROOT,stop_requested
        with tempfile.TemporaryDirectory(prefix='stop_check_',dir=ROOT/'dashboard') as temp:
            p=Path(temp);child=p/'nested';child.mkdir()
            self.assertFalse(stop_requested(child))
            (p/'STOP.flag').write_text('verification')
            self.assertTrue(stop_requested(child))

    def test_combat_observation_is_read_only(self):
        e=CombatGoldEnv({'target':'battle_win','start_states':['route29_battle.state']});e.reset(seed=9991)
        try:
            before=bytes(e.pyboy.memory[0xc000:0xe000]);obs=e._observation()
            self.assertTrue(e.observation_space.contains(obs))
            self.assertEqual(before,bytes(e.pyboy.memory[0xc000:0xe000]))
        finally:e.close()
    def test_healthy_teacher_closes_run_cursor_and_selects_fight(self):
        class Env:state={'battle':1};actions=[0.]
        b=dict(main=True,moves=False,naming=False,bag=False,party=False,hp=1,enemy_hp=1,
               ids=[33,43,0,0],pp=[35,30,0,0],power=[35,0,0,0],effect=[1,1,1,1],x=2,y=2)
        with patch('v3.combat.battle_info',return_value=b):
            self.assertEqual(teacher_action(Env()),3)
            b.update(x=2,y=1);self.assertEqual(teacher_action(Env()),1)
            b.update(x=1,y=1);self.assertEqual(teacher_action(Env()),4)
    def test_move_cursor_uses_live_menu_row_and_skips_empty_pp(self):
        class Env:state={'battle':2};actions=[0.]
        b=dict(main=False,moves=True,naming=False,bag=False,party=False,hp=.1,enemy_hp=1,
               ids=[33,52,0,0],pp=[0,10,0,0],power=[35,60,0,0],effect=[1,2,1,1],x=1,y=1,move_cursor=1)
        with patch('v3.combat.battle_info',return_value=b):
            self.assertEqual(teacher_action(Env()),0)
            b['y']=2;self.assertEqual(teacher_action(Env()),4)
    def test_status_move_pp_does_not_hide_empty_damaging_move(self):
        from v3.combat import demonstration_action
        b=dict(main=True,moves=False,naming=False,bag=False,party=False,hp=.8,enemy_hp=.6,
               ids=[33,43,0,0],pp=[0,30,0,0],power=[35,0,0,0],effect=[1,1,1,1],x=1,y=1)
        self.assertEqual(demonstration_action(b,1),0)  # wild: move toward Run
        self.assertEqual(demonstration_action(b,2),4)  # trainer: Fight
        b['pp'][0]=1
        self.assertEqual(demonstration_action(b,1),4)  # one usable attack remains
    def test_battle_win_requires_real_completed_fight(self):
        e=CombatGoldEnv({'target':'battle_win','start_states':['route29_battle.state'],'episode_steps':1000});e.reset(seed=9992)
        try:
            self.assertFalse(e.metrics()['target_success'])
            for _ in range(1000):
                _,_,done,truncated,_=e.step(teacher_action(e))
                if done or truncated:break
            m=e.metrics();self.assertEqual(m['battles_won'],1);self.assertEqual(m['battles_fled'],0)
            self.assertGreater(m['experience_gain'],0);self.assertTrue(m['target_success'])
        finally:e.close()

if __name__=='__main__':unittest.main()
