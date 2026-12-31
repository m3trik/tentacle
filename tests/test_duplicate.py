#!/usr/bin/python
# coding=utf-8
"""Regression tests for tentacle.slots.duplicate, the one Duplicate Slots class
(the marking-menu page; the Linear / Radial / Grid tool panels have their own).

It reaches its host only through ``self.tk``: a fake toolkit stands in for it
here and records the calls (plain pytest), and in Maya the same class drives
the real ``mtk``. What's worth pinning at this layer:

- tb000 (Convert to Instances): nothing selected warns without a call; the
  option box reaches ``NodeUtils.replace_with_instances(None, ...)``; the
  host's "fewer than two objects" reaches the user; Delete History is Maya's.
- tb001 (Select Instanced Objects): the All Instanced option picks the whole
  scene; otherwise the selection (warned when empty), and "none found" says so.
  The original selection stays selected beside its instances (the bug once
  fixed on the Maya side) -- pinned in Maya below and in the libraries.
- tb002 (Auto Instance): the option box reaches ``AutoInstancer.run_once``,
  which selects what survives; the report distinguishes "matched but not
  instanced" from "nothing matched".
The operations themselves are tested in mayatk and blendertk.
"""

import unittest
from unittest import mock

import pythontk as ptk
from uitk import OffscreenApp

from _host import MAYA_AVAILABLE, blendertk_on_path, maya_module
from tentacle.slots._slots import Slots
from tentacle.slots.duplicate import DuplicateSlots
from tentacle.testing import PanelStage


def _widget(**values):
    """A widget whose option-box menu holds fakes reading *values*."""
    widget = mock.MagicMock()
    for name, value in values.items():
        child = getattr(widget.option_box.menu, name)
        child.value.return_value = value
        child.isChecked.return_value = value
    return widget


#: tb002's option box, at the .ui defaults.
AUTO_DEFAULTS = dict(
    s000=0.001,
    chk004=True,
    chk014=True,
    chk006=False,
    chk007=False,
    chk008=False,
    chk009=True,
    chk010=True,
    chk011=True,
    s001=10000.0,
)


class _SlotsCase(unittest.TestCase):
    def setUp(self):
        migrated = Slots._legacy_repeat_last_migrated
        Slots._legacy_repeat_last_migrated = True  # no migration under test
        self.addCleanup(setattr, Slots, "_legacy_repeat_last_migrated", migrated)
        self.sb = mock.MagicMock()
        self.slots = DuplicateSlots(self.sb)
        self.tk = self.sb.tk
        self.tk.CoreUtils.selected_objects.return_value = ["a", "b"]

    def _message(self):
        call = self.sb.message_box.call_args
        return call.args[0] if call else None


class TestTb000ConvertToInstances(_SlotsCase):
    def _widget(self, **overrides):
        values = dict(
            chk000=False, chk001=True, chk002=True, chk012=False, chk013=False
        )
        values.update(overrides)
        return _widget(**values)

    def test_nothing_selected_warns_without_a_call(self):
        self.tk.CoreUtils.selected_objects.return_value = []
        self.slots.tb000(self._widget())
        self.tk.NodeUtils.replace_with_instances.assert_not_called()
        self.assertIn("Nothing selected", self._message())

    def test_the_option_box_reaches_the_host_on_the_selection(self):
        self.slots.tb000(
            self._widget(
                chk000=True, chk001=False, chk002=True, chk012=True, chk013=True
            )
        )
        self.tk.NodeUtils.replace_with_instances.assert_called_once_with(
            None,
            freeze_transforms=True,
            center_pivot=True,
            delete_history=False,
            retain_bbox_scale=True,
            retain_bbox_per_axis=True,
        )
        self.sb.message_box.assert_not_called()

    def test_too_few_objects_reaches_the_user(self):
        self.tk.NodeUtils.replace_with_instances.side_effect = ValueError("two objects")
        self.slots.tb000(self._widget())
        self.assertIn("Insufficient selection", self._message())
        self.assertIn("two objects", self._message())

    def test_a_refused_object_mode_reaches_the_user(self):
        self.tk.NodeUtils.replace_with_instances.side_effect = RuntimeError("Edit Mode")
        self.slots.tb000(self._widget())
        self.sb.message_box.assert_called_once_with("Edit Mode")

    def test_delete_history_is_mayas(self):
        menu = mock.MagicMock()
        made = {}

        def add(_kind, **kwargs):
            made[kwargs["setObjectName"]] = mock.MagicMock()
            return made[kwargs["setObjectName"]]

        menu.add.side_effect = add
        widget = mock.MagicMock()
        widget.option_box.menu = menu
        self.slots.tb000_init(widget)
        made["chk001"].setProperty.assert_called_once_with("requires", "maya")
        self.sb.apply_visibility_policy.assert_called_once_with(made["chk001"])
        self.assertEqual(
            sorted(made), ["chk000", "chk001", "chk002", "chk012", "chk013"]
        )


class TestTb001SelectInstanced(_SlotsCase):
    def test_all_instanced_selects_the_whole_scene(self):
        self.tk.NodeUtils.select_instances.return_value = ["i1", "i2"]
        self.slots.tb001(_widget(chk003=True))
        self.tk.NodeUtils.select_instances.assert_called_once_with(whole_scene=True)
        self.sb.message_box.assert_not_called()

    def test_the_selection_and_its_instances(self):
        self.tk.NodeUtils.select_instances.return_value = ["a", "i1"]
        self.slots.tb001(_widget(chk003=False))
        self.tk.NodeUtils.select_instances.assert_called_once_with(["a", "b"])
        self.sb.message_box.assert_not_called()

    def test_nothing_selected_warns_without_a_call(self):
        self.tk.CoreUtils.selected_objects.return_value = []
        self.slots.tb001(_widget(chk003=False))
        self.tk.NodeUtils.select_instances.assert_not_called()
        self.assertIn("All Instanced Objects", self._message())

    def test_none_found_says_so(self):
        self.tk.NodeUtils.select_instances.return_value = []
        for scene in (True, False):
            with self.subTest(whole_scene=scene):
                self.slots.tb001(_widget(chk003=scene))
                self.assertIn("No instanced objects found", self._message())


class TestTb002AutoInstance(_SlotsCase):
    def setUp(self):
        super().setUp()
        self.summary = {"matched_groups": 0}
        self.made = []
        self.tk.AutoInstancer.run_once.side_effect = lambda *a, **k: (
            self.made,
            self.summary,
        )
        self.tk.AutoInstancer.format_summary.return_value = "line one\nline two"

    def test_the_option_box_reaches_run_once_on_the_selection_or_scene(self):
        values = dict(AUTO_DEFAULTS, s000=0.05, chk004=False, chk014=False, s001=250.0)
        self.slots.tb002(_widget(**values))
        call = self.tk.AutoInstancer.run_once.call_args
        self.assertEqual(call.args, (None,))
        update = self.sb.progress.return_value.__enter__.return_value
        self.sb.progress_adapter.assert_called_once_with(update)
        self.assertEqual(
            call.kwargs,
            dict(
                tolerance=0.05,
                require_same_material=False,
                check_uvs=False,
                check_hierarchy=False,
                separate_combined=False,
                combine_assemblies=False,
                combine_non_instanced=True,
                combine_by_material=True,
                combine_by_distance=True,
                combine_distance_threshold=250.0,
                return_summary=True,
                select=True,
                progress_callback=self.sb.progress_adapter.return_value,
            ),
        )

    def test_a_long_run_can_be_stopped(self):
        """Hundreds of meshes that are almost equal took many minutes, with nothing said
        and no way out. Added: 2026-12-25"""
        self.assertTrue(DuplicateSlots.tb002._cancelable_meta)

    def test_a_stopped_run_says_what_it_left(self):
        """It said only that it was canceled, and what was made stayed. Added:
        2026-12-26"""
        self.tk.AutoInstancer.run_once.side_effect = ptk.OperationCancelled("what stays")
        with self.assertRaises(ptk.OperationCancelled):  # the switchboard's to report
            self.slots.tb002(_widget(**AUTO_DEFAULTS))
        self.sb.message_box.assert_called_once_with("what stays")
        self.sb.progress.return_value.__exit__.assert_called_once()

    def test_a_run_reports_its_summary(self):
        self.made = ["inst1", "inst2"]
        self.slots.tb002(_widget(**AUTO_DEFAULTS))
        self.tk.AutoInstancer.format_summary.assert_called_once_with(self.summary, 2)
        self.assertEqual(self._message(), "line one<br>line two")

    def test_no_match_says_so(self):
        """With the report: a copy may have been left for what it carries, and nothing
        said so."""
        self.slots.tb002(_widget(**AUTO_DEFAULTS))
        self.assertIn("No matching geometry found", self._message())
        self.assertIn("line one<br>line two", self._message())

    def test_matched_but_none_instanced_reports_why(self):
        self.summary["matched_groups"] = 2
        self.slots.tb002(_widget(**AUTO_DEFAULTS))
        self.assertIn("No objects were instanced", self._message())
        self.assertIn("line one<br>line two", self._message())
        self.assertNotIn("No matching geometry found", self._message())


@unittest.skipUnless(MAYA_AVAILABLE or blendertk_on_path(), "opens the page over a host's library")
class TestTheOptionBox(unittest.TestCase):
    """Auto Instance's option menu on the real page, opened unseen in the host that runs
    this (in Blender too, by ``blender/duplicate_check.py``)."""

    @classmethod
    def setUpClass(cls):
        try:
            platform = OffscreenApp.ensure().platformName()
        except RuntimeError as error:  # a batch Maya whose application holds no widgets
            raise unittest.SkipTest(str(error))
        if platform not in ("offscreen", "minimal"):
            raise unittest.SkipTest("a page is not opened in front of a person")

    def test_check_uvs_is_on_until_a_person_turns_it_off(self):
        """Off, copies that read other parts of a texture all show the first one's. One who
        never touched it gets the new default; one who turned it off keeps that.
        Changed: 2026-12-25"""
        for stands in (True, False):
            with PanelStage.open_tool("duplicate") as stage:
                menu = stage.find("tb002").option_box.menu
                menu.show_as_popup()
                box, store = menu.chk014, stage.panel.settings
                self.assertTrue(box.isVisible() and box.isEnabled())
                self.assertEqual(box.text(), "Check UVs")
                self.assertIn("its texture can change", box.toolTip())
                self.assertEqual(box.isChecked(), stands)
                stored = [key for key in store.keys() if "chk014" in key]
                self.assertEqual(len(stored), 0 if stands else 1)
                if stands:
                    stage.click("chk014")
                    self.assertFalse(box.isChecked())
                else:
                    store.remove(stored[0])

    def test_an_off_from_when_that_was_the_default_does_not_reach_check_uvs(self):
        """Until it was on by default the box was ``chk005``: an "off" stored under that
        name, by a person or a click tried and taken back, kept the new default from them.
        What is stored stays as it is. Added: 2026-12-26"""
        with PanelStage.open_tool("duplicate") as stage:
            store = stage.panel.settings
            store.setValue("chk005/toggled", False)
            store.sync()
        with PanelStage.open_tool("duplicate") as stage:
            menu, store = stage.find("tb002").option_box.menu, stage.panel.settings
            menu.show_as_popup()
            self.assertTrue(menu.chk014.isChecked())
            self.assertFalse(hasattr(menu, "chk005"))
            self.assertIn(store.value("chk005/toggled"), (False, "false"))
            store.remove("chk005/toggled")


class TestUninstanceAndPanels(_SlotsCase):
    def test_b005_uninstances_the_selection(self):
        self.slots.b005()
        self.tk.NodeUtils.uninstance.assert_called_once_with(None)
        self.sb.message_box.assert_not_called()

    def test_b005_a_refused_object_mode_reaches_the_user(self):
        self.tk.NodeUtils.uninstance.side_effect = RuntimeError("Edit Mode")
        self.slots.b005()
        self.sb.message_box.assert_called_once_with("Edit Mode")

    def test_the_launchers_open_their_panels(self):
        for slot in (
            self.slots.b000,
            self.slots.b006,
            self.slots.b007,
            self.slots.b008,
        ):
            slot()
        shown = [c.args[0] for c in self.sb.handlers.marking_menu.show.call_args_list]
        self.assertEqual(
            shown, ["mirror", "duplicate_linear", "duplicate_radial", "duplicate_grid"]
        )

    def test_the_panel_has_no_button_clashing_with_the_mirror_launcher(self):
        """Regression: the panel's "Instance Selected" button shared ``b000`` with
        the Mirror launcher, so clicking it opened Mirror (since 2023). Decided:
        the button goes; Convert to Instances (``tb000``) instances. Fixed:
        2026-10-31."""
        import xml.etree.ElementTree as ET
        from pathlib import Path

        ui = Path(__file__).resolve().parents[1] / "tentacle" / "ui" / "duplicate.ui"
        names = [w.get("name") for w in ET.parse(ui).iter("widget")]
        self.assertIn("tb000", names)
        self.assertNotIn("b000", names)

    def test_the_header_lists_the_launchers(self):
        widget = mock.MagicMock()
        self.slots.header_init(widget)
        names = [c.kwargs["setObjectName"] for c in widget.menu.add.call_args_list]
        self.assertEqual(names, ["b000", "b006", "b007", "b008"])
        self.assertTrue(widget.menu.hide_on_trigger)


@unittest.skipUnless(MAYA_AVAILABLE, "drives the real mtk; runs in a fresh Maya")
class TestDuplicateInMaya(_SlotsCase):
    """The same class over the real ``mtk``."""

    def setUp(self):
        super().setUp()
        self.cmds = maya_module("maya.cmds")
        self.cmds.file(new=True, force=True)
        self.sb.tk = maya_module("mayatk")

    def tearDown(self):
        self.cmds.file(new=True, force=True)

    def _tb000(self):
        self.slots.tb000(
            _widget(chk000=False, chk001=True, chk002=True, chk012=False, chk013=False)
        )

    def test_convert_to_instances_with_one_object_warns(self):
        self.cmds.select(self.cmds.polyCube(name="dup_one")[0])
        self._tb000()
        self.assertIn("Insufficient selection", self._message())

    def test_convert_to_instances_shares_the_first_selected_shape(self):
        src = self.cmds.polyCube(name="dup_src")[0]
        tgt = self.cmds.polyCube(name="dup_tgt")[0]
        self.cmds.select([src, tgt])
        self._tb000()
        self.sb.message_box.assert_not_called()
        self.assertTrue(self.sb.tk.NodeUtils.get_instances(src))

    def test_select_instanced_keeps_the_original_beside_its_instance(self):
        """Regression: only the *other* instances survived, dropping the object
        the user had selected."""
        src = self.cmds.polyCube(name="dup_tb001_src")[0]
        inst = self.cmds.instance(src, name="dup_tb001_inst")[0]
        self.cmds.select(src)
        self.slots.tb001(_widget(chk003=False))
        selected = self.cmds.ls(selection=True)
        self.assertIn(src, selected)
        self.assertIn(inst, selected)

    def test_select_instanced_on_a_lone_object_warns(self):
        self.cmds.select(self.cmds.polyCube(name="dup_tb001_lonely")[0])
        self.slots.tb001(_widget(chk003=False))
        self.assertIn("No instanced objects found", self._message())

    def test_stopping_auto_instance_leaves_one_undo(self):
        """What the message says stays, and what it says of the undo. Added: 2026-12-26"""
        kept = self.cmds.undoInfo(query=True, state=True)
        self.addCleanup(self.cmds.undoInfo, state=kept)
        self.cmds.undoInfo(state=True)
        balls = [self.cmds.polySphere(name=f"ball{i}", r=1 + i // 3, ch=False)[0] for i in range(6)]
        for i, ball in enumerate(balls):
            self.cmds.setAttr(f"{ball}.translateX", 9 * i)
        shapes = self.cmds.ls(type="mesh")
        self.cmds.select(balls)
        for stage, said, left in (
            ("Comparing meshes", "before it changed anything", 6),
            ("Making instances", "one Undo takes it back", 4),
        ):
            self.sb.progress_adapter.return_value = (
                lambda done, _, at, stage=stage: at != stage or not done
            )
            with self.assertRaises(ptk.OperationCancelled):
                self.slots.tb002(_widget(**AUTO_DEFAULTS))
            self.assertIn(said, self._message())
            self.assertEqual(len(self.cmds.ls(type="mesh")), left)
        self.cmds.undo()
        self.assertEqual(self.cmds.ls(type="mesh"), shapes)
        self.assertEqual(self.cmds.getAttr("ball5.translateX"), 45)

    def test_uninstance_forks_the_selection(self):
        src = self.cmds.polyCube(name="dup_b005_src")[0]
        inst = self.cmds.instance(src, name="dup_b005_inst")[0]
        self.cmds.select(inst)
        self.slots.b005()
        self.assertFalse(self.sb.tk.NodeUtils.get_instances(src))


if __name__ == "__main__":
    unittest.main()
