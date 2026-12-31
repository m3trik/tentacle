#!/usr/bin/python
# coding=utf-8
"""``tentacle.testing.PanelStage``: what the tools open from is never wired over the
person's settings."""

import unittest
from unittest import mock

from _host import blendertk_on_path
from uitk.testing import StageError, TestSandbox

from tentacle import testing


class TestSwitchboard(unittest.TestCase):
    def test_it_is_refused_with_no_sandbox_and_no_stage(self):
        """Made before any stage, it went on reading and writing the person's own
        settings through every panel opened from it."""
        wired = mock.patch.object(testing, "Switchboard")
        none = mock.patch.object(TestSandbox, "is_active", return_value=False)
        with wired as built, none:
            for tk in (None, mock.Mock()):
                with self.assertRaisesRegex(StageError, "person's settings"):
                    testing.PanelStage.switchboard(tk)
        built.assert_not_called()


class TestOpenTool(unittest.TestCase):
    @unittest.skipUnless(blendertk_on_path(), "opens the page over blendertk")
    def test_a_menu_page_opens_with_its_buttons(self):
        """The stage knew the tools alone: a page opened as a window with nothing in it.
        Added: 2026-12-24"""
        self.assertIn("animation", testing.PanelStage.pages())
        self.assertFalse(set(testing.PanelStage.pages()) & set(testing.PanelStage.tools()))
        with testing.PanelStage.open_tool("animation") as stage:
            menu = stage.find("tb019").option_box.menu
            self.assertEqual(menu.d018.text(), "Simplify: Off")
            menu.d018.stepUp()
            self.assertAlmostEqual(menu.d018.value(), 0.01)

    def test_a_name_that_is_neither_is_refused_with_the_near_ones(self):
        with self.assertRaisesRegex(StageError, "animation"):
            testing.PanelStage.open_tool("animations")


if __name__ == "__main__":
    unittest.main()
