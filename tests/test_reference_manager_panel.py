#!/usr/bin/python
# coding=utf-8
"""The Reference Manager panel's one Slots class, shared by both hosts.

It reaches its host only through ``self.tk``: the controller composes the host
toolkit's ``ReferenceManager`` engine, so a fake toolkit (with a fake engine whose
host facts are Maya's or Blender's) stands in for ``mtk`` / ``btk`` here and records
what the panel asks of it -- plain unittest, no DCC, no Qt widgets (a small table
fake stands in for uitk's ``TableWidget``). In Maya, the same class drives the real
``mtk`` (``TestReferenceManagerPanelInMaya``).

The panel-level suites of mayatk's and blendertk's ``test_reference_manager.py``
moved here with the panel: the listing and its filters, selection as the reference
set, the row toggles, the unsaved-changes prompt, the Naming conventions, the delete
prompt, the workspace history, the conversion prompts and progress, unlink and
un-reference. The engines' own behavior stays in those library tests.
"""

import contextlib
import html
import inspect
import json
import os
import re
import shutil
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import pythontk as ptk

from _host import MAYA_AVAILABLE, maya_module, qt_widgets_available
from tentacle.slots._slots import Slots
from tentacle.slots.tools import reference_manager as panel_module
from tentacle.slots.tools._reference_manager.scene_files import SceneFiles
from tentacle.slots.tools.reference_manager import ReferenceManagerSlots


# ----------------------------------------------------------------------------- fakes
class _Qt:
    UserRole = 256
    ItemIsSelectable = 1
    ItemIsEditable = 2
    ItemIsEnabled = 32


class _Item:
    """Enough ``QTableWidgetItem``."""

    def __init__(self, text=""):
        self._text = text
        self._data = {}
        self._flags = _Qt.ItemIsSelectable | _Qt.ItemIsEnabled
        self._selected = False
        self.tooltip = ""
        self._row = self._col = 0

    def text(self):
        return self._text

    def setText(self, text):
        self._text = text

    def data(self, role):
        return self._data.get(role)

    def setData(self, role, value):
        self._data[role] = value

    def flags(self):
        return self._flags

    def setFlags(self, flags):
        self._flags = flags

    def setSelected(self, state):
        self._selected = bool(state)

    def isSelected(self):
        return self._selected

    def setToolTip(self, text):
        self.tooltip = text

    def row(self):
        return self._row

    def column(self):
        return self._col


class _Index:
    def __init__(self, row, col):
        self._row, self._col = row, col

    def row(self):
        return self._row

    def column(self):
        return self._col

    def isValid(self):
        return self._row >= 0


class _Actions:
    def __init__(self):
        self.states = {}
        self.columns = {}

    def set(self, row, col, state):
        self.states[(row, col)] = state

    def add(self, col, states):
        self.columns[col] = states


class _Table:
    """Enough uitk ``TableWidget`` for the controller: items by (row, col), the
    action-icon states, row visibility and selection."""

    ACTION_COLOR_MAP = {"current": ("#6898b8",)}

    def __init__(self):
        self._items = {}
        self._rows = 0
        self.actions = _Actions()
        self.hidden_rows = set()
        self.formatted = []
        self.blocked = False
        self.has_menu = False
        self.menu = SimpleNamespace(btn_open_scene=mock.MagicMock())
        self.edited = []
        self.current = None
        self.sorting = True

    def setRowCount(self, n):
        self._rows = n
        self._items = {k: v for k, v in self._items.items() if k[0] < n}
        self.hidden_rows = {r for r in self.hidden_rows if r < n}

    def rowCount(self):
        return self._rows

    def item(self, row, col):
        return self._items.get((row, col))

    def setItem(self, row, col, item):
        item._row, item._col = row, col
        self._items[(row, col)] = item

    def setUpdatesEnabled(self, state):
        pass

    def isSortingEnabled(self):
        return self.sorting

    def setSortingEnabled(self, state):
        self.sorting = state

    def apply_formatting(self):
        pass

    def format_item(self, item, key=None, italic=False):
        self.formatted.append((item.text(), key, italic))

    def setRowHidden(self, row, hidden):
        (self.hidden_rows.add if hidden else self.hidden_rows.discard)(row)

    def isRowHidden(self, row):
        return row in self.hidden_rows

    def blockSignals(self, state):
        old, self.blocked = self.blocked, state
        return old

    def clearSelection(self):
        for item in self._items.values():
            item.setSelected(False)

    def selectedIndexes(self):
        return [
            _Index(r, c) for (r, c), item in self._items.items() if item.isSelected()
        ]

    def indexAt(self, pos):
        return _Index(pos, 0)

    def editItem(self, item):
        self.edited.append(item)

    def currentItem(self):
        return self.current


class _Combo:
    """Enough uitk ``ComboBox`` for the workspace combo (items are (text, data))."""

    def __init__(self):
        self.items = []
        self.index = -1

    def add(self, items):
        self.items.extend(items)
        if self.items and self.index == -1:
            self.index = 0

    def clear(self):
        self.items, self.index = [], -1

    def count(self):
        return len(self.items)

    def currentIndex(self):
        return self.index

    def setCurrentIndex(self, i):
        if 0 <= i < len(self.items):
            self.index = i

    def itemText(self, i):
        return self.items[i][0] if 0 <= i < len(self.items) else ""

    def itemData(self, i):
        return self.items[i][1] if 0 <= i < len(self.items) else None

    def blockSignals(self, state):
        return False


class _Field:
    def __init__(self, text=""):
        self._text = text

    def text(self):
        return self._text

    def setText(self, text):
        self._text = text


class _Switches:
    """A field's option box, as far as its named on/off buttons."""

    def __init__(self, **switches):
        self._switches = {k: SimpleNamespace(is_on=v) for k, v in switches.items()}

    def find_option(self, option_type, name=None):
        return self._switches.get(name)


class _Check:
    def __init__(self, checked=False):
        self.checked = checked

    def isChecked(self):
        return self.checked


class _Footer:
    """The footer's messages: ``text`` the last one (its markup taken out), its level;
    ``detail`` what hovering it adds."""

    def __init__(self):
        self.text = self.html = self.detail = None

    def setStatusText(self, text, level=None, detail=None):
        self.html, self.detail = text, detail
        plain = html.unescape(re.sub(r"<[^>]*>", "", text)).replace("\xa0", " ")
        self.text = (plain, level)

    setText = setStatusText

    def add_slot_buttons(self, buttons):
        """The buttons are built on a real one (``TestFooterLoaded``)."""


class _Settings(dict):
    def value(self, key, default=None):
        return self.get(key, default)

    def setValue(self, key, value):
        self[key] = value


class _Ref:
    """A reference as the engine answers it."""

    def __init__(self, path, namespace=None):
        self.path = path
        self.namespace = namespace or os.path.splitext(os.path.basename(path))[0]
        self.label = self.namespace


#: The host facts mayatk's engine declares; blendertk's override below.
MAYA_FACTS = dict(
    NATIVE_EXTENSIONS=(".ma", ".mb", ".fbx", *ptk.USD_EXTENSIONS),
    FOREIGN_EXTENSIONS=(".blend",),
    IMPORT_EXTENSIONS=(".blend", *ptk.USD_EXTENSIONS),
    INCLUDE_DEFAULTS=(".ma", ".mb"),
    SCENE_SAVE_EXTENSION=".ma",
    NAMESPACE_MODES=("remove", "keep", "root"),
    RIG_MODES=("rig", "bake"),
    PRESET_DIR="mayatk/reference_manager",
)
BLENDER_FACTS = dict(
    NATIVE_EXTENSIONS=(".blend",),
    FOREIGN_EXTENSIONS=(".ma", ".mb", ".fbx", *ptk.USD_EXTENSIONS),
    IMPORT_EXTENSIONS=(".ma", ".mb", ".fbx", *ptk.USD_EXTENSIONS),
    INCLUDE_DEFAULTS=(".blend",),
    SCENE_SAVE_EXTENSION=".blend",
    NAMESPACE_MODES=("remove",),
    RIG_MODES=("rig", "bake", "raw"),
    PRESET_DIR="blendertk/reference_manager",
)


def _norm(path):
    return os.path.normcase(os.path.normpath(path)) if path else ""


def _engine(facts=MAYA_FACTS, refs=(), current="", bakes=None):
    """A fake engine: *refs* are the scene's references, *current* the open scene,
    *bakes* ``{bake path: source}`` (a bake-backed reference's row is its source)."""
    engine = mock.MagicMock()
    for name, value in facts.items():
        setattr(engine, name, value)
    bakes = {_norm(k): v for k, v in (bakes or {}).items()}
    engine.current_references = list(refs)
    engine.bake_source.side_effect = lambda p: bakes.get(_norm(p))
    engine.row_key.side_effect = lambda p: _norm(bakes.get(_norm(p)) or p)
    engine.is_foreign.side_effect = lambda p: (
        bool(p) and os.path.splitext(p)[1].lower() in engine.FOREIGN_EXTENSIONS
    )
    engine.needs_conversion.side_effect = engine.is_foreign.side_effect
    engine.current_scene.return_value = current
    engine.is_current.side_effect = lambda p, current=None: (
        bool(engine.current_scene()) and _norm(p) == _norm(engine.current_scene())
    )
    engine.scene_modified.return_value = False
    engine.get_reference_display_mode.return_value = "off"
    engine.set_reference_display_mode.return_value = True
    engine.add_reference.return_value = True
    engine.remove_references.return_value = []
    engine.scene_has_complex_animation.return_value = False
    engine.workspace_files = {}
    engine.recursive_search = True
    engine.ignore_empty_workspaces = True
    engine.find_foreign_scenes.return_value = []
    engine.find_available_workspaces.return_value = []
    engine.current_working_dir = ""
    engine.current_workspace = ""
    return engine


def _header_menu(case="None", suffix="", structure="{scenes}", **checks):
    menu = SimpleNamespace(
        cmb_case_style=SimpleNamespace(currentText=lambda: case),
        txt_suffix=_Field(suffix),
        txt_subfolder_structure=_Field(structure),
    )
    for field, names in (
        (menu.txt_suffix, ("chk_filter_suffix", "chk_hide_suffix")),
        (menu.txt_subfolder_structure, ("chk_filter_folder_structure",)),
    ):
        field.option_box = _Switches(**{n: checks.get(n, False) for n in names})
    menu.chk_hide_extension = _Check(checks.get("chk_hide_extension", False))
    for t in ("ma", "mb", "fbx", "usd", "blend"):
        setattr(
            menu,
            f"chk_include_{t}",
            _Check(checks.get(f"chk_include_{t}", t in ("ma", "mb"))),
        )
    return menu


def _panel(engine=None, tk=None, answers=(), inputs=(), menu=None):
    """A Slots instance over a fake ui and toolkit (or *tk*, handed over before the
    panel is built, as ``Slots.tk`` is). ``sb.boxes`` records each message box;
    *answers* / *inputs* script the dialogs."""
    sb = mock.MagicMock()
    sb.QtCore.Qt = _Qt
    sb.QtWidgets.QTableWidgetItem = _Item
    sb.boxes = []
    replies = iter(answers)
    typed = iter(inputs)

    def _box(text, *buttons):
        sb.boxes.append(text)
        return next(replies, None)

    sb.message_box.side_effect = _box
    sb.input_dialog.side_effect = lambda *a, **k: next(typed, None)
    sb.defer_with_timer.side_effect = lambda fn, ms=0: None
    sb.busy_cursor.side_effect = lambda: contextlib.nullcontext()
    sb.bar = []

    @contextlib.contextmanager
    def _progress(ui=None, total=None, text="", busy=None):
        sb.bar.append(("start", total, text))
        yield lambda value=None, message=None: sb.bar.append((value, message)) or True

    sb.progress.side_effect = _progress
    sb.progress_adapter.side_effect = lambda update: (
        lambda current, total, message: update(current, message)
    )
    if tk is not None:
        sb.tk = tk
    else:
        sb.tk.ReferenceManager.return_value = engine or _engine()
    ui = sb.loaded_ui.reference_manager
    ui.tbl000 = _Table()
    ui.cmb000 = _Combo()
    ui.txt000 = _Field("")
    ui.footer = _Footer()
    sb.tooltip = mock.MagicMock(wraps=ptk.TooltipFormat)  # uitk's, its string half
    ui.btn_unlink_import_all = None  # the footer's: built on a real one (TestFooterLoaded)
    ui.settings = _Settings()
    ui.header.menu = menu if menu is not None else _header_menu()
    ui.txt001.option_box.menu = SimpleNamespace(
        chk_ignore_case=_Check(True),
        cmb_filter_target=SimpleNamespace(currentText=lambda: "Filter: All"),
    )
    slots = ReferenceManagerSlots(sb)
    return slots, sb


def _list(slots, files, workspace="C:/proj", notes=None):
    """Browse *workspace* holding *files* and list them (a real engine's scan cache
    is seeded, a fake's answered; the folders of a fake need not exist)."""
    c = slots.controller
    c.ui.cmb000.items = [(os.path.basename(workspace), workspace)]
    c.ui.cmb000.index = 0
    cache = {workspace: list(files)}
    real = not isinstance(c.engine, mock.Mock)
    if real:
        c.engine._workspace_files = cache
    else:
        c.engine.workspace_files = cache
    notes = notes or {}
    isdir = (
        contextlib.nullcontext()
        if real
        else mock.patch.object(os.path, "isdir", return_value=True)
    )
    with mock.patch.object(type(c), "note", lambda self, p: notes.get(p, "")), isdir:
        c.refresh_file_list()
    return c.ui.tbl000


def _row(table, name):
    for (r, col), item in table._items.items():
        if col == 0 and os.path.basename(item.data(_Qt.UserRole) or "") == name:
            return r, item
    raise AssertionError(f"no row for {name}")


class _PanelCase(unittest.TestCase):
    def setUp(self):
        migrated = Slots._legacy_repeat_last_migrated
        Slots._legacy_repeat_last_migrated = True  # no migration under test
        self.addCleanup(setattr, Slots, "_legacy_repeat_last_migrated", migrated)


# ----------------------------------------------------------------------------- tests
class TestComposition(_PanelCase):
    def test_the_engine_is_composed_with_the_panels_collaborators(self):
        slots, sb = _panel()
        c = slots.controller
        sb.tk.ReferenceManager.assert_called_once_with(
            progress=c.files.conversion_progress,
            bake_for_reference=c.files.bake_foreign_path,
            report=c.report,
        )
        self.assertIs(c.engine, sb.tk.ReferenceManager.return_value)

    def test_a_scene_opened_anywhere_relists(self):
        slots, sb = _panel()
        mgr = sb.tk.ScriptJobManager.instance.return_value
        event, callback = mgr.subscribe.call_args.args
        self.assertEqual(event, "SceneOpened")
        self.assertIs(mgr.subscribe.call_args.kwargs["owner"], slots)
        mgr.connect_cleanup.assert_called_once_with(slots.ui, owner=slots)
        callback()
        sb.defer_with_timer.assert_any_call(slots.controller.refresh_file_list, ms=0)

    def test_the_engines_report_is_escaped(self):
        slots, sb = _panel()
        slots.controller.report("Can't read </World>\nUnlink and Import it instead.")
        self.assertEqual(
            sb.boxes[-1], "Can't read &lt;/World&gt;<br>Unlink and Import it instead."
        )

    def test_the_module_imports_no_host(self):
        source = inspect.getsource(panel_module)
        for host in ("mayatk", "blendertk", "maya.", "bpy"):
            self.assertNotIn(f"import {host}", source)


class TestListing(_PanelCase):
    def test_rows_carry_their_path_label_and_full_name(self):
        slots, _ = _panel()
        table = _list(slots, ["C:/proj/scenes/hero_v01.ma", "C:/proj/scenes/set.mb"])
        self.assertEqual(table.rowCount(), 2)
        _r, item = _row(table, "hero_v01.ma")
        self.assertEqual(item.text(), "hero_v01.ma")
        self.assertEqual(item.tooltip, "hero_v01.ma")
        self.assertTrue(item.flags() & _Qt.ItemIsEditable)
        self.assertTrue(item.flags() & _Qt.ItemIsSelectable)

    def test_include_types_filter_the_cached_scan(self):
        slots, _ = _panel()
        table = _list(slots, ["C:/proj/a.ma", "C:/proj/b.fbx", "C:/proj/c.usda"])
        self.assertEqual(table.rowCount(), 1, "only the host's defaults list")
        slots.ui.header.menu.chk_include_usd.checked = True
        table = _list(slots, ["C:/proj/a.ma", "C:/proj/b.fbx", "C:/proj/c.usda"])
        self.assertEqual(table.rowCount(), 2, "usd lists every USD spelling")

    def test_without_a_menu_the_engines_defaults_list(self):
        slots, _ = _panel()
        slots.ui.header = None
        self.assertEqual(
            slots.controller.included_extensions(), set(MAYA_FACTS["INCLUDE_DEFAULTS"])
        )

    def test_a_foreign_row_toggles_like_a_native_row_but_is_never_selected(self):
        engine = _engine(
            refs=[_Ref("C:/proj/cache/bridge/abc.ma", "room")],
            bakes={"C:/proj/cache/bridge/abc.ma": "C:/proj/scenes/room.blend"},
        )
        engine.find_foreign_scenes.return_value = ["C:/proj/scenes/room.blend"]
        slots, _ = _panel(engine)
        slots.ui.header.menu.chk_include_blend.checked = True
        table = _list(slots, ["C:/proj/scenes/hero.ma"])
        row, item = _row(table, "room.blend")
        self.assertEqual(table.actions.states[(row, 1)], "referenced")
        self.assertFalse(item.flags() & _Qt.ItemIsSelectable)
        self.assertFalse(item.flags() & _Qt.ItemIsEditable)
        self.assertFalse(item.isSelected(), "a foreign row stays out of the selection")

    def test_a_referenced_bake_is_listed_by_its_source_row_not_as_external(self):
        engine = _engine(
            refs=[_Ref("C:/proj/cache/bridge/abc.ma", "shots")],
            bakes={"C:/proj/cache/bridge/abc.ma": "C:/proj/scenes/shots.fbx"},
        )
        slots, _ = _panel(engine)
        slots.ui.header.menu.chk_include_fbx.checked = True
        table = _list(slots, ["C:/proj/scenes/shots.fbx"])
        self.assertEqual(table.rowCount(), 1)
        row, item = _row(table, "shots.fbx")
        self.assertEqual(item.text(), "shots.fbx")
        self.assertEqual(table.actions.states[(row, 1)], "referenced")
        self.assertTrue(
            item.isSelected(), "the selection shows the row the bake stands for"
        )

    def test_an_external_reference_is_listed_first_and_tagged(self):
        slots, _ = _panel(_engine(refs=[_Ref("D:/elsewhere/prop.ma")]))
        table = _list(slots, ["C:/proj/scenes/hero.ma"])
        self.assertEqual(table.item(0, 0).text(), "prop.ma (External)")

    def test_the_current_scene_is_marked_and_cannot_be_selected(self):
        slots, _ = _panel(_engine(current="C:/proj/scenes/hero.ma"))
        table = _list(slots, ["C:/proj/scenes/hero.ma"])
        row, item = _row(table, "hero.ma")
        self.assertFalse(item.flags() & _Qt.ItemIsSelectable)
        self.assertEqual(table.actions.states[(row, 2)], "current")
        self.assertIn(("hero.ma", "current", True), table.formatted)

    def test_a_reused_foreign_item_becomes_editable_for_a_native_row(self):
        slots, _ = _panel()
        slots.ui.header.menu.chk_include_blend.checked = True
        _list(slots, ["C:/proj/a.blend"])
        table = _list(slots, ["C:/proj/b.ma"])
        self.assertTrue(table.item(0, 0).flags() & _Qt.ItemIsEditable)
        self.assertEqual(
            table.item(0, 0).tooltip, "b.ma", "the tooltip follows the reuse"
        )

    def test_the_text_filter_reads_names_and_notes(self):
        slots, _ = _panel()
        files = ["C:/proj/hero_ACTION.ma", "C:/proj/set.ma", "C:/proj/other.ma"]
        notes = {"C:/proj/set.ma": "Layout, Speedrun"}
        slots.controller.filter_text = "*ACTION*, Speedrun"
        table = _list(slots, files, notes=notes)
        visible = {
            os.path.basename(table.item(r, 0).data(_Qt.UserRole))
            for r in range(table.rowCount())
            if not table.isRowHidden(r)
        }
        self.assertEqual(visible, {"hero_ACTION.ma", "set.ma"})
        slots.controller.filter_text = ""
        table = _list(slots, files, notes=notes)
        self.assertEqual(table.hidden_rows, set())
        self.assertIn("3 files, 0 referenced", slots.ui.footer.text[0])

    def test_files_only_ignores_the_notes(self):
        slots, _ = _panel()
        slots.ui.txt001.option_box.menu.cmb_filter_target = SimpleNamespace(
            currentText=lambda: "Filter: Files"
        )
        slots.controller.filter_text = "Speedrun"
        table = _list(slots, ["C:/proj/set.ma"], notes={"C:/proj/set.ma": "Speedrun"})
        self.assertEqual(table.hidden_rows, {0})
        self.assertIn("0 files, 0 referenced, 1 hidden", slots.ui.footer.text[0])

    def test_a_refresh_follows_the_bakes_before_it_lists(self):
        engine = _engine()
        order = []
        engine.follow_bake_sources.side_effect = lambda: order.append("follow") or []
        type(engine).workspace_files = mock.PropertyMock(
            side_effect=lambda: order.append("list") or {}
        )
        slots, _ = _panel(engine)
        slots.ui.cmb000.items = [("proj", "C:/proj")]
        slots.ui.cmb000.index = 0
        with mock.patch.object(os.path, "isdir", return_value=True):
            slots.controller.refresh_file_list()
        self.assertEqual(order[:2], ["follow", "list"])


class TestNotes(_PanelCase):
    def test_notes_kept_in_the_panels_settings_move_into_the_project_store(self):
        slots, _ = _panel()
        slots.ui.settings["reference_notes"] = {"C:/proj/a.ma": "lighting"}
        with mock.patch.object(ptk.SceneNotes, "import_notes", return_value={}) as imp:
            slots.controller.migrate_settings_notes()
        imp.assert_called_once_with({"C:/proj/a.ma": "lighting"})
        self.assertEqual(slots.ui.settings["reference_notes"], {})

    def test_a_note_edit_is_saved_by_its_rows_path(self):
        slots, _ = _panel()
        item = _Item("  lighting pass ")
        item._col = 4
        item.setData(_Qt.UserRole, "C:/proj/a.ma")
        with mock.patch.object(ptk.SceneNotes, "set") as set_note:
            slots.controller.item_changed(item)
        set_note.assert_called_once_with("C:/proj/a.ma", "lighting pass")

    def test_a_store_that_cannot_be_written_is_said(self):
        slots, _ = _panel()
        with (
            mock.patch.object(
                ptk.SceneNotes, "set", side_effect=PermissionError(13, "denied")
            ),
            mock.patch.object(
                ptk.SceneNotes, "store_path", return_value="C:/proj/x.json"
            ),
        ):
            slots.controller.set_note("C:/proj/a.ma", "x")
        self.assertIn("read-only", slots.ui.footer.text[0])


class TestSelectionIsTheReferenceSet(_PanelCase):
    def test_selecting_references_and_deselecting_removes(self):
        engine = _engine(refs=[_Ref("C:/proj/b.ma", "b")])
        slots, _ = _panel(engine)
        table = _list(slots, ["C:/proj/a.ma", "C:/proj/b.ma"])
        _ra, a = _row(table, "a.ma")
        _rb, b = _row(table, "b.ma")
        a.setSelected(True)
        b.setSelected(False)
        slots.controller.handle_item_selection()
        engine.add_reference.assert_called_once_with("a.ma", "C:/proj/a.ma")
        engine.remove_references.assert_called_once_with(["b"])

    def test_a_reference_no_row_lists_survives_a_click(self):
        """An FBX the Include Types hide is in the scan but no row: a click on an
        unrelated row never un-references it."""
        engine = _engine(refs=[_Ref("C:/proj/prop.fbx", "prop")])
        slots, _ = _panel(engine)
        table = _list(slots, ["C:/proj/a.ma", "C:/proj/prop.fbx"])
        self.assertEqual(table.rowCount(), 1)
        _ra, a = _row(table, "a.ma")
        a.setSelected(True)
        slots.controller.handle_item_selection()
        engine.remove_references.assert_not_called()

    def test_a_failed_reference_is_deselected(self):
        engine = _engine()
        engine.add_reference.return_value = False
        slots, _ = _panel(engine)
        table = _list(slots, ["C:/proj/a.ma"])
        _r, a = _row(table, "a.ma")
        a.setSelected(True)
        slots.controller.handle_item_selection()
        self.assertFalse(a.isSelected())

    def test_a_link_error_is_shown(self):
        engine = _engine()
        engine.add_reference.side_effect = RuntimeError("bad <file>")
        slots, sb = _panel(engine)
        table = _list(slots, ["C:/proj/a.ma"])
        _r, a = _row(table, "a.ma")
        a.setSelected(True)
        slots.controller.handle_item_selection()
        self.assertIn("bad &lt;file&gt;", sb.boxes[-1])


class TestRowToggles(_PanelCase):
    def test_a_referenced_rows_icon_removes_every_reference_it_stands_for(self):
        engine = _engine(refs=[_Ref("C:/proj/a.ma", "a"), _Ref("C:/proj/a.ma", "a1")])
        slots, _ = _panel(engine)
        table = _list(slots, ["C:/proj/a.ma"])
        row, item = _row(table, "a.ma")
        slots.controller.references.toggle_reference_at_row(row)
        engine.remove_references.assert_called_once_with(["a", "a1"])
        self.assertFalse(item.isSelected())

    def test_referencing_the_open_scene_closes_it_and_sticks_in_one_click(self):
        engine = _engine(current="C:/proj/a.ma")
        engine.new_scene.side_effect = lambda: (
            engine.current_scene.configure_mock(return_value="") or True
        )
        slots, _ = _panel(engine)
        table = _list(slots, ["C:/proj/a.ma"])
        row, _item = _row(table, "a.ma")
        slots.controller.references.toggle_reference_at_row(row)
        engine.new_scene.assert_called_once_with()
        engine.add_reference.assert_called_once_with("a.ma", "C:/proj/a.ma")

    def test_unsaved_work_declined_keeps_the_open_scene(self):
        engine = _engine(current="C:/proj/a.ma")
        engine.scene_modified.return_value = True
        slots, _ = _panel(engine, answers=("Cancel",))
        table = _list(slots, ["C:/proj/a.ma"])
        row, _item = _row(table, "a.ma")
        slots.controller.references.toggle_reference_at_row(row)
        engine.new_scene.assert_not_called()
        engine.add_reference.assert_not_called()

    def test_a_foreign_row_references_its_bake_under_the_sources_stem(self):
        engine = _engine()
        engine.bake_project_root.return_value = "C:/proj"
        engine.bake_scene.return_value = "C:/proj/cache/bridge/abc.ma"
        engine.find_foreign_scenes.return_value = ["C:/proj/scenes/room.blend"]
        slots, sb = _panel(engine)
        slots.ui.header.menu.chk_include_blend.checked = True
        table = _list(slots, [])
        row, _item = _row(table, "room.blend")
        slots.controller.references.toggle_reference_at_row(row)
        kwargs = engine.bake_scene.call_args.kwargs
        self.assertEqual(kwargs["project"], "C:/proj")
        self.assertNotIn("rig_mode", kwargs)  # nothing was asked: the engine's own way
        engine.add_reference.assert_called_once_with(
            "room", "C:/proj/cache/bridge/abc.ma"
        )

    def test_the_display_icon_cycles_the_rows_references(self):
        engine = _engine(refs=[_Ref("C:/proj/a.ma")])
        slots, _ = _panel(engine)
        table = _list(slots, ["C:/proj/a.ma"])
        row, _item = _row(table, "a.ma")
        slots.controller.references.cycle_display_mode_at_row(row)
        engine.set_reference_display_mode.assert_called_once_with(
            engine.current_references[0], "reference"
        )
        self.assertEqual(table.actions.states[(row, 3)], "reference")

    def test_a_display_click_without_a_reference_shows_the_truth(self):
        slots, _ = _panel()
        table = _list(slots, ["C:/proj/a.ma"])
        row, _item = _row(table, "a.ma")
        slots.controller.references.cycle_display_mode_at_row(row)
        self.assertEqual(table.actions.states[(row, 3)], "unavailable")

    def test_the_open_icon_closes_the_open_scene(self):
        engine = _engine(current="C:/proj/a.ma")
        engine.new_scene.return_value = True
        slots, _ = _panel(engine)
        table = _list(slots, ["C:/proj/a.ma"])
        row, _item = _row(table, "a.ma")
        slots.controller.files.open_scene_at_row(row)
        engine.new_scene.assert_called_once_with()
        engine.open_scene.assert_not_called()

    def test_the_open_icon_opens_another_row_guarded(self):
        engine = _engine()
        slots, _ = _panel(engine)
        table = _list(slots, ["C:/proj/b.ma"])
        row, _item = _row(table, "b.ma")
        slots.controller.files.open_scene_at_row(row)
        engine.open_scene.assert_called_once_with("C:/proj/b.ma")

    def test_an_open_error_is_shown_escaped(self):
        engine = _engine()
        engine.open_scene.side_effect = RuntimeError("bad </World>")
        slots, sb = _panel(engine)
        self.assertFalse(slots.controller.files.open_path("C:/proj/R&D.ma"))
        self.assertIn("R&amp;D.ma", sb.boxes[-1])
        self.assertIn("&lt;/World&gt;", sb.boxes[-1])

    def test_a_foreign_open_says_what_it_opened(self):
        engine = _engine()
        engine.open_scene.return_value = True
        slots, _ = _panel(engine)
        slots.controller.files.open_path("C:/proj/room.blend")
        text, level = slots.ui.footer.text
        self.assertIn("room.blend", text)
        self.assertEqual(level, "success")


class TestContextMenu(_PanelCase):
    def test_the_open_action_reads_reopen_on_the_open_scenes_row(self):
        slots, _ = _panel(_engine(current="C:/proj/a.ma"))
        table = _list(slots, ["C:/proj/a.ma", "C:/proj/b.ma"])
        table.has_menu = True
        ra, _a = _row(table, "a.ma")
        rb, _b = _row(table, "b.ma")
        slots.controller.capture_context_row(ra)
        table.menu.btn_open_scene.setText.assert_called_with("Reopen")
        slots.controller.capture_context_row(rb)
        table.menu.btn_open_scene.setText.assert_called_with("Open")

    def test_a_menuless_table_is_left_alone(self):
        slots, _ = _panel()
        table = _list(slots, ["C:/proj/a.ma"])
        table.has_menu = False
        table.menu = None
        slots.controller.capture_context_row(0)  # must not touch table.menu

    def test_empty_space_targets_nothing(self):
        slots, sb = _panel()
        _list(slots, ["C:/proj/a.ma"])
        slots.controller.capture_context_row(-1)
        self.assertIsNone(slots.controller.context_row())
        slots.btn_copy_path()
        self.assertEqual(sb.boxes[-1], "No scene selected.")

    def test_copy_path_puts_the_rows_path_on_the_clipboard(self):
        slots, sb = _panel()
        _list(slots, ["C:/proj/a.ma"])
        slots.controller.capture_context_row(0)
        slots.btn_copy_path()
        sb.QtWidgets.QApplication.clipboard.return_value.setText.assert_called_once_with(
            os.path.normpath("C:/proj/a.ma")
        )


class TestUnsavedChangesPrompt(_PanelCase):
    def _files(self, modified=True, answers=(), saved=True, **kw):
        engine = _engine(**kw)
        engine.scene_modified.return_value = modified
        if isinstance(saved, Exception):
            engine.save_open_scene.side_effect = saved
        else:
            engine.save_open_scene.return_value = saved
        slots, sb = _panel(engine, answers=answers)
        return slots.controller.files, engine, sb

    def test_a_clean_scene_asks_nothing(self):
        files, _engine_, sb = self._files(modified=False)
        self.assertTrue(files.confirm_discard_unsaved())
        self.assertEqual(sb.boxes, [])

    def test_cancel_aborts_and_discard_proceeds(self):
        files, engine, _sb = self._files(answers=("Cancel",))
        self.assertFalse(files.confirm_discard_unsaved())
        files, engine, _sb = self._files(answers=("Discard",))
        self.assertTrue(files.confirm_discard_unsaved())
        engine.save_open_scene.assert_not_called()

    def test_save_flushes_in_place(self):
        files, engine, _sb = self._files(answers=("Save",))
        self.assertTrue(files.confirm_discard_unsaved())
        engine.save_open_scene.assert_called_once_with()

    def test_a_reopen_declined_keeps_the_open_scene(self):
        files, engine, _sb = self._files(answers=("Cancel",), current="C:/proj/a.ma")
        self.assertFalse(files.open_path("C:/proj/a.ma"))
        engine.open_scene.assert_not_called()

    def test_a_failed_save_aborts(self):
        files, _engine_, sb = self._files(answers=("Save",), saved=RuntimeError("disk"))
        self.assertFalse(files.confirm_discard_unsaved())
        self.assertIn("Failed to save the open scene", sb.boxes[-1])

    def test_a_scene_that_cannot_save_in_place_goes_through_save_to_workspace(self):
        files, engine, _sb = self._files(answers=("Save",), saved=None)
        with mock.patch.object(type(files), "save_to_workspace") as save:
            self.assertFalse(files.confirm_discard_unsaved(), "still modified: abort")
        save.assert_called_once_with()


class TestNaming(_PanelCase):
    def setUp(self):
        super().setUp()
        self.root = tempfile.mkdtemp(prefix="tentacle_rm_naming_")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.ws = os.path.join(self.root, "proj")
        os.makedirs(os.path.join(self.ws, "scenes"))

    def _slots(
        self, facts=MAYA_FACTS, current="", suffix="_v01", structure="{scenes}/{name}"
    ):
        slots, sb = _panel(
            _engine(facts, current=current),
            menu=_header_menu("None", suffix, structure),
        )
        slots.ui.cmb000.items = [("proj", self.ws)]
        slots.ui.cmb000.index = 0
        return slots, sb

    def test_the_save_target_is_workspace_structure_and_suffixed_name(self):
        slots, _ = self._slots()
        target = slots.controller.files.resolve_save_target(
            "hero", "None", "_v01", "{scenes}/{name}"
        )
        self.assertEqual(
            target,
            os.path.normpath(os.path.join(self.ws, "scenes", "hero", "hero_v01.ma")),
        )

    def test_blenders_engine_saves_a_blend(self):
        slots, _ = self._slots(facts=BLENDER_FACTS)
        target = slots.controller.files.resolve_save_target("hero", "None", "", "")
        self.assertTrue(target.endswith("hero.blend"))

    def test_an_invalid_workspace_is_refused(self):
        slots, _ = self._slots()
        slots.ui.cmb000.items = [("gone", os.path.join(self.root, "gone"))]
        with self.assertRaises(ValueError):
            slots.controller.files.resolve_save_target("hero", "None", "", "")

    def test_the_default_save_name_drops_every_trailing_suffix_and_keeps_dots(self):
        slots, _ = self._slots(current="C:/x/hero.rig_v01_v01.ma")
        self.assertEqual(
            slots.controller.files.default_save_name("None", "_v01"), "hero.rig"
        )

    def test_save_writes_a_typed_suffix_once(self):
        engine = _engine()
        slots, _ = _panel(
            engine, inputs=("villain_v01",), menu=_header_menu("None", "_v01")
        )
        slots.ui.cmb000.items = [("proj", self.ws)]
        slots.ui.cmb000.index = 0
        slots.controller.files.save_to_workspace()
        path = engine.save_scene.call_args.args[0]
        self.assertEqual(os.path.basename(path), "villain_v01.ma")
        self.assertEqual(os.path.basename(os.path.dirname(path)), "scenes")

    def test_the_scene_typo_reads_as_scenes(self):
        slots, _ = self._slots()
        self.assertEqual(
            slots.controller.files.normalize_structure_pattern(" {scene}/{name} "),
            "{scenes}/{name}",
        )

    def test_the_save_preview_shows_the_exact_path(self):
        slots, sb = self._slots(
            current=os.path.join(self.ws, "scenes", "villain_v01_v01.ma")
        )
        slots.controller.files.save_scene_preview()
        rows = sb.tooltip.fmt.call_args.kwargs["rows"]
        self.assertIn(
            os.path.normpath(
                os.path.join(self.ws, "scenes", "villain", "villain_v01.ma")
            ),
            rows[0][1],
        )

    def test_the_folder_preview_shows_the_folder_save_writes(self):
        """A padded Folder Structure field previewed ``proj\\ scenes/villain ``
        while Save wrote ``proj\\scenes\\villain``: the preview is Save's own
        target now."""
        slots, sb = self._slots(
            current=os.path.join(self.ws, "scenes", "villain_v01.ma"),
            structure=" {scenes}/{name} ",
        )
        slots.controller.files.folder_structure_preview()
        call = sb.tooltip.placeholder_preview.call_args
        self.assertEqual(call.args[0], "{scenes}/{name}")
        self.assertEqual(
            call.kwargs["final"], os.path.normpath(os.path.join(self.ws, "scenes", "villain"))
        )

    def test_the_folder_preview_says_why_save_cannot_write(self):
        slots, sb = self._slots()
        slots.ui.cmb000.items = [("gone", os.path.join(self.root, "gone"))]
        slots.controller.files.folder_structure_preview()
        call = sb.tooltip.placeholder_preview.call_args
        self.assertIsNone(call.kwargs["final"])
        self.assertIn("Current workspace directory is invalid.", call.kwargs["notes"])

    def test_rename_prefills_without_the_suffix_and_moves_the_folder_without_it(self):
        old = os.path.join(self.ws, "scenes", "hero", "hero_v01.ma")
        os.makedirs(os.path.dirname(old))
        open(old, "w").close()
        engine = _engine()
        engine.rename_scene_file.return_value = os.path.join(
            self.ws, "scenes", "villain", "villain_v01.ma"
        )
        slots, sb = _panel(
            engine,
            inputs=("villain_v01",),
            menu=_header_menu("None", "_v01", "{scenes}/{name}"),
        )
        slots.ui.cmb000.items = [("proj", self.ws)]
        slots.ui.cmb000.index = 0
        slots.ui.tbl000.setRowCount(1)
        item = _Item("hero")
        item.setData(_Qt.UserRole, old)
        slots.ui.tbl000.setItem(0, 0, item)
        slots.controller.context_menu_row = 0
        with mock.patch.object(ptk.SceneNotes, "move") as move:
            slots.controller.files.rename_scene()
        self.assertEqual(sb.input_dialog.call_args.args[2], "hero")
        engine.rename_scene_file.assert_called_once_with(
            old, os.path.join(os.path.dirname(old), "villain_v01.ma"), folder="villain"
        )
        move.assert_called_once()

    def test_an_unchanged_answer_renames_nothing(self):
        old = os.path.join(self.ws, "scenes", "hero_v01.ma")
        open(old, "w").close()
        engine = _engine()
        slots, _ = _panel(engine, inputs=("hero",), menu=_header_menu("None", "_v01"))
        slots.ui.tbl000.setRowCount(1)
        item = _Item("hero")
        item.setData(_Qt.UserRole, old)
        slots.ui.tbl000.setItem(0, 0, item)
        slots.controller.context_menu_row = 0
        slots.controller.files.rename_scene()
        engine.rename_scene_file.assert_not_called()

    def test_an_inline_rename_passes_the_typed_stem_less_the_suffix(self):
        old = os.path.join(self.ws, "scenes", "hero", "hero_v01.ma")
        os.makedirs(os.path.dirname(old))
        open(old, "w").close()
        engine = _engine()
        engine.rename_scene_file.return_value = None
        slots, _ = _panel(engine, menu=_header_menu("None", "_v01", "{scenes}/{name}"))
        item = _Item("villain_v01.ma")
        item.setData(_Qt.UserRole, old)
        item.setData(_Qt.UserRole + 2, "hero_v01.ma")
        slots.controller.editing_item = item
        slots.controller.item_changed(item)
        engine.rename_scene_file.assert_called_once_with(
            old, os.path.join(os.path.dirname(old), "villain_v01.ma"), folder="villain"
        )
        self.assertEqual(
            item.text(), "hero_v01.ma", "a refused rename restores the label"
        )

    def test_a_naming_edit_refilters_only_when_a_filter_reads_it(self):
        slots, _ = _panel()
        with mock.patch.object(type(slots.controller), "refresh_file_list") as refresh:
            slots.txt_suffix("_v02")
            refresh.assert_not_called()
            box = slots.ui.header.menu.txt_suffix.option_box
            box.find_option(None, name="chk_hide_suffix").is_on = True
            slots.txt_subfolder_structure("{scenes}/{name}")
            refresh.assert_called_once_with(invalidate=False)

    def test_a_folder_kept_report_reaches_the_user(self):
        slots, sb = _panel()
        slots.controller.report(
            "Renamed the scene, but its folder kept the old name:\nX"
        )
        self.assertIn("kept the old name", sb.boxes[-1])


class TestDelete(_PanelCase):
    def _delete(self, answers, removed, can_trash=True, structure="{scenes}/{name}"):
        engine = _engine()
        engine.remove_scene_file.side_effect = list(removed)
        slots, sb = _panel(
            engine, answers=answers, menu=_header_menu(structure=structure)
        )
        root = tempfile.mkdtemp(prefix="tentacle_rm_delete_")
        self.addCleanup(shutil.rmtree, root, True)
        path = os.path.join(root, "hero_v01.ma")
        open(path, "w").close()
        slots.ui.tbl000.setRowCount(1)
        item = _Item("hero")
        item.setData(_Qt.UserRole, path)
        slots.ui.tbl000.setItem(0, 0, item)
        slots.controller.context_menu_row = 0
        with (
            mock.patch.object(ptk.FileUtils, "can_trash", return_value=can_trash),
            mock.patch.object(ptk.SceneNotes, "remove") as notes,
        ):
            slots.controller.files.delete_scene()
        return engine, sb, notes, path

    def test_no_keeps_the_file(self):
        engine, sb, _notes, _path = self._delete(("No",), [])
        engine.remove_scene_file.assert_not_called()
        self.assertIn("hero_v01.ma", sb.boxes[0])

    def test_yes_trashes_it_and_drops_its_note(self):
        engine, sb, notes, path = self._delete(("Yes",), [True])
        engine.remove_scene_file.assert_called_once_with(
            path, permanent=False, use_folder=True
        )
        self.assertIn(ptk.FileUtils.trash_name(), sb.boxes[0])
        notes.assert_called_once_with(path)

    def test_a_drive_with_no_trash_asks_as_permanent(self):
        engine, sb, _notes, path = self._delete(("Yes",), [True], can_trash=False)
        self.assertIn("permanently", sb.boxes[0])
        engine.remove_scene_file.assert_called_once_with(
            path, permanent=True, use_folder=True
        )

    def test_a_trash_that_refuses_asks_again_before_anything_is_lost(self):
        engine, sb, notes, path = self._delete(("Yes", "No"), [None])
        self.assertEqual(len(sb.boxes), 2)
        self.assertIn("permanently", sb.boxes[1])
        notes.assert_not_called()
        engine, _sb, _notes, path = self._delete(("Yes", "Yes"), [None, True])
        self.assertEqual(engine.remove_scene_file.call_args.kwargs["permanent"], True)

    def test_a_flat_structure_keeps_the_folder(self):
        engine, _sb, _notes, path = self._delete(("Yes",), [True], structure="{scenes}")
        self.assertFalse(engine.remove_scene_file.call_args.kwargs["use_folder"])

    def test_a_failed_delete_is_said(self):
        _engine_, sb, notes, _path = self._delete(("Yes",), [False])
        self.assertIn("Could not delete", sb.boxes[-1])
        notes.assert_not_called()


class TestDeletePrompt(unittest.TestCase):
    """The delete confirmation (the listing and naming rules themselves are
    ``ptk.SceneListing``'s, tested in pythontk's ``test_scene_listing``)."""

    def test_the_delete_prompt_names_and_caps(self):
        trash = ptk.FileUtils.trash_name()
        self.assertIn("hero.ma", SceneFiles.delete_prompt(["C:/p/hero.ma"]))
        self.assertIn(trash, SceneFiles.delete_prompt(["C:/p/hero.ma"]))
        gone = SceneFiles.delete_prompt(["C:/p/a.ma"], ["C:/p/a.ma"])
        self.assertIn("permanently", gone)
        self.assertIn("cannot be undone", gone)
        mixed = SceneFiles.delete_prompt(["C:/p/a.ma", "C:/p/b.ma"], ["C:/p/b.ma"])
        self.assertIn("b.ma (permanently", mixed)
        self.assertNotIn("a.ma (permanently", mixed)
        many = [f"C:/p/{i}.ma" for i in range(SceneFiles.DELETE_PROMPT_MAX_NAMES + 3)]
        self.assertIn("...and 3 more", SceneFiles.delete_prompt(many))


class TestWorkspaces(_PanelCase):
    def test_history_is_per_root_and_capped(self):
        slots, _ = _panel()
        w = slots.controller.workspaces
        w.save_workspace_selection("C:/Root/", "a")
        w.save_workspace_selection("D:/other", "b")
        history = slots.ui.settings["workspace_history"]
        self.assertEqual(history[_norm("C:/Root")], "a")
        for i in range(60):
            w.save_workspace_selection(f"C:/r{i}", "x")
        self.assertEqual(
            len(slots.ui.settings["workspace_history"]), w.WORKSPACE_HISTORY_MAX
        )

    def test_the_combo_prefers_memory_then_history_then_the_first(self):
        engine = _engine()
        engine.find_available_workspaces.return_value = [
            ("a", "C:/r/a"),
            ("b", "C:/r/b"),
        ]
        slots, _ = _panel(engine)
        slots.ui.txt000.setText("C:/r")
        w = slots.controller.workspaces
        with mock.patch.object(os.path, "isdir", return_value=True):
            w.save_workspace_selection("C:/r", "b")
            w.update_workspace_combo()
            self.assertEqual(slots.ui.cmb000.currentIndex(), 1, "history")
            slots.ui.settings.clear()
            w.update_workspace_combo()
            self.assertEqual(slots.ui.cmb000.currentIndex(), 1, "in-memory")
            slots.ui.cmb000.clear()
            w.update_workspace_combo()
            self.assertEqual(slots.ui.cmb000.currentIndex(), 0, "first")

    def test_a_root_with_no_project_to_list_is_no_fault(self):
        """A new project has no scene yet, so nothing is listed: the panel warned of
        it each time it opened. Added: 2026-12-30"""
        slots, _ = _panel(_engine())  # finds none
        slots.ui.txt000.setText("C:/r")
        log = mock.Mock()
        with mock.patch.object(os.path, "isdir", return_value=True), mock.patch.object(
            slots.controller, "logger", log
        ):
            slots.controller.workspaces.update_workspace_combo()
        log.warning.assert_not_called()
        log.info.assert_called_once_with("No workspaces in C:/r")

        engine = _engine()
        engine.find_available_workspaces.return_value = [("a", "C:/r/a")]
        slots, _ = _panel(engine)
        slots.ui.txt000.setText("C:/r")
        engine.current_working_dir = "C:/r/a"
        with mock.patch.object(os.path, "isdir", return_value=True):
            slots.controller.workspaces.update_workspace_combo()
        engine.find_available_workspaces.assert_called_with("C:/r")

    def test_a_trailing_separator_is_no_change(self):
        engine = _engine()
        engine.current_working_dir = os.path.normpath("C:/r")
        slots, _ = _panel(engine)
        w = slots.controller.workspaces
        w._last_dir_valid = True
        with (
            mock.patch.object(os.path, "isdir", return_value=True),
            mock.patch.object(type(w), "update_workspace_combo") as repopulate,
        ):
            w.update_current_dir("C:/r/")
            repopulate.assert_not_called()
            w.update_current_dir("C:/elsewhere")
            repopulate.assert_called_once()

    def test_set_project_commits_the_browsed_workspace(self):
        tk = mock.MagicMock()
        tk.ReferenceManager.return_value = _engine()
        tk.EnvUtils.workspace_root.return_value = "C:/old"
        slots, _ = _panel(tk=tk)
        slots.ui.cmb000.items = [("proj", "C:/proj")]
        slots.ui.cmb000.index = 0
        with mock.patch.object(os.path, "isdir", return_value=True):
            self.assertTrue(slots.controller.workspaces.set_project())
        tk.EnvUtils.set_current_workspace.assert_called_once_with("C:/proj")

    def test_set_project_refuses_an_invalid_workspace(self):
        slots, sb = _panel()
        self.assertFalse(slots.controller.workspaces.set_project())
        self.assertIn("valid workspace", sb.boxes[-1])

    def test_a_new_workspace_is_made_under_the_root(self):
        tk = mock.MagicMock()
        tk.ReferenceManager.return_value = _engine()
        slots, _ = _panel(tk=tk)
        slots.ui.txt000.setText("C:/r")
        slots.sb.input_dialog.side_effect = lambda *a: "shot"
        with mock.patch.object(os.path, "isdir", return_value=True):
            slots.controller.workspaces.new_workspace()
        tk.EnvUtils.create_workspace.assert_called_once_with(
            os.path.join("C:/r", "shot")
        )


class TestForeignConversions(_PanelCase):
    def test_a_scene_is_converted_where_the_bridges_panel_says(self):
        for kept, passed in (("desktop", {"run_on": "desktop"}), ("", {}), ("gone", {})):
            slots, sb = _panel(_engine())
            converter = slots.controller.tk.ForeignSceneBridge.importer.return_value.return_value
            converter.machines.return_value = ["desktop"]
            converter.lacks = (None, None)
            sb.ui_settings.return_value.value.return_value = kept
            options = slots.controller.files.resolve_conversion("C:/proj/mesh.blend")
            self.assertEqual({k: v for k, v in options.items() if k == "run_on"}, passed)
            sb.ui_settings.assert_called_once_with("dcc_bridge")

    def test_a_bake_reports_into_the_footer_and_a_stop_is_no_failure(self):
        engine = _engine()

        def _bake(path, progress=None, project=None, **conv):
            progress(40, 100, "Blender: Writing the FBX")
            raise ptk.OperationCancelled("stop")

        engine.bake_scene.side_effect = _bake
        slots, sb = _panel(engine)
        self.assertIsNone(
            slots.controller.files.bake_foreign_path("C:/proj/mesh.blend")
        )
        self.assertIn((40, "Blender: Writing the FBX"), sb.bar)
        self.assertEqual(sb.bar[0][1], 100)
        self.assertIn("mesh.blend", sb.bar[0][2])
        self.assertEqual(sb.boxes, [], "a stop is not an error box")
        self.assertIn("Stopped converting mesh.blend", slots.ui.footer.text[0])

    def test_a_failed_bake_stays_named_in_the_footer(self):
        """The message box fades in seconds; the footer kept the step that was
        running (a full disk, 2026-12-15: "Maya: Writing the FBX")."""
        for error in (RuntimeError("no space left"), FileNotFoundError("no Maya")):
            with self.subTest(error=type(error).__name__):
                engine = _engine()
                engine.bake_scene.side_effect = error
                slots, sb = _panel(engine)
                self.assertIsNone(
                    slots.controller.files.bake_foreign_path("C:/p/mesh.blend")
                )
                self.assertIn(str(error), sb.boxes[-1])
                text, level = slots.ui.footer.text
                self.assertIn("mesh.blend", text)
                self.assertIn(str(error), text)
                self.assertEqual(level, "error")

    def test_a_finished_bake_returns_its_path(self):
        engine = _engine()
        engine.bake_scene.return_value = "C:/cache/mesh.ma"
        slots, _ = _panel(engine)
        self.assertEqual(
            slots.controller.files.bake_foreign_path("C:/p/mesh.blend"),
            "C:/cache/mesh.ma",
        )

    def test_a_missing_converter_is_named(self):
        engine = _engine()
        engine.bake_scene.side_effect = FileNotFoundError("Blender not found")
        slots, sb = _panel(engine)
        slots.controller.files.bake_foreign_path("C:/p/mesh.blend")
        self.assertIn("Blender not found", sb.boxes[-1])

    def test_the_rig_card_offers_the_engines_modes(self):
        """One card, Convert or Cancel, the rig's choice under it: raw only where
        the engine offers it, and "+ optimize" a bake whose keys are thinned."""
        for facts, answer, expected, offers_raw in (
            (MAYA_FACTS, "rig", {"rig_mode": "rig", "reduce_keys": None}, False),
            (MAYA_FACTS, "bake", {"rig_mode": "bake", "reduce_keys": None}, False),
            (MAYA_FACTS, "bake_optimize", {"rig_mode": "bake", "reduce_keys": "extremes"}, False),
            (MAYA_FACTS, None, None, False),
            (BLENDER_FACTS, "raw", {"rig_mode": "raw", "reduce_keys": None}, True),
        ):
            with self.subTest(facts=facts["PRESET_DIR"], answer=answer):
                engine = _engine(facts)
                engine.scene_has_complex_animation.return_value = True
                slots, sb = _panel(engine)
                sb.choice_dialog.side_effect = lambda *a, **k: answer
                self.assertEqual(
                    slots.controller.files.resolve_rig_mode("C:/p/rig.ma"), expected
                )
                offered = [value for value, _text, _note in sb.choice_dialog.call_args.args[0]]
                self.assertEqual("raw" in offered, offers_raw)
                self.assertEqual(sb.choice_dialog.call_args.kwargs["ok_text"], "Convert")

    def test_the_rig_card_opens_on_the_last_choice(self):
        engine = _engine(BLENDER_FACTS)
        engine.scene_has_complex_animation.return_value = True
        slots, sb = _panel(engine)
        kept = {}
        sb.SettingsManager.return_value.value.side_effect = lambda key, default=None: kept.get(key, default)
        sb.SettingsManager.return_value.setValue.side_effect = kept.__setitem__
        sb.choice_dialog.side_effect = lambda *a, **k: "raw"
        slots.controller.files.resolve_rig_mode("C:/p/rig.ma")
        self.assertEqual(sb.choice_dialog.call_args.kwargs["current"], "rig")
        slots.controller.files.resolve_rig_mode("C:/p/rig.ma")
        self.assertEqual(sb.choice_dialog.call_args.kwargs["current"], "raw")

    def test_no_rig_logic_asks_nothing(self):
        slots, sb = _panel()
        self.assertEqual(
            slots.controller.files.resolve_rig_mode("C:/p/a.blend"), {}
        )
        self.assertEqual(sb.boxes, [])
        sb.choice_dialog.assert_not_called()

    def test_an_unreferenced_usd_row_imports_without_a_question(self):
        engine = _engine()
        engine.import_scene.return_value = ["a"]
        slots, sb = _panel(engine)
        slots.controller.files.import_paths(["C:/p/set.usdc", "C:/p/shot.ma"])
        engine.import_scene.assert_called_once()
        self.assertEqual(engine.import_scene.call_args.args[0], "C:/p/set.usdc")
        self.assertEqual(sb.boxes, [])

    def test_an_import_error_reaches_the_box_as_text(self):
        engine = _engine()
        engine.import_scene.side_effect = RuntimeError("read </World/Crate> & skipped")
        slots, sb = _panel(engine)
        slots.controller.files.import_paths(["C:/p/R&D set.usda"])
        self.assertIn("&lt;/World/Crate&gt;", sb.boxes[-1])
        self.assertIn("R&amp;D set.usda", sb.boxes[-1])


class TestUnlinkAndRemove(_PanelCase):
    def test_the_namespace_action_follows_the_engines_modes(self):
        slots, _ = _panel()
        button = mock.MagicMock()
        slots.controller.references.add_unlink_namespace_action(button)
        states = button.option_box.set_action.call_args.kwargs["states"]
        self.assertEqual(len(states), 3)
        slots, _ = _panel(_engine(BLENDER_FACTS))
        button = mock.MagicMock()
        slots.controller.references.add_unlink_namespace_action(button)
        button.option_box.set_action.assert_not_called()

    def test_the_mode_defaults_to_remove_before_its_button_is_built(self):
        slots, _ = _panel()
        self.assertEqual(slots.controller.references.unlink_namespace_mode(), "remove")

    def test_unlink_all_forwards_the_mode_and_asks_about_scene_data(self):
        engine = _engine(refs=[_Ref("C:/p/a.ma")])
        slots, sb = _panel(engine, answers=("Yes",))
        slots.controller.references.unlink_all()
        engine.import_references.assert_called_once_with(
            namespace_mode="remove",
            scene_data=slots.controller.references.ask_scene_data,
        )
        self.assertIn("removed", sb.boxes[0])

    def test_blender_names_no_namespace_and_declining_imports_nothing(self):
        engine = _engine(BLENDER_FACTS, refs=[_Ref("C:/p/a.blend")])
        slots, sb = _panel(engine, answers=("No",))
        slots.controller.references.unlink_all()
        self.assertNotIn("namespace", sb.boxes[0])
        engine.import_references.assert_not_called()

    def test_scene_data_answers(self):
        for answer, expected in (("Yes", "merge"), ("No", "discard"), ("Cancel", None)):
            slots, _ = _panel(answers=(answer,))
            self.assertEqual(
                slots.controller.references.ask_scene_data(["shots: 2"], "kit"),
                expected,
            )

    def test_the_rows_unlink_makes_its_references_local_or_imports_it(self):
        engine = _engine(refs=[_Ref("C:/p/a.ma", "a")])
        slots, _ = _panel(engine, answers=("Yes",))
        table = _list(slots, ["C:/p/a.ma"], workspace="C:/p")
        slots.controller.context_menu_row = _row(table, "a.ma")[0]
        slots.controller.references.unlink_import_row()
        self.assertEqual(engine.import_references.call_args.kwargs["namespaces"], ["a"])
        for path, imports in (("C:/p/set.usdc", True), ("C:/p/shot.ma", False)):
            engine = _engine()
            slots, sb = _panel(engine)
            slots.ui.header.menu.chk_include_usd.checked = True
            table = _list(slots, [path], workspace="C:/p")
            slots.controller.context_menu_row = 0
            with mock.patch.object(type(slots.controller.files), "import_paths") as imp:
                slots.controller.references.unlink_import_row()
            self.assertEqual(imp.called, imports, path)

    def test_unreference_all_confirms_and_names_what_stayed(self):
        stuck = _Ref("C:/p/b.ma", "b")
        engine = _engine(refs=[_Ref("C:/p/a.ma"), stuck])
        engine.remove_references.return_value = [stuck]
        slots, sb = _panel(engine, answers=("Yes",))
        slots.controller.references.unreference_all()
        engine.remove_references.assert_called_once_with()
        self.assertIn("could not be removed", sb.boxes[-1])
        self.assertIn("b", sb.boxes[-1])

    def test_unreference_all_with_nothing_says_so(self):
        slots, sb = _panel()
        slots.controller.references.unreference_all()
        self.assertEqual(sb.boxes, ["No references to remove."])


class TestFooterStatus(_PanelCase):
    """The footer's standing status: the session's workspace, the listing's counts, and a
    warning when the files listed are another workspace's."""

    WARN = ptk.Palette.status()["warn"][0]
    #: The listed workspace, ``C:/work/proj_b``, spelled another way this OS reads as
    #: the same folder (case and separators fold on Windows alone), and its name so.
    SAME, SAME_NAME = (
        ("c:\\work\\PROJ_B\\", "PROJ_B") if os.name == "nt" else ("C:/work/proj_b/", "proj_b")
    )

    def _status(self, session, listed="C:/work/proj_b"):
        engine = _engine()
        engine.current_workspace = session
        slots, _ = _panel(engine)
        if listed:
            _list(slots, [f"{listed}/a.ma"], workspace=listed)
        else:
            slots.controller.workspaces.update_workspace_footer()
        return slots.ui.footer

    def test_the_sessions_workspace_is_bold_and_plain_when_it_is_the_one_listed(self):
        footer = self._status(self.SAME)
        self.assertIn(f"<b>{self.SAME_NAME}</b>", footer.html)
        self.assertEqual(footer.text[0], f"Workspace: {self.SAME_NAME}  1 file, 0 referenced")
        self.assertNotIn(self.WARN, footer.html)
        self.assertNotIn("home button", footer.detail)

    def test_another_workspaces_files_turn_it_the_warning_color_and_say_why(self):
        footer = self._status("C:/work/R&D_a")
        self.assertIn(f'<b style="color:{self.WARN}">R&amp;D_a</b>', footer.html)
        self.assertIn("<b>proj_b</b>", footer.detail)
        self.assertIn("home button", footer.detail)
        self.assertIn("C:/work/R&amp;D_a", footer.detail)
        self.assertIn("C:/work/proj_b", footer.detail)

    def test_a_session_with_no_workspace_says_so(self):
        footer = self._status("")
        self.assertIn(f'<b style="color:{self.WARN}">not set</b>', footer.html)

    def test_nothing_listed_is_no_mismatch(self):
        footer = self._status("C:/work/proj_a", listed="")
        self.assertEqual(footer.html, "Workspace: <b>proj_a</b>")
        self.assertEqual(self._status("", listed="").html, "")

    def test_it_follows_a_workspace_set_anywhere(self):
        tk = mock.MagicMock()
        tk.ScriptJobManager.WORKSPACE_EVENTS = ("workspaceChanged",)
        tk.ReferenceManager.return_value = engine = _engine()
        engine.current_workspace = "C:/work/proj_a"
        slots, _ = _panel(tk=tk)
        _list(slots, ["C:/work/proj_b/a.ma"], workspace="C:/work/proj_b")
        self.assertIn(self.WARN, slots.ui.footer.html)
        wired = {
            c.args[0]: c.args[1]
            for c in tk.ScriptJobManager.instance.return_value.subscribe.call_args_list
        }
        engine.current_workspace = "C:/work/proj_b"
        wired["workspaceChanged"]()
        self.assertNotIn(self.WARN, slots.ui.footer.html)

    def test_the_hosts_event_for_the_same_workspace_leaves_a_result_standing(self):
        # Maya fires its event after reference work too, the workspace unchanged.
        tk = mock.MagicMock()
        tk.ScriptJobManager.WORKSPACE_EVENTS = ("workspaceChanged",)
        tk.ReferenceManager.return_value = engine = _engine()
        engine.current_workspace = "C:/work/proj_b"
        slots, _ = _panel(tk=tk)
        _list(slots, ["C:/work/proj_b/a.ma"], workspace="C:/work/proj_b")
        wired = {
            c.args[0]: c.args[1]
            for c in tk.ScriptJobManager.instance.return_value.subscribe.call_args_list
        }
        slots.ui.footer.setStatusText("Removed 3 references.")
        engine.current_workspace = self.SAME
        wired["workspaceChanged"]()
        self.assertIn("Removed 3 references", slots.ui.footer.html)
        engine.current_workspace = "C:/work/proj_a"
        wired["workspaceChanged"]()
        self.assertIn("proj_a", slots.ui.footer.html)


class TestHeaderAndFooter(_PanelCase):
    def _header(self, tk=None):
        slots, sb = _panel(tk=tk)
        header = mock.MagicMock()
        header.is_initialized = False
        added = []

        def _add(kind, **kwargs):
            added.append(kwargs.get("setObjectName") or kwargs.get("setTitle") or kind)
            return mock.MagicMock()

        header.menu.add.side_effect = _add
        slots.header_init(header)
        return slots, header, added

    def test_pin_chrome_presets_and_naming_before_the_filters(self):
        slots, header, added = self._header()
        # Pin chrome, and no tap-to-pin override: the user's preference governs.
        header.config_buttons.assert_called_with("refresh", "menu", "collapse", "pin")
        self.assertNotIn("pin_on_tap", vars(header))
        self.assertEqual(header.menu.presets.preset_dir, "mayatk/reference_manager")
        self.assertLess(added.index("Naming:"), added.index("chk_hide_extension"))
        header.set_help_text.assert_called_once()

    def test_the_presets_are_the_hosts(self):
        tk = mock.MagicMock()
        tk.ReferenceManager.return_value = _engine(BLENDER_FACTS)
        _slots, header, _added = self._header(tk=tk)
        self.assertEqual(header.menu.presets.preset_dir, "blendertk/reference_manager")

    def test_the_include_row_defaults_to_the_hosts_own_types(self):
        slots, header, _added = self._header()
        items = header.menu.add_row.call_args.args[0]
        checked = {kw["setObjectName"]: kw["setChecked"] for _kind, kw in items}
        self.assertEqual(
            checked,
            {
                "chk_include_ma": True,
                "chk_include_mb": True,
                "chk_include_fbx": False,
                "chk_include_usd": False,
                "chk_include_blend": False,
            },
        )

    def test_the_header_menu_holds_settings_alone(self):
        """What acts on the scene's references, and Save, are the footer's."""
        _slots, _header, added = self._header()
        self.assertEqual([name for name in added if name.startswith("btn_")], [])
        self.assertNotIn("Operations:", added)


@unittest.skipIf(MAYA_AVAILABLE, "plain Python over a fake toolkit")
@unittest.skipUnless(qt_widgets_available(), "builds real widgets")
class _LoadedPanelCase(_PanelCase):
    """The panel loaded through a real Switchboard, its engine faked."""

    @classmethod
    def setUpClass(cls):
        from qtpy import QtWidgets
        from uitk.testing import TestSandbox

        TestSandbox.activate()  # the panel's settings stay off the live stores
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def _load(self, facts=MAYA_FACTS, refs=()):
        from uitk import Switchboard

        from tentacle.tcl import Tcl

        sb = Switchboard()
        Tcl.register_shared(sb)
        sb.tk = mock.MagicMock()
        sb.tk.ReferenceManager.return_value = self.engine = _engine(facts, refs=refs)
        sb.message_box = mock.MagicMock(return_value="Yes")
        ui = sb.get_ui("reference_manager")
        slots = sb.get_slots_instance(ui)
        self.addCleanup(ui.close)
        ui.show()
        for _ in range(6):
            self.app.processEvents()
        return ui, slots


class TestColumnsLoaded(_LoadedPanelCase):
    """The table's columns are shown and hidden from its header (uitk's ColumnConfig)."""

    NAME, REF, OPEN, DISPLAY, NOTES = range(5)

    def _table(self, facts=MAYA_FACTS):
        """The loaded panel's table and its column config."""
        ui, slots = self._load(facts)
        config = slots.sb.ColumnConfig.of(ui.tbl000)
        self.assertIsNotNone(config, "the header has no column menu")
        self.addCleanup(config.settings.clear)  # the sandbox outlives the test
        return ui, slots, config

    def _shown(self, table):
        """The columns showing, left to right."""
        header = table.horizontalHeader()
        order = [header.logicalIndex(v) for v in range(header.count())]
        return [c for c in order if not table.isColumnHidden(c)]

    def test_the_notes_column_starts_hidden(self):
        for facts in (MAYA_FACTS, BLENDER_FACTS):
            ui, _slots, _config = self._table(facts)
            self.assertEqual(
                self._shown(ui.tbl000), [self.NAME, self.DISPLAY, self.REF, self.OPEN]
            )

    def test_the_header_lists_every_column_by_name(self):
        _ui, _slots, config = self._table()
        self.assertEqual(
            [config.labels()[c] for c in config.order()],
            ["FILES:", "NOTES:", "Display", "Reference", "Open"],
        )

    def test_a_column_shown_or_hidden_stays_so_in_the_next_session(self):
        ui, _slots, config = self._table()
        self.assertTrue(config.set_hidden(self.NOTES, False))
        self.assertTrue(config.set_hidden(self.DISPLAY, True))
        shown = [self.NAME, self.NOTES, self.REF, self.OPEN]
        self.assertEqual(self._shown(ui.tbl000), shown)
        again, _slots, _config = self._table()
        self.assertIsNot(again.tbl000, ui.tbl000)
        self.assertEqual(self._shown(again.tbl000), shown)

    def test_the_name_column_always_shows(self):
        ui, _slots, config = self._table()
        self.assertFalse(config.set_hidden(self.NAME, True))
        self.assertFalse(ui.tbl000.isColumnHidden(self.NAME))

    def test_a_header_press_sorts_and_never_drags_a_column(self):
        ui, _slots, _config = self._table()
        self.assertTrue(ui.tbl000.isSortingEnabled())
        self.assertFalse(ui.tbl000.horizontalHeader().sectionsMovable())

    def test_the_layout_outlives_a_second_show(self):
        ui, slots, config = self._table()
        config.set_hidden(self.NOTES, False)
        slots.tbl000_init(ui.tbl000)  # the table re-inits on every show
        self.assertFalse(ui.tbl000.isColumnHidden(self.NOTES))

    def test_the_header_menu_holds_no_column_option(self):
        ui, _slots, _config = self._table()
        self.assertIsNone(getattr(ui.header.menu, "chk_show_notes_column", None))


class TestNamingButtonsLoaded(_LoadedPanelCase):
    """The suffix and folder-structure filters are buttons in the fields they read
    (2026-12-17), and the header menu's presets hold them as they held the
    checkboxes those were."""

    FIELDS = {
        "chk_filter_suffix": "txt_suffix",
        "chk_hide_suffix": "txt_suffix",
        "chk_filter_folder_structure": "txt_subfolder_structure",
    }

    def _switches(self):
        """The loaded panel and its naming buttons by name."""
        ui, slots = self._load()
        found = {}
        for name, field in self.FIELDS.items():
            box = getattr(ui.header.menu, field).option_box
            found[name] = box.find_option(slots.sb.ToggleOption, name=name)
            self.assertIsNotNone(found[name], name)
            # The sandbox outlives the test.
            self.addCleanup(found[name]._settings.clear)
        return ui, slots, found

    def _presets(self, ui):
        root = tempfile.mkdtemp(prefix="tentacle_rm_presets_")
        self.addCleanup(shutil.rmtree, root, True)
        ui.header.menu.presets.preset_dir = root
        return ui.header.menu.presets, root

    def test_each_is_a_button_in_the_field_it_reads_and_no_checkbox(self):
        ui, slots, switches = self._switches()
        for name, switch in switches.items():
            self.assertFalse(switch.is_on, name)
            self.assertIsNone(getattr(ui.header.menu, name, None), name)
            self.assertFalse(switch.widget.icon().isNull(), name)
        slots.txt_suffix_init(ui.header.menu.txt_suffix)  # a slots reload
        options = ui.header.menu.txt_suffix.option_box.get_options()
        self.assertEqual(len(options), 2, "made once")

    def test_a_click_lists_the_files_by_it(self):
        ui, slots, switches = self._switches()
        controller = type(slots.controller)
        for name, switch in switches.items():
            with mock.patch.object(controller, "refresh_file_list") as refresh:
                switch.widget.click()
            refresh.assert_called_once_with(invalidate=False)
            self.assertTrue(slots.controller.naming_switch(name), name)

    def test_the_menus_presets_hold_every_choice(self):
        ui, _slots, switches = self._switches()
        menu = ui.header.menu
        presets, _root = self._presets(ui)
        menu.txt_suffix.setText("_v01")
        menu.txt_subfolder_structure.setText("{scenes}/{name}")
        menu.chk_include_fbx.setChecked(True)
        for switch in switches.values():
            switch.set_on(True)
        presets.save("Mine")
        menu.txt_suffix.setText("")
        menu.txt_subfolder_structure.setText("{scenes}")
        menu.chk_include_fbx.setChecked(False)
        for switch in switches.values():
            switch.set_on(False)
        presets.load("Mine", block_signals=False)
        self.assertEqual(menu.txt_suffix.text(), "_v01")
        self.assertEqual(menu.txt_subfolder_structure.text(), "{scenes}/{name}")
        self.assertTrue(menu.chk_include_fbx.isChecked())
        self.assertEqual([s.is_on for s in switches.values()], [True] * 3)

    def test_a_preset_saved_with_the_checkboxes_sets_the_buttons(self):
        ui, _slots, switches = self._switches()
        presets, root = self._presets(ui)
        stored = {"_meta": {"version": 1}, "txt_suffix": "_v01"}
        stored.update(chk_filter_suffix=True, chk_hide_suffix=True)
        with open(os.path.join(root, "Old.json"), "w", encoding="utf-8") as f:
            json.dump(stored, f)
        presets.load("Old")
        self.assertEqual(ui.header.menu.txt_suffix.text(), "_v01")
        self.assertEqual(
            {name for name, switch in switches.items() if switch.is_on},
            {"chk_filter_suffix", "chk_hide_suffix"},
        )

    def test_what_a_checkbox_was_left_at_is_carried_over_once(self):
        ui, _slots, switches = self._switches()
        for switch in switches.values():
            switch._settings.clear()
        ui.settings.setValue("chk_hide_suffix/toggled", True)
        self.addCleanup(ui.settings.remove, "chk_hide_suffix/toggled")
        ui, slots, switches = self._switches()
        self.assertTrue(switches["chk_hide_suffix"].is_on)
        self.assertFalse(switches["chk_filter_suffix"].is_on)
        self.assertIsNone(ui.settings.value("chk_hide_suffix/toggled"))
        switches["chk_hide_suffix"].set_on(False)
        _ui, _slots, switches = self._switches()
        self.assertFalse(switches["chk_hide_suffix"].is_on, "theirs since")


class TestFooterLoaded(_LoadedPanelCase):
    """The footer's icon buttons, on the panel loaded through a real Switchboard."""

    #: Left to right: what keeps the content, what keeps nothing; then Save, in
    #: the corner.
    ACTIONS = (
        "btn_unlink_import_all",
        "btn_unreference_all",
        "btn_save_to_workspace",
    )

    def test_every_button_is_an_icon_that_fills_the_footer(self):
        from qtpy import QtCore

        for facts in (MAYA_FACTS, BLENDER_FACTS):
            ui, _slots = self._load(facts)
            left = []
            for name in self.ACTIONS:
                button = getattr(ui, name, None)
                at = button.mapTo(ui.footer, QtCore.QPoint(0, 0))
                left.append(at.x())
                self.assertEqual(button.text(), "", name)
                self.assertFalse(button.icon().isNull(), name)
                self.assertTrue(button.toolTip(), name)
                self.assertEqual((at.y(), button.height()), (0, ui.footer.height()), name)
            self.assertEqual(left, sorted(left), "in the order they are declared")

    def test_each_button_runs_its_action_once(self):
        refs = [_Ref("C:/p/a.ma")]
        ui, slots = self._load(refs=refs)
        ui.btn_unreference_all.click()
        self.engine.remove_references.assert_called_once_with()
        ui.btn_unlink_import_all.click()
        self.engine.import_references.assert_called_once()
        with mock.patch.object(slots.controller.files, "save_to_workspace") as save:
            ui.btn_save_to_workspace.click()
        save.assert_called_once_with()

    def test_the_namespace_button_beside_unlink_picks_the_mode(self):
        ui, slots = self._load()
        action = ui.btn_unlink_import_all.option_box.find_option(slots.sb.ActionOption)
        self.addCleanup(setattr, action, "current_state", 0)  # it is saved
        self.assertTrue(ui.footer.isAncestorOf(action.widget))
        self.assertEqual(action.widget.height(), ui.footer.height())
        self.assertEqual(slots.controller.references.unlink_namespace_mode(), "remove")
        action.widget.click()
        self.assertEqual(slots.controller.references.unlink_namespace_mode(), "keep")

    def test_a_host_with_one_namespace_mode_has_no_button_beside_unlink(self):
        ui, slots = self._load(BLENDER_FACTS)
        found = ui.btn_unlink_import_all.option_box.find_option(slots.sb.ActionOption)
        self.assertIsNone(found)


@unittest.skipUnless(MAYA_AVAILABLE, "drives the real mtk; runs in a fresh Maya")
class TestReferenceManagerPanelInMaya(_PanelCase):
    def setUp(self):
        super().setUp()
        self.cmds = maya_module("maya.cmds")
        self.cmds.file(new=True, force=True)
        self.mtk = maya_module("mayatk")
        project = self.cmds.workspace(q=True, rd=True)
        self.addCleanup(self.cmds.workspace, project, openWorkspace=True)
        self.addCleanup(self.cmds.file, new=True, force=True)
        self.root = tempfile.mkdtemp(prefix="tentacle_rm_maya_")
        self.addCleanup(shutil.rmtree, self.root, True)
        self.ws = os.path.join(self.root, "proj")
        os.makedirs(os.path.join(self.ws, "scenes"))
        self.mtk.EnvUtils.create_workspace(self.ws, create_dirs=False)
        self.prop = os.path.join(self.ws, "scenes", "prop.ma")
        self.cmds.polyCube(name="crate")
        self.cmds.file(rename=self.prop)
        self.cmds.file(save=True, type="mayaAscii")
        self.cmds.file(new=True, force=True)

    def _slots(self, **kwargs):
        slots, _sb = _panel(tk=self.mtk, **kwargs)
        # The real scriptJob subscription outlives the fake window: drop it.
        self.addCleanup(self.mtk.ScriptJobManager.instance().unsubscribe_all, slots)
        return slots

    def test_the_real_engine_is_composed_with_the_panels_collaborators(self):
        slots = self._slots()
        engine = slots.controller.engine
        self.assertIsInstance(engine, self.mtk.ReferenceManager)
        self.assertEqual(engine.SCENE_SAVE_EXTENSION, ".ma")

    def test_the_rows_icon_references_and_removes_the_scene(self):
        slots = self._slots()
        table = _list(slots, [self.prop], workspace=self.ws)
        row, _item = _row(table, "prop.ma")
        slots.controller.references.toggle_reference_at_row(row)
        self.assertEqual(len(self.mtk.ReferenceManager().current_references), 1)
        slots.controller.references.toggle_reference_at_row(row)
        self.assertEqual(self.mtk.ReferenceManager().current_references, [])

    def test_the_open_icon_opens_and_closes_the_scene(self):
        slots = self._slots()
        table = _list(slots, [self.prop], workspace=self.ws)
        row, _item = _row(table, "prop.ma")
        slots.controller.files.open_scene_at_row(row)
        self.assertTrue(slots.controller.engine.is_current(self.prop))
        slots.controller.files.open_scene_at_row(row)
        self.assertEqual(slots.controller.engine.current_scene(), "")


if __name__ == "__main__":
    unittest.main()
