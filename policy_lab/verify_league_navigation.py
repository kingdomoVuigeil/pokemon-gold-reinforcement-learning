"""Static staged route checks; no emulator, no gameplay-success claim."""
import unittest,importlib.util
from pathlib import Path
from collections import deque
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('staged_league_nav',Path(__file__).with_name('navigation.py'))
n=importlib.util.module_from_spec(spec);spec.loader.exec_module(n)

def reachable(graph,start,goal,blocked=frozenset()):
    seen={start};todo=deque([start])
    while todo:
        p=todo.popleft()
        if p==goal:return True
        for q in graph.get(p,()):
            if q not in seen and q not in blocked:seen.add(q);todo.append(q)
    return False

class LeagueRouteTests(unittest.TestCase):
    def env(self,name,x,y):
        return type('E',(),{'state':dict(map_name=name,x=x,y=y,badges=8,party=4,story=(1,1,1)), 'read':lambda self,k,c=1:255 if k=='wJohtoBadges' else 0})()
    def target(self,name,x,y,events=()):
        env=self.env(name,x,y)
        with patch.object(n,'event_set',side_effect=lambda e,k:k in events),patch.object(n,'live_path',return_value=0) as path:
            n.SearchTeacher().league_route(env)
            return path.call_args.args[1:]
    def test_tohjo_has_real_upward_waterfall_route(self):
        graph=n.phase_edges('TOHJO_FALLS','waterfall_surf')
        self.assertTrue(reachable(graph,(13,14),(25,15)))
        without={p:[q for q in ns if n.nav.grid('TOHJO_FALLS')[q[1]][q[0]] not in (0x33,0x3b)] for p,ns in graph.items()}
        self.assertFalse(reachable(without,(13,14),(25,15)))
    def test_waterfall_edges_are_vertical_not_horizontal_shortcuts(self):
        g=n.nav.grid('TOHJO_FALLS')
        for p,ns in n.phase_edges('TOHJO_FALLS','waterfall_surf').items():
            for q in ns:
                if g[p[1]][p[0]] in (0x33,0x3b) or g[q[1]][q[0]] in (0x33,0x3b):self.assertEqual(p[0],q[0])
    def test_victory_stairs_connect_each_real_floor(self):
        graph=n.nav.edges('VICTORY_ROAD');warps={(9,67),(1,49),(1,35),(13,31),(13,17),(17,33),(17,19),(0,11),(0,27),(13,5)}
        for start,target in [((9,67),(1,49)),((1,35),(13,31)),((13,17),(13,5))]:self.assertTrue(reachable(graph,start,target,warps-{start,target}))
    def test_same_map_stair_targets_depend_on_coordinates(self):
        self.assertEqual(self.target('VICTORY_ROAD',9,67)[0],((1,49),))
        self.assertEqual(self.target('VICTORY_ROAD',1,35)[0],((13,31),))
        self.assertEqual(self.target('VICTORY_ROAD',13,17)[0],((13,5),))
    def test_route26_pickup_precedes_gate(self):
        self.assertEqual(self.target('ROUTE_26',9,20)[0],((8,15),))
        self.assertEqual(self.target('ROUTE_26',9,20,['EVENT_ROUTE_26_MAX_ELIXER'])[0],((7,5),))
    def test_real_room_exit_flag_changes_door_collision(self):
        self.assertFalse(reachable(n.phase_edges('WILLS_ROOM','league:1:0'),(5,8),(5,2)))
        self.assertTrue(reachable(n.phase_edges('WILLS_ROOM','league:1:1'),(5,8),(5,2)))
    def test_room_battle_target_precedes_north_exit(self):
        self.assertEqual(self.target('WILLS_ROOM',5,13)[0],((5,8),))
        self.assertEqual(self.target('WILLS_ROOM',5,8,['EVENT_BEAT_ELITE_4_WILL'])[0],((4,2),(5,2)))
    def test_three_observed_league_losses_stage_without_claiming_success(self):
        env=self.env('INDIGO_PLATEAU_POKECENTER_1F',5,12);teacher=n.SearchTeacher();teacher.league_losses=3
        self.assertEqual(teacher.league_route(env),5);self.assertEqual(teacher.subgoal,'league_loss_staging')
    def test_hall_dialogue_continues_without_faking_success(self):
        teacher=n.SearchTeacher();self.assertEqual(teacher.league_route(self.env('HALL_OF_FAME',4,11)),4)
        self.assertEqual(teacher.subgoal,'hall_induction_waiting_strict_proof')
    def test_every_new_map_has_matching_block_dimensions(self):
        for name in ['ROUTE_45','ROUTE_46','ROUTE_29_ROUTE_46_GATE','ROUTE_27','TOHJO_FALLS','ROUTE_26','ROUTE_26_HEAL_HOUSE','VICTORY_ROAD_GATE','VICTORY_ROAD','ROUTE_23','INDIGO_PLATEAU_POKECENTER_1F','WILLS_ROOM','KOGAS_ROOM','BRUNOS_ROOM','KARENS_ROOM','LANCES_ROOM','HALL_OF_FAME']:
            g=n.nav.grid(name);self.assertEqual(len(g),n.nav.SPECS[name][2]*2)

if __name__=='__main__':unittest.main()
