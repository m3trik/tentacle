#!/usr/bin/python
# coding=utf-8
"""The LOD Groups panel's one Slots class, shared by both hosts.

It reaches its host only through ``self.tk``, so a fake toolkit stands in for
``mtk`` / ``btk`` and records what the panel asks of ``LodUtils``. The panel is
loaded the way a host opens it -- a real Switchboard with tentacle's shared
roots, offscreen Qt -- because what it does is widgets: a tab row over two
pages, a table edited in place. The rows are ``ptk.LodChain``'s own reading of
plain nodes, with the handles and heights a host adds
(``LodUtils.groups``: mayatk's and blendertk's ``test_lods``).
"""

import contextlib
import unittest
from unittest import mock

import pythontk as ptk

from _host import MAYA_AVAILABLE, maya_module, qt_widgets_available
from tentacle.slots._slots import Slots
from tentacle.slots.tools.lod_groups import LodGroupsSlots

cmds = maya_module("maya.cmds")
mtk = maya_module("mayatk")

BLENDER_OPTIONS = ("levels", "ratio", "targets", "unit", "deviation", "part_deviation", "part_thinning")
MAYA_OPTIONS = BLENDER_OPTIONS + ("preserve_borders", "preserve_hard_edges", "preserve_uv_borders")
#: A generator that judges no parts: the panel offers what a host honors.
PLAIN_OPTIONS = ("levels", "ratio", "targets", "unit", "deviation")
#: What each part is held to as the panel opens: each level's own.
PARTS_BY_LEVEL = {"part_thinning": ptk.LodChain.BY_SIGHT, "part_deviation": None}
#: The settings that say what is asked of the levels, by the name ``ptk.LodChain.check_goals`` takes each.
GOALS = {
    "values": "targets", "unit": "unit", "deviation": "deviation",
    "part_deviation": "part_deviation", "part_thinning": "part_thinning",
}  # fmt: skip


def _node(path, triangles=None):
    return {"path": path, "parent": path.rpartition("|")[0] or None, "triangles": triangles}


#: A scene of four groups, as ``ptk.LodChain`` sorts them: levels at the scene
#: root (an issue), a generator's containers (a note), a valid group, and one
#: whose levels do not fall (an issue).
SCENE = (
    _node("|seat_LOD0", 500),
    _node("|seat_LOD1", 100),
    _node("|LOD_Group_1|LOD_0"),
    _node("|LOD_Group_1|LOD_1"),
    _node("|chair|chair_LOD0", 3120),
    _node("|chair|chair_LOD1", 1560),
    _node("|chair|chair_LOD2", 780),
    _node("|lamp|lamp_LOD0", 900),
    _node("|lamp|lamp_LOD1", 900),
)
SEAT, CONTAINERS, CHAIR, LAMP = range(4)


def _rows(nodes=SCENE, heights=None):
    """*nodes* as a host's ``LodUtils.groups`` lists them (mayatk's handles:
    paths); *heights*: ``{group node: its heights}`` over the default ladder."""
    rows = ptk.LodChain.groups(nodes)
    for row in rows:
        node = row["parent"]
        count = sum(1 for level in row["levels"] if level)
        row["node"], row["nodes"] = node, list(row["levels"])
        row["heights"] = (heights or {}).get(node, ptk.LodChain.default_heights(count)) if node else []
    return rows


def _toolkit(options=MAYA_OPTIONS):
    tk = mock.MagicMock()
    tk.LodUtils.GENERATE_OPTIONS = options
    tk.LodUtils.groups.side_effect = lambda objects=None: _rows()
    tk.CoreUtils.selected_objects.return_value = ["ball"]
    tk.CoreUtils.undo_chunk.side_effect = lambda name="": contextlib.nullcontext()
    return tk


@unittest.skipIf(MAYA_AVAILABLE, "plain Python over a fake toolkit")
@unittest.skipUnless(qt_widgets_available(), "builds real widgets")
class _LoadedCase(unittest.TestCase):
    """The panel loaded through a real Switchboard, a fresh one per test."""

    OPTIONS = MAYA_OPTIONS

    def setUp(self):
        from qtpy import QtCore, QtWidgets
        from uitk import Switchboard

        from tentacle.tcl import Tcl

        migrated = Slots._legacy_repeat_last_migrated
        Slots._legacy_repeat_last_migrated = True
        self.addCleanup(setattr, Slots, "_legacy_repeat_last_migrated", migrated)
        self.Qt, self.QtWidgets = QtCore.Qt, QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        sb = Switchboard()
        Tcl.register_shared(sb)
        self.tk = sb.tk = _toolkit(self.OPTIONS)
        sb.message_box = mock.MagicMock()
        self.sb = sb
        self.ui = sb.get_ui("lod_groups")
        self.slots = sb.get_slots_instance(self.ui)
        self.addCleanup(self.ui.close)
        self.addCleanup(self._defaults, self.ui)
        self.lods = self.tk.LodUtils

    @staticmethod
    def _defaults(ui):
        """Leave the saved state as a first open finds it: the panel saves
        what a test sets, and the next test's panel restores it."""
        ui.tabs.set_current_key("create")
        ui.cmb000.setCurrentIndex(0)
        ui.txt000.setText("50%, 25%")
        ui.txt003.setText("2")
        ui.txt004.setText("")
        ui.txt005.setText("")
        for name, checked in (("chk000", True), ("chk001", False), ("chk002", False)):
            getattr(ui, name).setChecked(checked)

    def reopened(self):
        """The panel as a later session loads it: ``(ui, slots)`` on a new
        Switchboard, never shown."""
        from uitk import Switchboard

        from tentacle.tcl import Tcl

        sb = Switchboard()
        Tcl.register_shared(sb)
        sb.tk = _toolkit(self.OPTIONS)
        ui = sb.get_ui("lod_groups")
        self.addCleanup(ui.close)
        return ui, sb.get_slots_instance(ui)

    def settle(self):
        for _ in range(6):
            self.app.processEvents()

    def manage(self):
        """Show the panel on its Manage page, read."""
        self.ui.show()
        self.ui.tabs.set_current_key("manage")
        self.settle()
        return self.ui.tbl_groups

    def cells(self):
        table = self.ui.tbl_groups
        return [
            [table.item(r, c).text() for c in range(table.columnCount())] for r in range(table.rowCount())
        ]

    def marked(self):
        self.sb.refresh_dependencies(self.ui)  # at once, not after the typing pause
        return {
            name for name in ("txt000", "txt003", "txt004", "txt005")
            if getattr(self.ui, name).property("actionState") == "invalid"
        }


class TestLodGroupsPanelPages(_LoadedCase):
    def test_the_tab_row_lists_create_then_manage(self):
        self.assertIsInstance(self.slots, LodGroupsSlots)
        self.assertEqual(self.ui.tabs.keys(), ("create", "manage"))
        self.assertEqual([self.ui.tabs.tabText(i) for i in range(2)], ["Create", "Manage"])
        self.assertEqual(self.ui.tabs.current_key(), "create")

    def test_one_page_shows_at_a_time(self):
        """The pages are bound as the tab row is built (a show builds it
        before it sizes the window), so nothing waits for a later turn."""
        self.assertEqual(self.ui.tabs.current_key(), "create")
        self.assertFalse(self.ui.page_create.isHidden())
        self.assertTrue(self.ui.page_manage.isHidden())
        self.ui.tabs.set_current_key("manage")
        self.assertTrue(self.ui.page_create.isHidden())
        self.assertFalse(self.ui.page_manage.isHidden())

    def _rows(self):
        """Where each of the Create page's rows sits in the window."""
        origin = self.sb.QtCore.QPoint(0, 0)
        return [
            getattr(self.ui, name).mapTo(self.ui, origin).y()
            for name in ("txt000", "txt003", "txt004", "txt005", "chk000", "chk001", "chk002", "b000", "b001")
        ]

    def test_each_page_has_its_own_height(self):
        """Create is its rows and no more; Manage opens at least as tall as
        its table asks (a page not seen yet keeps a taller window: its table
        can use the room)."""
        self.ui.show()
        self.settle()
        create = self.ui.height()
        self.assertEqual(create, self.ui.minimumSizeHint().height(), "no dead space under Create")
        self.ui.tabs.set_current_key("manage")
        self.settle()
        self.assertTrue(self.ui.page_create.isHidden())
        self.assertGreaterEqual(self.ui.height(), self.ui.sizeHint().height())
        self.assertGreater(self.ui.height(), self.ui.minimumSizeHint().height(), "room for the table")

    def test_create_keeps_its_rows_where_they_are_after_a_tall_manage_page(self):
        """The Manage page dragged tall for its table, then left: Create
        stands at its own height, its rows as they were, and Manage comes
        back as tall as it was left."""
        self.ui.show()
        self.settle()
        create, rows = self.ui.height(), self._rows()
        self.ui.tabs.set_current_key("manage")
        self.settle()
        self.ui.resize(self.ui.width(), 620)
        self.settle()
        self.ui.tabs.set_current_key("create")
        self.settle()
        self.assertEqual(self.ui.height(), create)
        self.assertEqual(self._rows(), rows, "no row moved")
        self.ui.tabs.set_current_key("manage")
        self.settle()
        self.assertEqual(self.ui.height(), 620)

    def test_nothing_is_read_while_create_shows_or_the_panel_is_hidden(self):
        self.ui.tabs.set_current_key("manage")  # hidden: not read
        self.lods.groups.assert_not_called()
        self.ui.tabs.set_current_key("create")
        self.ui.show()
        self.settle()
        self.lods.groups.assert_not_called()

    def test_a_panel_left_on_manage_reads_the_scene_when_it_first_shows(self):
        self.ui.tabs.set_current_key("manage")
        self.ui.show()
        self.settle()
        self.lods.groups.assert_called()
        self.assertEqual(self.ui.tbl_groups.rowCount(), 4)

    def test_show_page_picks_the_tab(self):
        self.ui.tabs.set_current_key("manage")
        self.slots.show_page("create")
        self.assertEqual(self.ui.tabs.current_key(), "create")

    def test_the_page_left_is_the_page_reopened(self):
        self.ui.tabs.set_current_key("manage")
        ui, _slots = self.reopened()
        self.assertEqual(ui.tabs.current_key(), "manage")
        self.assertTrue(ui.page_create.isHidden())


class TestLodGroupsPanelCreate(_LoadedCase):
    def test_the_settings_are_generates_keywords(self):
        self.assertEqual(
            self.slots.options(),
            {
                "targets": [50.0, 25.0],
                "unit": "percent",
                "deviation": [2.0],
                **PARTS_BY_LEVEL,
                "preserve_borders": True,
                "preserve_hard_edges": False,
                "preserve_uv_borders": False,
            },
            "open borders held, each part judged by sight, and nothing that costs a level its shape",
        )
        self.ui.txt000.setText("60% 20, 5")
        self.ui.chk002.setChecked(True)
        options = self.slots.options()
        self.assertEqual((options["targets"], options["preserve_uv_borders"]), ([60.0, 20.0, 5.0], True))

    def test_targets_is_one_field_that_says_its_unit(self):
        """No unit picker and no list per unit: a ``%`` anywhere in the field
        makes the list percents of LOD0, and a list without one is triangle
        counts. A percent is never read as a count."""
        self.assertEqual((self.ui.txt000.prefix, self.ui.txt000.text()), ("Targets:", "50%, 25%"))
        for typed, unit, targets in (
            ("50%, 25%", "percent", [50.0, 25.0]),
            ("50, 25 %", "percent", [50.0, 25.0]),
            ("5000, 1000", "triangles", [5000, 1000]),
        ):
            self.ui.txt000.setText(typed)
            options = self.slots.options()
            self.assertEqual((options["unit"], options["targets"]), (unit, targets), typed)
            self.assertIn(unit, ptk.MeshReduction.TARGET_UNITS, typed)
        self.assertTrue(all(isinstance(count, int) for count in options["targets"]))

    def test_max_deviation_is_one_limit_one_per_level_or_none(self):
        """Its own setting: every target is held to it, whatever the unit."""
        for typed, limits in (("2", [2.0]), ("0.5, 1", [0.5, 1.0]), ("1 1", [1.0, 1.0]), ("", None), ("  ", None)):
            self.ui.txt003.setText(typed)
            self.assertEqual(self.slots.options()["deviation"], limits, typed)
        self.ui.txt000.setText("5000, 1000")
        self.ui.txt003.setText("0.5, 2")
        options = self.slots.options()
        self.assertEqual((options["unit"], options["targets"], options["deviation"]), ("triangles", [5000, 1000], [0.5, 2.0]))

    def test_blank_targets_ask_for_the_lightest_level_within_each_max_deviation(self):
        self.ui.txt000.setText("")
        self.ui.txt003.setText("0.5, 1, 2")
        options = self.slots.options()
        self.assertEqual((options["targets"], options["deviation"]), (ptk.LodChain.LIGHTEST, [0.5, 1.0, 2.0]))

    def test_what_a_part_is_held_to_is_one_value_or_one_per_level_or_each_levels_own(self):
        """Two fields named in place, blank as the panel opens: what suits the size a level is seen at
        is the tool's to know (``ptk.LodChain.BY_SIGHT``). One number holds every level, a list one each."""
        for option, name, label in (
            ("part_thinning", "txt005", "Part Thinning %:"),
            ("part_deviation", "txt004", "Part Deviation %:"),
        ):
            field = getattr(self.ui, name)
            self.assertEqual((field.prefix, field.text(), field.placeholderText()), (label, "", "each level's own"))
            self.assertEqual(self.slots.options()[option], PARTS_BY_LEVEL[option])
            for typed, read in (("4.5", [4.5]), ("4, 16", [4.0, 16.0])):
                field.setText(typed)
                self.assertEqual(self.slots.options()[option], read)
            field.setText("")

    def test_the_part_fields_tooltips_state_the_tools_own_limits(self):
        thinned = ptk.LodChain.thinnings(4)
        strays = [ptk.MeshReduction.PART_LIMIT * each / ptk.MeshReduction.PART_THINNING for each in thinned]
        for field, (first, second, *last) in ((self.ui.txt005, thinned), (self.ui.txt004, strays)):
            self.assertEqual(len(set(last)), 1)
            said = f"Blank: {first:g} at LOD1, {second:g} at LOD2, {last[0]:g} from LOD3 on."
            self.assertIn(said, field.toolTip())

    def test_a_part_deviation_that_is_no_one_percent_is_said_and_nothing_is_made(self):
        for typed, said in (
            ("4, 8, 16", "3 part deviations for 2 levels"),
            ("0", "above 0"),
            ("wide", "not a number"),
        ):
            self.ui.txt004.setText(typed)
            self.sb.message_box.reset_mock()
            self.assertEqual(self.slots.create_lods(), [], typed)
            self.assertIn(said, self.sb.message_box.call_args.args[0], typed)
        self.ui.txt004.setText("")
        self.ui.txt005.setText("120")
        self.assertEqual(self.slots.create_lods(), [])
        self.assertIn("100 at most", self.sb.message_box.call_args.args[0])
        self.lods.generate.assert_not_called()

    def test_max_deviation_is_one_widget_named_in_place(self):
        """The limit is one field with its label inside it (uitk's line edit
        prefix), as a spin box names itself: no label widget beside it."""
        from qtpy import QtWidgets

        field = self.ui.txt003
        self.assertEqual(field.prefix, "Mesh Deviation %:")
        self.assertEqual(field.text(), "2")
        self.assertEqual(field.placeholderText(), "off")
        self.assertEqual(self.ui.page_create.findChildren(QtWidgets.QLabel), [])

    def test_the_lists_take_pinned_values(self):
        """A budget or a limit used again is pinned on its field."""
        from uitk.widgets.optionBox.options.pin_values import PinValuesOption

        for name in ("txt000", "txt003", "txt004", "txt005"):
            self.assertIsNotNone(getattr(self.ui, name).option_box.find_option(PinValuesOption), name)

    def test_creates_settings_are_saved_and_loaded_as_a_preset(self):
        """The preset row above the action (uitk's ``PresetManager`` template
        on ``cmb001``) holds Create's settings under a name: the four fields
        and the Preserve switches, and nothing else of the panel. The header
        menu holds no second selector."""
        import json

        self.ui.show()  # the panel is built as it shows
        self.settle()
        presets = self.ui.presets
        self.assertTrue(presets.selector_wired)
        self.assertFalse(self.ui.header.menu.add_presets)
        self.assertEqual(self.ui.header.menu.findChildren(self.sb.QtWidgets.QComboBox, "cmb_presets"), [])
        self.assertFalse(self.ui.cmb001.restore_state, "its pick is the preset folder's, not a saved index")
        self.ui.txt000.setText("5000, 1000")
        self.ui.txt003.setText("1")
        self.ui.txt005.setText("40")
        self.ui.chk001.setChecked(True)
        presets.save("panel test")
        self.addCleanup(presets.delete, "panel test")
        with open(presets.preset_dir / "panel test.json", encoding="utf-8") as file:
            held = set(json.load(file)) - {"_meta"}
        self.assertEqual(held, set(self.slots.preset_fields()))
        self._defaults(self.ui)
        presets.load("panel test")
        self.assertEqual(
            [getattr(self.ui, name).text() for name in ("txt000", "txt003", "txt004", "txt005")],
            ["5000, 1000", "1", "", "40"],
        )
        self.assertTrue(self.ui.chk001.isChecked())

    def test_the_presets_it_ships_load_into_settings_the_tool_takes(self):
        """USER 12-24: "We can add some built in presets as we find values that are ideal for certain scenarios"."""
        self.ui.show()
        self.settle()
        presets = self.ui.presets
        shipped = sorted(path.stem for path in self.slots.PRESETS_DIR.glob("*.json"))
        self.assertGreaterEqual(len(shipped), 3)
        self.assertLessEqual(set(shipped), set(presets.list()))
        seen = []
        for name in shipped:
            self._defaults(self.ui)
            with mock.patch.object(presets.logger, "warning") as warned:
                presets.load(name)
            warned.assert_not_called()  # every setting of the panel is stated
            values = self.slots.options()
            self.assertEqual(self.marked(), set(), name)
            ptk.LodChain.check_goals(**{key: values[name] for key, name in GOALS.items()})
            seen.append(tuple(getattr(self.ui, field).text() for field in ("txt000", "txt003", "txt004", "txt005")))
        self.assertEqual(len(set(seen)), len(shipped), "no two alike")

    def test_a_list_the_targets_cannot_be_is_said_and_nothing_is_made(self):
        for typed, said in (("25%, 50%", "lower than the last"), ("half", "not a number")):
            self.ui.txt000.setText(typed)
            self.sb.message_box.reset_mock()
            self.assertEqual(self.slots.create_lods(), [], typed)
            self.assertIn(said, self.sb.message_box.call_args.args[0], typed)
        self.ui.txt000.setText("50%, 25%")
        for typed, said in (
            ("2, 1", "no lower than the last"),
            ("0.5, 1, 2", "3 max deviations for 2 levels"),
            ("wide", "not a number"),
            ("0", "above 0"),
        ):
            self.ui.txt003.setText(typed)
            self.sb.message_box.reset_mock()
            self.assertEqual(self.slots.create_lods(), [], typed)
            self.assertIn(said, self.sb.message_box.call_args.args[0], typed)
        self.ui.txt000.setText("")
        self.ui.txt003.setText("")
        self.assertEqual(self.slots.create_lods(), [], "neither a target nor a limit")
        self.assertIn("a target or a mesh deviation", self.sb.message_box.call_args.args[0])
        self.ui.txt003.setText("1, 1")
        self.assertEqual(self.slots.create_lods(), [], "with no target each limit makes a level")
        self.assertIn("higher than the last", self.sb.message_box.call_args.args[0])
        self.lods.generate.assert_not_called()

    def test_a_panel_never_shown_answers_with_the_settings_last_left(self):
        """A panel built and never shown reads the settings it was left with."""
        self.ui.txt000.setText("4000, 900")
        self.ui.chk001.setChecked(True)
        _ui, slots = self.reopened()
        options = slots.options()
        self.assertEqual(
            (options["unit"], options["targets"], options["preserve_hard_edges"]), ("triangles", [4000, 900], True)
        )

    def test_create_lods_generates_from_the_selection_and_says_what_was_made(self):
        self.lods.generate.return_value = ["|ball"]
        self.assertEqual(self.slots.create_lods(), ["|ball"])
        self.lods.generate.assert_called_once_with(None, note=mock.ANY, **self.slots.options())
        self.assertIn("Created", self.sb.message_box.call_args.args[0])

    def test_a_chain_that_ended_short_of_the_counts_asked_is_said_with_what_was_made(self):
        """A mesh reduces no further than its pieces allow: the count typed is
        not silently missed."""
        ended = [f"part{index}: ends at LOD2 with 635 triangles, not the 200 asked: the mesh reduces no further."
                 for index in range(5)]

        def generate(_objects, note=None, **_options):
            for sentence in ended:
                note(sentence)
            return ["|part0"]

        self.lods.generate.side_effect = generate
        with mock.patch.object(self.slots.logger, "warning") as logged:
            self.slots.create_lods()
        said = self.sb.message_box.call_args.args[0]
        self.assertIn("Created", said)
        self.assertIn(ended[0], said)
        self.assertIn(ended[2], said)
        self.assertNotIn(ended[3], said, "the first three; the rest are counted")
        self.assertIn("And 2 more: see the log.", said)
        self.assertEqual([call.args[0] for call in logged.call_args_list], ended)

    def test_nothing_made_because_no_level_could_be_says_so(self):
        def generate(_objects, note=None, **_options):
            note("cards: no level made. LOD1 came to 400 triangles, not the 200 asked, no fewer than LOD0: "
                 "the mesh reduces no further.")
            return []

        self.lods.generate.side_effect = generate
        self.slots.create_lods()
        said = self.sb.message_box.call_args.args[0]
        self.assertIn("No LOD group made", said)
        self.assertIn("cards: no level made", said)

    def test_nothing_selected_and_nothing_made_are_said(self):
        self.tk.CoreUtils.selected_objects.return_value = []
        self.assertEqual(self.slots.create_lods(), [])
        self.lods.generate.assert_not_called()
        self.assertIn("Nothing selected", self.sb.message_box.call_args.args[0])
        self.tk.CoreUtils.selected_objects.return_value = ["box"]
        self.lods.generate.return_value = []
        self.slots.b000()
        self.assertIn("No LOD group made", self.sb.message_box.call_args.args[0])

    def test_group_selected_as_levels_groups_the_selection(self):
        self.lods.create_group.return_value = "|chair"
        self.slots.b001()
        self.lods.create_group.assert_called_once_with(None)
        self.lods.groups.assert_called_with(["|chair"])
        self.assertIn("seat", self.sb.message_box.call_args.args[0])  # the first row read back

    def test_fewer_than_two_meshes_is_said(self):
        self.lods.create_group.return_value = None
        self.slots.b001()
        self.assertIn("two or more", self.sb.message_box.call_args.args[0])


class TestLodGroupsPanelCreateModes(_LoadedCase):
    """Create makes a group two ways, picked on a mode combo at the top of
    the page: Generate from LOD0 (the targets, the deviations, the switches,
    the presets and Generate LODs) or Group Selected as Levels (its button
    alone). Only the picked mode's fields show."""

    GENERATE = ("txt000", "txt003", "txt005", "txt004", "chk000", "chk001", "chk002", "cmb001", "b000")

    def shown(self):
        self.ui.show()
        self.settle()
        names = self.GENERATE + ("b001",)
        return {name for name in names if not getattr(self.ui, name).isHidden()}

    def test_the_mode_combo_lists_generate_then_group(self):
        combo = self.ui.cmb000
        self.assertEqual(
            [(combo.itemText(i), combo.itemData(i)) for i in range(combo.count())],
            [("Generate from LOD0", "generate"), ("Group Selected as Levels", "group")],
        )
        for i in range(combo.count()):
            self.assertTrue(combo.itemData(i, self.Qt.ToolTipRole), combo.itemText(i))

    def test_only_the_picked_modes_fields_show(self):
        self.assertEqual(self.shown(), set(self.GENERATE))
        self.ui.cmb000.setCurrentIndex(1)
        self.assertEqual(self.shown(), {"b001"})
        self.ui.cmb000.setCurrentIndex(0)
        self.assertEqual(self.shown(), set(self.GENERATE))

    def test_each_modes_action_is_the_pages_full_height_button(self):
        self.assertEqual(self.ui.b000.text(), "Generate LODs")
        for name in ("b000", "b001"):
            self.assertEqual(getattr(self.ui, name).minimumHeight(), 30, name)

    def test_a_fixed_gap_parts_the_settings_from_the_preset_and_the_action(self):
        layout = self.ui.page_create.layout()
        items = [layout.itemAt(i) for i in range(layout.count())]
        gaps = [i for i, item in enumerate(items) if item.spacerItem() is not None]
        self.assertEqual(len(gaps), 1)
        gap = items[gaps[0]].spacerItem()
        self.assertEqual(gap.sizeHint().height(), 10)
        self.assertEqual(gap.sizePolicy().verticalPolicy(), self.QtWidgets.QSizePolicy.Fixed)
        before, after = items[gaps[0] - 1].widget(), items[gaps[0] + 1].widget()
        self.assertIs(before, self.ui.chk002)
        self.assertTrue(after is self.ui.cmb001 or after.isAncestorOf(self.ui.cmb001), after)


class TestLodGroupsPanelChecksItsFields(_LoadedCase):
    """A field out of step with the others is marked while it is typed
    (``Switchboard.check_fields`` over ``ptk.LodChain.typed_rules``), with
    the reason on its tooltip: the one at fault, not the one edited."""

    def setUp(self):
        super().setUp()
        self.ui.show()  # the panel is built as it shows
        self.settle()

    def test_settings_in_step_mark_nothing(self):
        self.assertEqual(self.marked(), set())

    def test_a_deviation_list_out_of_step_with_the_targets_is_marked(self):
        self.ui.txt003.setText("0.5, 1")
        self.assertEqual(self.marked(), set())
        self.ui.txt000.setText("50%, 25%, 10%")
        self.assertEqual(self.marked(), {"txt003"}, "editing the targets marks the deviation it outgrew")
        self.assertIn("2 max deviations for 3 levels", self.ui.txt003.toolTip())
        self.ui.txt003.setText("0.5, 1, 2")
        self.assertEqual(self.marked(), set())

    def test_a_part_deviation_list_out_of_step_is_marked(self):
        self.ui.txt004.setText("4, 8")
        self.ui.txt000.setText("50%")
        self.assertEqual(self.marked(), {"txt004"})
        self.assertIn("2 part deviations for 1 level", self.ui.txt004.toolTip())
        self.ui.txt004.setText("")
        self.ui.txt005.setText("25, 50")
        self.assertEqual(self.marked(), {"txt005"})
        self.assertIn("2 part thinnings for 1 level", self.ui.txt005.toolTip())

    def test_targets_that_cannot_be_are_marked_alone(self):
        self.ui.txt000.setText("25%, 50%")
        self.assertEqual(self.marked(), {"txt000"})

    def test_a_field_marked_takes_the_same_reason_the_action_refuses_with(self):
        self.ui.txt003.setText("0.5, 1, 2")
        self.marked()
        self.assertEqual(self.slots.create_lods(), [])
        self.assertIn("3 max deviations for 2 levels", self.sb.message_box.call_args.args[0])
        self.assertIn("3 max deviations for 2 levels", self.ui.txt003.toolTip())


class TestLodGroupsPanelChecksWhereNoPartsAreJudged(_LoadedCase):
    OPTIONS = PLAIN_OPTIONS

    def test_a_hidden_part_deviation_is_never_marked(self):
        self.ui.show()
        self.settle()
        self.ui.txt004.setText("4, 8, 16")
        self.sb.refresh_dependencies(self.ui)
        self.assertIsNone(self.ui.txt004.property("actionState"))


class TestLodGroupsPanelCreateInBlender(_LoadedCase):
    OPTIONS = BLENDER_OPTIONS

    def test_a_setting_the_host_does_not_honor_is_hidden_and_not_passed(self):
        self.assertEqual(
            self.slots.options(),
            {"targets": [50.0, 25.0], "unit": "percent", "deviation": [2.0], **PARTS_BY_LEVEL},
        )
        self.ui.show()
        self.settle()
        for name in ("chk000", "chk001", "chk002"):
            self.assertTrue(getattr(self.ui, name).isHidden(), name)
        for name in ("txt000", "txt003", "txt004", "txt005"):
            self.assertFalse(getattr(self.ui, name).isHidden(), name)


class TestLodGroupsPanelCreateWhereNoPartsAreJudged(_LoadedCase):
    OPTIONS = PLAIN_OPTIONS

    def test_what_parts_are_held_to_is_hidden_and_not_passed(self):
        self.assertEqual(self.slots.options(), {"targets": [50.0, 25.0], "unit": "percent", "deviation": [2.0]})
        self.ui.show()
        self.settle()
        self.assertTrue(self.ui.txt004.isHidden())
        self.assertTrue(self.ui.txt005.isHidden())


class TestLodGroupsPanelManage(_LoadedCase):
    def test_each_group_is_a_row_with_its_levels_switches_and_state(self):
        self.manage()
        self.assertEqual(
            self.cells(),
            [
                ["seat", "2", "-", "issue"],
                ["LOD_Group_1", "2", "50", "note"],
                ["chair", "3", "50, 25", "ok"],
                ["lamp", "2", "50", "issue"],
            ],
        )
        self.assertEqual(self.ui.footer.statusText(), "4 LOD groups: 2 issues, 1 note.")

    def test_an_empty_scene_says_so(self):
        self.lods.groups.side_effect = lambda objects=None: []
        self.manage()
        self.assertEqual(self.ui.tbl_groups.rowCount(), 0)
        self.assertEqual(self.ui.footer.statusText(), "No LOD groups in the scene.")

    def test_a_row_tooltip_lists_its_levels_and_what_its_state_means(self):
        table = self.manage()
        tip = table.item(CHAIR, 0).toolTip()
        self.assertIn("chair_LOD0: 3,120 triangles", tip)
        self.assertIn("Switches at 50, 25% of the screen height.", tip)
        tip = table.item(SEAT, 0).toolTip()
        self.assertIn("<b>Issue</b>: its levels sit at the scene root", tip)
        tip = table.item(CONTAINERS, 0).toolTip()
        self.assertIn("&lt;base&gt;_LOD&lt;n&gt;", tip, "angle brackets survive a rich-text tooltip")

    def test_only_a_valid_groups_switch_cell_takes_an_edit(self):
        table = self.manage()
        editable = [bool(table.item(r, 2).flags() & self.Qt.ItemIsEditable) for r in range(4)]
        self.assertEqual(editable, [False, True, True, False])
        self.assertFalse(table.item(CHAIR, 0).flags() & self.Qt.ItemIsEditable)

    def test_the_level_count_of_a_group_of_named_levels_takes_an_edit(self):
        """Levels are removed and added by name: a group at the scene root
        or in containers has no node of named levels to do it under. One
        whose levels do not fall does: removing one may be its fix."""
        table = self.manage()
        editable = [bool(table.item(r, 1).flags() & self.Qt.ItemIsEditable) for r in range(4)]
        self.assertEqual(editable, [False, False, True, True])

    def test_a_value_deleted_from_switch_percent_removes_its_level(self):
        table = self.manage()
        self.lods.remove_levels.return_value = ["|chair|chair_LOD0", "|chair|chair_LOD1"]
        table.item(CHAIR, 2).setText("50")
        self.lods.remove_levels.assert_called_once_with("|chair", [2])
        self.lods.set_heights.assert_not_called()
        self.assertEqual(self.ui.footer.statusText(), "chair: LOD2 removed.")
        self.lods.remove_levels.reset_mock()
        table.item(CHAIR, 2).setText("25")
        self.lods.remove_levels.assert_called_once_with("|chair", [1])
        self.assertEqual(self.ui.footer.statusText(), "chair: LOD1 removed.")

    def test_a_shorter_list_that_is_not_the_old_one_with_values_deleted_removes_nothing(self):
        table = self.manage()
        for text, said in (
            ("40", "chair: delete a value to remove its level, or type 2 falling numbers."),
            ("", "chair: a group keeps a level under LOD0."),
        ):
            table.item(CHAIR, 2).setText(text)
            self.settle()
            self.assertEqual(self.ui.footer.statusText(), said, text)
            self.assertEqual(table.item(CHAIR, 2).text(), "50, 25", text)
        table.item(CONTAINERS, 2).setText("")
        self.settle()
        self.assertEqual(self.ui.footer.statusText(), "LOD_Group_1: a group keeps a level under LOD0.")
        self.lods.remove_levels.assert_not_called()

    def test_a_lower_level_count_removes_the_lowest_levels(self):
        table = self.manage()
        self.lods.remove_levels.return_value = ["|chair|chair_LOD0", "|chair|chair_LOD1"]
        table.item(CHAIR, 1).setText("2")
        self.lods.remove_levels.assert_called_once_with("|chair", [2])
        self.assertEqual(self.ui.footer.statusText(), "chair: LOD2 removed.")
        self.lods.rebuild.assert_not_called()

    def test_a_higher_level_count_adds_levels_below_the_ones_there(self):
        """``LodUtils.add_levels`` adds them (each at half the triangles of
        the level above it, the levels there kept as they are), with
        Create's switches and its max deviation as typed."""
        table = self.manage()
        self.ui.txt003.setText("0.5, 3")
        self.ui.chk001.setChecked(True)
        self.lods.add_levels.return_value = ["|chair"]
        table.item(CHAIR, 1).setText("5")
        self.lods.add_levels.assert_called_once_with(
            "|chair",
            2,
            deviation=[0.5, 3.0],
            note=mock.ANY,
            **PARTS_BY_LEVEL,
            preserve_borders=True,
            preserve_hard_edges=True,
            preserve_uv_borders=False,
        )
        self.assertEqual(self.ui.footer.statusText(), "chair: 2 levels added.")
        self.lods.remove_levels.assert_not_called()
        self.lods.rebuild.assert_not_called()

    def test_levels_added_with_no_max_deviation_are_not_held(self):
        table = self.manage()
        self.ui.txt003.setText("")
        self.lods.add_levels.return_value = ["|chair"]
        table.item(CHAIR, 1).setText("4")
        self.assertIsNone(self.lods.add_levels.call_args.kwargs["deviation"])
        self.assertEqual(self.lods.add_levels.call_args.args, ("|chair", 1))
        self.assertEqual(self.ui.footer.statusText(), "chair: 1 level added.")

    def test_a_level_added_that_is_not_what_was_asked_is_said(self):
        """Raised to hold its shape, or fewer made than asked: the log says which."""
        table = self.manage()

        def add_levels(group, count, note=None, **_options):
            note("chair: ends at LOD3 with 450 triangles, not the 390 asked: fewer strays past 2% of its size.")
            return [group]

        self.lods.add_levels.side_effect = add_levels
        with mock.patch.object(self.slots.logger, "warning"):
            table.item(CHAIR, 1).setText("4")
        self.assertEqual(self.ui.footer.statusText(), "chair: added, but not as asked: see the log.")

    def test_a_level_that_could_not_be_added_is_said(self):
        table = self.manage()

        def add_levels(group, count, note=None, **_options):
            note("chair: ends at LOD2: nothing lighter stays within 2% of its size.")
            return []

        self.lods.add_levels.side_effect = add_levels
        with mock.patch.object(self.slots.logger, "warning") as logged:
            table.item(CHAIR, 1).setText("4")
        self.assertEqual(self.ui.footer.statusText(), "chair: no level added: see the log.")
        self.assertIn("nothing lighter stays within 2%", logged.call_args.args[0])

    def test_a_level_count_that_is_none_is_refused_and_restored(self):
        table = self.manage()
        for text in ("1", "0", "nine", "9", "2.5", ""):
            table.item(CHAIR, 1).setText(text)
            self.settle()
            self.assertEqual(self.ui.footer.statusText(), "chair: 2 to 8 levels.", text)
            self.assertEqual(table.item(CHAIR, 1).text(), "3", text)
        table.item(CHAIR, 1).setText("3")
        self.settle()
        self.lods.remove_levels.assert_not_called()
        self.lods.rebuild.assert_not_called()

    def test_a_mesh_too_light_for_another_level_says_so(self):
        nodes = (_node("|peg|peg_LOD0", 200), _node("|peg|peg_LOD1", 100))
        self.lods.groups.side_effect = lambda objects=None: _rows(nodes)
        self.lods.add_levels.side_effect = ValueError("peg: too few triangles for another level.")
        table = self.manage()
        table.item(0, 1).setText("3")
        self.settle()
        self.assertEqual(self.ui.footer.statusText(), "peg: too few triangles for another level.")
        self.assertEqual(table.item(0, 1).text(), "2", "the cell reads what the scene holds")
        self.lods.rebuild.assert_not_called()

    def test_editing_switch_percent_sets_the_groups_heights(self):
        table = self.manage()
        table.item(CHAIR, 2).setText("60, 30")
        self.lods.set_heights.assert_called_once_with("|chair", [0.6, 0.3, 0.0])

    def test_an_edit_keeps_the_groups_cull(self):
        self.lods.groups.side_effect = lambda objects=None: _rows(heights={"|chair": [0.5, 0.25, 0.01]})
        table = self.manage()
        self.assertIn("culled below 1%", table.item(CHAIR, 0).toolTip())
        table.item(CHAIR, 2).setText("40 20")
        self.lods.set_heights.assert_called_once_with("|chair", [0.4, 0.2, 0.01])

    def test_a_cell_that_is_no_falling_ladder_is_refused_and_restored(self):
        table = self.manage()
        for text in ("25, 50", "50, 25, 10", "half", "120, 50"):
            table.item(CHAIR, 2).setText(text)
            self.settle()
            self.lods.set_heights.assert_not_called()
            self.assertEqual(self.ui.footer.statusText(), "chair: 2 falling numbers, e.g. 50, 25", text)
            self.assertEqual(table.item(CHAIR, 2).text(), "50, 25", text)
        self.lods.remove_levels.assert_not_called()

    def test_highlighting_rows_selects_their_groups(self):
        table = self.manage()
        table.selectRow(CHAIR)
        self.tk.CoreUtils.select.assert_called_with(["|chair"])
        table.selectRow(SEAT)  # no node of its own: its levels
        self.tk.CoreUtils.select.assert_called_with(["|seat_LOD0", "|seat_LOD1"])

    def test_a_refill_keeps_the_highlight_and_selects_nothing(self):
        table = self.manage()
        table.selectRow(CHAIR)
        self.tk.CoreUtils.select.reset_mock()
        self.slots.refresh()
        self.assertEqual({index.row() for index in table.selectedIndexes()}, {CHAIR})
        self.tk.CoreUtils.select.assert_not_called()

    def test_a_sorted_table_still_acts_on_the_row_it_shows(self):
        table = self.manage()
        # A header click. Ascending, because Qt sorts text by the system's collation: "LOD_Group_1"
        # falls before "chair" in C order (Linux CI) and after "lamp" in a case-blind one (Windows),
        # and only the ascending order moves "chair" off its row under both.
        table.sortItems(0, self.Qt.AscendingOrder)
        shown = [table.item(r, 0).text() for r in range(4)]
        self.assertNotEqual(shown.index("chair"), CHAIR, shown)
        table.item(shown.index("chair"), 2).setText("70, 10")
        self.lods.set_heights.assert_called_once_with("|chair", [0.7, 0.1, 0.0])

    def test_conform_turns_the_highlighted_container_groups(self):
        table = self.manage()
        table.selectAll()
        self.slots.conform_selected()
        self.lods.conform.assert_called_once_with(["|LOD_Group_1"])
        self.lods.conform.reset_mock()
        table.clearSelection()
        table.selectRow(CHAIR)
        self.slots.conform_selected()
        self.lods.conform.assert_not_called()
        self.assertIn("container group", self.ui.footer.statusText())

    def test_reset_heights_gives_each_highlighted_valid_group_the_default_ladder(self):
        table = self.manage()
        table.selectAll()
        self.slots.reset_heights()
        self.assertEqual(
            self.lods.set_heights.call_args_list,
            [mock.call("|LOD_Group_1", [0.5, 0.0]), mock.call("|chair", [0.5, 0.25, 0.0])],
        )
        self.tk.CoreUtils.undo_chunk.assert_called_once()

    def test_rebuild_levels_remakes_the_highlighted_groups_to_creates_targets(self):
        table = self.manage()
        self.ui.txt000.setText("40%, 10%")
        self.lods.rebuild.return_value = ["|chair", "|lamp"]
        table.selectAll()
        self.slots.rebuild_levels()
        self.lods.rebuild.assert_called_once_with(["|chair", "|lamp"], note=mock.ANY, **self.slots.options())
        self.assertEqual(self.lods.rebuild.call_args.kwargs["targets"], [40.0, 10.0])
        self.assertEqual(self.ui.footer.statusText(), "Rebuilt 2 groups.")

    def test_a_rebuild_that_ended_short_of_the_counts_asked_says_so(self):
        table = self.manage()

        def rebuild(nodes, note=None, **_options):
            note("chair: ends at LOD1 with 635 triangles, not the 200 asked: the mesh reduces no further.")
            return list(nodes)

        self.lods.rebuild.side_effect = rebuild
        table.selectAll()
        with mock.patch.object(self.slots.logger, "warning") as logged:
            self.slots.rebuild_levels()
        self.assertEqual(
            self.ui.footer.statusText(), "Rebuilt 2 groups; 1 ended short of the counts asked: see the log."
        )
        self.assertIn("chair: ends at LOD1", logged.call_args.args[0])

    def test_a_group_a_rebuild_leaves_is_said(self):
        table = self.manage()
        self.lods.rebuild.return_value = ["|chair"]
        table.selectAll()
        self.slots.rebuild_levels()
        self.assertIn("1 of 2", self.ui.footer.statusText())

    def test_a_rebuild_needs_named_levels_and_targets_it_can_read(self):
        table = self.manage()
        table.selectRow(CONTAINERS)
        self.slots.rebuild_levels()
        self.assertIn("named levels", self.ui.footer.statusText())
        table.selectRow(CHAIR)
        self.ui.txt000.setText("10%, 40%")
        self.slots.rebuild_levels()
        said = self.sb.message_box.call_args.args[0]
        self.assertIn("No level rebuilt", said)
        self.assertIn("lower than the last", said)
        self.lods.rebuild.assert_not_called()

    def test_the_menu_offers_what_the_highlighted_rows_can_take(self):
        table = self.manage()
        button = self.QtWidgets.QPushButton
        items = [table.menu.findChild(button, name) for name in ("rebuild_levels", "conform_selected", "reset_heights")]
        for row, offered in ((SEAT, (False, False, False)), (CONTAINERS, (False, True, True)), (CHAIR, (True, False, True))):
            table.selectRow(row)
            self.slots._fit_menu()
            self.assertEqual(tuple(item.isEnabled() for item in items), offered, row)

    def test_a_change_the_host_refuses_is_said_and_the_scene_read_again(self):
        table = self.manage()
        self.lods.set_heights.side_effect = RuntimeError("no such node")
        reads = self.lods.groups.call_count
        table.item(CHAIR, 2).setText("60, 30")
        self.settle()
        self.assertIn("Nothing changed", self.ui.footer.statusText())
        self.assertGreater(self.lods.groups.call_count, reads)

    def test_a_scene_that_cannot_be_read_is_said(self):
        self.lods.groups.side_effect = RuntimeError("boom")
        self.manage()
        self.assertIn("Could not read", self.ui.footer.statusText())


class TestLodGroupsPanelSceneEvents(_LoadedCase):
    def test_the_table_follows_scene_and_undo_events(self):
        jobs = self.tk.ScriptJobManager.instance.return_value
        events = {call.args[0]: call.args[1] for call in jobs.subscribe.call_args_list}
        self.assertEqual(set(events), {"SceneOpened", "NewSceneOpened", "Undo", "Redo"})
        jobs.connect_cleanup.assert_called_once_with(self.ui, owner=self.slots)
        self.manage()
        reads = self.lods.groups.call_count
        events["SceneOpened"]()
        events["SceneOpened"]()  # a host may report one load twice: one read
        self.settle()
        self.assertEqual(self.lods.groups.call_count, reads + 1)

    def test_a_later_show_reads_the_scene_again(self):
        self.manage()
        reads = self.lods.groups.call_count
        self.ui.hide()
        self.ui.show()
        self.settle()
        self.assertGreater(self.lods.groups.call_count, reads)


@unittest.skipUnless(MAYA_AVAILABLE and qt_widgets_available(), "needs a GUI Maya (--in-maya)")
class TestLodGroupsPanelInMaya(unittest.TestCase):
    """The panel over the real ``mtk``: what its buttons, its table and its
    menu do is read back from the scene. Blender's half is
    ``tests/blender/lod_groups_check.py``."""

    @classmethod
    def setUpClass(cls):
        from mayatk.ui_utils.maya_ui_handler import MayaUiHandler
        from qtpy import QtWidgets

        from tentacle.tcl import Tcl

        handler = MayaUiHandler.instance()
        Tcl.register_shared(handler.sb)
        cls.ui = handler.get("lod_groups")
        cls.slots = cls.ui.slots
        cls.app = QtWidgets.QApplication.instance()

    def setUp(self):
        cmds.file(new=True, force=True)
        said = mock.patch.object(self.slots.sb, "message_box")
        self.said = said.start()
        self.addCleanup(said.stop)
        self.addCleanup(self.ui.hide)
        self.addCleanup(_LoadedCase._defaults, self.ui)
        _LoadedCase._defaults(self.ui)
        self.ball = cmds.polySphere(name="ball", subdivisionsAxis=40, subdivisionsHeight=40)[0]
        cmds.select(self.ball, replace=True)

    def settle(self):
        for _ in range(8):
            self.app.processEvents()

    def manage(self):
        self.ui.show()
        self.ui.tabs.set_current_key("manage")
        self.slots.refresh()
        self.settle()
        return self.ui.tbl_groups

    def cells(self):
        table = self.ui.tbl_groups
        return [
            [table.item(r, c).text() for c in range(table.columnCount())] for r in range(table.rowCount())
        ]

    def heights(self, group="ball"):
        return [round(height, 6) for height in mtk.LodUtils.heights(group, 3)]

    def test_the_panel_drives_the_tool_in_this_host(self):
        self.assertIs(self.slots.tk, mtk)
        self.assertFalse(any(getattr(self.ui, name).isHidden() for name in ("chk000", "chk001", "chk002", "txt004", "txt005")))
        options = self.slots.options()
        self.assertEqual(
            (options.pop("targets"), options.pop("unit"), options.pop("deviation")), ([50.0, 25.0], "percent", [2.0])
        )
        self.assertEqual(
            options,
            {
                **PARTS_BY_LEVEL,
                "preserve_borders": True,
                "preserve_hard_edges": False,
                "preserve_uv_borders": False,
            },
        )
        self.assertLessEqual(set(self.slots.options()), set(mtk.LodUtils.GENERATE_OPTIONS))

    def test_create_lods_makes_a_group_the_manage_page_lists(self):
        self.slots.b000()
        self.assertEqual(cmds.objectType("ball"), "lodGroup")
        levels = sorted(child.rsplit("|", 1)[-1] for child in cmds.listRelatives("ball", children=True))
        self.assertEqual(levels, ["ball_LOD0", "ball_LOD1", "ball_LOD2"])
        counts = [cmds.polyEvaluate(f"ball|{level}", triangle=True) for level in levels]
        self.assertEqual(counts, sorted(set(counts), reverse=True))
        self.assertIn("Created", self.said.call_args.args[0])

        self.manage()
        (row,) = self.cells()
        self.assertEqual((row[0], row[1], row[2].replace(" ", ""), row[3]), ("ball", "3", "50,25", "ok"))

    def levels(self, group="ball"):
        return sorted(cmds.listRelatives(group, children=True, fullPath=True))

    def triangles(self, group="ball"):
        return [cmds.polyEvaluate(level, triangle=True) for level in self.levels(group)]

    def test_create_lods_makes_each_level_to_the_triangle_count_typed_for_it(self):
        self.ui.txt000.setText("200, 1000")
        self.slots.b000()
        self.assertEqual(cmds.objectType("ball"), "transform", "counts that do not fall make nothing")
        self.assertIn("lower than the last", self.said.call_args.args[0])
        self.ui.txt000.setText("1000, 200")
        self.slots.b000()
        counts = self.triangles()
        self.assertEqual(len(counts), 3)
        self.assertAlmostEqual(counts[1], 1000, delta=100)
        self.assertAlmostEqual(counts[2], 200, delta=20)

    def test_create_lods_with_no_target_makes_each_level_the_lightest_within_its_max_deviation(self):
        self.ui.txt000.setText("")
        self.ui.txt003.setText("0.5, 2")
        self.slots.b000()
        lod0, lod1, lod2 = self.levels()
        counts = self.triangles()
        self.assertEqual(counts, sorted(set(counts), reverse=True))
        self.assertLessEqual(mtk.Components.get_surface_deviation(lod1, lod0), 0.51)
        self.assertLessEqual(mtk.Components.get_surface_deviation(lod2, lod0), 2.01)
        self.assertIn("Created", self.said.call_args.args[0])

    def test_a_count_that_breaks_the_shape_is_raised_and_said(self):
        self.ui.txt000.setText("400, 8")
        self.slots.b000()
        counts = self.triangles()
        self.assertEqual(len(counts), 3)
        self.assertGreater(counts[2], 8 * 1.2, "eight triangles are no ball")
        self.assertIn("not the 8 asked: fewer strays past 2% of its size", self.said.call_args.args[0])

    def test_a_count_with_no_max_deviation_is_made_as_typed(self):
        self.ui.txt000.setText("400, 8")
        self.ui.txt003.setText("")
        self.slots.b000()
        counts = self.triangles()
        self.assertEqual(len(counts), 3)
        self.assertLessEqual(counts[2], 10, "eight triangles, as typed: nothing holds it to the ball")
        self.assertNotIn("not the 8 asked", self.said.call_args.args[0])

    def test_a_looser_max_deviation_for_a_lower_level_lets_it_stand(self):
        self.ui.txt000.setText("400, 8")
        self.ui.txt003.setText("2, 90")
        self.slots.b000()
        counts = self.triangles()
        self.assertEqual(len(counts), 3)
        self.assertLessEqual(counts[2], 10)
        self.assertNotIn("not the 8 asked", self.said.call_args.args[0])

    def test_rebuild_levels_remakes_the_highlighted_group_as_one_undo_step(self):
        self.slots.b000()
        mtk.LodUtils.set_heights("ball", [0.4, 0.1, 0.0])
        table = self.manage()
        table.selectRow(0)
        self.slots._fit_menu()
        self.assertTrue(table.menu.findChild(self.slots.sb.QtWidgets.QPushButton, "rebuild_levels").isEnabled())
        before = self.triangles()
        self.ui.txt000.setText("30%, 10%")
        self.slots.rebuild_levels()
        self.settle()
        counts = self.triangles()
        self.assertAlmostEqual(counts[1], counts[0] * 0.3, delta=counts[0] * 0.03)
        self.assertAlmostEqual(counts[2], counts[0] * 0.1, delta=counts[0] * 0.01)
        self.assertEqual(self.heights(), [0.4, 0.1, 0.0], "as many levels: the switch heights stay")
        self.assertEqual(self.ui.footer.statusText(), "Rebuilt 1 group.")
        cmds.undo()
        self.assertEqual(self.triangles(), before)

    def test_a_rebuild_to_a_longer_list_adds_a_level_the_table_reads(self):
        self.slots.b000()
        table = self.manage()
        table.selectRow(0)
        self.ui.txt000.setText("40%, 10%, 5%")
        self.slots.rebuild_levels()
        self.settle()
        self.assertEqual(
            [level.rsplit("|", 1)[-1] for level in self.levels()], ["ball_LOD0", "ball_LOD1", "ball_LOD2", "ball_LOD3"]
        )
        (row,) = self.cells()
        self.assertEqual((row[1], row[3]), ("4", "ok"))

    def test_a_value_deleted_from_the_switch_cell_removes_its_level_as_one_undo_step(self):
        self.ui.txt000.setText("50%, 25%, 12%")
        self.slots.b000()
        mtk.LodUtils.set_heights("ball", [0.6, 0.3, 0.1, 0.0])
        table = self.manage()
        before = self.triangles()
        table.item(0, self.slots.SWITCH_COLUMN).setText("60, 10")
        self.settle()
        self.assertEqual([level.rsplit("|", 1)[-1] for level in self.levels()], ["ball_LOD0", "ball_LOD1", "ball_LOD2"])
        self.assertEqual(self.triangles(), [before[0], before[1], before[3]])
        self.assertEqual(self.heights(), [0.6, 0.1, 0.0])
        (row,) = self.cells()
        self.assertEqual((row[1], row[2].replace(" ", ""), row[3]), ("3", "60,10", "ok"))
        self.assertEqual(self.ui.footer.statusText(), "ball: LOD2 removed.")
        cmds.undo()
        self.assertEqual(self.triangles(), before)

    def test_an_edited_level_count_removes_the_lowest_levels_or_adds_below_them(self):
        self.slots.b000()
        mtk.LodUtils.set_heights("ball", [0.4, 0.1, 0.0])
        table = self.manage()
        before = self.triangles()
        table.item(0, self.slots.LEVELS_COLUMN).setText("4")
        self.settle()
        counts = self.triangles()
        self.assertEqual(len(counts), 4)
        self.assertEqual(counts[:3], before, "the levels there are kept")
        self.assertAlmostEqual(counts[3], before[2] / 2, delta=before[2] * 0.06)
        self.assertEqual([round(h, 6) for h in mtk.LodUtils.heights("ball", 4)], [0.4, 0.1, 0.05, 0.0])
        self.assertEqual(self.ui.footer.statusText(), "ball: 1 level added.")
        self.assertEqual(self.cells()[0][1], "4")
        table.item(0, self.slots.LEVELS_COLUMN).setText("2")
        self.settle()
        self.assertEqual(self.triangles(), before[:2])
        self.assertEqual([round(h, 6) for h in mtk.LodUtils.heights("ball", 2)], [0.4, 0.0])
        self.assertEqual(self.ui.footer.statusText(), "ball: LOD2, LOD3 removed.")

    def test_an_edited_switch_cell_sets_the_heights_as_one_undo_step(self):
        self.slots.b000()
        table = self.manage()
        self.assertEqual(self.heights(), [0.5, 0.25, 0.0])
        table.item(0, self.slots.SWITCH_COLUMN).setText("40, 10")
        self.settle()
        self.assertEqual(self.heights(), [0.4, 0.1, 0.0])
        self.assertEqual(self.cells()[0][2].replace(" ", ""), "40,10")
        cmds.undo()
        self.assertEqual(self.heights(), [0.5, 0.25, 0.0])

    def test_numbers_that_do_not_fall_are_refused(self):
        self.slots.b000()
        table = self.manage()
        table.item(0, self.slots.SWITCH_COLUMN).setText("10, 40")
        self.settle()
        self.assertEqual(self.heights(), [0.5, 0.25, 0.0])
        self.assertEqual(self.cells()[0][2].replace(" ", ""), "50,25")

    def test_highlighting_a_row_selects_its_group(self):
        self.slots.b000()
        table = self.manage()
        cmds.select(clear=True)
        table.clearSelection()
        table.selectRow(0)
        self.settle()
        self.assertEqual(cmds.ls(selection=True), ["ball"])

    def test_reset_heights_returns_the_highlighted_group_to_the_default_ladder(self):
        self.slots.b000()
        mtk.LodUtils.set_heights("ball", [0.4, 0.1, 0.0])
        table = self.manage()
        table.selectRow(0)
        self.slots.reset_heights()
        self.settle()
        self.assertEqual(self.heights(), [0.5, 0.25, 0.0])

    def test_group_selected_as_levels_reduces_nothing(self):
        cmds.delete(self.ball)
        made = [
            cmds.polySphere(name=name, subdivisionsAxis=detail, subdivisionsHeight=detail)[0]
            for name, detail in (("crate_high", 32), ("crate_mid", 16), ("crate_low", 8))
        ]
        before = [cmds.polyEvaluate(mesh, triangle=True) for mesh in made]
        cmds.select(made, replace=True)
        self.slots.b001()
        (row,) = mtk.LodUtils.groups()
        self.assertEqual([cmds.polyEvaluate(node, triangle=True) for node in row["nodes"]], before)
        self.assertEqual(row["issues"], [])
        self.assertIn("Grouped", self.said.call_args.args[0])

    def test_conform_turns_another_tools_containers_into_named_levels(self):
        cmds.delete(self.ball)
        group = cmds.createNode("lodGroup", name="LOD_Group_1")
        for index, segments in enumerate((24, 8)):
            container = cmds.createNode("transform", name=f"LOD_{index}", parent=group)
            cmds.parent(cmds.polyTorus(name="wheel", sx=segments, sy=segments)[0], container)
        table = self.manage()
        self.assertEqual(self.cells()[0][3], "note")
        table.selectRow(0)
        self.slots.conform_selected()
        self.settle()
        self.assertEqual(
            sorted(child.rsplit("|", 1)[-1] for child in cmds.listRelatives(group, children=True)),
            ["wheel_LOD0", "wheel_LOD1"],
        )


if __name__ == "__main__":
    unittest.main()
