"""Regression checks and explicitly labelled saved-state diagnostics."""
import argparse
import json
from pathlib import Path
import time
import unittest
from unittest.mock import patch

from policy_lab.policies import (BASE_PARAMS, choose_params, resource_battle_action,
                                search_battle_info)


class MenuAndTransferChecks(unittest.TestCase):
    def test_move_name_in_learned_message_is_not_move_menu(self):
        class Env:
            def read(self, name, count=1):
                if name=='wDisabledMove':return 0
                return [0x80+ord(c)-ord('A') for c in 'EMBER']+[0]*355
        info=dict(main=False,moves=True,naming=False,bag=False,party=False,ids=[1,2,3,4],
                  pp=[1,10,10,25],power=[40,0,0,60],effect=[1]*4,hp=.7,enemy_hp=.5,x=1,y=1)
        with patch('policy_lab.policies.battle_info',return_value=info):
            observed=search_battle_info(Env())
        self.assertTrue(observed['legacy_moves']);self.assertFalse(observed['moves'])
        self.assertEqual(resource_battle_action(observed,2),4)

    def test_type_panel_is_still_a_real_move_menu(self):
        class Env:
            def read(self,name,count=1):return 0 if name=='wDisabledMove' else [0x80+ord(c)-ord('A') for c in 'TYPE']+[0]*356
        with patch('policy_lab.policies.battle_info',return_value=dict(main=False,moves=True)):
            self.assertTrue(search_battle_info(Env())['moves'])

    def test_disabled_panel_replaces_type_and_selects_other_move(self):
        class Env:
            def read(self,name,count=1):
                if name=='wDisabledMove':return 15
                tiles=[0]*360;tiles[201:209]=[0x83,0xA8,0xB2,0xA0,0xA1,0xAB,0xA4,0xA3]
                return tiles
        info=dict(main=False,moves=False,naming=False,bag=False,party=False,ids=[98,15,108,52],
                  pp=[30,20,20,20],power=[40,50,0,40],effect=[1]*4,hp=1,enemy_hp=1,x=1,y=2)
        with patch('policy_lab.policies.battle_info',return_value=info):observed=search_battle_info(Env())
        self.assertTrue(observed['moves']);self.assertEqual(resource_battle_action(observed,1),3)

    def test_disabled_word_in_narrative_is_not_move_menu(self):
        class Env:
            def read(self,name,count=1):
                if name=='wDisabledMove':return 15
                tiles=[0]*360;tiles[301:309]=[0x83,0xA8,0xB2,0xA0,0xA1,0xAB,0xA4,0xA3]
                return tiles
        with patch('policy_lab.policies.battle_info',return_value=dict(main=False,moves=False)):
            self.assertFalse(search_battle_info(Env())['moves'])

    def test_failed_navigation_family_can_adopt_successful_route(self):
        peer=dict(lane='hybrid',generation=0,origin_generation=20,source_session='previous',
                  summary_path='preserved.json',completed=True,completed_runs=5,
                  aggregate_rank=[0,1],params=BASE_PARAMS['hybrid'],
                  runs=[dict(violet_reached=True)]*5)
        params,reasons,sources=choose_params('temperature',1,[peer])
        self.assertTrue(params['guided_after_delivery'])
        route=next(s for s in sources if s['kind']=='shared scripted post-delivery navigation')
        self.assertEqual(route['origin_generation'],20)
        self.assertEqual(route['source_session'],'previous')
        self.assertTrue(any('scripted' in r for r in reasons))

    def test_baseline_never_adopts_scripted_route(self):
        peer=dict(lane='hybrid',generation=0,completed=True,completed_runs=5,aggregate_rank=[0,1],
                  runs=[dict(violet_reached=True)]*5)
        self.assertFalse(choose_params('baseline',1,[peer])[0].get('guided_after_delivery',False))



from policy_lab import navigation as candidate

class Env:
    def __init__(self,point=(6,30),npcs=((6,29),(6,28),(6,27))):
        self.state=dict(x=point[0],y=point[1],map_name='ROUTE_30',story=[1,1,1])
        self.raw=[0]*520;self.raw[0x10:0x12]=[point[0]+4,point[1]+4]
        for i,(x,y) in enumerate(npcs,1):
            off=i*40;self.raw[off]=1;self.raw[off+1]=i
            self.raw[off+0x10:off+0x14]=[x+4,y+4,x+4,y+4]
    def read(self,name,count):
        assert name=='wObjectStructs' and count==520
        return self.raw


class NavigationTests(unittest.TestCase):
    def test_npc_column_routes_left_instead_of_up(self):
        env=Env();d,exit_action=candidate.route('ROUTE_30','violet')
        targets=tuple(p for p,distance in d.items() if distance==0)
        self.assertEqual(candidate.live_path(env,targets,exit_action,True),1)

    def test_detour_keeps_progressing_instead_of_returning_to_obstacle(self):
        d,exit_action=candidate.route('ROUTE_30','violet');targets=tuple(p for p,v in d.items() if v==0)
        point=(6,30);visited=[point];deltas=((0,1),(-1,0),(1,0),(0,-1))
        for _ in range(6):
            action=candidate.live_path(Env(point),targets,exit_action,True)
            dx,dy=deltas[action];point=(point[0]+dx,point[1]+dy);visited.append(point)
        self.assertEqual(visited[1],(5,30));self.assertNotIn((6,30),visited[1:])
        self.assertLess(point[1],27)

    def test_both_live_and_previous_npc_tiles_block(self):
        env=Env(npcs=((6,29),));env.raw[40+0x12:40+0x14]=[11,33]
        self.assertEqual(candidate.occupied_tiles(env),{(6,29),(7,29)})

    def test_empty_and_emote_objects_do_not_block(self):
        env=Env(npcs=((6,29),));env.raw[44]=0x80
        self.assertFalse(candidate.occupied_tiles(env))

    def test_stale_player_coords_disable_live_overlay(self):
        env=Env();env.raw[0x10]+=1
        self.assertFalse(candidate.occupied_tiles(env))

    def test_goal_interaction_retains_button(self):
        env=Env((5,30));self.assertEqual(candidate.live_path(env,((5,30),),4),4)

    def test_npc_unloading_does_not_erase_known_blockers(self):
        env=Env((4,5),((4,10),(5,10),(5,7)))
        env.state['map_name']='AZALEA_GYM'
        candidate.occupied_tiles(env)
        env.state['y']=4;env.raw[0x11]=8;env.raw[40:]=[0]*480
        self.assertIn((4,10),candidate.occupied_tiles(env))
        self.assertIn((5,10),candidate.occupied_tiles(env))
        self.assertNotEqual(candidate.live_path(env,((4,15),(5,15)),0),0)

    def test_observed_npc_movement_replaces_old_position_and_map_change_clears(self):
        env=Env(npcs=((6,29),));candidate.occupied_tiles(env)
        env.raw[40+0x10:40+0x14]=[11,33,11,33]
        self.assertEqual(candidate.occupied_tiles(env),{(7,29)})
        env.state['map_name']='VIOLET_CITY';env.raw[40:]=[0]*480
        self.assertFalse(candidate.occupied_tiles(env))


class GymHealingChecks(unittest.TestCase):
    def test_partial_hp_in_gym_exits_for_center(self):
        from policy_lab.policies import SearchPolicy
        class HealEnv:
            state=dict(party=1,map_name='VIOLET_GYM',hp=[21],max_hp=[36],badges=0)
            steps=100
            def read(self,name,count=1):
                return [1,0,0,0] if name=='wPartyMon1Moves' else [20,0,0,0] if name=='wPartyMon1PP' else 0
        policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,1)
        with patch('v3.combat.move_table',return_value=({0:{'power':0},1:{'power':40}},{})),patch('policy_lab.policies.word',return_value=False),patch('policy_lab.policies._healing_path',return_value=0) as path:
            self.assertEqual(policy._heal(HealEnv()),0)
            path.assert_called_once_with(unittest.mock.ANY,((4,15),(5,15)),0)
        self.assertTrue(policy.healing);self.assertEqual(policy.counts['gym_readiness_detours'],1)

    def test_center_completion_finishes_dialogue_before_leaving(self):
        from policy_lab.policies import SearchPolicy
        class HealEnv:
            state=dict(party=1,map_name='VIOLET_POKECENTER_1F',hp=[36],max_hp=[36],badges=0)
            steps=100
            def read(self,name,count=1):
                return [1,0,0,0] if name=='wPartyMon1Moves' else [20,0,0,0] if name=='wPartyMon1PP' else 1
        policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,1);policy.healing=True
        with patch('v3.combat.move_table',return_value=({0:{'power':0},1:{'power':40}},{})):
            self.assertEqual(policy._heal(HealEnv()),5)
        self.assertFalse(policy.healing);self.assertTrue(policy.heal_exit)
        self.assertEqual(policy.heal_cooldown,164)


class PostFalknerChecks(unittest.TestCase):
    def _env(self,name,egg=False):
        class PostEnv:
            steps=100;actions=[0]
            state=dict(map_name=name,badges=1,battle=0,story=[1,1,1,0,int(egg)],x=5,y=2)
            def read(self,name,count=1):return [0]*count if count>1 else 0
        return PostEnv()

    def test_aide_event_gates_violet_destination(self):
        teacher=candidate.SearchTeacher()
        with patch('v2.environment.ui_flags',return_value=(False,False,False)),patch('v3.combat.word',return_value=False),patch('policy_lab.navigation.live_path',return_value=3) as path:
            self.assertEqual(teacher.action(self._env('VIOLET_CITY')),3)
            self.assertEqual(path.call_args.args[1],((31,25),))
            teacher.action(self._env('VIOLET_CITY',True))
            self.assertTrue(all(p[1]==35 for p in path.call_args.args[1]))

    def test_aide_is_approached_from_adjacent_tile(self):
        with patch('v2.environment.ui_flags',return_value=(False,False,False)),patch('v3.combat.word',return_value=False),patch('policy_lab.navigation.live_path',return_value=3) as path:
            candidate.SearchTeacher().action(self._env('VIOLET_POKECENTER_1F'))
            self.assertEqual(path.call_args.args[1],((4,4),))

    def test_script_dialogue_precedes_post_badge_movement(self):
        env=self._env('VIOLET_CITY');env.read=lambda name,count=1:[0]*count if count>1 else 1
        with patch('v2.environment.ui_flags',return_value=(False,False,False)),patch('policy_lab.navigation.live_path') as path:
            self.assertEqual(candidate.SearchTeacher().action(env),4);path.assert_not_called()

    def test_extended_maps_are_isolated_from_legacy_planner(self):
        from v2.teacher import nav as old_nav
        self.assertNotIn('ROUTE_32',old_nav.SPECS)
        for name in candidate.LATER_MAPS:self.assertTrue(candidate.phase_edges(name,'violet'))


class AzaleaQuestChecks(unittest.TestCase):
    def _env(self,name='AZALEA_TOWN',started=False,cleared=False,badges=1):
        class QuestEnv:
            steps=100;actions=[0]
            state=dict(map_name=name,badges=badges,battle=0,story=[1,1,1,0,1]+[0]*9+[int(cleared)],x=5,y=2)
            def read(self,name,count=1):
                if count==1:return 0
                values=[0]*count
                if name=='wEventFlags' and started:
                    i=candidate.EVENTS['EVENT_AZALEA_TOWN_SLOWPOKETAIL_ROCKET'];values[i//8]|=1<<(i%8)
                return values
        return QuestEnv()

    def test_azalea_destination_follows_real_quest_events(self):
        teacher=candidate.SearchTeacher()
        with patch('v2.environment.ui_flags',return_value=(False,False,False)),patch('v3.combat.word',return_value=False),patch('policy_lab.navigation.live_path',return_value=3) as path:
            for env,target in ((self._env(),(9,5)),(self._env(started=True),(31,7)),(self._env(started=True,cleared=True),(10,15)),(self._env(started=True,cleared=True,badges=2),(2,10))):
                teacher.action(env);self.assertIn(target,path.call_args.args[1])

    def test_kurt_rocket_and_bugsy_targets_are_adjacent(self):
        teacher=candidate.SearchTeacher()
        with patch('v2.environment.ui_flags',return_value=(False,False,False)),patch('v3.combat.word',return_value=False),patch('policy_lab.navigation.live_path',return_value=3) as path:
            for name,target,started in (('KURTS_HOUSE',(3,3),False),('SLOWPOKE_WELL_B1F',(5,3),True),('AZALEA_GYM',(5,8),True)):
                teacher.action(self._env(name,started));self.assertEqual(path.call_args.args[1],(target,))

    def test_second_badge_leaves_center_for_next_route(self):
        teacher=candidate.SearchTeacher()
        with patch('v2.environment.ui_flags',return_value=(False,False,False)),patch('v3.combat.word',return_value=False),patch('policy_lab.navigation.live_path',return_value=0) as path:
            self.assertEqual(teacher.action(self._env('AZALEA_POKECENTER_1F',True,True,2)),0)
            self.assertEqual(path.call_args.args[1],((3,7),(4,7)))

    def test_low_hp_well_healing_uses_real_exit(self):
        from policy_lab.policies import SearchPolicy
        env=self._env('SLOWPOKE_WELL_B1F',True)
        env.state.update(party=2,hp=[8,20],max_hp=[40,20])
        previous_read=env.read
        env.read=lambda name,count=1:([1,0,0,0] if name=='wPartyMon1Moves' else [20,0,0,0] if name=='wPartyMon1PP' else previous_read(name,count))
        policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,1)
        with patch('v3.combat.move_table',return_value=({0:{'power':0},1:{'power':40}},{})),patch('policy_lab.policies.word',return_value=False),patch('policy_lab.policies._healing_path',return_value=0) as path:
            self.assertEqual(policy._heal(env),0)
            path.assert_called_once_with(env,((17,15),),0)




from policy_lab import policies as inheritance_candidate

def _inheritance_batch(lane,generation,rank,violet,guided=False):
    params=dict(inheritance_candidate.BASE_PARAMS[lane])
    if lane!='hybrid':params['guided_after_delivery']=guided
    return dict(lane=lane,generation=generation,origin_generation=generation,
        source_session='prior',summary_path=f'{lane}_{generation}.json',
        completed=True,completed_runs=5,aggregate_rank=[rank],params=params,
        runs=[dict(violet_reached=i<violet) for i in range(5)])


class CutAndCombatChecks(unittest.TestCase):
    def test_farfetchd_interaction_waits_for_required_facing(self):
        class Facing:
            def read(self,*args):return 12
        self.assertEqual(candidate.face_then_talk(Facing(),0),0)
        self.assertEqual(candidate.face_then_talk(Facing(),2),4)

    def test_hm_cut_selection_does_not_match_fury_cutter(self):
        class Menu:
            def read(self,name,*args):return [98,43,108,52] if name=='wPartyMon1Moves' else 3
        teacher=candidate.SearchTeacher();teacher.teaching_cut=True
        lines=['']*18;lines[4]='>49 FURY CUTTER';lines[6]=' H1 CUT';lines[8]='CANCEL'
        with patch.object(teacher,'screen_lines',return_value=lines):self.assertEqual(teacher.teach_cut(Menu()),0)

    def test_stale_party_able_text_does_not_move_cursor_during_learning(self):
        class Menu:
            def read(self,name,*args):return [98,43,108,52] if name=='wPartyMon1Moves' else 3
        teacher=candidate.SearchTeacher();teacher.teaching_cut=True
        lines=['']*18;lines[2]='QUILAVA ABLE';lines[14]='1 2 AND POOF'
        with patch.object(teacher,'screen_lines',return_value=lines):self.assertEqual(teacher.teach_cut(Menu()),4)

    def test_disabled_strongest_move_is_not_selected(self):
        info=dict(naming=False,main=False,moves=True,bag=False,party=False,hp=1,enemy_hp=1,
                  ids=[15,52,0,0],pp=[20,20,0,0],power=[100,40,0,0],effect=[1]*4,x=1,y=1,disabled_move=15)
        self.assertEqual(resource_battle_action(info,2),0)

    def test_fainted_battler_party_selector_chooses_required_slot(self):
        self.assertEqual(resource_battle_action(dict(naming=False,forced_party_slot=2,y=1),2),0)
        self.assertEqual(resource_battle_action(dict(naming=False,forced_party_slot=2,y=2),2),4)

    def test_forced_party_selection_excludes_egg(self):
        class Party:
            state={'hp':[0,12,20,0,0,0]}
            def read(self,name,count=1):return [156,253,175,0,0,0] if name=='wPartySpecies' else [0]*count if count>1 else 0
        with patch('policy_lab.policies.battle_info',return_value=dict(moves=False,main=False,party=True,hp=0)),patch('policy_lab.policies.word',return_value=False):
            self.assertEqual(search_battle_info(Party())['forced_party_slot'],3)

    def test_disable_and_party_recovery_shared_with_guided_families(self):
        from policy_lab.policies import SearchPolicy
        class Battle:
            state=dict(map_name='ROUTE_34',x=5,y=20,battle=1,story=[1,1,1],badges=2)
            actions=[0]
            def read(self,*args):return 0
        for lane in ('temperature','exploration'):
            for combat in (dict(disabled_move=15),dict(forced_party_slot=2)):
                policy=SearchPolicy(lane,dict(BASE_PARAMS[lane]),None,1)
                with patch('policy_lab.policies.search_battle_info',return_value=combat),patch('policy_lab.policies.resource_battle_action',return_value=3):
                    self.assertEqual(policy.action(Battle(),None),3)
                    self.assertEqual(policy.counts['shared_battle_recovery'],1)

    def test_cut_tree_is_not_passable_without_observed_removal(self):
        self.assertNotIn((8,25),candidate.phase_edges('ILEX_FOREST','violet'))
        self.assertIn((8,25),candidate.phase_edges('ILEX_FOREST','forest_cut'))

    def test_menu_teaching_suppresses_exploration_override(self):
        from policy_lab.policies import SearchPolicy
        class MenuEnv:
            steps=0
            state=dict(map_name='ILEX_FOREST',x=5,y=29,battle=0,story=[1,1,1],badges=2)
            def read(self,*args):return 0
        class Teacher:
            teaching_cut=True
            def action(self,env):return 4
        policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,1)
        policy.teacher=Teacher();policy.still=100;policy.previous=('ILEX_FOREST',5,29)
        with patch.object(policy,'_heal',return_value=None),patch.object(policy,'_explore') as explore:
            self.assertEqual(policy.action(MenuEnv(),None),4);explore.assert_not_called()


class WhitneyAndEcruteakChecks(unittest.TestCase):
    def env(self,name,badges=2,flags=()):
        env=AzaleaQuestChecks()._env(name,True,True,badges)
        previous=env.read
        def read(name,count=1):
            result=previous(name,count)
            if name=='wEventFlags':
                for flag in flags:
                    index=candidate.EVENTS[flag];result[index//8]|=1<<(index%8)
            return result
        env.read=read
        return env

    def target(self,env):
        with patch('v2.environment.ui_flags',return_value=(False,False,False)),patch('v3.combat.word',return_value=False),patch('policy_lab.navigation.live_path',return_value=0) as path:
            candidate.SearchTeacher().action(env)
            return path.call_args.args[1:]

    def test_whitney_crying_requires_bridget_trigger_then_return(self):
        self.assertEqual(self.target(self.env('GOLDENROD_GYM',flags=('EVENT_BEAT_WHITNEY','EVENT_MADE_WHITNEY_CRY')))[0],((8,5),))
        self.assertEqual(self.target(self.env('GOLDENROD_GYM',flags=('EVENT_BEAT_WHITNEY',)))[0],((8,4),))

    def test_goldenrod_center_exits_and_upstairs_returns(self):
        self.assertEqual(self.target(self.env('GOLDENROD_POKECENTER_1F'))[0],((3,7),(4,7)))
        self.assertEqual(self.target(self.env('POKECENTER_2F'))[0],((0,7),))
        self.assertEqual(self.target(self.env('POKECENTER_2F'))[1],2)

    def test_third_badge_goes_to_bottle_before_northern_gate(self):
        self.assertEqual(self.target(self.env('GOLDENROD_CITY',3))[0],((33,5),))
        self.assertEqual(self.target(self.env('GOLDENROD_CITY',3,('EVENT_GOT_SQUIRTBOTTLE',)))[0],((19,1),))

    def test_sudowoodo_approach_is_reachable_before_tree_disappears(self):
        target=self.target(self.env('ROUTE_36',3,('EVENT_GOT_SQUIRTBOTTLE',)))[0]
        self.assertEqual(target,((35,10),))
        distances=candidate._distances('ROUTE_36','violet',target,frozenset(((35,9),)),True)
        self.assertIn((32,14),distances)

    def test_sudowoodo_hidden_event_retires_correct_object(self):
        env=self.env('ROUTE_36',3,('EVENT_ROUTE_36_SUDOWOODO',));env.state.update(x=35,y=10)
        env._search_npc_map='ROUTE_36';env._search_npc_positions={3:{(31,14)},4:{(35,9)}}
        previous=env.read
        def read(name,count=1):
            if name=='wObjectStructs':
                raw=[0]*count;raw[16]=39;raw[17]=14;return raw
            return previous(name,count)
        env.read=read
        self.assertEqual(candidate.occupied_tiles(env),frozenset(((31,14),)))

    def test_won_whitney_claim_precedes_healing(self):
        from policy_lab.policies import SearchPolicy
        env=self.env('GOLDENROD_GYM',2,('EVENT_BEAT_WHITNEY',));env.state.update(party=1,hp=[5],max_hp=[70])
        policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,1)
        with patch.object(policy,'_heal') as heal,patch.object(policy.teacher,'action',return_value=4):
            self.assertEqual(policy.action(env,None),4);heal.assert_not_called()

    def test_surf_staging_disables_random_wandering(self):
        from policy_lab.policies import SearchPolicy
        env=self.env('OLIVINE_CITY',4,('EVENT_GOT_GOOD_ROD',));env.state.update(party=1,hp=[70],max_hp=[70],x=15,y=23)
        policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,1)
        policy.still=200;policy.previous=(env.state['map_name'],env.state['x'],env.state['y'])
        with patch.object(policy,'_heal',return_value=None),patch.object(policy,'_explore') as explore,patch('v2.environment.ui_flags',return_value=(False,False,False)),patch('v3.combat.word',return_value=False):
            self.assertEqual(policy.action(env,None),0);explore.assert_not_called()


class MortyOlivineChecks(unittest.TestCase):
    def test_acquisition_menu_owns_button_before_healing(self):
        from policy_lab.policies import SearchPolicy
        env=WhitneyAndEcruteakChecks().env('OLIVINE_CITY',4);policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,1)
        policy.surf_acquisition.owns_menu=True
        with patch.object(policy.surf_acquisition,'action',return_value=4),patch.object(policy.ball_supply,'action',return_value=None),patch.object(policy,'_heal') as heal:
            self.assertEqual(policy.action(env,None),4);heal.assert_not_called()

    def test_active_restock_suspends_capture_menu_until_return(self):
        from policy_lab.policies import SearchPolicy
        env=WhitneyAndEcruteakChecks().env('OLIVINE_CITY',4);policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,1)
        policy.ball_supply.active=True
        with patch.object(policy.ball_supply,'action',return_value=2),patch.object(policy.surf_acquisition,'action') as surf,patch.object(policy,'_heal') as heal:
            self.assertEqual(policy.action(env,None),2);surf.assert_not_called();heal.assert_not_called()

    def test_invisible_pit_warps_are_avoided_but_floor_destinations_remain(self):
        graph=candidate.phase_edges('ECRUTEAK_GYM','violet')
        self.assertTrue(candidate.MORTY_FALSE_FLOORS)
        self.assertFalse(any(n in candidate.MORTY_FALSE_FLOORS for ns in graph.values() for n in ns))
        self.assertNotIn((6,7),candidate.MORTY_FALSE_FLOORS)
        self.assertIn((6,7),graph[(5,7)])
        distances=candidate._distances('ECRUTEAK_GYM','violet',((5,2),),frozenset(((3,13),(2,7),(7,5),(7,9),(7,15))),False)
        self.assertIn((4,17),distances)

    def test_kimono_flags_select_remaining_girl_then_real_gift(self):
        helper=WhitneyAndEcruteakChecks();flags=[]
        for who,pos in candidate.KIMONO_TARGETS:
            self.assertEqual(helper.target(helper.env('DANCE_THEATER',3,flags))[0],(pos,))
            flags.append('EVENT_BEAT_KIMONO_GIRL_'+who)
        self.assertEqual(helper.target(helper.env('DANCE_THEATER',3,flags))[0],((7,11),))

    def test_city_orders_surf_gift_before_morty_then_west(self):
        helper=WhitneyAndEcruteakChecks()
        self.assertEqual(helper.target(helper.env('ECRUTEAK_CITY',3))[0],((23,21),))
        self.assertEqual(helper.target(helper.env('ECRUTEAK_CITY',3,('EVENT_GOT_HM03_SURF',)))[0],((6,27),))
        self.assertEqual(helper.target(helper.env('ECRUTEAK_CITY',4,('EVENT_GOT_HM03_SURF',)))[0],((0,18),(0,19)))

    def test_morty_target_adjacent_and_fourth_badge_exits(self):
        helper=WhitneyAndEcruteakChecks()
        self.assertEqual(helper.target(helper.env('ECRUTEAK_GYM',3))[0],((5,2),))
        self.assertEqual(helper.target(helper.env('ECRUTEAK_GYM',4))[0],((4,17),(5,17)))

    def test_good_rod_gift_precedes_shore(self):
        helper=WhitneyAndEcruteakChecks()
        self.assertEqual(helper.target(helper.env('OLIVINE_CITY',4))[0],((13,15),))
        self.assertEqual(helper.target(helper.env('OLIVINE_CITY',4,('EVENT_GOT_GOOD_ROD',)))[0],((15,23),))
        self.assertEqual(helper.target(helper.env('OLIVINE_GOOD_ROD_HOUSE',4))[0],((2,4),))

    def test_ghost_readiness_requires_non_normal_attack_pp(self):
        from policy_lab.policies import SearchPolicy
        env=WhitneyAndEcruteakChecks().env('ECRUTEAK_GYM',3,('EVENT_GOT_HM03_SURF',));env.state.update(party=1,hp=[70],max_hp=[70])
        previous=env.read
        env.read=lambda name,count=1:[1,2,0,0] if name=='wPartyMon1Moves' else [35,0,0,0] if name=='wPartyMon1PP' else previous(name,count)
        table={0:{'power':0,'type':0},1:{'power':40,'type':0},2:{'power':40,'type':20}}
        policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,1)
        with patch('v3.combat.move_table',return_value=(table,{})),patch('policy_lab.policies.word',return_value=False),patch('policy_lab.policies._healing_path',return_value=0) as path:
            self.assertEqual(policy._heal(env),0)
            self.assertEqual(path.call_args.args[1],((4,17),(5,17)))
            self.assertTrue(policy.healing);self.assertEqual(policy.counts['heals_completed'],0)


class WesternRouteChecks(unittest.TestCase):
    def env(self,name,mask=15,flags=()):
        env=WhitneyAndEcruteakChecks().env(name,mask.bit_count(),flags)
        old=env.read
        env.read=lambda n,c=1:mask if n=='wJohtoBadges' else old(n,c)
        return env

    def target(self,env,losses=0):
        teacher=candidate.SearchTeacher();teacher.chuck_losses=losses
        with patch('policy_lab.navigation.live_path',return_value=0) as path:
            teacher.western_route(env)
            return path.call_args.args[1:]

    def test_cafe_talks_from_walkable_tile_below_sailor(self):
        env=self.env('OLIVINE_CAFE')
        self.assertEqual(self.target(env)[0],((4,4),))
        self.assertTrue(candidate.nav.land(candidate.nav.grid('OLIVINE_CAFE'),4,4))
        self.assertFalse(candidate.nav.land(candidate.nav.grid('OLIVINE_CAFE'),3,3))

    def test_sea_graph_contains_actual_water_but_excludes_whirlpools(self):
        graph=candidate.phase_edges('ROUTE_41','surf');g=candidate.nav.grid('ROUTE_41')
        self.assertIn((45,0),graph)
        self.assertIn((0,28),graph)
        self.assertFalse(any(g[y][x]==0x24 for x,y in graph))

    def test_chuck_loss_fallback_resumes_after_mineral_badge(self):
        flags=('EVENT_GOT_SECRETPOTION_FROM_PHARMACY',)
        env=self.env('CIANWOOD_CITY',15,flags)
        self.assertEqual(self.target(env,3)[0],((29,28),))
        env=self.env('CIANWOOD_CITY',31,flags)
        self.assertEqual(self.target(env,3)[0],((8,43),))
        self.assertEqual(self.target(env,6)[0],((23,43),))

    def test_badge_identity_not_count_controls_western_gym(self):
        flags=('EVENT_GOT_SECRETPOTION_FROM_PHARMACY',)
        self.assertEqual(self.target(self.env('CIANWOOD_CITY',47,flags))[0],((29,28),))
        self.assertEqual(self.target(self.env('CIANWOOD_CITY',31,flags))[0],((8,43),))

    def test_both_western_badges_stage_in_center_without_exit_loop(self):
        teacher=candidate.SearchTeacher();env=self.env('OLIVINE_POKECENTER_1F',63)
        self.assertEqual(teacher.western_route(env),5)
        self.assertEqual(teacher.subgoal,'western_verified_staging')

    def test_lighthouse_request_finishes_before_descending(self):
        self.assertEqual(self.target(self.env('OLIVINE_LIGHTHOUSE_6F'))[0],((8,9),))
        env=self.env('OLIVINE_LIGHTHOUSE_6F',flags=('EVENT_JASMINE_EXPLAINED_AMPHYS_SICKNESS',))
        self.assertEqual(self.target(env)[0],((16,5),))

    def test_strength_menu_owns_actions_and_suppresses_healing(self):
        from policy_lab.policies import SearchPolicy
        env=self.env('OLIVINE_CAFE');policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,1)
        policy.strength_teaching.owns_menu=True
        with patch.object(policy.strength_teaching,'action',return_value=4),patch.object(policy,'_heal') as heal:
            self.assertEqual(policy.action(env,None),4);heal.assert_not_called()

    def test_chuck_puzzle_uses_actual_map_object_ids(self):
        env=self.env('CIANWOOD_GYM');old=env.read;raw=[0]*520
        for slot,identity,x,y in ((1,8,3,6),(2,9,4,7),(3,10,5,7)):
            raw[slot*40]=1;raw[slot*40+1]=identity;raw[slot*40+16]=x+4;raw[slot*40+17]=y+4
        env.read=lambda n,c=1:raw if n=='wObjectStructs' else old(n,c)
        self.assertEqual(self.target(env)[0],((5,8),))
        raw[3*40+17]=10
        self.assertEqual(self.target(env)[0],((5,7),))
        raw[2*40+16]=7
        self.assertEqual(self.target(env)[0],((4,2),))

    def test_chuck_upgrade_requires_observed_loss_then_owns_menu(self):
        from policy_lab.policies import SearchPolicy
        env=self.env('CIANWOOD_POKECENTER_1F');env.battle_records=[]
        policy=SearchPolicy('temperature',{**BASE_PARAMS['temperature'],'guided_after_delivery':True},None,1)
        with patch.object(policy.lead_strength_teaching,'action',return_value=None) as upgrade,patch.object(policy,'_heal',return_value=5):
            policy.action(env,None);self.assertFalse(upgrade.call_args.kwargs['enabled'])
        policy.chuck_battle_starts.add(123);env.battle_records=[dict(start_action=123,outcome='loss')]
        policy.lead_strength_teaching.owns_menu=True
        with patch.object(policy.lead_strength_teaching,'action',return_value=4) as upgrade,patch.object(policy,'_heal') as heal:
            self.assertEqual(policy.action(env,None),4)
            self.assertTrue(upgrade.call_args.kwargs['enabled']);heal.assert_not_called()


class InheritanceChecks(unittest.TestCase):
    def test_old_unguided_parent_does_not_erase_successful_guided_route(self):
        old=_inheritance_batch('exploration',26,20,0)
        recent=_inheritance_batch('exploration',27,10,1,True)
        hybrid=_inheritance_batch('hybrid',26,10,2)
        params,reasons,sources=inheritance_candidate.choose_params('exploration',28,[old,recent,hybrid])
        self.assertTrue(params['guided_after_delivery'])
        self.assertEqual(next(s for s in sources if s['kind']=='same-family parent')['origin_generation'],26)
        self.assertTrue(any('selected parent' in r for r in reasons))

    def test_same_family_guided_evidence_suffices_without_hybrid_summary(self):
        old=_inheritance_batch('exploration',26,20,0)
        recent=_inheritance_batch('exploration',27,10,1,True)
        params,_,sources=inheritance_candidate.choose_params('exploration',28,[old,recent])
        self.assertTrue(params['guided_after_delivery'])
        route=next(s for s in sources if s['kind']=='shared scripted post-delivery navigation')
        self.assertEqual(route['origin_generation'],27)
        self.assertEqual(route['summary_path'],'exploration_27.json')

    def test_selected_unguided_parent_with_navigation_success_can_remain_unguided(self):
        good=_inheritance_batch('exploration',26,20,3)
        recent=_inheritance_batch('exploration',27,10,1,True)
        params,_,_=inheritance_candidate.choose_params('exploration',28,[good,recent])
        self.assertFalse(params['guided_after_delivery'])

    def test_baseline_still_never_adopts(self):
        params,_,_=inheritance_candidate.choose_params('baseline',28,[_inheritance_batch('hybrid',26,20,5)])
        self.assertFalse(params.get('guided_after_delivery',False))



class MahoganyChecks(unittest.TestCase):
    def target(self,name,flags=(),mask=63):
        env=WesternRouteChecks().env(name,mask,flags)
        with patch('policy_lab.navigation.live_path',return_value=0) as path:
            candidate.SearchTeacher().mahogany_route(env)
            return path.call_args.args[1:]

    def test_route42_uses_connected_east_edge_not_isolated_strip(self):
        targets,_=self.target('ROUTE_42')
        d=candidate._distances('ROUTE_42','surf',targets,frozenset(),True)
        self.assertIn((0,8),d)
        self.assertNotIn((59,8),targets)

    def test_route43_enters_lake_shore_not_separate_forest(self):
        targets,_=self.target('ROUTE_43')
        self.assertTrue(targets);self.assertTrue(all(x>=10 and y==0 for x,y in targets))

    def test_passwords_require_retalk_before_office_route(self):
        self.assertEqual(self.target('TEAM_ROCKET_BASE_B3F')[0],((21,8),))
        self.assertEqual(self.target('TEAM_ROCKET_BASE_B3F',('EVENT_LEARNED_SLOWPOKETAIL',))[0],((5,16),))
        self.assertEqual(self.target('TEAM_ROCKET_BASE_B2F',('EVENT_LEARNED_SLOWPOKETAIL','EVENT_LEARNED_RATICATE_TAIL'))[0],((3,2),))

    def test_source_dynamic_doors_open_only_after_real_event(self):
        self.assertNotIn((10,9),candidate.phase_edges('TEAM_ROCKET_BASE_B3F','violet'))
        self.assertIn((10,9),candidate.phase_edges('TEAM_ROCKET_BASE_B3F','rocket_open'))
        self.assertIn((14,12),candidate.phase_edges('TEAM_ROCKET_BASE_B2F','rocket_open'))
        self.assertIn((7,3),candidate.phase_edges('MAHOGANY_MART_1F','mart_open'))

    def test_ice_solver_reaches_pryce_using_stopping_positions(self):
        env=WesternRouteChecks().env('MAHOGANY_GYM',63);env.state.update(x=4,y=16)
        occupied=frozenset(((5,3),(4,6),(0,17),(9,17),(5,9),(2,4),(7,15)))
        g=candidate.nav.grid('MAHOGANY_GYM')
        for _ in range(32):
            if (env.state['x'],env.state['y'])==(5,4):break
            action=candidate.ice_path(env,((5,4),),4,occupied)
            self.assertIn(action,(0,1,2,3))
            dx,dy={0:(0,1),1:(-1,0),2:(1,0),3:(0,-1)}[action]
            q=env.state['x']+dx,env.state['y']+dy
            while g[q[1]][q[0]]==0x23:
                nxt=q[0]+dx,q[1]+dy
                if nxt in occupied or not candidate.nav.land(g,*nxt):break
                q=nxt
            env.state.update(x=q[0],y=q[1]);env.steps+=1
        self.assertEqual((env.state['x'],env.state['y']),(5,4))

    def test_glacier_is_seventh_badge_and_safe_staging(self):
        env=WesternRouteChecks().env('MAHOGANY_POKECENTER_1F',127)
        teacher=candidate.SearchTeacher();self.assertEqual(teacher.mahogany_route(env),5)
        self.assertEqual(teacher.subgoal,'glacier_verified_staging')


class RadioRescueChecks(unittest.TestCase):
    def env(self,name,flags=(),keys=()):
        env=WesternRouteChecks().env(name,127,flags);old=env.read
        def read(n,c=1):
            if n=='wNumKeyItems':return len(keys)
            if n=='wKeyItems':return list(keys)+[255]+[0]*(25-len(keys))
            return old(n,c)
        env.read=read;return env

    def target(self,env,path_return=0):
        with patch('policy_lab.navigation.live_path',return_value=path_return) as path:
            candidate.SearchTeacher().radio_route(env)
            return path.call_args.args[1:]

    def test_actual_key_inventory_gates_basement_not_defeat_flag(self):
        env=self.env('GOLDENROD_CITY',('EVENT_BEAT_ROCKET_EXECUTIVEM_3',))
        self.assertEqual(self.target(env)[0],((5,15),))
        self.assertEqual(self.target(self.env('GOLDENROD_CITY',keys=(133,)))[0],((9,5),))
        self.assertEqual(self.target(self.env('GOLDENROD_CITY',keys=(133,127)))[0],((5,15),))

    def test_same_map_warp_annex_routes_to_switch_room(self):
        env=self.env('GOLDENROD_UNDERGROUND',('EVENT_USED_BASEMENT_KEY',),(133,));env.state.update(x=21,y=31)
        self.assertEqual(self.target(env)[0],((22,27),))

    def test_switch_sequence_is_three_two_one(self):
        name='GOLDENROD_UNDERGROUND_SWITCH_ROOM_ENTRANCES'
        env=self.env(name,keys=(133,));env.state.update(x=23,y=3)
        self.assertEqual(self.target(env)[0],((2,2),))
        env=self.env(name,('EVENT_SWITCH_3',),(133,));env.state.update(x=2,y=2)
        self.assertEqual(self.target(env)[0],((10,2),))
        env=self.env(name,('EVENT_SWITCH_3','EVENT_SWITCH_2'),(133,));env.state.update(x=10,y=2)
        self.assertEqual(self.target(env)[0],((16,2),))

    def test_warehouse_reset_requires_emergency_switch_return(self):
        env=self.env('GOLDENROD_UNDERGROUND_SWITCH_ROOM_ENTRANCES',keys=(133,127));env.state.update(x=23,y=11)
        self.assertEqual(self.target(env,None)[0],((20,12),))

    def test_real_open_door_flags_connect_puzzle_regions(self):
        name='GOLDENROD_UNDERGROUND_SWITCH_ROOM_ENTRANCES';bits=sum(1<<(i-1) for i in (3,5,6,8,9,11))
        self.assertNotIn((23,3),candidate._distances(name,'radio:0',((22,10),),frozenset(),False))
        self.assertIn((23,3),candidate._distances(name,'radio:'+str(bits),((22,10),),frozenset(),False))

    def test_fire_pp_detour_persists_across_map_change_until_healed(self):
        from policy_lab.policies import SearchPolicy
        env=self.env('GOLDENROD_UNDERGROUND_SWITCH_ROOM_ENTRANCES',keys=(133,));env.state.update(x=23,y=3,hp=[100],max_hp=[100],party=1)
        old=env.read;pp=[0,30,20,7]
        def read(n,c=1):
            if n=='wPartyMon1Moves':return [172,15,108,70]
            if n=='wPartyMon1PP':return pp
            return old(n,c)
        env.read=read;policy=SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,1)
        with patch.object(policy.teacher,'radio_route',return_value=0):policy._heal(env)
        self.assertTrue(policy.healing);self.assertTrue(policy.radio_restoring)
        env.state.update(map_name='GOLDENROD_UNDERGROUND',x=22,y=27)
        with patch.object(policy.teacher,'radio_route',return_value=0):policy._heal(env)
        self.assertTrue(policy.healing)
        env.state.update(map_name='GOLDENROD_POKECENTER_1F',x=3,y=3);pp[:]=[25,30,20,15]
        with patch('policy_lab.policies._healing_path',return_value=0):policy._heal(env)
        self.assertFalse(policy.healing);self.assertFalse(policy.radio_restoring)


def diagnostic():
    """Three saved-state A/B comparisons, never fresh-game completion evidence."""
    import policy_lab.policies as policies
    from policy_lab.common import ROOT, HOME, write_json, append_event
    from policy_lab.worker import TrialVideo
    from v2.locking import ExperimentLock
    from v3.combat import CombatGoldEnv, battle_info
    folder=HOME/'diagnostics'/('learned_move_repair_'+time.strftime('%Y%m%d_%H%M%S'))
    folder.mkdir(parents=True,exist_ok=False)
    prior=HOME/'sessions/20261104_003226_d359fe/lanes/hybrid'
    starts=[prior/'generation_0095/run_03/attempt_01/end.state',
            prior/'generation_0093/run_01/attempt_01/end.state',
            prior/'generation_0016/run_03/attempt_01/end.state']
    fixed=policies.search_battle_info;results=[]
    with ExperimentLock():
        for index,state in enumerate(starts):
            for variant in ('old','fixed'):
                destination=folder/f'case_{index+1}_{variant}';destination.mkdir()
                note='SAVED-STATE DIAGNOSTIC, not a fresh-start game and not Hall of Fame success.\n'
                note+='Same actual level-12 gym save and 2048-action budget. Old interprets EMBER dialogue as a move menu; fixed requires visible TYPE panel. No game memory changes; ordinary buttons only.\n'
                note+='Input state: '+str(state)+'\n'
                (destination/'notes.txt').write_text(note,encoding='utf-8')
                policies.search_battle_info=battle_info if variant=='old' else fixed
                env=CombatGoldEnv(dict(start_states=[str(state)],episode_steps=2049,target='hall_of_fame'),evaluation=True)
                video=TrialVideo(destination,'DIAGNOSTIC '+variant+' | preserved gym save')
                try:
                    obs,_=env.reset(seed=97101+index)
                    initial=env.metrics();policy=policies.SearchPolicy('hybrid',dict(BASE_PARAMS['hybrid']),None,97101+index)
                    video.add(env,force=True)
                    for step in range(2048):
                        action=policy.action(env,obs);obs,_,done,truncated,_=env.step(action)
                        video.add(env)
                        if env.state['badges']>initial['badges'] or done or truncated:break
                    video.add(env,force=True);media=video.close()
                    end=destination/'end.state'
                    with end.open('wb') as stream:env.pyboy.save_state(stream)
                    result=dict(variant=variant,case=index+1,source_state=str(state),initial=initial,
                                **env.metrics(),**media,policy_actions=dict(policy.counts),
                                badge_gained=env.state['badges']>initial['badges'],full_game_success=False,
                                notes=str(destination/'notes.txt'),end_state=str(end))
                    write_json(destination/'evaluation.json',result);results.append(result)
                    with (destination/'notes.txt').open('a',encoding='utf-8') as stream:
                        stream.write(json.dumps(result,indent=2)+'\n')
                    print(json.dumps({k:result.get(k) for k in ('variant','case','steps','badges','badge_gained','map','battles_won','battles_lost')}),flush=True)
                finally:env.close()
    policies.search_battle_info=fixed
    write_json(folder/'comparison.json',results)
    append_event(HOME,'learned_move_dialogue_diagnostic',dict(folder=str(folder),
        change='Use visible TYPE panel for move selection; learned EMBER dialogue now advances with A.',
        old_badges=sum(r['badge_gained'] for r in results if r['variant']=='old'),
        fixed_badges=sum(r['badge_gained'] for r in results if r['variant']=='fixed'),
        limitation='Loaded advanced game states only; full fresh-start validation is still required.'))
    print('DIAGNOSTIC',folder,flush=True)
    return folder


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--diagnostic',action='store_true');args=parser.parse_args()
    if args.diagnostic:diagnostic()
    else:unittest.main(argv=['verify_policy_navigation'])

class IceAndBlackthornChecks(unittest.TestCase):
    def test_surf_graph_preserves_blackthorn_downward_ledge(self):
        graph=candidate.phase_edges('BLACKTHORN_CITY','surf')
        self.assertIn((36,12),graph[(36,10)])
        self.assertNotIn((36,10),graph[(36,12)])

    def test_blackthorn_bridges_join_second_stair_to_clair(self):
        from policy_lab.navigation import _distances
        occupied=frozenset(((5,3),(6,6),(9,2),(1,14),(7,15),(1,7)))
        self.assertNotIn((7,9),_distances('BLACKTHORN_GYM_1F','blackthorn:0',((5,4),),occupied,False))
        self.assertIn((7,9),_distances('BLACKTHORN_GYM_1F','blackthorn:7',((5,4),),occupied,False))

    def test_only_registered_ids_can_complete_ice_plan(self):
        from policy_lab.strength_puzzles import PLANS
        self.assertEqual({p[0] for p in PLANS['ICE_PATH_B1F']},{2,3,4,5})
        destinations={p[0]:p[3] for p in PLANS['ICE_PATH_B1F']}
        self.assertEqual(destinations,{2:(11,2),3:(4,7),4:(5,12),5:(12,13)})

    def test_embedded_plans_preserve_assigned_gym_holes(self):
        from policy_lab.strength_puzzles import PLANS
        destinations={p[0]:p[3] for p in PLANS['BLACKTHORN_GYM_2F']}
        self.assertEqual({k:destinations[k] for k in (4,5,6)},{4:(8,3),5:(2,5),6:(8,7)})

    def test_completed_ice_flags_skip_old_initial_pushes(self):
        from policy_lab.strength_puzzles import StrengthPuzzle
        env=type('E',(),{'state':dict(map_name='ICE_PATH_B1F',x=3,y=15), 'read':lambda self,name,count=1:[0]*(count)})()
        with patch('policy_lab.navigation.occupied_tiles',return_value=frozenset()),patch('policy_lab.navigation.event_set',return_value=True):
            puzzle=StrengthPuzzle();self.assertIsNone(puzzle.action(env));self.assertEqual(puzzle.phase,'complete')

    def test_unexpected_boulder_position_fails_without_push(self):
        from policy_lab.strength_puzzles import StrengthPuzzle
        raw=[0]*520;raw[40]=1;raw[41]=4;raw[56:58]=[12,14]
        env=type('E',(),{'state':dict(map_name='ICE_PATH_B1F',x=7,y=9),'read':lambda self,name,count=1:raw if name=='wObjectStructs' else 0})()
        with patch('policy_lab.navigation.occupied_tiles',return_value=frozenset()),patch('policy_lab.navigation.event_set',return_value=False):
            puzzle=StrengthPuzzle();self.assertEqual(puzzle.action(env),5);self.assertIn('unexpected_boulder',puzzle.failure)

    def test_clair_flag_does_not_skip_dragon_fang_quest(self):
        env=type('E',(),{'state':dict(map_name='BLACKTHORN_CITY',x=20,y=10,badges=7),'read':lambda self,name,count=1:127})()
        with patch('policy_lab.navigation.event_set',return_value=True),patch('policy_lab.navigation.live_path',return_value=3) as path:
            teacher=candidate.SearchTeacher();teacher.eighth_route(env)
            self.assertEqual(path.call_args.args[1],((20,1),));self.assertEqual(teacher.subgoal,'dragon_fang_quest')

    def test_actual_rising_bit_stages_at_center(self):
        env=type('E',(),{'state':dict(map_name='BLACKTHORN_CITY',x=20,y=10,badges=8),'read':lambda self,name,count=1:255})()
        with patch('policy_lab.navigation.event_set',return_value=True),patch('policy_lab.navigation.live_path',return_value=3) as path:
            teacher=candidate.SearchTeacher();teacher.eighth_route(env)
            self.assertEqual(path.call_args.args[1],((21,29),));self.assertEqual(teacher.subgoal,'rising_verified_staging')


class IceReceiverRegression(unittest.TestCase):
    def env(self):
        return type('E',(),{'steps':0,'state':dict(map_name='ICE_PATH_B2F_MAHOGANY_SIDE',x=12,y=12,party=4,badges=7,story=(1,1,1)),'read':lambda self,name,count=1:0})()

    def test_actual_fallen_boulder_position_can_slide_left_to_receiver(self):
        env=self.env();occupied=frozenset(((11,3),(4,7),(3,12),(12,13),(8,9),(0,2)))
        with patch('policy_lab.navigation.occupied_tiles',return_value=occupied):
            self.assertEqual(candidate.live_path(env,((9,11),),3),1)
            self.assertEqual(env._search_ice_slide[0],(4,12))

    def test_receiver_entries_are_not_artificial_stoppers(self):
        env=self.env()
        with patch('policy_lab.navigation.occupied_tiles',return_value=frozenset()),patch('policy_lab.navigation.ice_path',return_value=1) as slide:
            candidate.live_path(env,((9,11),),3)
            blocked=slide.call_args.args[3]
            self.assertIn((17,1),blocked)
            for receiver in ((11,4),(4,6),(4,12),(12,12)):self.assertNotIn(receiver,blocked)
