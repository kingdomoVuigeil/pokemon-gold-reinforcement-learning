"""Regressions for recorded Gold Pack, redraw and trapped-RUN failures."""
import unittest
from unittest.mock import patch
from policy_lab import policies as policy

class Env:
    def __init__(self,pack=False,text='',cursor=True):
        self.tiles=[0x7F]*360
        if pack:self.tiles[:20]=list(range(0x28,0x3C))
        for i,ch in enumerate(text):
            self.tiles[40+i]=0x80+ord(ch)-ord('A') if ch!=' ' else 0x7F
        if cursor:self.tiles[60]=0xED
        self.state={'hp':[0,10,1,0,0,0]}
    def read(self,name,count=1):
        if name=='wDisabledMove':return 0
        if name=='wPartySpecies':return [157,253,98,0,0,0]
        assert name=='wTilemap';return self.tiles[:]

def base(**extra):
    result=dict(main=False,moves=False,naming=False,bag=False,party=False,
        ids=[172,15,108,70],pp=[5,25,20,15],power=[60,50,0,80],effect=[1]*4,
        hp=.7,enemy_hp=.5,x=1,y=1)
    result.update(extra);return result

class GraphicPackChecks(unittest.TestCase):
    def observe(self,env,**extra):
        with patch.object(policy,'battle_info',return_value=base(**extra)):
            return policy.search_battle_info(env)
    def test_graphic_full_heal_inventory_is_dismissed(self):
        info=self.observe(Env(True,'FULL HEAL'))
        self.assertTrue(info['bag']);self.assertTrue(info['graphic_pack'])
        self.assertEqual(policy.resource_battle_action(info,2),5)
    def test_use_quit_overlay_is_dismissed(self):
        info=self.observe(Env(True,'USE QUIT'))
        self.assertEqual(policy.resource_battle_action(info,2),5)
    def test_pack_description_cannot_fake_move_panel(self):
        info=self.observe(Env(True,'TYPE'),moves=True)
        self.assertFalse(info['moves']);self.assertEqual(policy.resource_battle_action(info,2),5)
    def test_pack_description_cannot_fake_main_menu(self):
        info=self.observe(Env(True,'FIGHT'),main=True)
        self.assertFalse(info['main']);self.assertEqual(policy.resource_battle_action(info,2),5)
    def test_header_without_active_cursor_does_not_override(self):
        self.assertFalse(self.observe(Env(True,'FULL HEAL',False))['graphic_pack'])
    def test_partial_graphic_header_does_not_override(self):
        env=Env(True,'FULL HEAL');env.tiles[19]=0
        self.assertFalse(self.observe(env)['graphic_pack'])
    def test_actual_type_panel_remains_moves(self):
        self.assertTrue(self.observe(Env(False,'TYPE'),moves=True)['moves'])
    def test_ember_narrative_remains_advance(self):
        info=self.observe(Env(False,'EMBER'),moves=True)
        self.assertFalse(info['moves']);self.assertEqual(policy.resource_battle_action(info,2),4)
    def test_healthy_party_cancel_remains_cancel(self):
        info=self.observe(Env(False,'CANCEL'),party=True)
        self.assertEqual(policy.resource_battle_action(info,2),5)
    def test_forced_switch_skips_egg(self):
        info=self.observe(Env(False,'CANCEL'),party=True,hp=0)
        self.assertEqual(info['forced_party_slot'],3)
        self.assertEqual(policy.resource_battle_action(info,2),0)


class CommandRedrawChecks(unittest.TestCase):
    def grid(self,cursor=None):
        env=Env(False,cursor=False)
        for x,y,text in ((10,14,'FIGHT'),(10,16,'PACK'),(16,16,'RUN')):
            env.tiles[y*20+x:y*20+x+len(text)]=[0x80+ord(c)-ord('A') for c in text]
        if cursor:
            x,y=cursor;env.tiles[y*20+x]=0xED
        return env
    def observe(self,env):
        with patch.object(policy,'battle_info',return_value=base(main=True,x=1,y=1)):
            return policy.search_battle_info(env)
    def test_exact_observed_redraw_ignores_stale_fight_coordinates(self):
        info=self.observe(self.grid())
        self.assertTrue(info['main_menu_settling']);self.assertFalse(info['main'])
        self.assertEqual(policy.resource_battle_action(info,2),5)
    def test_pack_cursor_overrides_stale_fight_coordinates(self):
        info=self.observe(self.grid((9,16)))
        self.assertFalse(info['main_menu_settling']);self.assertTrue(info['main'])
        self.assertEqual((info['x'],info['y']),(1,2))
        self.assertEqual(policy.resource_battle_action(info,2),3)
    def test_all_four_ready_positions_are_read_visually(self):
        for tile,expected in (((9,14),(1,1)),((15,14),(2,1)),((9,16),(1,2)),((15,16),(2,2))):
            info=self.observe(self.grid(tile));self.assertEqual((info['x'],info['y']),expected)
    def test_hollow_or_foreign_cursor_does_not_accept_command(self):
        for position,value in ((329,0xEC),(60,0xED)):
            env=self.grid();env.tiles[position]=value
            self.assertTrue(self.observe(env)['main_menu_settling'])
    def test_incomplete_text_grid_does_not_claim_redraw(self):
        env=self.grid();env.tiles[16*20+16]=0x7F
        self.assertFalse(self.observe(env)['main_menu_settling'])
    def test_redraw_preserves_owned_item_cleanup_without_calling_helper(self):
        from collections import Counter
        from unittest.mock import Mock
        env=self.grid();env.state=dict(map_name='ROUTE_26',x=4,y=2,battle=1,badges=8,story=[1,1,1])
        read=env.read
        env.read=lambda name,count=1:0 if name=='wJohtoBadges' else read(name,count)
        instance=policy.SearchPolicy.__new__(policy.SearchPolicy)
        instance.lane='hybrid';instance.params={};instance.gym_recovery=None;instance.teacher=None
        instance.counts=Counter();instance.last_action=4
        helper=Mock(pending=False,cleaning=True);instance.lance_status_cure=helper
        with patch.object(policy,'search_battle_info',return_value={'main_menu_settling':True}):
            self.assertEqual(instance.action(env,None),5)
        helper.action.assert_not_called();self.assertTrue(helper.cleaning)
        self.assertEqual(instance.counts['battle_command_redraw_waits'],1)

class WildTrapChecks(unittest.TestCase):
    def observe(self,wrap=0,enemy_flags=0,battle=1):
        env=Env(False,cursor=False);env.state['battle']=battle
        original=env.read
        env.read=lambda name,count=1:wrap if name=='wPlayerWrapCount' else enemy_flags if name=='wEnemySubStatus5' else original(name,count)
        with patch.object(policy,'battle_info',return_value=base(main=True,x=2,y=2,hp=.1,enemy_hp=1)):
            return policy.search_battle_info(env)

    def test_actual_fire_spin_state_fights_instead_of_repeating_run(self):
        info=self.observe(wrap=4)
        self.assertTrue(info['escape_blocked'])
        self.assertEqual(policy.resource_battle_action(info,1,emergency_hp=.18),3)

    def test_emergency_escape_remains_available_after_trap_clears(self):
        info=self.observe(wrap=0)
        self.assertFalse(info['escape_blocked'])
        self.assertEqual(policy.resource_battle_action(info,1,emergency_hp=.18),4)

    def test_mean_look_blocks_escape_but_unrelated_substatus_does_not(self):
        self.assertTrue(self.observe(enemy_flags=128)['escape_blocked'])
        self.assertFalse(self.observe(enemy_flags=1)['escape_blocked'])

    def test_trainer_keeps_no_run_policy_and_ignores_stale_wild_trap(self):
        info=self.observe(wrap=4,enemy_flags=128,battle=2)
        self.assertFalse(info['escape_blocked'])
        self.assertEqual(policy.resource_battle_action(info,2,emergency_hp=.18),3)

if __name__=='__main__':unittest.main()
