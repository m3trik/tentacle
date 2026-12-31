#!/usr/bin/python
# coding=utf-8
"""Regression tests for tentacle.slots.settings, the one Settings Slots class.

Host-free but for two calls: the updater's interpreter
(``self.tk.EnvUtils.python_executable``) and Reload Scripts (the launcher's
``Tcl.reload``, tested in ``test_tcl_launcher.py``). What's worth pinning here:

- b023: opens the focused "marking_menu_shortcuts" editor, the one home of every
  marking-menu binding and its reset (the panel keeps no binding controls).
- tb001: Reload Scripts goes through the launcher and reports its failure.
- check_for_update: the whole ecosystem, through the host's interpreter.

The bindings themselves (the key, each chord's menu, the reset, the guard that
keeps the Main menu reachable) live in uitk's MarkingMenu and ShortcutEditor,
covered by their own tests; tentacle's part, ``Tcl.KEEP_REACHABLE``, by
``test_tcl_launcher.py``.
"""
import logging
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from _host import MAYA_AVAILABLE, maya_module
from tentacle.slots.settings import SettingsSlots


class _FakeEditors:
    def __init__(self):
        self.shown = []

    def show(self, name):
        self.shown.append(name)


class _FakeSb:
    def __init__(self, answer="Yes", python="python"):
        self.editors = _FakeEditors()
        self.answer = answer  # what a modal message_box returns
        self.boxes = []  # (text, buttons) per message_box call
        self.logger = logging.getLogger("test_settings")  # a failure is logged too
        self.tk = SimpleNamespace(
            EnvUtils=SimpleNamespace(python_executable=lambda: python)
        )
        from tentacle.tcl import Tcl

        self.launcher = Tcl  # what Tcl.build sets beside sb.tk

    def message_box(self, text, *buttons):
        self.boxes.append((text, buttons))
        return self.answer if buttons else None


def _settings_instance(sb):
    inst = SettingsSlots.__new__(SettingsSlots)
    inst.sb = sb
    return inst


class TestEditors(unittest.TestCase):
    def test_b023_opens_the_marking_menu_shortcuts_editor(self):
        sb = _FakeSb()
        _settings_instance(sb).b023()
        self.assertEqual(sb.editors.shown, ["marking_menu_shortcuts"])

    def test_the_panel_keeps_no_binding_controls(self):
        """Every binding and its reset is the editor's: a second home on this panel
        (combos, a reset that knew only the chords) is what made the two disagree."""
        for name in ("b_reset_bindings", "cmb_bind_default_init", "_on_binding_change"):
            self.assertFalse(hasattr(SettingsSlots, name), name)


class TestReloadScripts(unittest.TestCase):
    """tb001 is the launcher's reload; only a failure that reaches the slot is the
    panel's to report (Maya reports through Maya, its reload never raises)."""

    def test_reload_goes_through_the_launcher(self):
        """The launcher the switchboard carries (``sb.launcher``, set by
        ``Tcl.build``): a Slots class never imports the launcher (2026-12-18)."""
        sb = _FakeSb()
        sb.launcher = SimpleNamespace(reload=Mock(return_value=3))
        _settings_instance(sb).tb001()
        sb.launcher.reload.assert_called_once_with()
        self.assertEqual(sb.boxes, [])

    def test_without_a_launcher_the_reload_says_so(self):
        sb = _FakeSb()
        sb.launcher = None
        _settings_instance(sb).tb001()
        (text, _buttons), = sb.boxes
        self.assertIn("launcher", text)

    def test_a_failed_reload_is_reported_escaped(self):
        sb = _FakeSb()
        with patch("tentacle.tcl.Tcl.reload", side_effect=RuntimeError("<boom>")):
            _settings_instance(sb).tb001()
        (text, _buttons), = sb.boxes
        self.assertIn("Reload failed", text)
        self.assertIn("&lt;boom&gt;", text)


class _UpdaterHost(SettingsSlots):
    """The slot class with ``ecosystem_dists`` PINNED: the real one reads this
    interpreter's installed metadata (the launcher's ``Tcl.update_dists``), so leaving it live
    would make every updater assertion depend on what the test host has installed.
    The derivation itself is covered by :class:`TestEcosystemDistsDerivation`.
    """

    #: A Maya install: base deps + Maya's engine extra + self. No ``blendertk``.
    DISTS = ("pythontk", "uitk", "mayatk", "tentacletk")

    def __init__(self, sb, dists=None):  # no QObject / loaded .ui needed here
        self.sb = sb
        self._dists = self.DISTS if dists is None else dists

    def ecosystem_dists(self, installed=None):
        self.seen_installed = installed  # the real one uses it; pin that it arrives
        return self._dists


class _FakePkgMgr:
    installed = {}
    latest = {}
    updated_with = None
    python_path = None

    def __init__(self, python_path=None):
        type(self).python_path = python_path

    def list_packages(self):
        return dict(type(self).installed)

    def latest_versions(self, names, timeout=None):
        # Mirrors the real contract: an unreachable lookup maps to None.
        return {n: type(self).latest.get(n) for n in names}

    def update(self, names):
        type(self).updated_with = names


class TestCheckForUpdate(unittest.TestCase):
    """The updater diffs the WHOLE ecosystem, not just tentacletk: a fix routinely
    ships as a dependency patch with no tentacletk bump, and pip's only-if-needed
    strategy leaves satisfied pins untouched (dep-blind regression, 2026-08-06).
    """

    ALL_CURRENT = {d: "1.0" for d in _UpdaterHost.DISTS}

    def _run(self, installed, latest, answer="Yes"):
        _FakePkgMgr.installed = installed
        _FakePkgMgr.latest = latest
        _FakePkgMgr.updated_with = None
        sb = _FakeSb(answer=answer, python="C:/maya/bin/mayapy.exe")
        with patch("tentacle.slots.settings.ptk.PackageManager", _FakePkgMgr):
            _UpdaterHost(sb).check_for_update()
        return sb

    def test_pip_runs_through_the_hosts_interpreter(self):
        self._run(dict(self.ALL_CURRENT), dict(self.ALL_CURRENT))
        self.assertEqual(_FakePkgMgr.python_path, "C:/maya/bin/mayapy.exe")

    def test_stale_dependency_is_detected_without_a_tentacletk_bump(self):
        latest = dict(self.ALL_CURRENT)
        latest["uitk"] = "1.1"  # dep patch release; tentacletk unchanged
        sb = self._run(dict(self.ALL_CURRENT), latest)
        self.assertEqual(_FakePkgMgr.updated_with, "uitk")
        self.assertTrue(any("uitk" in text for text, _b in sb.boxes))

    def test_all_current_reports_latest_and_updates_nothing(self):
        sb = self._run(dict(self.ALL_CURRENT), dict(self.ALL_CURRENT))
        self.assertIsNone(_FakePkgMgr.updated_with)
        self.assertTrue(any("latest" in text for text, _b in sb.boxes))

    def test_declining_the_dialog_updates_nothing(self):
        latest = dict(self.ALL_CURRENT)
        latest["mayatk"] = "2.0"
        self._run(dict(self.ALL_CURRENT), latest, answer="No")
        self.assertIsNone(_FakePkgMgr.updated_with)

    def test_multiple_outdated_upgrade_in_one_pip_run(self):
        latest = dict(self.ALL_CURRENT)
        latest["pythontk"] = "2.0"
        latest["tentacletk"] = "2.0"
        self._run(dict(self.ALL_CURRENT), latest)
        self.assertEqual(_FakePkgMgr.updated_with, "pythontk tentacletk")

    def test_missing_dist_is_offered_for_install(self):
        installed = dict(self.ALL_CURRENT)
        del installed["mayatk"]
        self._run(installed, dict(self.ALL_CURRENT))
        self.assertEqual(_FakePkgMgr.updated_with, "mayatk")

    def test_an_unreachable_lookup_is_not_reported_as_outdated(self):
        latest = dict(self.ALL_CURRENT)
        del latest["uitk"]  # lookup failed for this one only
        self._run(dict(self.ALL_CURRENT), latest)
        self.assertIsNone(_FakePkgMgr.updated_with)

    def test_every_lookup_failing_reports_a_failure_not_all_current(self):
        sb = self._run(dict(self.ALL_CURRENT), {})
        self.assertIsNone(_FakePkgMgr.updated_with)
        self.assertTrue(any("failed" in text for text, _b in sb.boxes))
        self.assertFalse(any("latest version" in text for text, _b in sb.boxes))

    def test_a_failure_surfaces_instead_of_raising(self):
        _FakePkgMgr.installed = dict(self.ALL_CURRENT)
        _FakePkgMgr.latest = dict(self.ALL_CURRENT)
        sb = _FakeSb()
        with patch("tentacle.slots.settings.ptk.PackageManager", _FakePkgMgr):
            with patch.object(
                _FakePkgMgr, "list_packages", side_effect=RuntimeError("no network")
            ):
                _UpdaterHost(sb).check_for_update()  # must not propagate
        self.assertTrue(any("failed" in text for text, _b in sb.boxes))

    def test_dialog_buttons_are_qt_standard_names(self):
        # MessageBox silently DROPS non-StandardButton names, leaving the dialog
        # without its affirmative action.
        qt_names = {
            "Ok", "Open", "Save", "Cancel", "Close", "Discard", "Apply",
            "Reset", "RestoreDefaults", "Help", "SaveAll", "Yes", "YesToAll",
            "No", "NoToAll", "Abort", "Retry", "Ignore",
        }
        latest = dict(self.ALL_CURRENT)
        latest["uitk"] = "9.9"
        sb = self._run(dict(self.ALL_CURRENT), latest)
        confirm_buttons = next(b for _t, b in sb.boxes if b)
        self.assertTrue(set(confirm_buttons) <= qt_names, confirm_buttons)


class TestEcosystemDistsDerivation(unittest.TestCase):
    """The updater's dist list is DERIVED per host, not hardcoded: the engines are
    extras, so a Maya install has no ``blendertk``, and a hardcoded list naming
    both made the updater pip-install the other DCC's engine into mayapy."""

    def test_the_hosts_engine_is_included_and_the_others_is_not(self):
        from tentacle.tcl import Tcl

        if not Tcl._requires():
            self.skipTest("no installed metadata (source checkout)")

        with patch("tentacle.tcl.Tcl.host", classmethod(lambda cls: "maya")):
            maya = Tcl.update_dists()
        with patch("tentacle.tcl.Tcl.host", classmethod(lambda cls: "blender")):
            blender = Tcl.update_dists()

        self.assertIn("mayatk", maya)
        self.assertNotIn("blendertk", maya)
        self.assertIn("blendertk", blender)
        self.assertNotIn("mayatk", blender)

    def test_an_already_installed_foreign_engine_keeps_being_maintained(self):
        from tentacle.tcl import Tcl

        if not Tcl._requires():
            self.skipTest("no installed metadata (source checkout)")
        installed = {
            "pythontk": "1.0",
            "uitk": "1.0",
            "mayatk": "1.0",
            "blendertk": "1.0",
            "tentacletk": "1.0",
        }
        with patch("tentacle.tcl.Tcl.host", classmethod(lambda cls: "maya")):
            dists = Tcl.update_dists(installed)
        self.assertIn("blendertk", dists)
        self.assertIn("mayatk", dists)

    def test_an_absent_foreign_engine_is_never_added(self):
        from tentacle.tcl import Tcl

        if not Tcl._requires():
            self.skipTest("no installed metadata (source checkout)")
        installed = {"pythontk": "1.0", "uitk": "1.0", "mayatk": "1.0", "tentacletk": "1.0"}
        with patch("tentacle.tcl.Tcl.host", classmethod(lambda cls: "maya")):
            self.assertNotIn("blendertk", Tcl.update_dists(installed))
        with patch("tentacle.tcl.Tcl.host", classmethod(lambda cls: "maya")):
            self.assertNotIn("blendertk", Tcl.update_dists())

    def test_the_updater_passes_the_installed_map_through(self):
        seen = {}

        class _Host(_UpdaterHost):
            def ecosystem_dists(self, installed=None):
                seen["installed"] = installed
                return ("pythontk", "tentacletk")

        _FakePkgMgr.installed = {"pythontk": "1.0", "tentacletk": "1.0"}
        _FakePkgMgr.latest = {"pythontk": "1.0", "tentacletk": "1.0"}
        with patch("tentacle.slots.settings.ptk.PackageManager", _FakePkgMgr):
            _Host(_FakeSb()).check_for_update()
        self.assertEqual(seen["installed"], {"pythontk": "1.0", "tentacletk": "1.0"})

    def test_the_static_fallback_names_no_engine_at_all(self):
        self.assertNotIn("mayatk", SettingsSlots.ECOSYSTEM_DISTS)
        self.assertNotIn("blendertk", SettingsSlots.ECOSYSTEM_DISTS)
        self.assertIn("tentacletk", SettingsSlots.ECOSYSTEM_DISTS)

    def test_empty_metadata_falls_back_instead_of_checking_nothing(self):
        panel = _settings_instance(_FakeSb())
        with patch("tentacle.tcl.Tcl.declared_dists", return_value=()):
            self.assertEqual(panel.ecosystem_dists(), SettingsSlots.ECOSYSTEM_DISTS)

    def test_a_failing_or_absent_launcher_falls_back(self):
        panel = _settings_instance(_FakeSb())
        with patch("tentacle.tcl.Tcl.declared_dists", side_effect=RuntimeError("boom")):
            self.assertEqual(panel.ecosystem_dists(), SettingsSlots.ECOSYSTEM_DISTS)
        panel.sb.launcher = None
        self.assertEqual(panel.ecosystem_dists(), SettingsSlots.ECOSYSTEM_DISTS)

    def test_the_updater_consumes_the_derived_list_not_the_constant(self):
        """If ``check_for_update`` reverted to reading the class constant, the
        per-host derivation would be dead code: the derived list must hold a dist
        the CONSTANT does not, and that dist must be the outdated one."""
        self.assertNotIn("mayatk", SettingsSlots.ECOSYSTEM_DISTS)  # fixture premise

        host = _UpdaterHost(_FakeSb(), dists=("pythontk", "mayatk", "tentacletk"))
        _FakePkgMgr.installed = {"pythontk": "1.0", "mayatk": "1.0", "tentacletk": "1.0"}
        _FakePkgMgr.latest = {"pythontk": "1.0", "mayatk": "2.0", "tentacletk": "1.0"}
        _FakePkgMgr.updated_with = None
        with patch("tentacle.slots.settings.ptk.PackageManager", _FakePkgMgr):
            host.check_for_update()
        self.assertEqual(_FakePkgMgr.updated_with, "mayatk")


@unittest.skipUnless(MAYA_AVAILABLE, "drives the real mtk; runs in a fresh Maya")
class TestUpdaterInMaya(unittest.TestCase):
    """Over the real ``mtk``, pip runs through this Maya's mayapy."""

    def test_the_interpreter_is_mayapy(self):
        mtk = maya_module("mayatk")
        sb = _FakeSb()
        sb.tk = mtk
        _FakePkgMgr.installed = {d: "1.0" for d in _UpdaterHost.DISTS}
        _FakePkgMgr.latest = dict(_FakePkgMgr.installed)
        with patch("tentacle.slots.settings.ptk.PackageManager", _FakePkgMgr):
            _UpdaterHost(sb).check_for_update()
        self.assertEqual(_FakePkgMgr.python_path, mtk.EnvUtils.get_env_info("mayapy"))


if __name__ == "__main__":
    unittest.main()
