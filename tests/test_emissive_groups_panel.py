# !/usr/bin/python
# coding=utf-8
"""Panel-wiring tests for the shared ``emissive_groups`` tool (``ui/tools/`` + ``slots/tools/``).

Maya-hosted, in a fresh GUI Maya (``run_tests.py --in-maya``): the panel hosts a
uitk ``TableWidget``, and Qt table classes hard-crash mayapy in batch. It loads
the way a bare host handler stands it up (``MayaUiHandler`` with tentacle's
shared roots), so its Slots class reaches Maya through ``Slots.tk``.

Where ``test_emissive_groups.py`` covers the tool, this covers what
the engine tests can't see: that the ``.ui`` parses and its uitk custom widgets
resolve, the ``tb000`` option box builds with its control, the table
configures (columns / scrub / single-click edit) and re-wires its signals, and
every button path drives the engine end-to-end against a real scene: a group's
faces wear a copy of their material, its emission keyed by the weight.
"""

import unittest

from _host import MAYA_AVAILABLE, maya_module, qt_widgets_available

cmds = maya_module("maya.cmds")
mtk = maya_module("mayatk")
EmissiveGroups = mtk.EmissiveGroups if mtk else None


@unittest.skipUnless(
    MAYA_AVAILABLE and qt_widgets_available(), "needs a GUI Maya (--in-maya)"
)
class _PanelCase(unittest.TestCase):
    """Load the panel once; each test gets a clean scene + registry."""

    @classmethod
    def setUpClass(cls):
        from mayatk.ui_utils.maya_ui_handler import MayaUiHandler
        from tentacle.tcl import Tcl

        handler = MayaUiHandler.instance()
        Tcl.register_shared(handler.sb)
        cls.ui = handler.get("emissive_groups")
        cls.slots = cls.ui.slots
        cls.sb = cls.slots.sb

    def setUp(self):
        cmds.file(new=True, force=True)  # drops the data nodes with the scene
        self.cube = cmds.polyCube(name="eg_panel_cube")[0]
        self.mat = cmds.shadingNode("standardSurface", asShader=True, name="glowMat")
        cmds.setAttr(f"{self.mat}.emission", 1.0)
        mtk.MatUtils.assign_mat([self.cube], self.mat)
        self.slots._refresh_table()

    def _add(self, name, face):
        cmds.select(f"{self.cube}.f[{face}]", replace=True)
        self.ui.txt000.setText(name)
        self.slots.b000()


class TestPanelSurface(_PanelCase):
    """The .ui parses and every widget the slots address exists."""

    def test_the_panel_drives_the_tool_in_this_host(self):
        self.assertEqual(
            type(self.slots).__module__,
            "tentacle.slots.tools.emissive_groups",
        )
        self.assertIs(self.slots.tk, mtk)
        self.assertIs(self.slots.engine, EmissiveGroups)

    def test_widgets_resolve(self):
        for name in (
            "header",
            "txt000",
            "b000",
            "b001",
            "b002",
            "b003",
            "tb000",
            "tbl000",
            "footer",
        ):
            self.assertIsNotNone(getattr(self.ui, name, None), name)

    def test_table_is_uitk_tablewidget(self):
        self.assertEqual(type(self.ui.tbl000).__name__, "TableWidget")

    def test_table_columns(self):
        table = self.ui.tbl000
        self.assertEqual(table.columnCount(), 5)
        self.assertEqual(
            [table.horizontalHeaderItem(i).text() for i in range(5)],
            list(self.slots.COLUMNS),
        )

    def test_weight_column_is_scrub_and_click_editable(self):
        table = self.ui.tbl000
        col = self.slots.WEIGHT_COL
        self.assertIn(col, table._scrub_columns)
        self.assertIn(col, table._single_click_edit_columns)

    def test_option_box_control(self):
        """Shape only -- NOT the factory value (uitk persists widget state)."""
        menu = self.ui.tb000.option_box.menu
        self.assertIsInstance(menu.chk001, self.sb.QtWidgets.QCheckBox)

    def test_menu_items_have_slot_methods(self):
        """Every menu entry dispatches by objectName to a slot method."""
        self.assertTrue(hasattr(self.ui.header.menu, "convert_legacy"))
        self.assertTrue(callable(getattr(self.slots, "convert_legacy", None)))
        for name in (
            "select_members",
            "remove_group",
            "remove_faces",
            "weights_all_on",
            "weights_all_off",
            "key_weights",
            "key_states",
            "remove_keys",
        ):
            self.assertTrue(hasattr(self.ui.tbl000.menu, name), name)
            self.assertTrue(callable(getattr(self.slots, name, None)), name)


@unittest.skipUnless(qt_widgets_available(), "needs Qt widgets")
class TestStateCell(unittest.TestCase):
    """The State cell's dropdown, headless: it needs only Qt."""

    @classmethod
    def setUpClass(cls):
        from types import SimpleNamespace

        from qtpy import QtWidgets

        from tentacle.slots.tools.emissive_groups import EmissiveGroupsSlots

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        cls.slots = SimpleNamespace(
            sb=SimpleNamespace(QtWidgets=QtWidgets), _on_state_chosen=lambda *_: None
        )
        cls.build = staticmethod(EmissiveGroupsSlots._state_box)

    def test_the_list_opens_as_wide_as_its_widest_state(self):
        """Bug: the list opened as narrow as its cell and clipped "green". Fixed: 2026-11-29."""
        states = {"off": {}, "green": {}, "amber": {}}
        box = self.build(
            self.slots,
            "panel",
            {"states": states, "state": "green", "tint": (0, 1, 0), "keyed": False},
        )
        widest = max(box.fontMetrics().horizontalAdvance(text) for text in states)
        self.assertGreater(box.view().minimumWidth(), widest)
        self.assertEqual(box.currentText(), "green")


class TestPanelWorkflow(_PanelCase):
    """Buttons drive the engine and the table reflects scene state."""

    def weight(self, name="headlights"):
        return EmissiveGroups.list_groups()[name]["weight"]

    def test_add_populates_row(self):
        self._add("headlights", 0)
        table = self.ui.tbl000
        self.assertEqual(table.rowCount(), 1)
        self.assertEqual(
            [table.item(0, c).text() for c in range(5)],
            ["headlights", "1", "", "1", "1"],
        )
        # The name stays, so a second Add extends the same group.
        self.assertEqual(self.ui.txt000.text(), "headlights")
        self.assertTrue(cmds.objExists("glowMat_headlights"))

    def test_add_without_name_autonames(self):
        cmds.select(f"{self.cube}.f[0]", replace=True)
        self.ui.txt000.clear()
        self.slots.b000()
        self.assertEqual(self.ui.tbl000.item(0, 0).text(), "group_0")
        self.assertEqual(self.ui.txt000.text(), "group_0")

    def test_an_auto_name_never_joins_an_existing_group(self):
        """Reported: with group_0 removed and group_1 left, a blank-name Add
        was named group_1 (one per group counted) and merged into it."""
        for face in (0, 1):
            cmds.select(f"{self.cube}.f[{face}]", replace=True)
            self.ui.txt000.clear()
            self.slots.b000()
        EmissiveGroups.remove_group("group_0")
        cmds.select(f"{self.cube}.f[2]", replace=True)
        self.ui.txt000.clear()
        self.slots.b000()
        groups = EmissiveGroups.list_groups()
        self.assertEqual(sorted(groups), ["group_0", "group_1"])
        self.assertEqual(groups["group_1"]["faces"], 1, "group_1 kept to itself")

    def test_rows_are_by_name(self):
        self._add("b", 0)
        self._add("a", 1)
        table = self.ui.tbl000
        self.assertEqual([table.item(r, 0).text() for r in range(2)], ["a", "b"])

    def test_weight_cell_edit_writes_through(self):
        self._add("headlights", 0)
        self.ui.tbl000.item(0, self.slots.WEIGHT_COL).setText("0.25")
        self.assertAlmostEqual(self.weight(), 0.25)
        self.assertAlmostEqual(cmds.getAttr("glowMat_headlights.emission"), 0.25)

    def test_unparseable_weight_reverts(self):
        self._add("headlights", 0)
        self.ui.tbl000.item(0, self.slots.WEIGHT_COL).setText("bogus")
        self.assertAlmostEqual(self.weight(), 1.0)
        self.assertEqual(self.ui.tbl000.item(0, self.slots.WEIGHT_COL).text(), "1")

    def test_scrub_previews_then_commits_on_release(self):
        """Moves only repaint the cell; the scene write happens once, on release."""
        self._add("headlights", 0)
        col = self.slots.WEIGHT_COL
        self.slots._on_scrub_started(0, col)
        self.slots._on_scrub_moved(0, col, -self.slots.SCRUB_PX_PER_UNIT / 2, 0)
        self.assertEqual(self.ui.tbl000.item(0, col).text(), "0.5")
        self.assertAlmostEqual(self.weight(), 1.0)
        self.slots._on_scrub_finished(0, col)
        self.assertAlmostEqual(self.weight(), 0.5, places=5)

    def test_scrub_clamps(self):
        self._add("headlights", 0)
        col = self.slots.WEIGHT_COL
        for dx, expected in ((10000, 1.0), (-10000, 0.0)):
            self.slots._on_scrub_started(0, col)
            self.slots._on_scrub_moved(0, col, dx, 0)
            self.slots._on_scrub_finished(0, col)
            self.assertAlmostEqual(self.weight(), expected)

    def test_scrub_without_movement_is_a_noop(self):
        """Click-through on the scrub column must not rewrite the weight."""
        self._add("headlights", 0)
        col = self.slots.WEIGHT_COL
        self.slots._on_scrub_started(0, col)
        self.slots._on_scrub_finished(0, col)
        self.assertAlmostEqual(self.weight(), 1.0)

    def test_weights_all_on_off(self):
        self._add("a", 0)
        self._add("b", 1)
        self.slots.weights_all_off()
        self.assertTrue(all(g["weight"] == 0.0 for g in EmissiveGroups.list_groups().values()))
        self.slots.weights_all_on()
        self.assertTrue(all(g["weight"] == 1.0 for g in EmissiveGroups.list_groups().values()))

    def test_all_off_is_one_undo_step(self):
        self._add("a", 0)
        self._add("b", 1)
        self.slots.weights_all_off()
        cmds.undo()
        self.assertTrue(all(g["weight"] == 1.0 for g in EmissiveGroups.list_groups().values()))

    def test_key_weights_and_remove_keys(self):
        self._add("headlights", 0)
        self.slots.key_weights()
        self.assertTrue(EmissiveGroups.list_groups()["headlights"]["keyed"])
        self.ui.tbl000.setCurrentCell(0, 0)
        self.slots.remove_keys()
        self.assertFalse(EmissiveGroups.list_groups()["headlights"]["keyed"])

    def test_a_keyed_weight_edit_keys_it_at_the_current_frame(self):
        """Reported: a keyed group's cell was read-only and Key re-keyed the
        value it had, so the panel could only key a constant curve."""
        self._add("headlights", 0)
        cmds.currentTime(1)
        self.ui.tbl000.item(0, self.slots.WEIGHT_COL).setText("0")
        self.ui.tbl000.setCurrentCell(0, 0)
        self.slots.key_weights()
        cmds.currentTime(24)
        self.ui.tbl000.item(0, self.slots.WEIGHT_COL).setText("1")
        keys = cmds.keyframe("glowMat_headlights.emission", query=True, valueChange=True)
        times = cmds.keyframe("glowMat_headlights.emission", query=True, timeChange=True)
        self.assertEqual(list(zip(times, keys)), [(1.0, 0.0), (24.0, 1.0)])

    def _pick_state(self, state, row=0):
        """Pick *state* in the row's State dropdown, as a click does; the
        refresh it defers runs."""
        self.ui.tbl000.cellWidget(row, self.slots.STATE_COL).setCurrentText(state)
        self.sb.QtWidgets.QApplication.processEvents()

    def test_a_picked_state_rests_the_group_in_its_tint_and_weight(self):
        self._add("led", 0)
        box = self.ui.tbl000.cellWidget(0, self.slots.STATE_COL)
        self.assertEqual(
            [box.itemText(i) for i in range(box.count())],
            ["", "off", "green", "blue", "amber", "red"],
            "the indicator states, for a group with none of its own",
        )
        self._pick_state("green")
        colour = [round(cmds.getAttr(f"glowMat_led.emissionColor{c}"), 4) for c in "RGB"]
        self.assertEqual(colour, [0.0, 1.0, 0.0])
        self.assertEqual(EmissiveGroups.list_groups()["led"]["state"], "green")
        self.assertEqual(self.ui.tbl000.item(0, self.slots.STATE_COL).text(), "green")
        self.assertEqual(self.ui.tbl000.cellWidget(0, self.slots.STATE_COL).currentText(), "green")
        self._pick_state("off")
        self.assertEqual(self.weight("led"), 0.0, "off: its weight 0")

    def test_a_group_over_a_mapped_colour_picks_its_weights_states(self):
        """Review (2026-11-24): the dropdown offered the coloured indicator
        states to a group that cannot be tinted, and every pick was refused,
        off included. It offers off and on, and a pick rests it."""
        glow = cmds.shadingNode("file", asTexture=True, name="glowMap")
        cmds.connectAttr(f"{glow}.outColor", f"{self.mat}.emissionColor")
        self._add("screen", 0)
        box = self.ui.tbl000.cellWidget(0, self.slots.STATE_COL)
        self.assertEqual([box.itemText(i) for i in range(box.count())], ["", "off", "on"])
        self._pick_state("off")
        self.assertEqual(self.weight("screen"), 0.0)
        self.assertEqual(EmissiveGroups.list_groups()["screen"]["state"], "off")

    def test_key_states_then_a_pick_keys_the_next_state_stepped(self):
        self._add("led", 0)
        cmds.currentTime(1)
        self._pick_state("off")
        self.ui.tbl000.setCurrentCell(0, 0)
        self.slots.key_states()
        cmds.currentTime(12)
        self.slots._refresh_table()
        self._pick_state("red")
        times = cmds.keyframe("glowMat_led.emissionColorR", query=True, timeChange=True)
        self.assertEqual(times, [1.0, 12.0])
        self.assertAlmostEqual(cmds.getAttr("glowMat_led.emissionColorR", time=12), 1.0)
        self.assertAlmostEqual(cmds.getAttr("glowMat_led.emissionColorG", time=12), 0.0)
        self.assertEqual(set(cmds.keyTangent("glowMat_led.emission", query=True, outTangentType=True)), {"step"})

    def test_a_first_pick_is_one_undo_step(self):
        """Review (2026-11-26): a pick on a group with no states of its own
        stored the defaults and then rested the state, two undo steps; one
        undo left the states stored. One pick, one step."""
        self._add("led", 0)
        self._pick_state("green")
        self.assertEqual(list(EmissiveGroups.states("led")), list(EmissiveGroups.DEFAULT_STATES))
        cmds.undo()
        self.assertEqual(EmissiveGroups.states("led"), {}, "the defaults go with the pick")
        colour = [round(cmds.getAttr(f"glowMat_led.emissionColor{c}"), 4) for c in "RGB"]
        self.assertEqual(colour, [1.0, 1.0, 1.0])

    def test_key_states_keys_every_group_in_one_undo_step(self):
        self._add("a", 0)
        self._add("b", 1)
        for row, state in ((0, "green"), (1, "red")):
            self._pick_state(state, row)
        self.ui.tbl000.setCurrentCell(-1, -1)
        cmds.currentTime(5)
        self.slots.key_states()
        groups = EmissiveGroups.list_groups()
        self.assertTrue(groups["a"]["keyed"] and groups["b"]["keyed"])
        cmds.undo()
        groups = EmissiveGroups.list_groups()
        self.assertFalse(groups["a"]["keyed"] or groups["b"]["keyed"], "one undo takes both")

    def test_a_weight_edit_on_a_group_whose_tint_alone_is_keyed_rests_it(self):
        """Review (2026-11-26): ``keyed`` counted the tint's keys, so a Weight
        edit on a group whose tint alone was keyed keyed its weight."""
        self._add("led", 0)
        EmissiveGroups.key_tint("led", [0, 1, 0], frame=1)
        self.slots._refresh_table()
        self.ui.tbl000.item(0, self.slots.WEIGHT_COL).setText("0.5")
        self.assertFalse(cmds.keyframe("glowMat_led.emission", query=True, keyframeCount=True))
        self.assertAlmostEqual(cmds.getAttr("glowMat_led.emission"), 0.5)

    def test_key_weights_keys_only_the_highlighted_group(self):
        self._add("a", 0)
        self._add("b", 1)
        self.ui.tbl000.setCurrentCell(0, 0)  # rows by name: a
        self.slots.key_weights()
        groups = EmissiveGroups.list_groups()
        self.assertTrue(groups["a"]["keyed"])
        self.assertFalse(groups["b"]["keyed"])

    def test_select_members(self):
        self._add("headlights", 0)
        self.ui.tbl000.setCurrentCell(0, 0)
        self.slots.b002()
        self.assertEqual(cmds.ls(sl=True), [f"{self.cube}.f[0]"])

    def test_remove_group_updates_table(self):
        self._add("a", 0)
        self._add("b", 1)
        self.ui.tbl000.setCurrentCell(0, 0)
        self.slots.b001()
        self.assertEqual(self.ui.tbl000.rowCount(), 1)
        self.assertNotIn("a", EmissiveGroups.list_groups())
        self.assertFalse(cmds.objExists("glowMat_a"))

    def test_sync_via_the_option_box(self):
        self._add("headlights", 0)
        cmds.setAttr(f"{self.mat}.baseColor", 0.9, 0.1, 0.1, type="double3")
        menu = self.ui.tb000.option_box.menu
        menu.chk001.setChecked(True)
        self.slots.tb000(self.ui.tb000)
        self.assertNotAlmostEqual(cmds.getAttr("glowMat_headlights.baseColorR"), 0.9)
        menu.chk001.setChecked(False)
        self.slots.tb000(self.ui.tb000)
        self.assertAlmostEqual(cmds.getAttr("glowMat_headlights.baseColorR"), 0.9)

    def test_convert_old_groups(self):
        import json

        import pythontk as ptk
        from mayatk.node_utils.data_nodes import DataNodes

        cmds.sets([f"{self.cube}.f[0:1]"], name="emissiveGroup_old")
        DataNodes.write(
            ptk.Scope.PRIVATE,
            "emissive_registry",
            json.dumps({"schema": 1, "groups": {"old": {"slot": 0, "default": 0.5}}}),
        )
        self.slots.convert_legacy()
        self.assertEqual(self.ui.tbl000.item(0, 0).text(), "old")
        self.assertAlmostEqual(self.weight("old"), 0.5)

    def test_table_signal_rewire_survives_a_new_slots_instance(self):
        """The QWidget outlives the slots instance; a re-init must rebind.

        Qt connects to a *bound method* without keeping the instance alive,
        so a table left wired to a dropped slots object goes inert -- which
        is why ``tbl000_init`` re-wires unconditionally on every show. The
        fresh instance is kept referenced for the test's lifetime and the
        panel's own wiring is restored on cleanup, so this can't leave the
        shared table bound to a dead receiver for later tests.
        """
        self._add("headlights", 0)
        self.addCleanup(self.slots.tbl000_init, self.ui.tbl000)
        self._fresh = type(self.slots)(self.slots.sb)
        self._fresh.tbl000_init(self.ui.tbl000)
        self.ui.tbl000.item(0, self.slots.WEIGHT_COL).setText("0.5")
        self.assertAlmostEqual(self.weight(), 0.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
