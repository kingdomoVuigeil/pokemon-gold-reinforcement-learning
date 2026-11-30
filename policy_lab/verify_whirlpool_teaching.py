"""Regressions from actual Whirlpool prompt/overlay replay, fake screens only."""
import unittest
from policy_lab.whirlpool_teaching import WhirlpoolTeaching
from policy_lab.verify_surf_acquisition import Env


class WhirlpoolLiveMenuRegressions(unittest.TestCase):
    def setUp(self):
        self.env=Env();self.helper=WhirlpoolTeaching()
        self.env.captured((57,70,11,106))
        self.env.memory['wTMsHMs'][55]=1
        self.env.memory.update(wPutativeTMHMMove=250,wCurPartyMon=2,wScriptMode=1)

    def test_scrolled_make_room_question_without_delete_is_accepted(self):
        self.env.screen([(8,'              >YES'),(10,'               NO'),
                         (14,'MOVE TO MAKE ROOM'),(16,'FOR WHIRLPOOL?')])
        self.assertEqual(self.helper(self.env),4)

    def test_underlying_not_able_is_not_the_no_menu_row(self):
        self.env.screen([(2,'QUILAVA NOT ABLE'),(8,'              >YES'),
                         (10,'               NO'),(14,'STOP LEARNING'),(16,'WHIRLPOOL?')])
        self.assertEqual(self.helper(self.env),0)

    def test_pack_labels_left_of_yes_do_not_hide_right_overlay(self):
        self.env.screen([(6,'H4 STRENG'.ljust(14)+'>YES'),
                         (8,'H6 WHIRL'.ljust(14)+' NO'),(14,'TEACH WHIRLPOOL?')],pack=True)
        self.assertEqual(self.helper(self.env),4)

    def test_right_overlay_navigation_ignores_underlying_left_cursor(self):
        self.env.screen([(3,'>KRABBY ABLE'),(6,'H4 STRENG'.ljust(14)+' YES'),
                         (8,'H6 WHIRL'.ljust(14)+'>NO'),(14,'TEACH WHIRLPOOL?')],pack=True)
        self.assertEqual(self.helper(self.env),3)


if __name__=='__main__':unittest.main()
