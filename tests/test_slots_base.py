#!/usr/bin/python
# coding=utf-8
"""Regression tests for the base ``tentacle.slots._slots.Slots``.

Pins ``mirror_app_state`` (widgets whose value IS live DCC state are never persisted —
see ``TestMirrorAppState``) and the repeat-last consolidation:

- The legacy per-slot ``Ctrl+Shift+R`` QShortcut machinery is GONE. It created
  one application-scoped shortcut in every slot instance's ``__init__`` (so N
  loaded UIs stacked N identical shortcuts on the marking menu → Qt declared an
  ambiguous overload and fired none). Repeat-last is now the single uitk
  ``repeat_last_command`` command.
- ``_migrate_legacy_repeat_last`` folds a *customized* legacy key into that
  command once, and is a no-op when the key was never set.

These run under plain pytest — ``_slots.py`` imports only ``qtpy`` (no maya).
"""
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # before any widget is built

from qtpy import QtCore, QtWidgets  # noqa: E402
from uitk.managers.state_manager import StateManager  # noqa: E402
from tentacle.slots._slots import Slots  # noqa: E402


def _can_create_widgets() -> bool:
    """False under mayapy.standalone / maya -batch: Maya's non-GUI Qt stub
    hard-crashes on QWidget construction (exit 9, no traceback) — the offscreen
    QPA above does not help there. Same discriminator as test_overlay_safety.
    The migration tests below use pure doubles and run everywhere."""
    try:
        import maya.cmds as cmds
    except ImportError:
        return True
    try:
        return not bool(cmds.about(batch=True))
    except Exception:
        return False


class _Item:
    """Stand-in for a ``SettingsManager`` SettingItem (get/set proxy)."""

    def __init__(self, value):
        self._v = value

    def get(self, default=None):
        return self._v if self._v is not None else default

    def set(self, value):
        self._v = value


class _Cfg:
    """Stand-in for ``sb.configurable`` exposing the legacy key + clear()."""

    def __init__(self, legacy):
        self.repeat_last_shortcut = _Item(legacy)
        self.cleared = False

    def clear(self, key=None):
        self.cleared = True
        self.repeat_last_shortcut._v = None


class _Sb:
    """Minimal switchboard double for the migration path."""

    def __init__(self, legacy=None, cmd_default=""):  # command ships unbound
        self.configurable = _Cfg(legacy)
        self._cmd_default = cmd_default
        self.set_calls = []

    def get_command_registry(self):
        return [
            {
                "method": "repeat_last_command",
                "default": self._cmd_default,
                "current": self._cmd_default,
                "command": True,
            }
        ]

    def set_command_shortcut(self, name, sequence, scope=None):
        self.set_calls.append((name, sequence, scope))


@unittest.skipUnless(
    _can_create_widgets(),
    "QWidget tests need an interactive-Qt context "
    "(plain Python or interactive Maya — not mayapy.standalone / batch).",
)
class TestMirrorAppState(unittest.TestCase):
    """``mirror_app_state`` keeps live-DCC-state widgets out of QSettings.

    The bug: opening tentacle's Blender selection submenu popped "<hl>Box Select</hl> tool
    active." every time. chk005 (Select Style: Marquee) persisted like any widget, and
    restoring it *fires the slot* — ``StateManager.apply`` unblocks signals per
    ``block_signals_on_restore`` (default False) — so merely opening the panel re-set the
    viewport tool and toasted. Same shape across submenus: symmetry re-mirrored the mesh,
    subdivision re-subdivided the selection, preferences overwrote the scene's units.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def _checkbox(self, name="chk005", checked=False):
        """A QCheckBox stamped like ``MainWindow.register_widget`` leaves one."""
        w = QtWidgets.QCheckBox()
        w.setObjectName(name)
        w.setChecked(checked)
        w.restore_state = True
        w.derived_type = QtWidgets.QCheckBox
        w.default_signals = lambda: "toggled"
        return w

    def _state_manager(self):
        """Real StateManager over a throwaway INI — never the live ``uitk\\shared`` store."""
        tmp = tempfile.NamedTemporaryFile(suffix=".ini", delete=False)
        tmp.close()
        self.addCleanup(lambda: os.path.exists(tmp.name) and os.unlink(tmp.name))
        qs = QtCore.QSettings(tmp.name, QtCore.QSettings.IniFormat)
        return StateManager(qs)

    def test_marks_widget_as_not_restorable(self):
        w = self._checkbox()
        Slots.mirror_app_state(w)
        self.assertFalse(w.restore_state)

    def test_seed_applies_value_without_firing_the_slot(self):
        w = self._checkbox(checked=False)
        fired = []
        w.toggled.connect(fired.append)

        Slots.mirror_app_state(w, lambda: w.setChecked(True))

        self.assertTrue(w.isChecked())  # seeded from "live DCC state"
        self.assertEqual(fired, [])  # ...but the command never ran

    def test_seed_leaves_signals_unblocked_afterwards(self):
        """Seeding must not leave the widget deaf to the user's own clicks."""
        w = self._checkbox()
        Slots.mirror_app_state(w, lambda: w.setChecked(True))
        self.assertFalse(w.signalsBlocked())

        fired = []
        w.toggled.connect(fired.append)
        w.setChecked(False)  # stands in for a real user toggle
        self.assertEqual(fired, [False])

    def test_seed_preserves_an_outer_block(self):
        """``init_slot`` wraps ``*_init`` in blockSignals(True); seeding must restore it."""
        w = self._checkbox()
        w.blockSignals(True)
        Slots.mirror_app_state(w, lambda: w.setChecked(True))
        self.assertTrue(w.signalsBlocked())

    def test_mark_survives_a_seed_that_re_arms_restore_state(self):
        """``ComboBox.add`` ends with ``restore_state = not self.has_header``, so a headerless
        combo seeded by its own ``add`` re-arms persistence mid-seed. The mark has to land
        after the seed, or the three headerless combos silently opt back in."""
        w = self._checkbox()

        def seed():
            w.setChecked(True)
            w.restore_state = True  # what ComboBox.add does on a headerless combo

        Slots.mirror_app_state(w, seed)
        self.assertFalse(w.restore_state)
        self.assertTrue(w.isChecked())

    def test_without_a_seed_the_value_is_untouched(self):
        w = self._checkbox(checked=True)
        fired = []
        w.toggled.connect(fired.append)
        Slots.mirror_app_state(w)
        self.assertTrue(w.isChecked())
        self.assertEqual(fired, [])

    def test_state_manager_restore_fires_the_slot_without_the_guard(self):
        """Positive control: this is the bug. Without ``mirror_app_state``, restoring a
        stored value runs the slot — so the toast fires on panel open, not on a click."""
        state = self._state_manager()
        w = self._checkbox(checked=False)
        state.save(w, True)  # a previous session left "Marquee" checked

        w2 = self._checkbox(checked=False)
        fired = []
        w2.toggled.connect(fired.append)
        state.load(w2)

        self.assertTrue(w2.isChecked())
        self.assertEqual(fired, [True], "restore must fire the slot when unguarded")

    def test_state_manager_skips_a_mirrored_widget(self):
        """The fix: a mirrored widget is neither restored nor re-fired on panel open."""
        state = self._state_manager()
        seeded = self._checkbox(checked=False)
        state.save(seeded, True)  # a stale "Marquee" is still on disk

        w = self._checkbox(checked=False)
        Slots.mirror_app_state(w)
        fired = []
        w.toggled.connect(fired.append)
        state.load(w)

        self.assertFalse(w.isChecked(), "stale stored state must not reach the widget")
        self.assertEqual(fired, [], "the tool must not be set (nor toasted) on panel open")

    def test_a_mirrored_widget_is_not_saved(self):
        """The DCC is the source of truth, so nothing is written back to persist over it."""
        state = self._state_manager()
        w = self._checkbox(checked=False)
        Slots.mirror_app_state(w)
        state.save(w, True)
        self.assertIsNone(state.qsettings.value("chk005/toggled"))


@unittest.skipUnless(
    _can_create_widgets(),
    "QWidget tests need an interactive-Qt context "
    "(plain Python or interactive Maya — not mayapy.standalone / batch).",
)
class TestAddSlotWidget(unittest.TestCase):
    """``add_slot_widget`` — a slot-wired widget as an ExpandableList entry.

    Backs the Scene submenu's Export list, whose first entry is the tb003
    exporter *widget* (option-box gear and all) rather than a plain label. Two
    cross-package uitk behaviors carry that design, and both would fail silently
    if uitk changed — hence real widgets here, not doubles:

    1. The widget must be PARENTED before its ``*_init`` runs. uitk wraps an
       option box synchronously only while ``parent()`` is set; unparented, the
       wrap defers to a retry timer and the gear misses the first paint. The
       helper's add-then-register order is what guarantees it.
    2. The wrap REPLACES the widget with its container in the list layout, so the
       widget leaves ``get_items()``. That is what stops the list from consuming
       its mouse release (``eventFilter`` gates on item membership) and lets its
       own ``clicked`` drive its slot.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def _slot(self, init=None):
        """A bare Slots instance whose sb yields a real uitk PushButton, plus a
        stand-in MainWindow that registers like the real one (running the
        widget's ``*_init``)."""
        from types import SimpleNamespace
        from uitk.widgets.pushButton import PushButton

        registered = []

        class _Ui:
            def register_widget(_self, widget):
                # Mirrors MainWindow.register_widget's order: bind, then init.
                registered.append((widget, widget.parent()))
                widget.ui = _self
                widget.is_initialized = False
                if init:
                    init(widget)
                widget.is_initialized = True

        slot = Slots.__new__(Slots)
        slot.sb = SimpleNamespace(
            registered_widgets=SimpleNamespace(PushButton=PushButton)
        )
        return slot, _Ui(), registered

    def _list(self, ui):
        from uitk.widgets.expandableList import ExpandableList

        lst = ExpandableList()
        lst.ui = ui
        self.addCleanup(lst.deleteLater)
        return lst

    def test_widget_is_added_and_registered(self):
        slot, ui, registered = self._slot()
        lst = self._list(ui)
        root = lst.add("Export")

        w = slot.add_slot_widget(root.sublist, setObjectName="tb003", setText="Export Scene")

        self.assertEqual(w.objectName(), "tb003")
        self.assertIn(w, root.sublist.get_items())
        self.assertEqual([r[0] for r in registered], [w], "must register exactly once")

    def test_widget_is_parented_before_registration(self):
        """The ordering that makes an option-box wrap synchronous (see class docstring)."""
        slot, ui, registered = self._slot()
        lst = self._list(ui)
        root = lst.add("Export")

        slot.add_slot_widget(root.sublist, setObjectName="tb003")

        _widget, parent_at_register = registered[0]
        self.assertIsNotNone(
            parent_at_register,
            "widget must already be in the sublist layout when its *_init runs — "
            "an unparented widget defers its option-box wrap to a retry timer",
        )

    def test_option_box_wrap_leaves_the_row_clickable(self):
        """An *_init that builds an option box leaves the entry click-through."""
        def _init(widget):
            widget.option_box.menu.add("QComboBox", setObjectName="cmb_scope")

        slot, ui, _registered = self._slot(init=_init)
        lst = self._list(ui)
        root = lst.add("Export")

        w = slot.add_slot_widget(root.sublist, setObjectName="tb003")

        self.assertTrue(w.option_box._is_wrapped, "wrap must complete during *_init")

        # Asserted by CLICKING, not by membership in get_items(). This used to
        # read `assertNotIn(w, root.sublist.get_items())`, which was a proxy:
        # the list consumes the release of anything it drives, and a wrapped
        # row used to be absent from that set. uitk 1.3.102 made get_items()
        # report the ROW inside the wrap (it is what a caller added, and what
        # carries a value), and the release filter it fed then consumed
        # that row's release -- so the proxy broke while the behavior it
        # stood for broke too. So assert the behavior directly and
        # let uitk own where the membership lives.
        from qtpy.QtTest import QTest

        fired = []
        w.clicked.connect(lambda *_: fired.append(True))
        lst.show()
        self.addCleanup(lst.hide)
        QtWidgets.QApplication.processEvents()
        QTest.mouseClick(w, QtCore.Qt.LeftButton, pos=w.rect().center())
        QtWidgets.QApplication.processEvents()

        self.assertTrue(
            fired,
            "an option-box row must still emit clicked — while the list treats "
            "it as its own item it consumes the release and clicked never fires",
        )

    def test_widget_without_option_box_stays_an_item(self):
        """The documented contract's other half: no option box ⇒ still an item, so
        the list consumes its release and the list's own handler must dispatch it."""
        slot, ui, _registered = self._slot()
        lst = self._list(ui)
        root = lst.add("Export")

        w = slot.add_slot_widget(root.sublist, setObjectName="b099")

        self.assertIn(w, root.sublist.get_items())


@unittest.skipUnless(
    _can_create_widgets(),
    "QWidget tests need an interactive-Qt context "
    "(plain Python or interactive Maya — not mayapy.standalone / batch).",
)
class TestListRows(unittest.TestCase):
    """What the expandable lists' handlers share: a table of rows by category
    fills the list, and the item picked finds its row again."""

    setUpClass = TestAddSlotWidget.setUpClass
    _slot, _list = TestAddSlotWidget._slot, TestAddSlotWidget._list

    ROWS = {
        "View": [("Grid", "_grid", None), ("Outline", "_outline", "maya")],
        "Color": [("Grid", "_color_grid", "blender")],
    }

    def _filled(self):
        slot, ui, _registered = self._slot()
        slot.requires = lambda widget, host: tagged.append((widget.item_text(), host))
        tagged = []
        lst = self._list(ui)
        root = lst.add("Display")
        slot._add_list_rows(root.sublist, self.ROWS)
        categories = [row for row in root.sublist.get_items() if row.sublist.get_items()]
        return slot, root, categories, tagged

    def test_the_rows_fill_the_list_and_keep_their_host_tags(self):
        _slot, _root, categories, tagged = self._filled()
        self.assertEqual([c.item_text() for c in categories], ["View", "Color"])
        self.assertEqual(
            [[leaf.item_text() for leaf in c.sublist.get_items()] for c in categories],
            [["Grid", "Outline"], ["Grid"]],
        )
        self.assertEqual(tagged, [("Grid", None), ("Outline", "maya"), ("Grid", "blender")])

    def test_a_picked_item_finds_its_row_by_category(self):
        slot, _root, categories, _tagged = self._filled()
        view, color = categories
        self.assertEqual(slot._picked_row(view.sublist.get_items()[0], self.ROWS)[1], "_grid")
        self.assertEqual(
            slot._picked_row(color.sublist.get_items()[0], self.ROWS)[1], "_color_grid"
        )
        self.assertIsNone(slot._picked_row(view.sublist.get_items()[0], {}))

    def test_a_category_is_no_pick(self):
        slot, root, categories, _tagged = self._filled()
        for item in (root, *categories):
            self.assertTrue(slot._is_category(item))
            self.assertIsNone(slot._picked_row(item, {"Display": [("View", "_view")], "": [("Display", "_d")]}))
        self.assertFalse(slot._is_category(categories[0].sublist.get_items()[0]))

    def test_a_tools_leaf_is_a_label_unless_its_slot_has_an_init(self):
        """The init builds the option box, which a plain label has no room for."""
        slot, ui, registered = self._slot()
        slot.requires = lambda widget, host: tagged.append((widget, host))
        slot.tb001_init = lambda widget: None
        tagged = []
        category = self._list(ui).add("Setup")
        plain = slot._add_tools_leaf(category.sublist, "Reload", "b013", "Reloads.", "maya")
        wired = slot._add_tools_leaf(category.sublist, "Info", "tb001")
        self.assertEqual([w for w, _parent in registered], [wired])
        self.assertEqual((wired.objectName(), wired.text(), wired.toolTip()), ("tb001", "Info", ""))
        self.assertEqual((plain.item_text(), plain.toolTip()), ("Reload", "Reloads."))
        self.assertEqual(tagged, [(plain, "maya"), (wired, None)])


class TestLater(unittest.TestCase):
    """``_later``: one read per burst of events."""

    class _Timer:
        made = []

        def __init__(self, parent):
            self.parent, self.started, self.fire = parent, [], None
            self.timeout = self
            self.made.append(self)

        def connect(self, callback):
            self.fire = callback

        def setSingleShot(self, on):
            self.single = on

        def start(self, ms):
            self.started.append(ms)

    def test_a_key_has_one_timer_which_each_call_restarts(self):
        from types import SimpleNamespace

        self._Timer.made = []
        slot = Slots.__new__(Slots)
        slot.ui = object()
        slot.sb = SimpleNamespace(QtCore=SimpleNamespace(QTimer=self._Timer))
        ran = []
        slot._later("scene", 0, lambda: ran.append("scene"))
        slot._later("scene", 200, lambda: ran.append("again"))
        slot._later("state", 0, lambda: ran.append("state"))
        scene, state = self._Timer.made
        self.assertEqual((scene.started, state.started), ([0, 200], [0]))
        self.assertTrue(scene.single and scene.parent is slot.ui)
        scene.fire()
        state.fire()
        self.assertEqual(ran, ["scene", "state"])


class TestPanelLog(unittest.TestCase):
    """``_log_to``: a panel's log view shows loggers and runs the links in it."""

    class _Log(QtCore.QObject):
        anchorClicked = QtCore.Signal(object)

    class _Logger:
        def __init__(self):
            self.calls = []

        def set_text_handler(self, handler):
            self.calls.append(("handler", handler))

        def setup_logging_redirect(self, target):
            self.calls.append(("redirect", target))

    def _slot(self, ran):
        from types import SimpleNamespace

        slot = Slots.__new__(Slots)
        slot.logger = self._Logger()
        utils = SimpleNamespace(dispatch_log_link=lambda url, logger: ran.append((url, logger)))
        slot.sb = SimpleNamespace(
            tk=SimpleNamespace(UiUtils=utils),
            registered_widgets=SimpleNamespace(TextEditLogHandler="handler class"),
        )
        return slot

    def test_each_logger_streams_into_the_view_the_panels_by_default(self):
        slot, log, engine = self._slot([]), self._Log(), self._Logger()
        slot._log_to(log)
        streamed = [("handler", "handler class"), ("redirect", log)]
        self.assertEqual(slot.logger.calls, streamed)
        slot._log_to(log, engine)
        self.assertEqual(engine.calls, streamed)
        self.assertEqual(slot.logger.calls, streamed, "only what it was asked")

    def test_a_link_runs_once_on_the_host_for_the_panel_that_is_there(self):
        """The view outlives the panel's instance: a reload left the dead one's
        handler beside the new, and a link ran twice."""
        ran, log = [], self._Log()
        dead, slot = self._slot(ran), self._slot(ran)
        for panel in (dead, slot, slot):  # reloaded, then an engine added
            panel._log_to(log)
        log.anchorClicked.emit("action://select?node=a")
        self.assertEqual(ran, [("action://select?node=a", slot.logger)])


class TestLegacyRepeatLastRemoved(unittest.TestCase):
    """The old per-slot shortcut machinery must stay deleted."""

    def test_no_legacy_attributes_or_method(self):
        for name in (
            "_update_repeat_last_shortcut",
            "_repeat_last_shortcut",
            "repeat_last_command",
        ):
            self.assertFalse(
                hasattr(Slots, name),
                f"legacy repeat-last surface {name!r} should be gone",
            )


class TestMigrateLegacyRepeatLast(unittest.TestCase):
    """``_migrate_legacy_repeat_last`` folds a customized key into the command."""

    def test_absent_key_is_noop(self):
        sb = _Sb(legacy=None)
        Slots._migrate_legacy_repeat_last(sb)
        self.assertEqual(sb.set_calls, [])
        self.assertFalse(sb.configurable.cleared)  # nothing to retire

    def test_customized_key_becomes_command_override(self):
        sb = _Sb(legacy="Ctrl+R")
        Slots._migrate_legacy_repeat_last(sb)
        self.assertEqual(
            sb.set_calls, [("repeat_last_command", "Ctrl+R", "application")]
        )
        self.assertTrue(sb.configurable.cleared)

    def test_value_equal_to_unbound_default_retired_without_override(self):
        # The command ships UNBOUND, so a legacy value equal to that empty
        # default — i.e. the user had explicitly *disabled* repeat-last — is just
        # retired: no redundant "" override is written, because the unbound
        # default already yields the same (no shortcut) result.
        sb = _Sb(legacy="")
        Slots._migrate_legacy_repeat_last(sb)
        self.assertEqual(sb.set_calls, [])
        self.assertTrue(sb.configurable.cleared)

    def test_legacy_old_default_preserved_as_override(self):
        # A user carrying the *old* Ctrl+Shift+R default (from before repeat-last
        # was unbound) keeps it: it differs from the new empty default, so it's
        # folded into an explicit override rather than silently dropped.
        sb = _Sb(legacy="Ctrl+Shift+R")
        Slots._migrate_legacy_repeat_last(sb)
        self.assertEqual(
            sb.set_calls, [("repeat_last_command", "Ctrl+Shift+R", "application")]
        )
        self.assertTrue(sb.configurable.cleared)

    def test_missing_command_keeps_legacy_key(self):
        # If repeat_last_command isn't registered, the legacy key must NOT be
        # cleared into the void — that would silently lose the user's value.
        class _SbNoCmd(_Sb):
            def get_command_registry(self):
                return []

        sb = _SbNoCmd(legacy="Ctrl+R")
        Slots._migrate_legacy_repeat_last(sb)
        self.assertEqual(sb.set_calls, [])
        self.assertFalse(sb.configurable.cleared)  # legacy preserved, not lost
        self.assertEqual(sb.configurable.repeat_last_shortcut.get(None), "Ctrl+R")


class TestLaunchApp(unittest.TestCase):
    """``Slots.launch_app``: a standalone app that will not open -- not
    installed and declined, outside tentacle's range, or broken -- is a
    message naming why, never a traceback (2026-10-31: the Scene and Rendering
    launches raised)."""

    def _slots(self):
        from unittest import mock

        slots = Slots.__new__(Slots)
        slots.sb = mock.MagicMock()
        return slots

    def test_a_refused_launch_is_a_message_and_none(self):
        slots = self._slots()
        slots.sb.handlers.external_app.launch.side_effect = RuntimeError(
            "extapps 0.7.0 is outside extapps>=0.8.0,<0.9"
        )
        self.assertIsNone(slots.launch_app("mesh_convert", show=False))
        message = slots.sb.message_box.call_args.args[0]
        self.assertIn("Mesh Convert", message)
        self.assertIn("outside", message)

    def test_a_launch_returns_the_window(self):
        slots = self._slots()
        window = slots.sb.handlers.external_app.launch.return_value
        self.assertIs(slots.launch_app("webxr_preview"), window)
        slots.sb.handlers.external_app.launch.assert_called_once_with(
            "webxr_preview", show=True
        )


class TestConfirmDiscardUnsaved(unittest.TestCase):
    """``Slots.confirm_discard_unsaved``: the one guard every panel that replaces
    the open scene asks first (Save / Discard / Cancel, as the host's own File >
    Open does). Hierarchy Sync's Open and the Scene menu's Recent Files and
    Autosave opened over unsaved work unasked (2026-11-27, measured in Maya)."""

    def _slots(self, modified=True, answer=None, saved=True):
        from unittest import mock

        slots = Slots.__new__(Slots)
        slots.sb = mock.MagicMock()
        slots.sb.message_box.return_value = answer
        env = slots.sb.tk.EnvUtils
        env.scene_has_unsaved_changes.return_value = modified
        if isinstance(saved, Exception):
            env.save_open_scene.side_effect = saved
        else:
            env.save_open_scene.return_value = saved
        return slots, env

    def test_a_clean_scene_asks_nothing(self):
        slots, _env = self._slots(modified=False)
        self.assertTrue(slots.confirm_discard_unsaved())
        slots.sb.message_box.assert_not_called()

    def test_cancel_stops_and_discard_goes_on_unsaved(self):
        slots, env = self._slots(answer="Cancel")
        self.assertFalse(slots.confirm_discard_unsaved())
        slots, env = self._slots(answer="Discard")
        self.assertTrue(slots.confirm_discard_unsaved())
        env.save_open_scene.assert_not_called()

    def test_save_saves_the_open_scene_in_place(self):
        slots, env = self._slots(answer="Save")
        self.assertTrue(slots.confirm_discard_unsaved())
        env.save_open_scene.assert_called_once_with()

    def test_a_scene_with_no_file_to_save_to_stops_and_says_so(self):
        slots, _env = self._slots(answer="Save", saved=None)
        self.assertFalse(slots.confirm_discard_unsaved())
        self.assertIn("Save As", slots.sb.message_box.call_args.args[0])

    def test_a_failed_save_stops_and_says_why(self):
        slots, _env = self._slots(answer="Save", saved=RuntimeError("disk full"))
        self.assertFalse(slots.confirm_discard_unsaved())
        self.assertIn("disk full", slots.sb.message_box.call_args.args[0])

    def test_a_caller_may_bring_its_own_check_and_save(self):
        slots, env = self._slots(answer="Save")
        saves = []
        self.assertTrue(
            slots.confirm_discard_unsaved(modified=lambda: True, save=lambda: saves.append(1) or True)
        )
        self.assertEqual(saves, [1])
        env.scene_has_unsaved_changes.assert_not_called()
        env.save_open_scene.assert_not_called()


class TestMigrationRunsOnce(unittest.TestCase):
    """Instantiating slots migrates once per process, not per instance."""

    def setUp(self):
        Slots._legacy_repeat_last_migrated = False

    def tearDown(self):
        Slots._legacy_repeat_last_migrated = False

    def test_only_first_slot_instance_migrates(self):
        sb1 = _Sb(legacy="Ctrl+R")
        Slots(sb1)
        self.assertEqual(
            sb1.set_calls, [("repeat_last_command", "Ctrl+R", "application")]
        )

        # A second slot instance (same process) must NOT re-run the migration.
        sb2 = _Sb(legacy="Ctrl+R")
        Slots(sb2)
        self.assertEqual(sb2.set_calls, [])
        self.assertFalse(sb2.configurable.cleared)

    def test_migration_failure_does_not_block_slot_init(self):
        class _BadSb:
            configurable = property(lambda self: (_ for _ in ()).throw(RuntimeError))

        # Must not raise — slot init has to survive a migration hiccup.
        Slots(_BadSb())


class _Signal:
    """Connectable signal double recording its connections."""

    def __init__(self):
        self.connected = []

    def connect(self, fn):
        self.connected.append(fn)


class _MarkingMenu:
    """Marking-menu double exposing the double-click signal the wiring uses."""

    def __init__(self):
        self.left_mouse_double_click = _Signal()


class _CmdSb:
    """Switchboard double with a handlers namespace + command registry."""

    def __init__(self, marking_menu=True):
        self.handlers = type("Handlers", (), {})()
        if marking_menu:
            self.handlers.marking_menu = _MarkingMenu()
        self._commands = {}
        self.register_calls = []

    def register_command(self, name, **kwargs):
        self._commands[name] = kwargs
        self.register_calls.append((name, kwargs))


class _HistorySb:
    """Switchboard double exposing the two surfaces ``toggle_camera_view`` reads:
    ``get_methods_by_string_pattern`` (the b000-b007 slot set) and ``slot_history``."""

    def __init__(self, history=None, slots=None):
        self._history = list(history or [])
        self._slots = list(slots or [])

    def get_methods_by_string_pattern(self, instance, pattern):
        return self._slots

    def slot_history(self, index=None, inc=None, add=None):
        if add is not None:
            self._history.append(add)
            return
        if index is not None:
            return self._history[index]
        return list(self._history)


class TestToggleCameraView(unittest.TestCase):
    """``toggle_camera_view`` (base ``Slots``) alternates between perspective
    (``b004``) and the last non-perspective view in ``slot_history``. DCC-agnostic
    — pinned here without Maya, on a bare ``Slots`` with stubbed b-methods."""

    def setUp(self):
        self.instance = Slots.__new__(Slots)
        self.calls = []

        def _record(name):
            def _f(*a, **kw):
                self.calls.append(name)

            _f.__name__ = name
            return _f

        for name in ("b000", "b001", "b002", "b003", "b004", "b005", "b006", "b007"):
            setattr(self.instance, name, _record(name))

    def test_empty_history_is_noop(self):
        self.instance.sb = _HistorySb(history=[], slots=[self.instance.b004])
        self.instance.toggle_camera_view()
        self.assertEqual(self.calls, [])

    def test_last_was_non_persp_goes_to_persp(self):
        self.instance.sb = _HistorySb(
            history=[self.instance.b000],  # last view = back
            slots=[self.instance.b000, self.instance.b004],
        )
        self.instance.toggle_camera_view()
        self.assertEqual(self.calls, ["b004"])

    def test_last_was_persp_restores_prior_non_persp(self):
        self.instance.sb = _HistorySb(
            history=[self.instance.b000, self.instance.b004],
            slots=[self.instance.b000, self.instance.b004],
        )
        self.instance.toggle_camera_view()
        self.assertEqual(self.calls, ["b000"])

    def test_last_was_persp_no_prior_is_noop(self):
        self.instance.sb = _HistorySb(
            history=[self.instance.b004],
            slots=[self.instance.b004],
        )
        self.instance.toggle_camera_view()
        self.assertEqual(self.calls, [])

    def test_history_updated_after_toggle_to_persp(self):
        sb = _HistorySb(
            history=[self.instance.b000],
            slots=[self.instance.b000, self.instance.b004],
        )
        self.instance.sb = sb
        self.instance.toggle_camera_view()
        self.assertEqual(sb._history[-1].__name__, "b004")


class TestRegisterCameraViewToggle(unittest.TestCase):
    """``register_camera_view_toggle`` wires the double-click gesture AND registers
    the keyable ``toggle_camera_view`` command, once, defensively."""

    @staticmethod
    def _slot(sb):
        slot = Slots.__new__(Slots)  # bypass __init__ (no migration side-effects)
        slot.sb = sb
        return slot

    def test_connects_double_click_and_registers_unbound_command(self):
        sb = _CmdSb()
        slot = self._slot(sb)
        slot.register_camera_view_toggle()

        # The double-click gesture is connected to the toggle.
        self.assertEqual(
            sb.handlers.marking_menu.left_mouse_double_click.connected,
            [slot.toggle_camera_view],
        )
        # The command is registered, unbound, application-scoped, routed to the toggle.
        self.assertIn("toggle_camera_view", sb._commands)
        spec = sb._commands["toggle_camera_view"]
        self.assertEqual(spec["sequence"], "")  # default trigger stays the double-click
        self.assertEqual(spec["scope"], "application")
        self.assertEqual(spec["callback"], slot.toggle_camera_view)

    def test_idempotent_across_rebuilds(self):
        sb = _CmdSb()
        self._slot(sb).register_camera_view_toggle()
        # A second cameras instance (slot rebuild) must not re-register or re-connect.
        self._slot(sb).register_camera_view_toggle()

        self.assertEqual(len(sb.register_calls), 1)
        self.assertEqual(
            len(sb.handlers.marking_menu.left_mouse_double_click.connected), 1
        )

    def test_no_marking_menu_still_registers_command(self):
        sb = _CmdSb(marking_menu=False)  # e.g. a bare / test switchboard
        self._slot(sb).register_camera_view_toggle()  # must not raise
        self.assertIn("toggle_camera_view", sb._commands)

    def test_no_register_command_is_graceful(self):
        # Older uitk / a switchboard double without the command API.
        class _BareSb:
            def __init__(self):
                self.handlers = type("Handlers", (), {})()

        self._slot(_BareSb()).register_camera_view_toggle()  # no-op, must not raise


class _GateSb:
    """Switchboard double recording ``gate`` / ``recheck_gates`` calls."""

    def __init__(self, available=True):
        import logging

        self.available = available
        self.gated = []  # (widget, is_available, message)
        self.rechecks = 0
        self.logger = logging.getLogger("test_slots_base")

    def gate(self, widget, requirement, message=None):
        ok = bool(requirement())
        self.gated.append((widget, ok, message))
        return ok

    def recheck_gates(self):
        self.rechecks += 1
        return len(self.gated)


class _Spec:
    """``ptk.AppSpec`` stand-in: an ``available`` probe with a droppable cache.

    The real spec is a frozen dataclass whose ``path`` memoizes, so it is hashable
    and safe in a set; this mirrors both properties without dragging pythontk in.
    """

    def __init__(self, installed=False):
        self.installed = installed
        self.not_found_message = "Toolbag is not installed."
        self.refreshes = 0
        self._cached = None

    @property
    def available(self):
        if self._cached is None:
            self._cached = self.installed
        return self._cached

    def refresh(self):
        self.refreshes += 1
        self._cached = None


class TestGateOnApp(unittest.TestCase):
    """``gate_on_app`` — the panel-side half of ``sb.gate`` for an optional app.

    The tentacle-side glue only: uitk's own suite covers ``gate`` / ``unmet_policy``
    / ``recheck_gates``. What is pinned here is the deferral contract (the spec is
    reached through a CALLABLE so an unimportable engine costs its own entry a gate,
    not the whole panel) and the registry scope that makes the re-check reachable
    from a different panel than the one that gated.
    """

    def setUp(self):
        # The registry is process-wide by design (see ``Slots._app_gate_specs``),
        # so each test starts from a known-empty one and restores it after.
        self._saved = set(Slots._app_gate_specs)
        Slots._app_gate_specs.clear()
        self.addCleanup(
            lambda: (
                Slots._app_gate_specs.clear(),
                Slots._app_gate_specs.update(self._saved),
            )
        )

    def _slot(self, sb):
        slot = Slots.__new__(Slots)
        slot.sb = sb
        return slot

    def test_an_installed_app_gates_open(self):
        sb = _GateSb()
        widget = object()
        spec = _Spec(installed=True)
        self.assertTrue(self._slot(sb).gate_on_app(widget, lambda: spec))
        self.assertEqual(sb.gated, [(widget, True, spec.not_found_message)])

    def test_a_missing_app_gates_shut_and_carries_the_message(self):
        sb = _GateSb()
        spec = _Spec(installed=False)
        self.assertFalse(self._slot(sb).gate_on_app(None, lambda: spec))
        self.assertEqual(sb.gated[0][1:], (False, spec.not_found_message))

    def test_an_unresolvable_spec_leaves_the_widget_ungated(self):
        """Reaching a bridge's ``APP`` IMPORTS its engine. A broken engine must cost
        its own entry a gate — not take the Tools list, and every tool in it, down."""
        sb = _GateSb()

        def boom():
            raise ImportError("no engine")

        self.assertTrue(self._slot(sb).gate_on_app(object(), boom))
        self.assertEqual(sb.gated, [], "an unresolved spec must not be gated at all")
        self.assertEqual(Slots._app_gate_specs, set())

    def test_the_requirement_is_re_asked_not_frozen(self):
        """``sb.gate`` receives a callable, not the bool it evaluates to now — that is
        what lets a re-check see an app that appeared mid-session."""
        sb = _GateSb()
        spec = _Spec(installed=False)
        self._slot(sb).gate_on_app(object(), lambda: spec)
        self.assertFalse(sb.gated[0][1])
        # The same spec, re-asked after the app appears and its probe is dropped.
        spec.installed = True
        spec.refresh()
        sb.gated.clear()
        self._slot(sb).gate_on_app(object(), lambda: spec)
        self.assertTrue(sb.gated[0][1])

    def test_the_registry_is_shared_across_slot_objects(self):
        """Materials/UV register the gates; PREFERENCES triggers the re-check. A
        per-instance registry would leave that trigger refreshing nothing."""
        sb = _GateSb()
        spec = _Spec()
        self._slot(sb).gate_on_app(object(), lambda: spec)
        self.assertIn(spec, self._slot(sb)._app_gate_specs)


class TestRecheckAppGates(unittest.TestCase):
    """``recheck_app_gates`` — drop the memoized probes, THEN re-apply the gates."""

    def setUp(self):
        self._saved = set(Slots._app_gate_specs)
        Slots._app_gate_specs.clear()
        self.addCleanup(
            lambda: (
                Slots._app_gate_specs.clear(),
                Slots._app_gate_specs.update(self._saved),
            )
        )

    def _slot(self, sb):
        slot = Slots.__new__(Slots)
        slot.sb = sb
        return slot

    def test_a_mid_session_install_becomes_visible(self):
        """The pair has to happen together: refreshing alone leaves the widgets as
        they were, re-gating alone re-reads the same cached miss."""
        sb = _GateSb()
        spec = _Spec(installed=False)
        gating = self._slot(sb)
        gating.gate_on_app(object(), lambda: spec)
        self.assertFalse(spec.available)

        spec.installed = True  # the user installs Toolbag without restarting
        self.assertFalse(spec.available, "the probe is memoized on purpose")

        self._slot(sb).recheck_app_gates()  # a DIFFERENT panel's slots object
        self.assertEqual(spec.refreshes, 1)
        self.assertTrue(spec.available)
        self.assertEqual(sb.rechecks, 1)

    def test_one_bad_spec_does_not_abort_the_sweep(self):
        sb = _GateSb()
        good = _Spec()

        class _Bad(_Spec):
            def refresh(self):
                raise RuntimeError("probe blew up")

        Slots._app_gate_specs.update({good, _Bad()})
        self.assertEqual(self._slot(sb).recheck_app_gates(), 0)
        self.assertEqual(good.refreshes, 1)


@unittest.skipUnless(_can_create_widgets(), "no widgets under a batch Maya")
class TestToolkit(unittest.TestCase):
    """A shared Slots class reaches the host through ``self.tk``, the toolkit
    the host's entry point sets on the switchboard -- never the host itself."""

    def setUp(self):
        migrated = Slots._legacy_repeat_last_migrated
        Slots._legacy_repeat_last_migrated = True  # no migration under test
        self.addCleanup(setattr, Slots, "_legacy_repeat_last_migrated", migrated)

    def test_tk_is_the_toolkit_the_entry_point_set(self):
        sb = _Sb()
        sb.tk = object()
        self.assertIs(Slots(sb).tk, sb.tk)

    def test_without_one_tk_is_none(self):
        self.assertIsNone(Slots(_Sb()).tk)

    def test_the_one_launcher_sets_the_hosts_toolkit(self):
        """Read off the source: ``Tcl.build`` sets ``sb.tk`` to the host's toolkit, once,
        for every host -- the launcher imports no toolkit by name."""
        import ast
        from pathlib import Path

        package = Path(__file__).resolve().parents[1] / "tentacle"
        tree = ast.parse((package / "tcl.py").read_text(encoding="utf-8"))
        sets = [
            node.value.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Name)
            and any(ast.unparse(t).endswith("sb.tk") for t in node.targets)
        ]
        self.assertEqual(sets, ["toolkit"])


if __name__ == "__main__":
    unittest.main()
