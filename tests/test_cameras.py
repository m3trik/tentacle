#!/usr/bin/python
# coding=utf-8
"""Regression tests for tentacle.slots.cameras, the one Cameras Slots class.

It reaches its host only through ``self.tk`` (``CamUtils`` /
``CameraVisibility``): a fake toolkit stands in for it here and records the
calls (plain pytest), and in Maya the same class drives the real ``mtk``.
What's worth pinning at this layer:

- b000-b006: each maps to mayatk's view name (``switch_viewport_camera``), and a
  failed switch is reported.
- b007 (Align View): nothing selected is reported and makes no camera.
- b010-b013: each arms its navigation mode; a refusal is shown.
- list000: the categories and their leaves in order, Look Through with the
  user's cameras, then the host's own under Default, and each leaf's operation.

The DCC-agnostic ``toggle_camera_view`` dispatch lives on the shared base
``tentacle.slots._slots.Slots`` and is pinned, without Maya, in
``test_slots_base.py::TestToggleCameraView``.
"""
import unittest
from unittest import mock

from _host import MAYA_AVAILABLE, maya_module, qt_widgets_available
from tentacle.slots._slots import Slots
from tentacle.slots.cameras import CamerasSlots


def _item(text, parent, data=None):
    """A list000 leaf: its text, its category's text and its data."""
    item = mock.MagicMock()
    item.sublist.get_items.return_value = []
    item.item_text.return_value = text
    item.parent_item_text.return_value = parent
    item.item_data.return_value = data
    return item


class _SlotsCase(unittest.TestCase):
    def setUp(self):
        migrated = Slots._legacy_repeat_last_migrated
        Slots._legacy_repeat_last_migrated = True  # no migration under test
        self.addCleanup(setattr, Slots, "_legacy_repeat_last_migrated", migrated)
        self.sb = mock.MagicMock()
        self.slots = CamerasSlots(self.sb)
        self.cams = self.sb.tk.CamUtils
        self.visibility = self.sb.tk.CameraVisibility


class TestViews(_SlotsCase):
    def test_each_button_maps_to_mayatks_view_name(self):
        """Right is Maya's 'side' camera (historical naming)."""
        for name, view in (
            ("b000", "back"),
            ("b001", "top"),
            ("b002", "side"),
            ("b003", "left"),
            ("b004", "persp"),
            ("b005", "front"),
            ("b006", "bottom"),
        ):
            getattr(self.slots, name)()
            self.cams.switch_viewport_camera.assert_called_with(view)
        self.sb.message_box.assert_not_called()

    def test_a_refused_switch_is_shown(self):
        self.cams.switch_viewport_camera.side_effect = RuntimeError("No 3D viewport")
        self.slots.b001()
        self.sb.message_box.assert_called_once_with("No 3D viewport")

    def test_a_switch_that_found_no_camera_is_reported(self):
        self.cams.switch_viewport_camera.return_value = None  # mayatk: default cam missing
        self.slots.b005()
        (message,), _ = self.sb.message_box.call_args
        self.assertIn("front", message)


class TestAlignView(_SlotsCase):
    def test_nothing_selected_says_so(self):
        self.cams.align_view_to_selection.return_value = []
        self.slots.b007()
        self.sb.message_box.assert_called_once_with(CamerasSlots.NOTHING_SELECTED)

    def test_an_alignment_says_nothing(self):
        self.cams.align_view_to_selection.return_value = ["pCube1.f[0]"]
        self.slots.b007()
        self.sb.message_box.assert_not_called()

    def test_a_refusal_is_shown(self):
        self.cams.align_view_to_selection.side_effect = RuntimeError("No 3D viewport")
        self.slots.b007()
        self.sb.message_box.assert_called_once_with("No 3D viewport")


class TestNavigationTools(_SlotsCase):
    def test_each_button_arms_its_mode(self):
        for name, mode in (
            ("b010", "DOLLY"),
            ("b011", "ROLL"),
            ("b012", "TRACK"),
            ("b013", "ORBIT"),
        ):
            getattr(self.slots, name)()
            self.cams.navigate_view.assert_called_with(mode)

    def test_a_refusal_is_shown(self):
        self.cams.navigate_view.side_effect = RuntimeError("interactive session")
        self.slots.b013()
        self.sb.message_box.assert_called_once_with("interactive session")


@unittest.skipUnless(qt_widgets_available(), "builds the real list widget")
class TestList000Rows(_SlotsCase):
    """The rows of a real list, and what a pick of each camera row does."""

    def _build(self, cameras, defaults=()):
        """list000 over a real list: ``{category: [leaf, or {category: [leaf]}]}``."""
        from qtpy import QtWidgets
        from uitk.widgets.expandableList import ExpandableList

        self.cams.get_cameras.side_effect = lambda default=False: list(
            defaults if default else cameras
        )
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.widget = ExpandableList()
        self.addCleanup(self.widget.deleteLater)
        self.widget.is_initialized = False
        self.slots.list000_init(self.widget)

        def tree(sublist):
            rows = []
            for row in sublist._row_widgets():
                below = tree(row.sublist)
                rows.append({row.item_text(): below} if below else row.item_text())
            return rows

        return {name: rows for row in tree(self.widget) for name, rows in row.items()}

    def _row(self, text):
        (row,) = [r for r in self.widget.get_items() if r.item_text() == text]
        return row

    def test_the_categories_in_order_and_their_leaves(self):
        built = self._build(["shotCam"], ["persp", "top"])
        self.assertEqual(
            list(built),
            ["Create Camera", "Look Through", "Visibility Settings", "Camera Options"],
        )
        self.assertEqual(
            built["Create Camera"],
            ["Standard Camera", "Wide Angle Camera", "Telephoto Camera"],
        )
        self.assertEqual(self._row("Telephoto Camera").item_data(), 85)
        self.assertEqual(built["Look Through"], ["shotCam", {"Default": ["persp", "top"]}])
        self.assertEqual(
            built["Visibility Settings"],
            [
                "Exclusive to Camera",
                "Hidden from Camera",
                "Remove from Exclusive",
                "Remove from Hidden",
                "Remove All for Camera",
                "Remove All",
            ],
        )
        self.assertEqual(
            built["Camera Options"], ["Auto Adjust Clipping", "Reset Clipping"]
        )

    def test_a_scene_with_only_the_hosts_cameras_still_offers_look_through(self):
        """A new Maya scene: the category was missing."""
        built = self._build([], ["persp", "top"])
        self.assertEqual(built["Look Through"], [{"Default": ["persp", "top"]}])

    def test_a_host_without_cameras_of_its_own_has_no_default_row(self):
        self.assertEqual(self._build(["Camera"])["Look Through"], ["Camera"])

    def test_no_camera_at_all_leaves_out_look_through(self):
        self.assertNotIn("Look Through", self._build([]))

    def test_a_picked_camera_is_looked_through_and_the_selection_kept(self):
        self._build(["shotCam"], ["persp"])
        for name in ("shotCam", "persp"):
            self.slots.list000(self._row(name))
            self.cams.look_through.assert_called_with(name)

    def test_the_default_row_only_expands(self):
        self._build(["shotCam"], ["persp"])
        self.slots.list000(self._row("Default"))
        self.cams.look_through.assert_not_called()
        self.sb.message_box.assert_not_called()

    def test_a_camera_named_default_is_a_camera(self):
        self._build(["Default"])
        self.slots.list000(self._row("Default"))
        self.cams.look_through.assert_called_once_with("Default")


class TestList000(_SlotsCase):
    def test_create_camera_takes_the_leafs_focal_length(self):
        self.slots.list000(_item("Telephoto Camera", "Create Camera", 85))
        self.cams.create_camera.assert_called_once_with(focal_length=85.0)

    def test_each_visibility_leaf_runs_its_operation(self):
        for text, operation in (
            ("Exclusive to Camera", "set_exclusive"),
            ("Hidden from Camera", "set_hidden"),
            ("Remove from Exclusive", "remove_from_exclusive"),
            ("Remove from Hidden", "remove_from_hidden"),
            ("Remove All for Camera", "remove_all"),
            ("Remove All", "remove_all_for_all"),
        ):
            self.slots.list000(_item(text, "Visibility Settings"))
            getattr(self.visibility, operation).assert_called_once_with()

    def test_a_grown_set_reports_its_size(self):
        self.visibility.set_exclusive.return_value = ["a", "b"]
        self.slots.list000(_item("Exclusive to Camera", "Visibility Settings"))
        (message,), _ = self.sb.message_box.call_args
        self.assertIn("<hl>2</hl>", message)

    def test_a_removal_reports_nothing(self):
        self.slots.list000(_item("Remove All", "Visibility Settings"))
        self.sb.message_box.assert_not_called()

    def test_a_refusal_is_shown(self):
        self.visibility.set_hidden.side_effect = ValueError("A camera is required")
        self.slots.list000(_item("Hidden from Camera", "Visibility Settings"))
        self.sb.message_box.assert_called_once_with("A camera is required")

    def test_clipping_leaves_send_their_directive(self):
        for text, directive in (("Auto Adjust Clipping", "auto"), ("Reset Clipping", "reset")):
            self.slots.list000(_item(text, "Camera Options"))
            self.cams.adjust_camera_clipping.assert_called_with(
                near_clip=directive, far_clip=directive
            )

    def test_a_category_row_runs_nothing(self):
        self.slots.list000(_item("Create Camera", None))
        self.cams.create_camera.assert_not_called()
        self.sb.message_box.assert_not_called()


@unittest.skipUnless(MAYA_AVAILABLE, "drives the real mtk; runs in a fresh Maya")
class TestCamerasInMaya(_SlotsCase):
    """The same class over the real ``mtk``."""

    def setUp(self):
        super().setUp()
        self.cmds = maya_module("maya.cmds")
        self.cmds.file(new=True, force=True)
        self.sb.tk = maya_module("mayatk")

    def tearDown(self):
        self.cmds.file(new=True, force=True)

    def test_align_with_nothing_selected_warns_and_makes_no_camera(self):
        self.cmds.select(clear=True)
        self.slots.b007()
        self.assertFalse(self.cmds.objExists("alignToPoly"))
        self.assertTrue(self.sb.message_box.called)

    def test_look_through_lists_the_users_cameras_apart_from_mayas(self):
        cam = self.cmds.camera(name="shot_cam")[0]
        widget = mock.MagicMock()
        self.slots.list000_init(widget)
        added = widget.add.return_value.sublist.add
        self.assertIn([cam], [c.args[0] for c in added.call_args_list])
        added.return_value.sublist.add.assert_called_once_with(
            ["persp", "top", "front", "side"]
        )

    def test_looking_through_a_camera_keeps_the_selection(self):
        if self.cmds.about(batch=True):
            self.skipTest("lookThru needs a model panel")
        cam = self.cmds.camera(name="shot_cam")[0]
        cube = self.cmds.polyCube()[0]
        current = self.sb.tk.CamUtils.get_current_cam
        try:
            for name, category in ((cam, "Look Through"), ("top", "Default")):
                self.cmds.select(cube)
                self.slots.list000(_item(name, category))
                self.assertEqual(self.cmds.ls(selection=True), [cube])
                self.assertEqual(current().split("|")[1], name)
        finally:
            self.sb.tk.CamUtils.look_through("persp")

    def test_create_camera_sets_the_focal_length(self):
        before = set(self.cmds.ls(type="camera"))
        self.slots.list000(_item("Wide Angle Camera", "Create Camera", 18))
        (shape,) = set(self.cmds.ls(type="camera")) - before
        self.assertAlmostEqual(self.cmds.getAttr(f"{shape}.focalLength"), 18.0)


if __name__ == "__main__":
    unittest.main()
