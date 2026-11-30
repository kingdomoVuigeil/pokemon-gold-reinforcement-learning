"""Fake RAM/screen unit tests only; never creates an emulator."""
import unittest

from policy_lab.surf_acquisition import SurfAcquisition, party_surf, screen_lines, select_row


class Env:
    def __init__(self):
        self.state = dict(map_name='OLIVINE_CITY', battle=0, x=15, y=23)
        self.current_battle = None
        self.memory = dict(wNumBalls=1, wBalls=[4, 5], wPartyCount=2,
            wPartySpecies=[156, 253, 0, 0, 0, 0], wJohtoBadges=15,
            wTMsHMs=[0]*57, wNumKeyItems=1, wKeyItems=[59, 255],
            wPlayerDirection=0, wScriptMode=0, wEnemyMonSpecies=98,
            wCurPocket=0, wCurItem=0, wMenuCursorY=1, wMenuScrollPosition=0,
            wTMHMPocketScrollPosition=0, wCurPartyMon=0, wPartyMenuActionText=3)
        self.memory['wTMsHMs'][52] = 1
        for i in range(1, 7): self.memory[f'wPartyMon{i}Moves'] = [33, 43, 0, 0]
        self.screen()

    def read(self, name, count=1):
        value = self.memory.get(name, 0)
        if count == 1: return value[0] if isinstance(value, list) else value
        return (value+[0]*count)[:count] if isinstance(value, list) else [value]*count

    def screen(self, rows=(), pack=False):
        tiles = [0x7f]*360
        for y, text in rows:
            for x, c in enumerate(text[:20]):
                tiles[y*20+x] = (0x80+ord(c)-65 if 'A' <= c <= 'Z' else
                                0xf6+int(c) if c.isdigit() else
                                {'>': 0xed, '?': 0xe6, '/': 0xf3}.get(c, 0x7f))
        if pack: tiles[:20] = list(range(0x28, 0x3c))
        self.memory['wTilemap'] = tiles

    def captured(self, moves=(145, 43, 11, 106)):
        self.memory['wPartyCount'] = 3
        self.memory['wPartySpecies'][2] = 98
        self.memory['wPartyMon3Moves'] = list(moves)


def main(**kwargs):
    result = dict(main=True, x=1, y=1, hp=1, moves=False, party=False)
    result.update(kwargs)
    return result


class SurfAcquisitionTests(unittest.TestCase):
    def setUp(self):
        self.env = Env()
        self.helper = SurfAcquisition()

    def test_visible_start_menu_precedes_script_mode_dialogue(self):
        self.env.memory['wScriptMode']=1
        self.env.screen([(2,'>POKEDEX'),(4,'POKEMON'),(6,'PACK'),(10,'SAVE'),(12,'OPTION')])
        self.assertEqual(self.helper(self.env),0)

    def test_blank_start_transition_does_not_confirm_pokedex(self):
        self.env.memory['wScriptMode']=1
        self.assertEqual(self.helper(self.env),0)

    def test_stale_able_party_without_solid_cursor_advances_learning(self):
        self.env.captured();self.env.memory['wScriptMode']=1
        self.env.screen([(2,'QUILAVA NOT ABLE'),(6,'KRABBY ABLE'),(8,'CANCEL'),(14,'K')])
        self.assertEqual(self.helper(self.env),4)

    def test_capture_end_delayed_ball_debit_is_counted(self):
        self.helper._engaged=True;self.helper.phase='capture';self.helper._last_ball_total=5
        self.env.memory['wBalls']=[5,4]
        self.helper._observe_balls(self.env,[(5,4)])
        self.assertEqual(self.helper.total_ball_uses,1)

    def test_corsola_balls_not_spent_but_owned_corsola_teachable(self):
        self.engage();self.wild(222)
        self.assertIsNone(self.helper(self.env,main()))
        self.env.captured();self.env.memory['wPartySpecies'][2]=222
        self.assertEqual(party_surf(self.env),(None,3))

    def test_low_health_between_casts_yields_for_center_healing(self):
        self.env.state.update(hp=[50],max_hp=[100])
        self.assertIsNone(self.helper(self.env));self.assertFalse(self.helper.owns_menu)
        self.env.state['hp']=[100]
        self.assertEqual(self.helper(self.env),6)

    def test_engaged_helper_allows_olivine_center_detour(self):
        self.engage();self.env.state['map_name']='OLIVINE_POKECENTER_1F'
        self.assertIsNone(self.helper(self.env));self.assertIsNone(self.helper.failure)

    def engage(self):
        self.assertEqual(self.helper(self.env), 6)

    def wild(self, species=98):
        self.env.state['battle'] = 1
        self.env.memory['wEnemyMonSpecies'] = species
        self.env.current_battle = dict(mode='wild', start_action=100)

    def test_prerequisites_use_actual_inventory_and_fog_bit(self):
        for field, value, phase in [('wJohtoBadges', 7, 'waiting_fog_badge'),
                                    ('wNumKeyItems', 0, 'waiting_good_rod')]:
            env = Env(); env.memory[field] = value
            helper = SurfAcquisition()
            self.assertIsNone(helper(env)); self.assertEqual(helper.phase, phase)
        self.env.memory['wTMsHMs'][52] = 0
        self.assertIsNone(self.helper(self.env))
        self.assertEqual(self.helper.phase, 'waiting_hm03')

    def test_no_balls_reports_requirement_and_can_resume_after_real_purchase(self):
        self.env.memory['wBalls'] = [4, 0]
        self.assertIsNone(self.helper(self.env)); self.assertTrue(self.helper.needs_balls)
        self.assertIn('buy_at_mart', self.helper.failure)
        self.env.memory['wBalls'] = [4, 5]
        self.assertEqual(self.helper(self.env), 6)
        self.assertFalse(self.helper.needs_balls)

    def test_party_capacity_and_shore_are_bounded_prerequisites(self):
        self.env.state['x'] = 14
        self.assertIsNone(self.helper(self.env)); self.assertEqual(self.helper.phase, 'waiting_shore')
        self.env.memory['wPartyCount'] = 6
        self.assertIsNone(self.helper(self.env)); self.assertIn('party_full', self.helper.failure)

    def test_turn_down_then_start_and_select_pack_without_zero_button_bug(self):
        self.env.memory['wPlayerDirection'] = 4
        self.assertEqual(self.helper(self.env), 0)
        self.env.memory['wPlayerDirection'] = 0
        self.assertEqual(self.helper(self.env), 6)
        self.env.screen([(1, '>POKEMON'), (3, ' PACK'), (5, ' SAVE'), (7, ' OPTION')])
        self.assertEqual(self.helper(self.env), 0)
        self.env.screen([(1, ' POKEMON'), (3, '>PACK'), (5, ' SAVE'), (7, ' OPTION')])
        self.assertEqual(self.helper(self.env), 4)

    def test_actual_graphics_header_identifies_pack_not_stale_pocket(self):
        self.engage()
        self.env.memory['wCurPocket'] = 0
        self.env.screen([(2, '>POTION'), (4, ' CANCEL')], pack=True)
        self.assertEqual(self.helper(self.env), 2)
        # Identical cursor/labels without the graphics header is NOT a pocket.
        self.env.screen([(2, '>POTION'), (4, ' CANCEL')])
        self.assertFalse(self.helper._pack_visible(self.env, screen_lines(self.env)))

    def test_rod_selection_actual_use_and_no_duplicate_cast_count(self):
        self.engage(); self.env.memory['wCurPocket'] = 2
        self.env.screen([(2, '>GOOD ROD'), (4, ' CANCEL')], pack=True)
        self.assertEqual(self.helper(self.env), 4)
        self.env.memory['wCurItem'] = 59
        self.env.screen([(7, '>USE'), (9, ' QUIT')], pack=True)
        self.assertEqual(self.helper(self.env), 4); self.assertEqual(self.helper.casts, 1)
        self.assertEqual(self.helper(self.env), 4); self.assertEqual(self.helper.casts, 1)
        self.env.memory['wScriptMode'] = 1
        self.env.screen([(14, 'NOT EVEN A NIBBLE')])
        self.assertEqual(self.helper(self.env), 4)

    def test_wrong_rod_submenu_is_cancelled(self):
        self.engage(); self.env.memory['wCurItem'] = 58
        self.env.screen([(7, '>USE'), (9, ' QUIT')], pack=True)
        self.assertEqual(self.helper(self.env), 5)
        self.assertEqual(self.helper.casts, 0)

    def test_capture_uses_pack_bottom_left_never_trainer_or_magikarp(self):
        self.engage(); self.wild()
        self.assertEqual(self.helper(self.env, main()), 0)
        self.assertEqual(self.helper(self.env, main(x=2, y=2)), 1)
        self.assertEqual(self.helper(self.env, main(x=1, y=2)), 4)
        self.env.state['battle'] = 2
        self.assertIsNone(self.helper(self.env, main(x=1, y=2)))
        self.wild(129)
        self.assertIsNone(self.helper(self.env, main()))

    def test_capture_ball_pocket_and_safe_ball_submenu(self):
        self.engage(); self.wild()
        self.env.memory['wCurPocket'] = 2
        self.env.screen([(2, '>GOOD ROD'), (4, ' CANCEL')], pack=True)
        self.assertEqual(self.helper(self.env), 1)
        self.env.memory['wCurPocket'] = 1
        self.env.screen([(2, '>GREAT BALL'), (4, ' CANCEL')], pack=True)
        self.assertEqual(self.helper(self.env), 4)
        self.env.memory['wCurItem'] = 1  # Master Ball is never used.
        self.env.screen([(7, '>USE'), (9, ' QUIT')], pack=True)
        self.assertEqual(self.helper(self.env), 5)
        self.env.memory['wCurItem'] = 4
        self.assertEqual(self.helper(self.env), 4)

    def test_counts_real_ball_decrements_not_repeated_menu_presses(self):
        self.helper = SurfAcquisition(per_encounter_balls=2)
        self.engage(); self.wild()
        for _ in range(10): self.helper(self.env, main(y=2))
        self.assertEqual(self.helper.total_ball_uses, 0)
        self.env.memory['wBalls'] = [4, 4]; self.helper(self.env, main(y=2))
        self.env.memory['wBalls'] = [4, 3]
        self.assertIsNone(self.helper(self.env, main(y=2)))
        self.assertEqual(self.helper.total_ball_uses, 2)
        self.assertEqual(self.helper.encounter_ball_uses, 2)

    def test_declines_nickname_and_finishes_accidental_naming_screen(self):
        self.engage(); self.wild(); self.env.captured()
        self.env.screen([(8, '>YES'), (10, ' NO'), (14, 'GIVE A NICKNAME TO')])
        self.assertEqual(self.helper(self.env), 0)
        self.env.screen([(8, ' YES'), (10, '>NO'), (14, 'GIVE A NICKNAME TO')])
        self.assertEqual(self.helper(self.env), 4)
        self.env.screen([(16, 'DEL       END')])
        self.assertEqual(self.helper(self.env), 6)
        self.assertEqual(self.helper(self.env), 4)

    def test_teaches_correct_third_party_slot_not_quilava_or_egg(self):
        self.env.captured()
        self.assertEqual(party_surf(self.env), (None, 3))
        self.env.screen([(1, '>QUILAVA UNABLE'), (3, ' EGG UNABLE'), (5, ' KRABBY ABLE'),
                         (8, ' CANCEL'), (14, 'TEACH WHICH')])
        self.assertEqual(self.helper(self.env), 0)
        self.env.memory['wMenuCursorY'] = 3
        self.assertEqual(self.helper(self.env), 4)
        self.assertNotEqual(self.helper.phase, 'complete')

    def test_surf_tm_list_and_wrong_tm_confirmation(self):
        self.env.captured(); self.env.memory['wCurPocket'] = 3
        self.env.screen([(2, '>H1 CUT'), (4, ' H3 SURF'), (6, ' CANCEL')], pack=True)
        self.assertEqual(self.helper(self.env), 0)
        self.env.screen([(8, '>YES'), (10, ' NO'), (14, 'TEACH CUT')])
        self.assertEqual(self.helper(self.env), 0)
        self.env.screen([(8, '>YES'), (10, ' NO'), (14, 'TEACH SURF')])
        self.assertEqual(self.helper(self.env), 4)

    def test_forget_status_move_but_preserve_hms_and_require_correct_party(self):
        self.env.captured((15, 43, 70, 250)); self.env.memory['wCurPartyMon'] = 2
        self.env.screen([(14, 'WHICH MOVE SHOULD BE'), (16, 'FORGOTTEN')])
        self.assertEqual(self.helper(self.env), 0)
        self.env.memory['wMenuCursorY'] = 2
        self.assertEqual(self.helper(self.env), 4)
        self.env.memory['wCurPartyMon'] = 0
        self.assertIsNone(self.helper(self.env)); self.assertIn('unexpected_teaching', self.helper.failure)

    def test_egg_hidden_surf_does_not_count_and_actual_learned_move_does(self):
        self.env.memory['wPartyMon2Moves'] = [57, 0, 0, 0]
        self.assertEqual(party_surf(self.env), (None, None))
        self.env.captured(); self.helper(self.env)
        self.env.memory['wPartyMon3Moves'] = [57, 43, 11, 106]
        self.env.screen([(14, 'KRABBY LEARNED SURF')])
        self.assertEqual(self.helper(self.env), 5)
        self.assertEqual(self.helper(self.env), 5)
        self.assertIsNone(self.helper(self.env))
        self.assertEqual(self.helper.phase, 'complete'); self.assertFalse(self.helper.owns_menu)

    def test_bounds_stop_without_fabricating_success(self):
        self.helper = SurfAcquisition(max_actions=1)
        self.engage()
        self.assertIsNone(self.helper(self.env))
        self.assertEqual(self.helper.phase, 'blocked')
        self.assertIsNone(self.helper.surf_slot)

    def test_hollow_cursor_is_not_active(self):
        self.env.screen([(4, ' USE'), (6, '>QUIT')])
        self.env.memory['wTilemap'][4*20] = 0xec
        self.assertEqual(select_row(screen_lines(self.env), 'USE'), 3)


if __name__ == '__main__': unittest.main()
