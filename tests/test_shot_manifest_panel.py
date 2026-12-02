#!/usr/bin/python
# coding=utf-8
"""Panel tests for the shared Shot Manifest tool, in Maya.

The tool is ``ui/tools/shot_manifest.ui`` and ``slots/tools/shot_manifest.py``,
with its controller in ``slots/tools/_shot_manifest/``. These tests run its
controller (ranges, Local Edits, row tags, view combos, Export, following the
store) against mayatk's ``ManifestHost``, handed over as the controller's
``tk`` the way ``Slots.tk`` hands it in production.

Maya-hosted, in a fresh GUI Maya (``run_tests.py --in-maya``): the shots store
registers OpenMaya and scriptJob callbacks that need a real Maya event loop.
The engine's tests are pythontk's; the Maya side's (``ManifestHost``,
``ShotManifest``, the behaviors) are mayatk's ``test_shot_manifest.py``.
"""

import json
import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import mayatk
from _host import MAYA_AVAILABLE, qt_widgets_available, use_memory_clipboard


def setUpModule():
    if not (MAYA_AVAILABLE and qt_widgets_available()):
        raise unittest.SkipTest("needs a GUI Maya (--in-maya)")


# ---------------------------------------------------------------------------
# Imports under test
# ---------------------------------------------------------------------------
from mayatk.anim_utils.shots._shots import ShotStore
from mayatk.anim_utils.shots.shot_manifest._shot_manifest import (
    BuilderStep,
    BuilderObject,
    StepStatus,
)
from pythontk.core_utils.engines.shots.manifest.mapping import Mapping
from mayatk.anim_utils.shots.shot_manifest.behaviors import Behaviors


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_steps(*names, behaviors=None):
    """Create a list of BuilderSteps with one object each."""
    if behaviors is None:
        behaviors = ["show", "hide"]
    steps = []
    for name in names:
        step = BuilderStep(
            step_id=name,
            section="A",
            section_title="Section A",
            description=f"Content for {name}",
        )
        step.objects.append(
            BuilderObject(name=f"obj_{name}", behaviors=list(behaviors))
        )
        steps.append(step)
    return steps


def _fresh_store():
    """Create and activate a fresh ShotStore."""
    ShotStore._persistence = None  # clear class-level persistence from prior tests
    store = ShotStore()
    ShotStore._active = store
    return store


def _mock_undo_info(test_case):
    """Neutralize undo bracketing during a controller ``build()`` WITHOUT
    leaking the mock.

    Under mayapy, ``maya.cmds`` is the real shared module — a bare
    ``_cmds.undoInfo = MagicMock()`` (the old pattern here) permanently
    replaced the real function for every test module that runs later in the
    suite: their undo chunks silently stopped opening and ``cmds.undo()``
    reverted only single commands (test_skinning's undo test failed exactly
    this way under ``--all``). ``patch.object`` restores the original (or
    removes the attribute if it was genuinely missing) when the test ends.
    """
    import maya.cmds as _cmds

    patcher = patch.object(_cmds, "undoInfo", MagicMock(), create=True)
    patcher.start()
    test_case.addCleanup(patcher.stop)


# Qt setup
from qtpy import QtCore, QtWidgets


from uitk.managers.settings_manager import SettingsManager


_app = QtWidgets.QApplication.instance()


if _app is None:
    _app = QtWidgets.QApplication(sys.argv)


from tentacle.slots.tools._shot_manifest.controller import ShotManifestController


from tentacle.slots.tools._shot_manifest.manifest_data import (
    COL_STEP,
    COL_ABOUT,
    COL_DESC,
    COL_START,
    COL_END,
    COL_STATUS,
    COL_NOTES,
)


class _UitkSwitchboard(MagicMock):
    """A mock switchboard that resolves uitk's public names as a real one does
    (``self.sb.ComboBox`` is uitk's ``ComboBox``): the panel reaches uitk only
    through its switchboard."""

    def __getattr__(self, name):
        import uitk

        if name[:1].isupper() and name in getattr(uitk, "__all__", ()):
            return getattr(uitk, name)
        return super().__getattr__(name)


class _ControllerHarness:
    """Creates a ShotManifestController with a minimal fake UI."""

    def setup_controller(self):
        """Build a controller with a mocked switchboard and tree widget."""
        from uitk.widgets.treeWidget import TreeWidget

        self.tree = TreeWidget()
        self.tree.setColumnCount(5)

        # Minimal slots_instance mock (controller reads .sb and .ui)
        slots_instance = MagicMock()
        slots_instance.tk = mayatk  # what Slots.tk hands the controller
        slots_instance.sb = _UitkSwitchboard()
        slots_instance.ui.tbl_steps = self.tree
        # The view row's search field, as the .ui declares it (a uitk LineEdit).
        from uitk.widgets.lineEdit import LineEdit

        self.search_holder = QtWidgets.QWidget()
        QtWidgets.QHBoxLayout(self.search_holder).addWidget(LineEdit())
        slots_instance.ui.txt_search = self.search_holder.layout().itemAt(0).widget()
        slots_instance.ui.footer = MagicMock()
        slots_instance.ui.btn_build = MagicMock()
        slots_instance.sb.get_setting.return_value = None
        # Wired as production wires it -- a field's ``ui`` is its panel, the
        # panel's ``sb`` the switchboard -- answering a standalone host's ""
        # suffix, so the recent-paths store keys on a real name rather than on
        # a MagicMock's repr (TestHarnessPersistsUnderRealKeys).
        slots_instance.sb._host_suffix.return_value = ""
        slots_instance.ui.sb = slots_instance.sb
        slots_instance.ui.txt_csv_path.ui = slots_instance.ui
        # An empty source field: the scene's own shots are the source.
        slots_instance.ui.txt_csv_path.text.return_value = ""

        # Create the controller
        self.ctrl = ShotManifestController(slots_instance)
        self.ctrl.logger = MagicMock()

        # Convenience references
        self.sb = self.ctrl.sb
        self.ui = self.ctrl.ui

        # Load steps
        self.steps = _make_steps("A01", "A02", "A03")
        self.ctrl._steps = self.steps
        # The store's invalidation registry is class-level: a controller left
        # in it answers every later test's scene swap.
        self.addCleanup(self.ctrl.remove_callbacks)


class TestHarnessPersistsUnderRealKeys(unittest.TestCase, _ControllerHarness):
    """Nothing a harness-built controller persists is keyed on a MagicMock.

    The recent-CSV-paths store keys on its ``settings_key`` plus the host
    suffix the field's switchboard answers (``field.ui.sb._host_suffix()``),
    and a bare MagicMock answered with another MagicMock: every controller
    built here persisted under ``RecentValues/<MagicMock name=...>``, a new key
    per test (2,995 of them in a developer's live store, 2026-10-04). The
    sandbox now keeps them off that store, but a key named after a mock is a
    store nothing will ever read again, in a sandbox or out of it.
    """

    def test_recent_csv_paths_persist_under_their_settings_key(self):
        self.setup_controller()

        settings = self.ctrl._recent_csv_option.store._settings
        self.assertEqual(settings.namespace, "shot_manifest_csv_paths")


class TestHelpLinksTheGuide(unittest.TestCase, _ControllerHarness):
    """The header's help is the short form; its link opens the full guide,
    tentacle's ``docs/tools/shot_manifest.md`` (one guide for both hosts)."""

    def test_the_help_links_the_guide(self):
        self.setup_controller()

        url = self.ui.header.set_help_text.call_args.kwargs.get("url")
        self.assertEqual(url, ShotManifestController.DOCS_URL)
        self.assertEqual(url, "https://github.com/m3trik/tentacle/blob/main/docs/tools/shot_manifest.md")
        repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertTrue(os.path.isfile(os.path.join(repo, "docs", "tools", "shot_manifest.md")))


class TestResolveRanges(unittest.TestCase, _ControllerHarness):
    """Test _resolve_ranges() merging user pins with auto-fill."""

    def setUp(self):
        self.setup_controller()
        _fresh_store()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.behaviors.Behaviors.compute_duration")
    def test_user_pin_overrides_auto_fill(self, mock_dur, mock_regions):
        mock_dur.return_value = 30.0
        mock_regions.return_value = []

        self.ctrl._user_ranges["A02"] = (200.0, None)

        resolved = self.ctrl._resolve_ranges()
        # A02 should start at 200
        a02 = next(r for r in resolved if r[0] == "A02")
        self.assertEqual(a02[1], 200.0)
        self.assertTrue(a02[3])  # is_user

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.behaviors.Behaviors.compute_duration")
    def test_gap_detection_used_for_auto_fill(self, mock_dur, mock_regions):
        mock_dur.return_value = 30.0
        mock_regions.return_value = [
            {"name": "S", "start": 50.0, "end": 80.0, "objects": []},
            {"name": "S", "start": 150.0, "end": 180.0, "objects": []},
            {"name": "S", "start": 250.0, "end": 280.0, "objects": []},
        ]

        resolved = self.ctrl._resolve_ranges()
        # Steps should use region-start positions
        self.assertEqual(resolved[0][1], 50.0)  # A01 at region 1
        self.assertEqual(resolved[1][1], 150.0)  # A02 at region 2
        self.assertEqual(resolved[2][1], 250.0)  # A03 at region 3
        # None of these are user-entered
        for r in resolved:
            self.assertFalse(r[3])

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.behaviors.Behaviors.compute_duration")
    def test_many_regions_pruned_to_step_count(self, mock_dur, mock_regions):
        """When more regions than steps, largest gaps become boundaries."""
        mock_dur.return_value = 30.0
        # 6 region starts (5 gaps) but only 3 steps.
        # Diffs: 5, 5, 90, 5, 95 -> top 2 are 95 (idx 4) and 90 (idx 2)
        # Selected regions: [0, 100, 200]
        mock_regions.return_value = [
            {"name": "S", "start": 0.0, "end": 30.0, "objects": []},
            {"name": "S", "start": 5.0, "end": 35.0, "objects": []},
            {"name": "S", "start": 10.0, "end": 40.0, "objects": []},
            {"name": "S", "start": 100.0, "end": 130.0, "objects": []},
            {"name": "S", "start": 105.0, "end": 135.0, "objects": []},
            {"name": "S", "start": 200.0, "end": 230.0, "objects": []},
        ]

        resolved = self.ctrl._resolve_ranges()
        self.assertEqual(resolved[0][1], 0.0)  # A01
        self.assertEqual(resolved[1][1], 100.0)  # A02
        self.assertEqual(resolved[2][1], 200.0)  # A03

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.behaviors.Behaviors.compute_duration")
    def test_end_derived_from_next_start(self, mock_dur, mock_regions):
        """End of step N = start of step N+1 minus gap."""
        mock_dur.return_value = 30.0
        mock_regions.return_value = []
        store = ShotStore.active()
        store.gap = 5.0

        resolved = self.ctrl._resolve_ranges()
        # A01 end should be A02.start - gap
        self.assertAlmostEqual(resolved[0][2], resolved[1][1] - 5.0, places=1)

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.behaviors.Behaviors.compute_duration")
    def test_from_step_idx_freezes_prefix(self, mock_dur, mock_regions):
        """from_step_idx preserves earlier steps and re-resolves later ones."""
        mock_dur.return_value = 30.0
        mock_regions.return_value = [
            {"name": "S", "start": 10.0, "end": 40.0, "objects": []},
            {"name": "S", "start": 100.0, "end": 130.0, "objects": []},
            {"name": "S", "start": 200.0, "end": 230.0, "objects": []},
        ]

        # First full resolve - gaps assigned to all 3 steps
        resolved_full = self.ctrl._resolve_ranges()
        self.assertEqual(resolved_full[0][1], 10.0)  # A01 at gap 1
        self.assertEqual(resolved_full[1][1], 100.0)  # A02 at gap 2
        self.assertEqual(resolved_full[2][1], 200.0)  # A03 at gap 3

        # Re-resolve from step 2 (A03): A01 and A02 should be frozen
        resolved_partial = self.ctrl._resolve_ranges(from_step_idx=2)
        self.assertEqual(resolved_partial[0], resolved_full[0])  # A01 frozen
        self.assertEqual(resolved_partial[1], resolved_full[1])  # A02 frozen
        # A03 re-resolves - gap 200 is past A02's end, so it uses it
        self.assertEqual(resolved_partial[2][1], 200.0)

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.behaviors.Behaviors.compute_duration")
    def test_set_start_cascades_subsequent(self, mock_dur, mock_regions):
        """Setting a user pin clears subsequent user ranges so they re-flow."""
        mock_dur.return_value = 30.0
        mock_regions.return_value = []
        # Contiguous, whatever a new store's gap defaults to (10 since
        # 2026-10-11): the cascade is under test, not the spacing.
        ShotStore.active().gap = 0.0

        # Pin all three steps
        self.ctrl._user_ranges["A01"] = (1.0, 30.0)
        self.ctrl._user_ranges["A02"] = (50.0, 80.0)
        self.ctrl._user_ranges["A03"] = (100.0, 130.0)

        # Simulate "Set Start to Current Frame" on A02: clears A03's pin
        step_idx = 1  # A02
        for s in self.ctrl._steps[step_idx + 1 :]:
            self.ctrl._user_ranges.pop(s.step_id, None)
        self.ctrl._user_ranges["A02"] = (500.0, None)

        resolved = self.ctrl._resolve_ranges()
        self.assertEqual(resolved[0][1], 1.0)  # A01 pinned
        self.assertEqual(resolved[1][1], 500.0)  # A02 at new pin
        # A03 should cascade from A02's end (500+30=530)
        self.assertEqual(resolved[2][1], 530.0)


class TestValidateCollisions(unittest.TestCase, _ControllerHarness):
    """Test _validate_range_collisions() detecting overlapping ranges."""

    def setUp(self):
        self.setup_controller()
        _fresh_store()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.behaviors.Behaviors.compute_duration")
    def test_no_collision_when_ranges_are_ordered(self, mock_dur, mock_regions):
        mock_dur.return_value = 30.0
        mock_regions.return_value = []

        self.ctrl._user_ranges["A01"] = (1.0, 30.0)
        self.ctrl._user_ranges["A02"] = (31.0, 60.0)
        self.ctrl._user_ranges["A03"] = (61.0, 90.0)

        # Populate tree so validation has items
        self.ctrl._populate_table()
        count = self.ctrl._validate_range_collisions()
        self.assertEqual(count, 0)

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.behaviors.Behaviors.compute_duration")
    def test_collision_detected_when_ranges_overlap(self, mock_dur, mock_regions):
        """Overlapping ranges should be flagged as collisions.

        Bug context: Without collision detection, overlapping user ranges
        would silently create overlapping shots in the store.
        """
        mock_dur.return_value = 30.0
        mock_regions.return_value = []

        self.ctrl._user_ranges["A01"] = (1.0, 50.0)
        self.ctrl._user_ranges["A02"] = (40.0, 70.0)  # overlaps A01
        self.ctrl._user_ranges["A03"] = (80.0, 100.0)

        self.ctrl._populate_table()
        count = self.ctrl._validate_range_collisions()
        self.assertGreater(count, 0)

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.behaviors.Behaviors.compute_duration")
    def test_no_collision_when_ranges_are_contiguous(self, mock_dur, mock_regions):
        """Adjacent ranges where end == next_start should NOT collide.

        Bug: >= comparison treated contiguous (touching) ranges as
        overlapping, causing every auto-filled shot to show a collision
        when gap=0. Fixed to strict > comparison.
        """
        mock_dur.return_value = 30.0
        mock_regions.return_value = []

        self.ctrl._user_ranges["A01"] = (1.0, 30.0)
        self.ctrl._user_ranges["A02"] = (30.0, 60.0)  # touches A01 exactly
        self.ctrl._user_ranges["A03"] = (60.0, 90.0)  # touches A02 exactly

        self.ctrl._populate_table()
        count = self.ctrl._validate_range_collisions()
        self.assertEqual(count, 0, "Contiguous ranges should not be collisions")

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.behaviors.Behaviors.compute_duration")
    def test_a_collision_is_a_row_status_not_a_tint(self, mock_dur, mock_regions):
        """Both rows of an overlap say so in their row tooltip; the range
        cells stay untinted (2026-10-12: the colour coding "overlaps and is
        confusing")."""
        from qtpy.QtCore import Qt

        mock_dur.return_value = 30.0
        mock_regions.return_value = []

        self.ctrl._user_ranges["A01"] = (1.0, 50.0)
        self.ctrl._user_ranges["A02"] = (40.0, 70.0)  # overlaps A01
        self.ctrl._user_ranges["A03"] = (80.0, 100.0)

        self.ctrl._populate_table()
        self.ctrl._validate_range_collisions()

        tips = {}
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            step = item.data(0, Qt.UserRole)
            tips[step.step_id] = self.tree.row_tooltip(item) or ""
            self.assertEqual(item.background(COL_START).style(), Qt.NoBrush)
        self.assertIn("overlaps 'A02'", tips["A01"])
        self.assertIn("overlaps 'A01'", tips["A02"])
        self.assertEqual(tips["A03"], "")


class TestUserRangesPersistence(unittest.TestCase, _ControllerHarness):
    """Test that _user_ranges survive table rebuilds (Stage 3)."""

    def setUp(self):
        self.setup_controller()
        _fresh_store()

    def test_user_ranges_survive_populate(self):
        """User-entered ranges must persist after _populate_table() rebuild."""
        self.ctrl._user_ranges["A02"] = (200.0, 300.0)

        # Rebuild the table
        self.ctrl._populate_table()

        # Check that A02's range is written into the tree
        from qtpy.QtCore import Qt

        found = False
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            step_data = item.data(0, Qt.UserRole)
            if isinstance(step_data, BuilderStep) and step_data.step_id == "A02":
                start_text = item.text(COL_START)
                end_text = item.text(COL_END)
                self.assertIn("200", start_text)
                self.assertIn("300", end_text)
                found = True
        self.assertTrue(found, "A02 range not found in tree after rebuild")


class TestRangeReadOnlyPostBuild(unittest.TestCase, _ControllerHarness):
    """Test that Range column is read-only after build (Stage 7)."""

    def setUp(self):
        self.setup_controller()
        store = _fresh_store()
        # Simulate a built state by adding shots to the store
        store.define_shot("A01", 1, 31, ["obj_A01"])
        store.define_shot("A02", 31, 61, ["obj_A02"])
        store.define_shot("A03", 61, 91, ["obj_A03"])

    def test_is_built_returns_true(self):
        self.assertTrue(self.ctrl._is_built)

    def test_editable_flag_removed_post_build(self):
        """Parent rows should NOT have ItemIsEditable after build."""
        from qtpy.QtCore import Qt

        self.ctrl._populate_table()
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            flags = item.flags()
            self.assertFalse(
                flags & Qt.ItemIsEditable,
                f"Row {i} should not be editable post-build",
            )


class TestRangeAbsorption(unittest.TestCase, _ControllerHarness):
    """Test that a user range whose end consumes the next gap pushes it forward.

    Bug: When a user entered e.g. "100-500" on step 1 and gap boundaries were
    at [100, 200, 300], step 2 would still be placed at 200 (inside step 1's
    range) instead of being pushed past 500 + gap.
    Fixed: 2026-03-21
    """

    def setUp(self):
        self.setup_controller()
        _fresh_store()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.behaviors.Behaviors.compute_duration")
    def test_user_end_past_next_gap_pushes_downstream(self, mock_dur, mock_regions):
        """Step 2 must start at or after step 1's user-end + gap, not at gap boundary."""
        mock_dur.return_value = 30.0
        mock_regions.return_value = [
            {"name": "S", "start": 100.0, "end": 130.0, "objects": []},
            {"name": "S", "start": 200.0, "end": 230.0, "objects": []},
            {"name": "S", "start": 300.0, "end": 330.0, "objects": []},
        ]

        store = ShotStore.active()
        store.gap = 5.0

        # User pins step 1 with an end that consumes gap boundary at 200
        self.ctrl._user_ranges["A01"] = (100.0, 500.0)
        resolved = self.ctrl._resolve_ranges()

        # A01 is user-pinned
        self.assertEqual(resolved[0][1], 100.0)
        self.assertEqual(resolved[0][2], 500.0)
        self.assertTrue(resolved[0][3])

        # A02 must be at 505 (500 + 5 gap), NOT 200
        self.assertGreaterEqual(resolved[1][1], 505.0)
        # A03 must follow A02
        self.assertGreater(resolved[2][1], resolved[1][1])


class TestDetectController(unittest.TestCase, _ControllerHarness):
    """Test controller.detect() populates the table from scene detection."""

    def setUp(self):
        self.setup_controller()
        _fresh_store()
        # Add spn_gap mock to the UI
        spn_mock = MagicMock()
        spn_mock.value.return_value = 5.0
        self.ui.spn_gap = spn_mock
        self.ui.txt_csv_path = MagicMock()
        # Patch QMessageBox so confirmation dialog auto-confirms
        patcher = patch(
            "qtpy.QtWidgets.QMessageBox",
        )
        self._mock_msgbox = patcher.start()
        self._mock_msgbox.question.return_value = self._mock_msgbox.Yes
        self.addCleanup(patcher.stop)

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_detect_populates_steps_and_ranges(self, mock_regions):
        """detect() fills _steps and _user_ranges from detection results."""
        mock_regions.return_value = [
            {"name": "Shot 1", "start": 10.0, "end": 50.0, "objects": ["ctrl_A"]},
            {"name": "Shot 2", "start": 60.0, "end": 100.0, "objects": ["ctrl_B"]},
        ]
        self.ctrl.detect()

        self.assertEqual(len(self.ctrl._steps), 2)
        self.assertEqual(self.ctrl._steps[0].step_id, "Shot 1")
        self.assertEqual(self.ctrl._user_ranges["Shot 1"], (10.0, 50.0))
        self.assertEqual(self.ctrl._user_ranges["Shot 2"], (60.0, 100.0))

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_detect_ranges_are_editable_user_ranges(self, mock_regions):
        """Detection ranges are stored as user_ranges (non-dim, editable)."""
        mock_regions.return_value = [
            {"name": "Shot 1", "start": 10.0, "end": 50.0, "objects": []},
        ]
        self.ctrl.detect()

        # user_ranges has a complete (start, end) tuple
        rng = self.ctrl._user_ranges.get("Shot 1")
        self.assertIsNotNone(rng)
        self.assertEqual(rng, (10.0, 50.0))
        # _all_ranges_complete should be True
        self.assertTrue(self.ctrl._all_ranges_complete())

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_detect_clears_csv_path(self, mock_regions):
        """detect() clears the CSV path, entering detection mode."""
        mock_regions.return_value = [
            {"name": "S1", "start": 0.0, "end": 10.0, "objects": []},
        ]
        self.ctrl._csv_path = "/some/file.csv"
        self.ctrl.detect()

        self.assertEqual(self.ctrl._csv_path, "")
        self.assertTrue(self.ctrl._is_detection_mode)

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_detect_no_animation_clears_table(self, mock_regions):
        """detect() with no regions clears the table and shows a message.

        Bug: detect() returning early without clearing left stale CSV
        data visible after unchecking the CSV checkbox.
        Fixed: 2026-03-22
        """
        mock_regions.return_value = []
        self.ctrl.detect()

        self.assertEqual(self.ctrl._steps, [])
        self.assertEqual(self.ctrl._csv_path, "")

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_csv_after_detect_replaces_data(self, mock_regions):
        """Loading a CSV after detect replaces the detection data."""
        mock_regions.return_value = [
            {"name": "S1", "start": 0.0, "end": 10.0, "objects": []},
        ]
        self.ctrl.detect()
        self.assertTrue(self.ctrl._is_detection_mode)

        # Simulate CSV load
        self.ctrl._csv_path = "/some/file.csv"
        self.ctrl._steps = _make_steps("A01", "A02")
        self.assertFalse(self.ctrl._is_detection_mode)

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_detect_after_csv_replaces_data(self, mock_regions):
        """Detecting after CSV load replaces CSV data."""
        self.ctrl._csv_path = "/some/file.csv"
        self.ctrl._steps = _make_steps("A01")

        mock_regions.return_value = [
            {"name": "Shot 1", "start": 5.0, "end": 15.0, "objects": ["x"]},
        ]
        self.ctrl.detect()

        self.assertEqual(len(self.ctrl._steps), 1)
        self.assertEqual(self.ctrl._steps[0].step_id, "Shot 1")
        self.assertEqual(self.ctrl._csv_path, "")

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_all_ranges_complete_false_for_csv(self, mock_regions):
        """_all_ranges_complete() returns False when CSV steps lack user ranges."""
        mock_regions.return_value = []
        # Steps from setup_controller have no user_ranges
        self.ctrl._user_ranges.clear()
        self.assertFalse(self.ctrl._all_ranges_complete())


class TestLocalEditsCells(unittest.TestCase, _ControllerHarness):
    """Step names, descriptions and object names edit through Local Edits
    (``ManifestEditor``): always in force, recorded against the sheet's IDs,
    kept on the scene's store, never written into the loaded steps; Edits >
    Compare to Original Sheet shows the sheet as delivered, read-only, Build
    off."""

    SHEET = "/some/file.csv"

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()

    def _load(self, on=True):
        """Load the sheet; *on* False views the original sheet."""
        self.ctrl._load_data(_make_steps("A01", "A02", "A03"), csv_path=self.SHEET)
        self.ctrl._editor.view_original(not on)
        for _ in range(3):
            QtWidgets.QApplication.processEvents()

    def _commit(self, item, column, text):
        """Open the cell the way a double-click does, type, commit."""
        self.assertTrue(self.ctrl._editor.begin_edit(item, column))
        item.setText(column, text)  # what the editor's commit writes
        for _ in range(3):
            QtWidgets.QApplication.processEvents()

    def test_edits_are_in_force_by_default(self):
        """2026-10-10 ("the general idea is sound"): the edits are the
        manifest's own revision -- always applied and editable -- where an
        option, off by default, used to gate both."""
        self._load()
        self.assertTrue(
            self.ctrl._editor.begin_edit(self.tree.topLevelItem(0), COL_STEP)
        )
        self.assertIsNotNone(self.ctrl._editor._pending)

    def test_the_retired_option_leaves_the_users_settings(self):
        key = f"{self.ctrl._settings.namespace}/local_edits"
        qs = self.ctrl._settings.settings
        qs.setValue(key, True)
        self.addCleanup(qs.remove, key)
        self.setup_controller()
        self.assertFalse(qs.contains(key))

    def test_viewing_the_original_sheet_edits_nothing(self):
        self._load(on=False)
        parent = self.tree.topLevelItem(0)
        for col in (COL_STEP, COL_DESC):
            self.assertTrue(self.ctrl._editor.begin_edit(parent, col))
            self.assertIsNone(self.ctrl._editor._pending, "no editor opened")
        self.assertIn("another Edits mode", self.ui.footer.setText.call_args[0][0])

    def test_an_edit_runs_the_assessment_again_and_a_rename_wants_a_build(self):
        """Bug: a Local Edit left the last Assess up and marked Build due
        whatever it said, so every hide meant pressing Assess again ("once I
        hide shots, I have to re-assess every time"); and an Assess after a
        built step's rename turned Build off -- Assess never saw a rename, so
        it was never built.
        Fixed: 2026-10-11"""
        import pythontk as ptk

        self._load()
        ptk.ShotManifest(self.store).update(self.ctrl._steps, initial_shot_length=50)
        self.ctrl._redraw()
        self.ctrl.assess(skip_key_check=True)
        # Built; their missing objects are an artist's to add, not Build's.
        self.ui.b003.setEnabled.assert_called_with(False)

        def soon(note=""):  # the timer's work, now
            self.ctrl._reassess_note = note
            self.ctrl._reassess()

        with patch.object(self.ctrl, "_reassess_soon", side_effect=soon) as reassess:
            self._commit(self.tree.topLevelItem(0), COL_STEP, "Renamed")
        reassess.assert_called_once()
        footer = self.ui.footer.setText.call_args[0][0]
        self.assertTrue(footer.startswith("Renamed 'A01' to 'Renamed'"), footer)
        self.assertIn("Assessment:", footer)
        self.assertEqual(self.ctrl._last_results[0].updates, ["name"])
        self.ui.b003.setEnabled.assert_called_with(True)

    def test_the_original_view_shows_the_sheet_turns_build_off_and_loses_nothing(self):
        self._load()
        self._commit(self.tree.topLevelItem(0), COL_STEP, "Renamed")
        self.ctrl._editor.view_original(True)
        self.assertEqual(self.tree.topLevelItem(0).text(COL_STEP), "A01")
        self.ui.b003.setEnabled.assert_called_with(False)
        with patch.object(self.ctrl, "_ensure_steps") as ensure:
            self.ctrl.build()
        ensure.assert_not_called()  # refused before anything ran
        self.ctrl._editor.view_original(False)
        self.assertEqual(self.tree.topLevelItem(0).text(COL_STEP), "Renamed")
        self.assertEqual(
            self.store.manifest_edits[self.SHEET]["steps"]["A01"], {"name": "Renamed"}
        )

    def test_a_moved_sheet_keeps_its_edits_and_the_next_edit_re_keys_them(self):
        """Bug: the edit layer was found by the sheet's exact path, so a sheet
        moved or opened through another mount silently lost its edits
        (a production scene keeps its 5 name fixes under a personal Dropbox
        folder's path).
        Fixed: 2026-10-11 -- the path, else the one layer of that file name
        (``ManifestEdits.layer_key``); a save re-keys it to the new path."""
        self._load()
        self._commit(self.tree.topLevelItem(0), COL_STEP, "Renamed")
        moved = "D:/moved/elsewhere/file.csv"
        self.ctrl._load_data(_make_steps("A01", "A02", "A03"), csv_path=moved)
        for _ in range(3):
            QtWidgets.QApplication.processEvents()
        self.assertEqual(self.tree.topLevelItem(0).text(COL_STEP), "Renamed")
        self._commit(self.tree.topLevelItem(1), COL_DESC, "Moved on")
        self.assertEqual(list(self.store.manifest_edits), [moved])
        self.assertEqual(
            self.store.manifest_edits[moved]["steps"]["A01"], {"name": "Renamed"}
        )

    def test_description_edit_is_a_local_edit(self):
        self._load()
        self._commit(self.tree.topLevelItem(0), COL_ABOUT, "Updated description")  # the Description column (2026-12-01)
        self.assertEqual(self.ctrl._steps[0].description, "Updated description")
        self.assertEqual(self.ctrl._sheet_steps[0].description, "Content for A01")
        record = self.store.manifest_edits[self.SHEET]["steps"]["A01"]
        self.assertEqual(record, {"description": "Updated description"})

    def test_notes_are_a_hidden_column_a_local_edit_changes(self):
        """Revision 4.2 (2026-11-27): a comment is the sheet's Notes column, never a word;
        the panel shows it in a column hidden until shown, and an edit of it is a Local
        Edit, the sheet's own kept beside, drawn as a redline."""
        self._load()
        self.assertEqual(self.tree.headerItem().text(COL_NOTES), "Notes")
        self.assertTrue(self.tree.isColumnHidden(COL_NOTES), "hidden until shown")
        self._commit(self.tree.topLevelItem(0), COL_NOTES, "Mine")
        self.assertEqual(self.ctrl._steps[0].notes, "Mine")
        record = self.store.manifest_edits[self.SHEET]["steps"]["A01"]
        self.assertEqual(record, {"notes": "Mine"})
        self.assertTrue(self.tree.topLevelItem(0).font(COL_NOTES).italic(), "a redline")

    def test_rename_keeps_the_step_id_and_its_typed_range(self):
        """Bug (superseded): a rename rewrote ``step_id`` -- the step's shot
        binding -- so a renamed built step built a second shot.
        Fixed: 2026-10-06"""
        self._load()
        self.ctrl._user_ranges["A01"] = (10.0, 50.0)
        self._commit(self.tree.topLevelItem(0), COL_STEP, "Renamed")
        step = self.ctrl._steps[0]
        self.assertEqual((step.step_id, step.shot_name), ("A01", "Renamed"))
        self.assertEqual(self.ctrl._user_ranges["A01"], (10.0, 50.0))
        self.assertEqual(self.tree.topLevelItem(0).text(COL_STEP), "Renamed")

    def test_empty_or_taken_names_are_refused(self):
        self._load()
        for name in ("   ", "a02"):
            self._commit(self.tree.topLevelItem(0), COL_STEP, name)
            self.assertEqual(self.ctrl._steps[0].shot_name, "A01")
        self.assertNotIn(self.SHEET, self.store.manifest_edits)

    def test_a_closed_behavior_menu_is_deleted(self):
        """Bug: each click on an object's Behaviors cell parented a new menu
        to the cell's label and never deleted it -- one hidden menu kept per
        click until the table was next drawn.
        Fixed: 2026-10-10"""
        from qtpy.QtCore import QCoreApplication, QEvent
        from uitk.widgets.menu import Menu
        from tentacle.slots.tools._shot_manifest.manifest_data import (
            COL_BEHAVIORS,
        )

        self._load()
        chips = self.tree.itemWidget(self.tree.topLevelItem(0).child(0), COL_BEHAVIORS)
        for _ in range(2):
            chips.plus.click()  # opens the add menu; nothing ticked
            menus = chips.findChildren(Menu)
            self.assertEqual(len(menus), 1)
            menus[0].hide()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertEqual(chips.findChildren(Menu), [])

    def test_each_behavior_is_a_chip_coloured_by_its_state_with_its_own_menu(self):
        """The Behaviors cell, the Unity manifest's design: a chip a behavior,
        coloured by its state, its own tooltip; a click opens its own menu
        (on or off here, its mode for every row); + adds one.
        Added: 2026-11-23"""
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_BEHAVIORS

        self._load()
        child = self.tree.topLevelItem(0).child(0)
        chips = self.tree.itemWidget(child, COL_BEHAVIORS)
        obj = child.data(0, __import__("qtpy").QtCore.Qt.UserRole)
        self.assertEqual([c.property("behavior_raw") for c in chips.chips], list(obj.behaviors))
        self.assertTrue(all(c.toolTip() for c in chips.chips), "each its own tooltip")
        self.assertIsNotNone(chips.plus, "+ adds one")
        raw = obj.behaviors[0]
        self.ctrl._editor.set_behaviors("A01", obj, [b for b in obj.behaviors if b != raw])
        for _ in range(3):  # the table redraws on the next turn
            QtWidgets.QApplication.processEvents()
        # The redrawn row's object (Off types were struck as off, so the stale
        # one passed for a taken one).
        obj = self.tree.topLevelItem(0).child(0).data(0, QtCore.Qt.UserRole)
        self.assertNotIn(raw, obj.behaviors)
        states = {c.behavior: (c.state, c.struck) for c in self.ctrl._behavior_chips(obj, "A01")}
        self.assertEqual(states[raw], ("taken", True), "taken away here: struck, to give back with a click")

    def test_a_chip_on_an_unbuilt_step_says_to_build_never_built(self):
        """Bug: a chip said "built" on a step with no shot: the panel judged
        the chip itself, and an existing object of an unbuilt step assesses
        valid. Fixed: 2026-11-23 -- pythontk's ``StepStatus.behavior_states``
        judges it; the panel draws it."""
        from pythontk import ObjectStatus, StepStatus
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_BEHAVIORS

        self.addCleanup(self.ctrl._settings.clear, "keyed_behaviors")
        self.addCleanup(self.ctrl._settings.clear, "marked_behaviors")
        self._load()
        child = self.tree.topLevelItem(0).child(0)
        obj = child.data(0, QtCore.Qt.UserRole)
        for name in obj.behaviors:
            self.ctrl._set_behavior_mode(name, "key")
        # What Assess says of an unbuilt step whose object is in the scene.
        found = ObjectStatus(obj.name, True, "valid", list(obj.behaviors))
        self.ctrl._last_results = [StepStatus("A01", built=False, objects=[found])]
        self.ctrl._apply_assessment(self.ctrl._last_results)
        cell = self.tree.itemWidget(self.tree.topLevelItem(0).child(0), COL_BEHAVIORS)
        self.assertTrue(cell.shown)
        for chip in cell.shown:
            self.assertEqual(chip.state, "to_build", chip)
            self.assertNotIn("built)", chip.line.replace("to build", ""))
            self.assertIn("●", chip.text, "the note's glyph leads it")

    def test_a_marked_behaviors_chip_says_so_on_its_face(self):
        """Marker and Key read alike in the cell (both green, the tooltip
        alone told them apart). Fixed: 2026-11-23 -- a marked type's chip
        leads with the marker's glyph."""
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_BEHAVIORS, ManifestData

        self.addCleanup(self.ctrl._settings.clear, "marked_behaviors")
        self.addCleanup(self.ctrl._settings.clear, "keyed_behaviors")
        self._load()
        obj = self.tree.topLevelItem(0).child(0).data(0, QtCore.Qt.UserRole)
        self.assertEqual(sorted(obj.behaviors), ["hide", "show"])  # one family: one mode
        def chips():  # the redrawn row's
            return self.tree.itemWidget(self.tree.topLevelItem(0).child(0), COL_BEHAVIORS).shown

        self.ctrl._set_behavior_mode("show", "marker")
        for chip in chips():
            self.assertIn(ManifestData.MARKED_GLYPH, chip.text, chip)
        self.ctrl._set_behavior_mode("show", "key")
        for chip in chips():
            self.assertNotIn(ManifestData.MARKED_GLYPH, chip.text, chip)

    def test_a_familys_chips_read_as_one_behavior_with_a_suffix(self):
        """User 2026-11-23: consolidate the behaviors, a suffix saying how one
        is set (the Unity manifest's chips). Added: 2026-11-24 -- show and
        hide are one Visibility (pythontk ``Behaviors.family_of``): their chips
        read *Show* / *Hide*, and one chip's mode sets both."""
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_BEHAVIORS

        self.addCleanup(self.ctrl._settings.clear, "keyed_behaviors")
        self.addCleanup(self.ctrl._settings.clear, "marked_behaviors")
        self._load()
        cell = self.tree.itemWidget(self.tree.topLevelItem(0).child(0), COL_BEHAVIORS)
        self.assertEqual(
            {c.behavior: c.text for c in cell.shown},
            {"show": "Show", "hide": "Hide"},
        )
        self.ctrl._set_behavior_mode("hide", "key")  # Key for Every Row on one chip
        self.assertEqual(self.ctrl._keyed_behaviors(), frozenset({"show", "hide"}))

    def test_an_off_types_chip_offers_its_mode_even_on_a_locked_step(self):
        """Bug: every chip stayed struck whatever was clicked -- every type
        was Off (the default), its menu led with a per-object toggle that
        changes nothing an Off type shows, and a locked step's chip opened no
        menu at all. Fixed: 2026-11-24 -- the Unity manifest's menu: an Off
        type offers its mode, a build option no step lock refuses."""
        self.addCleanup(self.ctrl._settings.clear, "keyed_behaviors")
        self.addCleanup(self.ctrl._settings.clear, "marked_behaviors")
        self._load()
        obj = self.tree.topLevelItem(0).child(0).data(0, QtCore.Qt.UserRole)
        raw = obj.behaviors[0]
        self.ctrl._set_behavior_mode(raw, "off")
        opened = []

        def chip_menu():
            with (
                patch.object(QtWidgets.QMenu, "popup", lambda menu, _pos: opened.append(menu)),
                patch.object(self.ctrl, "_refused", return_value=True),  # a locked step
            ):
                self.ctrl._chip_menu(obj, "A01", raw, QtCore.QPoint(), self.tree)
            return {a.text(): a for a in opened[-1].actions() if a.text()}

        items = chip_menu()
        self.assertFalse([t for t in items if t.startswith("Turn ")], "no per-object toggle on an Off type")
        self.assertTrue(items["Off"].isChecked())
        items["Key"].trigger()
        self.assertEqual(self.ctrl._behavior_mode(raw), "key")
        chip = next(c for c in self.ctrl._behavior_chips(obj, "A01") if c.behavior == raw)
        self.assertFalse(chip.struck, chip)
        items = chip_menu()
        self.assertIn("Turn Off", items, "a keyed type: the per-object toggle")
        with patch.object(self.ctrl._editor, "set_behaviors") as edited, patch.object(
            self.ctrl, "_refused", return_value=True
        ):
            items["Turn Off"].trigger()
        edited.assert_not_called()  # the locked step refuses the object's own edit

    def test_the_plus_shows_only_where_the_kind_has_more_to_give(self):
        """A + whose menu could only say "Nothing more to give" (CODE_STANDARD
        section 15: a control with no function is hidden). Fixed: 2026-11-23"""
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_BEHAVIORS

        self._load()
        child = self.tree.topLevelItem(0).child(0)
        obj = child.data(0, QtCore.Qt.UserRole)
        cell = self.tree.itemWidget(child, COL_BEHAVIORS)
        cell.setProperty("choices", list(obj.behaviors))  # its kind has nothing more
        self.ctrl._color_behavior_chips(obj, cell, step_id="A01")
        self.assertIsNone(cell.plus)
        cell.setProperty("choices", list(obj.behaviors) + ["highlight"])
        self.ctrl._color_behavior_chips(obj, cell, step_id="A01")
        self.assertIsNotNone(cell.plus)

    def test_the_plus_lists_each_behaviors_children_the_build_keys(self):
        """Revision 5 (the user's OK, 2026-11-29): under each behavior, the + offers its children
        as ready-made entries -- only those whose settings this Build keys (``EffectRecipe.ROW_SETTINGS``:
        a ring or an outline is the tool's that runs the steps, so it is not offered here). Ticking
        one adds the behavior with those settings, one Local Edit, and its chip says the child."""
        import pythontk as ptk
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_BEHAVIORS

        self._load()
        child = self.tree.topLevelItem(0).child(0)
        obj = child.data(0, QtCore.Qt.UserRole)
        cell = self.tree.itemWidget(child, COL_BEHAVIORS)
        obj.behaviors = [b for b in obj.behaviors if b not in ("show", "highlight")]  # both to give
        cell.setProperty("choices", ["show", "highlight"])
        offered = self.ctrl._add_entries(obj, cell.property("choices"))
        for raw, title, settings in offered:
            with self.subTest(raw=raw, title=title):
                self.assertTrue(set(settings) <= set(ptk.EffectRecipe.ROW_SETTINGS), settings)
        self.assertNotIn("A ring around it", [title for _r, title, _s in offered])
        self.assertIn(("show", "Show", {}), offered)
        self.assertIn(("show", "At once", {"fade": "0"}), offered)
        self.assertIn(("highlight", "Highlight", {}), offered)
        with patch.object(self.ctrl._editor, "set_behaviors") as edited:
            self.ctrl._add_chosen("A01", obj, [("show", {"fade": "0"})])
        edited.assert_called_once_with("A01", obj, list(obj.behaviors) + ["show"], settings={"show": {"fade": "0"}})

    def test_a_chip_says_the_child_its_look_settings_make(self):
        self.assertEqual(self.ctrl._chip_name("show", {"fade": "0"}), "Show at once")
        self.assertEqual(self.ctrl._chip_name("show", {}), "Show")
        self.assertEqual(self.ctrl._chip_name("ghost", {"opacity": "0.3", "edge": "0.8"}), "Ghost opacity, framed",
                         "several children, each named, between commas")
        self.assertEqual(self.ctrl._chip_name("set_clip", {}), "Set Clip", "a behavior no block names")

    def test_the_behaviors_column_holds_its_chips(self):
        """The column stayed 110 px whatever its chips needed: they clipped.
        Fixed: 2026-11-23 -- sized from them, within bounds; past the bound a
        chip is elided (test_behavior_chips)."""
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_BEHAVIORS
        from tentacle.slots.tools._shot_manifest.table_presenter import ManifestTableMixin

        self._load()
        low, high = ManifestTableMixin.BEHAVIORS_WIDTH
        cell = self.tree.itemWidget(self.tree.topLevelItem(0).child(0), COL_BEHAVIORS)
        width = self.tree.header().sectionSize(COL_BEHAVIORS)
        self.assertEqual(width, min(max(cell.preferred_width(), low), high))

    def test_the_behaviors_column_follows_chips_an_assessment_grows(self):
        """Bug: the column was sized only as the table was built; a chip an
        assessment redrew in place (a type set to Marker leads with its glyph)
        read cut off until the next full redraw. Fixed: 2026-11-27 -- fitted
        again after each assessment."""
        from pythontk import ObjectStatus, StepStatus
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_BEHAVIORS
        from tentacle.slots.tools._shot_manifest.table_presenter import ManifestTableMixin

        self._load()
        low, high = ManifestTableMixin.BEHAVIORS_WIDTH
        child = self.tree.topLevelItem(0).child(0)
        obj = child.data(0, QtCore.Qt.UserRole)
        cell = self.tree.itemWidget(child, COL_BEHAVIORS)
        before = cell.preferred_width()
        drawn = self.ctrl._behavior_chips

        def longer(o, step_id=None):  # what a longer state says on the chip's face
            return [c._replace(text=c.text + " (a longer state)") for c in drawn(o, step_id)]

        results = [StepStatus("A01", built=True, objects=[ObjectStatus(obj.name, True, "valid", list(obj.behaviors))])]
        self.ctrl._last_results = results
        with patch.object(self.ctrl, "_behavior_chips", side_effect=longer):
            self.ctrl._apply_assessment(results)
        self.assertGreater(cell.preferred_width(), before)
        width = self.tree.header().sectionSize(COL_BEHAVIORS)
        self.assertEqual(width, min(max(cell.preferred_width(), low), high))


class TestTheSheetFieldSaysASheetChangedSinceItWasRead(unittest.TestCase, _ControllerHarness):
    """The maintainer (2026-11-27): the sheet field coloured for a broken link or an outdated sheet, a re-read
    button left of it only while it helps -- as the Unity Manifest's source row."""

    def setUp(self):
        import pythontk as ptk

        self.setup_controller()
        tmp = ptk.TempArtifacts("mtk_manifest_sheet_watch", policy="scoped")
        self.addCleanup(tmp.cleanup)
        self.csv = os.path.join(tmp.dir_path(), "sheet.csv")
        with open(self.csv, "w", encoding="utf-8", newline="") as fh:
            fh.write("Step,Step Contents,Asset Names\nA01.),Red Door fades in,\n")

    def test_a_changed_file_turns_the_field_amber_and_offers_reload_and_a_link_always_offers_it(self):
        ctrl = self.ctrl
        ctrl._csv_path = self.csv
        ctrl._watch_csv(self.csv)
        self.assertFalse(ctrl._csv_reload_on, "read just now: nothing to read again")
        self.assertIn(self.csv.replace("\\", "/"), [f.replace("\\", "/") for f in ctrl._csv_watcher.files()])
        ctrl._on_csv_file_changed(self.csv)
        self.assertFalse(ctrl._csv_reload_on, "the same stamp: no change")

        ctrl._csv_stamp = (0.0, 0)  # as if read before the save below
        ctrl.ui.txt_csv_path.set_action_color.reset_mock()
        ctrl._on_csv_file_changed(self.csv)
        ctrl.ui.txt_csv_path.set_action_color.assert_called_with("warning")
        self.assertTrue(ctrl._csv_reload_on, "Reload shows while it helps")

        ctrl._watch_csv("https://example.com/sheet.csv")
        self.assertTrue(ctrl._csv_reload_on, "a link's change cannot be seen: Reload always")
        self.assertEqual(ctrl._csv_watcher.files(), [], "nothing on disk to watch")
        ctrl._watch_csv("")
        self.assertFalse(ctrl._csv_reload_on, "the scene's own shots: nothing to read")


class TestTheSheetsOptionsLiveOnTheScene(unittest.TestCase, _ControllerHarness):
    """Bug: a sheet's mapping-template options were kept per user, so a scene
    reopened on its sheet read it another way than it was built
    (a production scene, built with Object Case = upper, read As written:
    every built object missing, all 5 Local Edits stale).
    Fixed: 2026-10-12 (maintainer) -- per sheet, on the scene, beside its
    Local Edits; the user's own options only seed a sheet the scene never read."""

    CSV = "Step,Step Contents,Asset Names\nA01.),Red Door fades in,\n"

    def setUp(self):
        import json
        import maya.cmds as cmds
        import pythontk as ptk

        cmds.file(new=True, force=True)
        cmds.polyCube(name="RED_DOOR")
        self.setup_controller()
        self.store = _fresh_store()
        p = patch(
            "mayatk.anim_utils.shots._shots.ShotStore.active", return_value=self.store
        )
        p.start()
        self.addCleanup(p.stop)
        tmp = ptk.TempArtifacts("mtk_manifest_sheet_options", policy="scoped")
        self.addCleanup(tmp.cleanup)
        self.csv = os.path.join(tmp.dir_path(), "sheet.csv")
        with open(self.csv, "w", encoding="utf-8", newline="") as fh:
            fh.write(self.CSV)
        key = "mapping_options/default"
        self.addCleanup(self.ctrl._settings.setValue, key, "")
        self._user = lambda values: self.ctrl._settings.setValue(
            key, json.dumps(values)
        )
        _mock_undo_info(self)

    def _open(self):
        """A panel opening on the scene: a fresh controller, the default
        template, the scene's sheet loaded as ``_open_scene_source`` loads it."""
        self.setup_controller()
        self.ctrl._apply_mapping("default", persist=False)
        self.assertTrue(self.ctrl._load_csv(self.store.source_csv or self.csv))
        return [o.name for o in self.ctrl._steps[0].objects]

    def test_a_reopened_scene_reads_its_sheet_as_it_was_built(self):
        self._user({"object_case": "upper"})
        self.assertEqual(self._open(), ["RED_DOOR"])
        self.ctrl.build()
        self.assertEqual(
            self.store.manifest_options[self.csv]["values"]["object_case"], "upper"
        )
        self._user({})  # the user's own options since: As written
        self.assertEqual(self._open(), ["RED_DOOR"], "read as it was built")
        self.ctrl.assess(skip_key_check=True)
        found = {o.name: o.exists for r in self.ctrl._last_results for o in r.objects}
        self.assertEqual(found, {"RED_DOOR": True})

    def test_a_sheet_the_scene_never_read_takes_the_users_options(self):
        self._user({"object_case": "upper"})
        self.assertEqual(self._open(), ["RED_DOOR"])
        self.assertEqual(self.store.manifest_options, {}, "reading writes nothing")
        self._user({})
        self.assertEqual(self._open(), ["Red_Door"])

    def test_a_sheet_written_in_cells_is_read_with_its_own_template(self):
        """The format's own starter sheet, under a new user's template (the tolerant default),
        did not load: "Column 'description' not found in header row". A sheet in cells names
        the template it is written for; the user's own stays theirs. Added: 2026-11-25"""
        from pythontk.core_utils.engines.shots.manifest.mapping import Mapping

        starter = str(Mapping.starter_sheet("interactive"))
        self.setup_controller()
        self.ctrl._apply_mapping("default", persist=False)
        self.assertTrue(self.ctrl._load_csv(starter))
        self.assertEqual(self.ctrl._mapping_name, "interactive")
        self.assertEqual(self.ctrl._user_template, "default", "shown for this sheet, never saved as the user's")
        self.assertEqual(self.ctrl._steps[0].step_id, "IN_01")
        self.assertEqual(self.store.manifest_options, {}, "reading writes nothing")
        # A sheet of sentences names no template: the user's reads it, as before.
        self.assertTrue(self.ctrl._load_csv(self.csv))
        self.assertEqual(self.ctrl._mapping_name, "default")

    def test_an_option_changed_for_the_sheet_is_the_scenes(self):
        self._open()
        self.ctrl._on_option_changed("object_case", "upper")
        self.assertEqual(
            self.store.manifest_options[self.csv]["values"]["object_case"], "upper"
        )
        self._user({})
        self.assertEqual(self._open(), ["RED_DOOR"])

    def _other_sheet(self, text):
        """A second sheet beside the first, browsed to as the user would."""
        path = os.path.join(os.path.dirname(self.csv), "other.csv")
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        self.ctrl.ui.txt_csv_path.text.return_value = path  # the field holds it
        return path

    def test_a_sheet_the_scene_never_read_takes_the_users_template(self):
        """Bug: a template switched in for one sheet's record stayed current,
        so the next sheet -- one the scene had never read -- was read with it,
        not with the user's own.
        Fixed: 2026-10-12"""
        import shutil
        import pythontk as ptk
        from pythontk.core_utils.engines.shots.manifest import mapping

        tmp = ptk.TempArtifacts("mtk_manifest_templates", policy="scoped")
        self.addCleanup(tmp.cleanup)
        folder = tmp.dir_path()
        default = os.path.join(os.path.dirname(mapping.__file__), "default.json")
        for name in ("mine", "theirs"):
            shutil.copy(default, os.path.join(folder, f"{name}.json"))
        self.ctrl._mapping_dir = folder
        self.ctrl._apply_mapping("mine", persist=False)
        ptk.ManifestEdits.set_sheet_options(self.store, self.csv, "theirs", {})
        self.assertTrue(self.ctrl._load_csv(self.csv))
        self.assertEqual(self.ctrl._mapping_name, "theirs", "precondition: its record")

        self.assertTrue(self.ctrl._load_csv(self._other_sheet(self.CSV)))
        self.assertEqual(self.ctrl._mapping_name, "mine")

    def test_a_sheet_that_fails_to_load_leaves_the_shown_sheets_record(self):
        """Bug: a sheet that read no step was refused, but its own options
        stayed adopted, so a Build then recorded them on the sheet still
        shown (Object Case upper -> As written).
        Fixed: 2026-10-12"""
        self._user({"object_case": "upper"})
        self._open()
        self.ctrl.build()
        self._user({})  # the user's own since: As written
        other = self._other_sheet("Step,Step Contents,Asset Names\n")
        self.assertFalse(self.ctrl._load_csv(other), "precondition: no step read")
        self.ctrl.build()
        self.assertEqual(
            self.store.manifest_options[self.csv]["values"].get("object_case"),
            "upper",
        )

    def test_an_option_set_after_a_sheet_read_no_step_reads_that_sheet(self):
        """Bug: the field said to set the sheet's Step IDs, but the option
        change read the sheet shown before again and recorded it there.
        Fixed: 2026-10-12"""
        self._user({"step_ids": "classic"})  # reads the A01.) sheet shown
        self._open()
        other = self._other_sheet(
            "Step,Step Contents,Asset Names\nIN_01,Red Door fades in,\n"
        )
        self.assertFalse(self.ctrl._load_csv(other), "precondition: no step read")
        self.ctrl._on_option_changed("step_ids", "numbered")
        self.assertEqual(self.ctrl._csv_path, other)
        self.assertEqual([s.step_id for s in self.ctrl._steps], ["IN_01"])
        self.assertNotIn(self.csv, self.store.manifest_options, "not that sheet's")


class TestRowTags(unittest.TestCase, _ControllerHarness):
    """Colour tags on the step rows, picked from the real context menu: the
    user's kept on the scene's store under the sheet (never a Local Edit),
    the template's ``color_by`` shown under them."""

    SHEET = "/some/tagged.csv"

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.tags = self.ctrl._row_tags

    def _load(self, steps=None):
        steps = steps or _make_steps("A01", "A02", "A03")
        self.ctrl._load_data(steps, csv_path=self.SHEET)
        return [self.tree.topLevelItem(i) for i in range(len(steps))]

    def _pick(self, item, swatch):
        """Right-click step row *item*, click swatch *swatch* (0: clear)."""
        from qtpy.QtCore import Qt
        from qtpy.QtTest import QTest
        from qtpy.QtWidgets import QMenu, QWidgetAction

        def chosen(menu, *_args):
            row = next(  # the swatch row; the menu's section titles are widget actions too
                a.defaultWidget()
                for a in menu.actions()
                if isinstance(a, QWidgetAction) and hasattr(a.defaultWidget(), "swatches")
            )
            QTest.mouseClick(row.swatches[swatch], Qt.LeftButton)
            return None

        with patch.object(self.tree, "itemAt", return_value=item):
            with patch.object(QMenu, "exec_", chosen):
                self.ctrl._show_item_menu(self.tree.visualItemRect(item).center())

    def _shown(self, items):
        return [self.tags.shown_tag(item) for item in items]

    def test_a_pick_tags_the_selected_steps_and_survives_a_reload(self):
        a01, a02, a03 = self._load()
        self.tree.clearSelection()
        a01.setSelected(True)
        a03.setSelected(True)
        self._pick(a01, 3)
        self.assertEqual(
            self.store.manifest_tags, {self.SHEET: {"A01": "tag3", "A03": "tag3"}}
        )
        self.assertNotIn(self.SHEET, self.store.manifest_edits, "not a Local Edit")
        self.assertEqual(self._shown(self._load()), ["tag3", None, "tag3"])

    def test_an_unselected_step_is_tagged_alone(self):
        a01, a02, _a03 = self._load()
        self.tree.clearSelection()
        a01.setSelected(True)
        self._pick(a02, 1)
        self.assertEqual(self.store.manifest_tags[self.SHEET], {"A02": "tag1"})

    def test_a_closed_item_menu_is_not_kept(self):
        """Bug: every right-click parented a fresh ``QMenu`` to the tree and
        never deleted it, so each menu (swatch row and all) lived as long as
        the panel.
        Fixed: 2026-10-09"""
        from qtpy.QtCore import QCoreApplication, QEvent, Qt
        from qtpy.QtWidgets import QMenu

        a01, _a02, _a03 = self._load()
        for swatch in (1, 2, 0):
            self._pick(a01, swatch)
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertEqual(
            self.tree.findChildren(QMenu, "", Qt.FindDirectChildrenOnly), []
        )

    def test_object_rows_show_their_steps_colour(self):
        a01, _a02, _a03 = self._load()
        self._pick(a01, 4)
        self.assertEqual(self.tags.shown_tag(a01.child(0)), "tag4")

    def test_color_by_section_shows_under_the_users_pick(self):
        """The template's ``color_by``: each section its own colour -- the
        next section a far hue, never the neighbouring one (tag4 after tag1:
        ``Palette.contrast_order``); a pick shows over it, and clearing the
        pick shows the section's again."""
        steps = _make_steps("A01", "A02", "B01")
        steps[2].section = "B"
        self.ctrl._active_mapping = {"color_by": "section"}
        a01, a02, b01 = self._load(steps)
        self.assertEqual(self._shown((a01, a02, b01)), ["tag1", "tag1", "tag4"])
        self._pick(a02, 5)
        self.assertEqual(self.tags.shown_tag(a02), "tag5")
        self._pick(a02, 0)
        self.assertEqual(self.tags.shown_tag(a02), "tag1")
        self.assertNotIn(self.SHEET, self.store.manifest_tags)


class TestBuildDetectionMode(unittest.TestCase, _ControllerHarness):
    """Test that build() in detection mode short-circuits and passes remove_missing=False."""

    def setUp(self):
        self.setup_controller()
        _fresh_store()
        self.ui.spn_gap = MagicMock(value=MagicMock(return_value=5.0))
        self.ui.txt_csv_path = MagicMock()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    @patch("qtpy.QtWidgets.QMessageBox")
    def test_build_after_detect_uses_detection_ranges(
        self, mock_msgbox, mock_active, mock_manifest_cls, mock_regions
    ):
        """build() after detect() uses pre-filled ranges and remove_missing=False."""
        # Make QMessageBox.question return Yes so detect() proceeds
        mock_msgbox.question.return_value = mock_msgbox.Yes

        # During detect(), ShotStore.active() must return a real-ish store
        # so _detect_regions reads use_selected_keys=False correctly.
        detect_store = _fresh_store()
        mock_active.return_value = detect_store

        mock_regions.return_value = [
            {"name": "S1", "start": 10.0, "end": 50.0, "objects": ["obj_A"]},
            {"name": "S2", "start": 60.0, "end": 100.0, "objects": ["obj_B"]},
        ]
        self.ctrl.detect()

        # Confirm detection mode is active
        self.assertTrue(self.ctrl._is_detection_mode)
        self.assertTrue(self.ctrl._all_ranges_complete())

        # Mock the ShotManifest instance returned by the constructor
        mock_store = _fresh_store()
        mock_active.return_value = mock_store

        mock_builder = MagicMock()
        mock_builder.sync.return_value = (
            {"S1": "created", "S2": "created"},
            {"applied": [], "skipped": []},
            [],
        )
        mock_manifest_cls.return_value = mock_builder

        _mock_undo_info(self)

        self.ctrl.build()

        # Verify sync was called with the detection ranges and remove_missing=False
        mock_builder.sync.assert_called_once()
        _, kwargs = mock_builder.sync.call_args
        self.assertFalse(kwargs["remove_missing"])
        self.assertEqual(kwargs["ranges"], {"S1": (10.0, 50.0), "S2": (60.0, 100.0)})


class TestAllRangesCompleteBothComponents(unittest.TestCase, _ControllerHarness):
    """Verify _all_ranges_complete checks both start and end."""

    def setUp(self):
        self.setup_controller()

    def test_none_start_returns_false(self):
        """A range with (None, 50.0) is not complete."""
        self.ctrl._user_ranges["A01"] = (None, 50.0)
        self.ctrl._user_ranges["A02"] = (10.0, 60.0)
        self.ctrl._user_ranges["A03"] = (70.0, 100.0)
        self.assertFalse(self.ctrl._all_ranges_complete())

    def test_none_end_returns_false(self):
        """A range with (10.0, None) is not complete."""
        self.ctrl._user_ranges["A01"] = (10.0, None)
        self.ctrl._user_ranges["A02"] = (50.0, 80.0)
        self.ctrl._user_ranges["A03"] = (90.0, 120.0)
        self.assertFalse(self.ctrl._all_ranges_complete())

    def test_both_present_returns_true(self):
        """All ranges with (start, end) returns True."""
        self.ctrl._user_ranges["A01"] = (0.0, 30.0)
        self.ctrl._user_ranges["A02"] = (40.0, 70.0)
        self.ctrl._user_ranges["A03"] = (80.0, 110.0)
        self.assertTrue(self.ctrl._all_ranges_complete())

    def test_empty_steps_returns_false(self):
        """No steps means ranges can't be complete."""
        self.ctrl._steps = []
        self.assertFalse(self.ctrl._all_ranges_complete())


class TestUseSelectedKeysGuard(unittest.TestCase, _ControllerHarness):
    """Verify build() aborts when use_selected_keys is on but no keys are selected.

    Bug: _detect_regions correctly showed a warning and returned [], but
    _resolve_ranges fell through to sequential placement from cursor=1.0,
    generating fallback ranges.  build() then proceeded to sync().
    Fixed: 2025-07-25
    """

    def setUp(self):
        self.setup_controller()
        store = _fresh_store()
        store.detection_mode = "all"
        store.detection_threshold = 5.0
        store.gap = 0.0
        self.ui.spn_gap = MagicMock(value=MagicMock(return_value=5.0))
        self.ui.txt_csv_path = MagicMock()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
        return_value=[],
    )
    def test_resolve_ranges_returns_empty_when_no_selected_keys(self, _mock_sel):
        """_resolve_ranges must return [] when use_selected_keys is on and no keys found."""
        self.ctrl._cached_gaps = None
        resolved = self.ctrl._resolve_ranges()
        self.assertEqual(resolved, [])

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
        return_value=[],
    )
    def test_resolve_ranges_empty_even_with_user_ranges(self, _mock_sel):
        """_resolve_ranges returns [] even when some steps have user-entered ranges.

        Bug: The guard checked `not self._user_ranges`, so pre-existing CSV
        ranges caused the guard to be bypassed and sequential fallback to generate
        ranges for the remaining steps.
        Fixed: 2026-03-23
        """
        self.ctrl._user_ranges = {"A01": (10.0, 50.0)}
        self.ctrl._cached_gaps = None
        resolved = self.ctrl._resolve_ranges()
        self.assertEqual(resolved, [])

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
        return_value=[],
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_build_aborts_when_no_selected_keys(
        self, mock_active, mock_manifest_cls, _mock_sel
    ):
        """build() must not call sync() when use_selected_keys yields no regions."""
        mock_active.return_value = _fresh_store()
        mock_active.return_value.detection_mode = "all"

        mock_builder = MagicMock()
        mock_manifest_cls.return_value = mock_builder

        _mock_undo_info(self)

        self.ctrl._cached_gaps = None
        self.ctrl.build()

        mock_builder.sync.assert_not_called()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
        return_value=[],
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_build_aborts_even_with_complete_user_ranges(
        self, mock_active, mock_manifest_cls, _mock_sel
    ):
        """build() aborts when use_selected_keys is on, even if all ranges are complete.

        Bug: _all_ranges_complete() returned True when CSV provided full ranges,
        causing build to bypass _resolve_ranges entirely and use stale ranges.
        Fixed: 2026-03-23
        """
        # All steps have complete user ranges (simulates CSV with full ranges)
        self.ctrl._user_ranges = {
            "A01": (10.0, 50.0),
            "A02": (60.0, 100.0),
            "A03": (110.0, 150.0),
        }
        self.assertTrue(self.ctrl._all_ranges_complete())

        mock_store = _fresh_store()
        mock_store.detection_mode = "all"
        mock_active.return_value = mock_store

        mock_builder = MagicMock()
        mock_manifest_cls.return_value = mock_builder

        _mock_undo_info(self)

        self.ctrl._cached_gaps = None
        self.ctrl.build()

        mock_builder.sync.assert_not_called()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
    )
    def test_resolve_ranges_no_sequential_fallback_with_partial_regions(self, mock_sel):
        """_resolve_ranges must not add sequential-placement entries for steps
        that have no matching detected region when use_selected_keys is on.

        Bug: When use_selected_keys=True and 2 selected-key regions were
        found for 28 CSV steps, the remaining 26 steps received sequential
        fallback ranges starting at the cursor.  This made it appear as if
        all steps had valid ranges even though only 2 key regions existed.
        Fixed: 2026-03-23
        """
        mock_sel.return_value = [
            {"name": "R1", "start": 0.0, "end": 400.0, "objects": ["obj"]},
        ]
        self.ctrl._cached_gaps = None
        resolved = self.ctrl._resolve_ranges()

        # Only 1 detected region -> at most 1 step should have a range.
        self.assertEqual(len(resolved), 1, "Extra steps received fallback ranges")
        self.assertEqual(resolved[0][0], "A01")

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_build_only_syncs_resolved_steps_in_selected_keys_mode(
        self, mock_active, mock_manifest_cls, mock_sel
    ):
        """build() must only sync steps that received resolved ranges.

        Bug: update() created shots for all 28 CSV steps using its own
        sequential cursor fallback even though only a few key regions
        existed.
        Fixed: 2026-03-23
        """
        mock_sel.return_value = [
            {"name": "R1", "start": 0.0, "end": 400.0, "objects": ["obj"]},
        ]

        mock_store = _fresh_store()
        mock_store.detection_mode = "all"
        mock_active.return_value = mock_store

        mock_builder = MagicMock()
        mock_builder.sync.return_value = (
            {"A01": "created"},
            {"applied": [], "skipped": []},
            [],
        )
        mock_manifest_cls.return_value = mock_builder

        _mock_undo_info(self)

        self.ctrl._cached_gaps = None
        self.ctrl.build()

        # sync() should be called with only the steps that have ranges
        mock_builder.sync.assert_called_once()
        synced_steps = mock_builder.sync.call_args[0][0]
        synced_ids = [s.step_id for s in synced_steps]
        self.assertEqual(synced_ids, ["A01"])


class TestMappingCombo(unittest.TestCase, _ControllerHarness):
    """Integration tests for JSON mapping combo on the controller."""

    def setUp(self):
        self.setup_controller()

    def test_mapping_combo_exists(self):
        """Controller has a _cmb_mapping combo after init."""
        self.assertTrue(hasattr(self.ctrl, "_cmb_mapping"))
        self.assertIsNotNone(self.ctrl._cmb_mapping)

    def test_active_mapping_defaults_to_none(self):
        """No mapping is active by default."""
        self.assertIsNone(self.ctrl._active_mapping)

    def test_on_mapping_changed_sets_active(self):
        """Selecting a mapping name loads the JSON dict."""
        import os
        import shutil
        import json

        tmp = tempfile.mkdtemp()
        try:
            data = {"columns": {"step_id": ["ID"]}}
            path = os.path.join(tmp, "test_map.json")
            with open(path, "w") as f:
                json.dump(data, f)
            self.ctrl._mapping_dir = tmp
            self.ctrl._load_csv = MagicMock()
            self.ctrl._on_mapping_changed("test_map")
            self.assertIsNotNone(self.ctrl._active_mapping)
            self.assertEqual(self.ctrl._active_mapping["columns"]["step_id"], ["ID"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_on_mapping_changed_none_clears(self):
        """Selecting '(none)' clears the active mapping."""
        self.ctrl._active_mapping = {"columns": {}}
        self.ctrl._load_csv = MagicMock()
        self.ctrl._on_mapping_changed("(none)")
        self.assertIsNone(self.ctrl._active_mapping)

    def test_on_mapping_changed_reparses_csv(self):
        """Changing mapping re-parses the current CSV."""
        self.ctrl._csv_path = "/fake/path.csv"
        self.ctrl._load_csv = MagicMock()
        self.ctrl._active_mapping = None
        self.ctrl._on_mapping_changed("(none)")
        self.ctrl._load_csv.assert_called_once_with("/fake/path.csv")

    def test_on_mapping_changed_bad_name_clears(self):
        """Bad mapping name logs error and clears active mapping."""
        import shutil

        tmp = tempfile.mkdtemp()
        try:
            self.ctrl._mapping_dir = tmp
            self.ctrl._load_csv = MagicMock()
            self.ctrl._on_mapping_changed("nonexistent")
            self.assertIsNone(self.ctrl._active_mapping)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_option_box_toolbar_constructs_on_real_combo(self):
        """The option-box toolbar builds on a real ComboBox and matches the row.

        The other mapping tests use a mocked combo, so this is the offscreen
        check that the real construction is correct (what a live Maya session
        would otherwise be the first to exercise): exactly two square icon
        buttons (Refresh + Open folder, no in-place editing controls), and the
        combo plus both buttons pinned to the header row height.
        """
        from qtpy import QtWidgets
        from uitk.widgets.comboBox import ComboBox

        host = QtWidgets.QWidget()
        QtWidgets.QVBoxLayout(host)
        cmb = ComboBox()
        host.layout().addWidget(cmb)
        cmb.addItem("(none)", None)

        ctrl = object.__new__(ShotManifestController)
        ctrl._mapping_dir = None
        ctrl._cmb_mapping = cmb

        target = 20
        ctrl._wire_mapping_option_box(cmb, target_h=target)  # must not raise

        # Combo pinned to the row height.
        self.assertEqual(cmb.maximumHeight(), target)

        # Toolbar = exactly two square icon buttons, both sized to the row.
        layout = cmb.option_box.container.layout()
        btns = [layout.itemAt(i).widget() for i in range(1, layout.count())]
        self.assertEqual(len(btns), 2)
        for b in btns:
            self.assertEqual(b.maximumHeight(), target)

        # Order: Refresh then Open folder (both equal-priority ActionOptions,
        # so the option box's stable sort keeps Refresh on the left, as asked).
        handlers = [
            getattr(o, "_action_handler", None)
            for o in cmb.option_box._option_box.get_options()
        ]
        self.assertEqual(
            handlers, [ctrl._refresh_mapping_list, ctrl._open_mappings_folder]
        )

    def test_wire_option_box_is_noop_on_non_widget(self):
        """Toolbar wiring is a clean no-op when the combo isn't a real widget
        (the mocked controller-test UI)."""
        ctrl = object.__new__(ShotManifestController)
        ctrl._wire_mapping_option_box(MagicMock())  # must not raise

    def test_seed_mappings_folder_seeds_empty_then_noops(self):
        """First open of an empty mappings folder drops an example + format
        reference (the externally-managed workflow needs a model to copy);
        a populated folder is left untouched on later opens."""
        import shutil
        from pathlib import Path
        from pythontk import TemplateSet

        tmp = Path(tempfile.mkdtemp())
        try:
            ts = TemplateSet(
                "seed_test", Mapping.templates().spec, "mayatk", user_dir=tmp
            )
            udir = ts.user_dir
            udir.mkdir(parents=True, exist_ok=True)

            ShotManifestController._seed_mappings_folder(ts)
            names = sorted(p.name for p in udir.iterdir())
            self.assertIn("example.json", names)
            self.assertIn("MAPPING_FORMAT.md", names)

            # Non-empty folder → no-op: a user edit survives a second open.
            (udir / "example.json").write_text("EDIT", encoding="utf-8")
            ShotManifestController._seed_mappings_folder(ts)
            self.assertEqual(
                (udir / "example.json").read_text(encoding="utf-8"), "EDIT"
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_seed_survives_active_sentinel(self):
        """Regression: selecting a mapping writes the PresetStore ``.active``
        bookkeeping dotfile into the user folder; that must NOT count as
        'non-empty', or the first 'Open folder' after a selection would skip
        seeding (no example/reference)."""
        import shutil
        from pathlib import Path
        from pythontk import TemplateSet

        tmp = Path(tempfile.mkdtemp())
        try:
            ts = TemplateSet(
                "seed_test", Mapping.templates().spec, "mayatk", user_dir=tmp
            )
            udir = ts.user_dir
            udir.mkdir(parents=True, exist_ok=True)
            ts.active = "speedrun"  # writes the `.active` dotfile, as a selection does
            self.assertTrue((udir / ".active").is_file())

            ShotManifestController._seed_mappings_folder(ts)
            names = sorted(p.name for p in udir.iterdir())
            self.assertIn("example.json", names)  # seed not defeated by `.active`
            self.assertIn("MAPPING_FORMAT.md", names)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestStepIsBuilt(unittest.TestCase, _ControllerHarness):
    """Test per-step _step_is_built() vs global _is_built.

    Bug: _is_built returned True for ALL steps when any step was built,
    blocking range editing for newly-added CSV steps.
    Fixed: 2026-04-03
    """

    def setUp(self):
        self.setup_controller()
        store = _fresh_store()
        # Only A01 is built
        store.define_shot("A01", 1, 31, ["obj_A01"])

    def test_is_built_true_when_any_step_built(self):
        self.assertTrue(self.ctrl._is_built)

    def test_step_is_built_true_for_built_step(self):
        self.assertTrue(self.ctrl._step_is_built("A01"))

    def test_step_is_built_false_for_unbuilt_step(self):
        self.assertFalse(self.ctrl._step_is_built("A02"))
        self.assertFalse(self.ctrl._step_is_built("A03"))


class TestLoadCsvSeedsStoreRanges(unittest.TestCase, _ControllerHarness):
    """Test that _load_csv seeds _user_ranges from existing store positions.

    When a CSV is re-loaded after some shots are already built, the table
    should immediately show correct Start/End for built steps.
    Fixed: 2026-04-03
    """

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.store.define_shot("A01", 10, 40, ["obj_A01"])
        self.store.define_shot("A02", 50, 80, ["obj_A02"])

    @patch(
        "tentacle.slots.tools._shot_manifest.manifest_source.ManifestModel.parse_csv"
    )
    def test_store_ranges_seeded_into_user_ranges(self, mock_parse):
        mock_parse.return_value = _make_steps("A01", "A02", "A03")
        import os

        with patch.object(os.path, "isfile", return_value=True):
            self.ctrl._load_csv("/fake/path.csv")

        # Built steps should have their store ranges
        self.assertEqual(self.ctrl._user_ranges["A01"], (10, 40))
        self.assertEqual(self.ctrl._user_ranges["A02"], (50, 80))
        # Unbuilt step should NOT have a range
        self.assertNotIn("A03", self.ctrl._user_ranges)


class TestIncrementalBuild(unittest.TestCase, _ControllerHarness):
    """Test the incremental build branch in build().

    When _is_built is True and not in selected-keys mode, build() should
    import store positions for existing shots and pass
    zero_duration_fallback=True to sync().
    Fixed: 2026-04-03
    """

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.store.define_shot("A01", 10, 40, ["obj_A01"])

    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    def test_incremental_passes_zero_duration_flag(self, mock_cls):
        """sync() should receive zero_duration_fallback=True in incremental mode."""
        mock_builder = MagicMock()
        mock_builder.sync.return_value = ({}, {}, [])
        mock_builder.plan_insertions.return_value = []
        mock_cls.return_value = mock_builder
        _mock_undo_info(self)

        self.ctrl.build()

        mock_builder.sync.assert_called_once()
        call_kwargs = mock_builder.sync.call_args
        self.assertTrue(
            call_kwargs.kwargs.get("zero_duration_fallback")
            or (len(call_kwargs.args) > 4 and call_kwargs.args[4]),
            "sync should be called with zero_duration_fallback=True",
        )

    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    def test_a_typed_start_alone_builds_at_that_frame(self, mock_cls):
        """Bug: Set Start to Current Frame types ``(frame, None)``, and the
        incremental Build handed that ``None`` end straight to the engine,
        whose zero-duration placement adds to it (a TypeError: Build failed).
        A typed start alone is a place: zero-length there.
        Fixed: 2026-10-10"""
        mock_builder = MagicMock()
        mock_builder.sync.return_value = ({}, {}, [])
        mock_builder.plan_insertions.return_value = []
        mock_cls.return_value = mock_builder
        _mock_undo_info(self)
        self.ctrl._steps = _make_steps("A01", "A02")
        self.ctrl._user_ranges["A02"] = (300.0, None)

        self.ctrl.build()

        ranges = mock_builder.sync.call_args.kwargs["ranges"]
        self.assertEqual(ranges["A01"], (10, 40), "a built step keeps its shot")
        self.assertEqual(ranges["A02"], (300.0, 300.0))


class TestCsvModeRespectsDetectionMode(unittest.TestCase, _ControllerHarness):
    """CSV mode must respect store.detection_mode for use_sel gating.

    The CSV defines step names, objects, and behaviors.  The store's
    detection_mode independently controls how timing boundaries are
    discovered (auto = full scene, skip_zero/all = selected keys).

    Bug: _csv_path was used to gate both step-source AND detection-mode,
    forcing auto-detect whenever CSV was loaded.  This broke selected-
    keys range detection for CSV users.
    Fixed: 2026-04-07
    """

    def setUp(self):
        self.setup_controller()
        store = _fresh_store()
        store.detection_mode = "all"
        store.detection_threshold = 5.0
        store.gap = 0.0
        # Simulate CSV mode — _csv_path is set
        self.ctrl._csv_path = "/fake/shots.csv"

    def test_resolve_ranges_respects_detection_mode_in_csv_mode(self):
        """_resolve_ranges should use selected-keys when detection_mode is non-auto,
        even in CSV mode."""
        with (
            patch(
                "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions",
            ) as mock_auto,
            patch(
                "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
                return_value=[],
            ) as mock_sel,
        ):
            self.ctrl._cached_gaps = None
            self.ctrl._resolve_ranges()
            mock_sel.assert_called_once()
            mock_auto.assert_not_called()

    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    def test_build_uses_selected_keys_in_csv_mode(self, mock_cls):
        """build() in CSV mode with non-auto detection_mode should use
        selected-keys detection for range verification."""
        mock_builder = MagicMock()
        mock_builder.sync.return_value = ({}, {}, [])
        mock_builder.plan_insertions.return_value = []
        mock_cls.return_value = mock_builder
        _mock_undo_info(self)

        with patch(
            "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
            return_value=[],
        ) as mock_sel:
            self.ctrl.build()
            mock_sel.assert_called_once()


class TestSyncDetectionWidgets(unittest.TestCase, _ControllerHarness):
    """_sync_detection_widgets delegates to ShotsController.refresh_state.

    Fixed: 2026-04-03
    Updated: 2026-04-16 — Now delegates to refresh_state via slot_instances.
    """

    def setUp(self):
        self.setup_controller()
        # Create mock detection widgets on a fake parent shots UI
        self.mock_shots_ui = MagicMock()
        self.mock_shots_ui.cmb_detection_mode = MagicMock()
        self.mock_shots_ui.spn_detection = MagicMock()
        # The panel is only ever peeked at, never built.
        self.sb.loaded_ui.peek.side_effect = lambda name: (
            self.mock_shots_ui if name == "shots" else None
        )

    def test_delegates_to_refresh_state(self):
        """When slot_instances has a shots controller, delegates to it."""
        _fresh_store()
        mock_ctrl = MagicMock()
        mock_slots = MagicMock()
        mock_slots.controller = mock_ctrl
        self.sb.slot_instances = {"shots": mock_slots}

        self.ctrl._sync_detection_widgets()
        mock_ctrl.refresh_state.assert_called_once()

    def test_fallback_widgets_disabled_when_built(self):
        """Fallback: direct widget manipulation when controller unavailable."""
        store = _fresh_store()
        store.define_shot("A01", 1, 31, ["obj_A01"])
        self.assertTrue(self.ctrl._is_built)
        # No slots controller available
        self.sb.slot_instances = {}

        self.ctrl._sync_detection_widgets()

        self.mock_shots_ui.cmb_detection_mode.setEnabled.assert_called_with(False)
        self.mock_shots_ui.spn_detection.setEnabled.assert_called_with(False)

    def test_fallback_widgets_enabled_when_not_built(self):
        """Fallback: widgets enabled when no shots exist."""
        _fresh_store()
        self.assertFalse(self.ctrl._is_built)
        self.sb.slot_instances = {}

        self.ctrl._sync_detection_widgets()

        self.mock_shots_ui.cmb_detection_mode.setEnabled.assert_called_with(True)
        self.mock_shots_ui.spn_detection.setEnabled.assert_called_with(True)

    def test_tolerates_missing_shots_ui(self):
        """Should not raise if shots UI is not loaded."""
        self.sb.slot_instances = {}
        self.sb.loaded_ui.peek.side_effect = None
        self.sb.loaded_ui.peek.return_value = None
        _fresh_store()
        # Should not raise
        self.ctrl._sync_detection_widgets()


class TestRangeEditValidation(unittest.TestCase, _ControllerHarness):
    """Validate _on_item_changed() rejects invalid range edits and accepts valid ones.

    These cover the validation rules in the range column edit handler:
    non-numeric text, negative start, end <= start, overlap with previous
    step's resolved end, and the happy path of a valid range flowing into
    _user_ranges.
    Fixed: 2026-04-03
    """

    def setUp(self):
        self.setup_controller()
        _fresh_store()
        self.ctrl._populate_table()
        # Seed resolved ranges so _revert_range_cell and overlap checks work.
        self.ctrl._last_resolved = [
            ("A01", 1.0, 31.0, False),
            ("A02", 31.0, 61.0, False),
            ("A03", 61.0, 91.0, False),
        ]

    def _find_item(self, step_id):
        from qtpy.QtCore import Qt

        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            data = item.data(0, Qt.UserRole)
            if isinstance(data, BuilderStep) and data.step_id == step_id:
                return item
        self.fail(f"Step {step_id} not found in tree")

    def test_valid_range_stored(self):
        """A valid start/end pair should be accepted into _user_ranges."""
        item = self._find_item("A02")
        self.tree.blockSignals(True)
        item.setText(COL_START, "40")
        item.setText(COL_END, "70")
        self.tree.blockSignals(False)
        self.ctrl._on_item_changed(item, COL_START)
        self.assertEqual(self.ctrl._user_ranges["A02"], (40.0, 70.0))

    def test_non_numeric_start_rejected(self):
        """Non-numeric start value should revert the cell."""
        item = self._find_item("A02")
        self.tree.blockSignals(True)
        item.setText(COL_START, "abc")
        item.setText(COL_END, "70")
        self.tree.blockSignals(False)
        self.ctrl._on_item_changed(item, COL_START)
        self.assertNotIn("A02", self.ctrl._user_ranges)

    def test_non_numeric_end_rejected(self):
        """Non-numeric end value should revert the cell."""
        item = self._find_item("A02")
        self.tree.blockSignals(True)
        item.setText(COL_START, "40")
        item.setText(COL_END, "xyz")
        self.tree.blockSignals(False)
        self.ctrl._on_item_changed(item, COL_START)
        self.assertNotIn("A02", self.ctrl._user_ranges)

    def test_negative_start_rejected(self):
        """Negative start frame should be rejected."""
        item = self._find_item("A02")
        self.tree.blockSignals(True)
        item.setText(COL_START, "-10")
        item.setText(COL_END, "70")
        self.tree.blockSignals(False)
        self.ctrl._on_item_changed(item, COL_START)
        self.assertNotIn("A02", self.ctrl._user_ranges)

    def test_end_less_than_start_rejected(self):
        """End <= start should be rejected."""
        item = self._find_item("A02")
        self.tree.blockSignals(True)
        item.setText(COL_START, "50")
        item.setText(COL_END, "30")
        self.tree.blockSignals(False)
        self.ctrl._on_item_changed(item, COL_START)
        self.assertNotIn("A02", self.ctrl._user_ranges)

    def test_end_equal_start_rejected(self):
        """End == start should be rejected (zero-duration via manual edit)."""
        item = self._find_item("A02")
        self.tree.blockSignals(True)
        item.setText(COL_START, "50")
        item.setText(COL_END, "50")
        self.tree.blockSignals(False)
        self.ctrl._on_item_changed(item, COL_START)
        self.assertNotIn("A02", self.ctrl._user_ranges)

    def test_start_before_previous_end_rejected(self):
        """Start that precedes the previous step's resolved end is rejected."""
        item = self._find_item("A02")
        # A01 resolved end is 31.0, so start=25 overlaps
        self.tree.blockSignals(True)
        item.setText(COL_START, "25")
        item.setText(COL_END, "70")
        self.tree.blockSignals(False)
        self.ctrl._on_item_changed(item, COL_START)
        self.assertNotIn("A02", self.ctrl._user_ranges)

    def test_clear_both_removes_user_range(self):
        """Clearing both start and end should remove the user range."""
        self.ctrl._user_ranges["A02"] = (40.0, 70.0)
        item = self._find_item("A02")
        self.tree.blockSignals(True)
        item.setText(COL_START, "")
        item.setText(COL_END, "")
        self.tree.blockSignals(False)
        self.ctrl._on_item_changed(item, COL_START)
        self.assertNotIn("A02", self.ctrl._user_ranges)


class TestIncrementalPlacement(unittest.TestCase, _ControllerHarness):
    """On a built timeline Build inserts a new step's shot in sheet order --
    after its previous step's shot -- and the later shots move out of its
    way, after the user confirms how many move.

    Bug: New CSV step A09 (between A08 and A10) was placed at frame
    21041 (end of timeline) instead of at A08's end (2520).
    Fixed: 2026-04-04
    Bug: the fix placed it zero-length at A08's end, ON A10, and a step with
    a stale resolved range wherever that range was: Build with Hide Missing
    Shots off left overlapping, zero-length, out-of-order shots (SOL: 37 new
    shots, dozens of overlaps, 9 zero-length).
    Fixed: 2026-10-12
    """

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.store.gap = 0.0
        self.store.define_shot("A01", 1, 100, ["obj_A01"])
        self.store.define_shot("A02", 100, 200, ["obj_A02"])
        self.store.define_shot("A03", 200, 300, ["obj_A03"])
        self.ctrl._csv_path = "/fake.csv"
        self.ctrl._source = "csv"
        _mock_undo_info(self)

    def _layout(self):
        return [(s.name, s.start, s.end) for s in self.store.sorted_shots()]

    def _build(self, *ids, answer="Insert"):
        self.ctrl._steps = _make_steps(*ids, behaviors=[])
        self.sb.message_box.return_value = answer
        self.ctrl.build()

    def test_a_new_step_goes_after_its_previous_step_and_the_rest_ripple(self):
        length = self.ctrl._initial_shot_length
        self._build("A01", "A02", "B01", "A03")
        self.assertEqual(
            self._layout(),
            [
                ("A01", 1, 100),
                ("A02", 100, 200),
                ("B01", 200, 200 + length),
                ("A03", 200 + length, 300 + length),
            ],
        )
        self.sb.message_box.assert_called_once()
        self.assertIn("1 existing shot moves later", self.sb.message_box.call_args.args[0])

    def test_consecutive_new_steps_keep_their_sheet_order(self):
        length = self.ctrl._initial_shot_length
        self._build("A01", "B01", "B02", "A02", "A03")
        names = [name for name, _start, _end in self._layout()]
        self.assertEqual(names, ["A01", "B01", "B02", "A02", "A03"])
        rows = self._layout()
        for (_a, _s, end), (_b, start, _e) in zip(rows, rows[1:]):
            self.assertLessEqual(end, start, "no overlap")
        self.assertEqual(rows[1][1:], (100, 100 + length))

    def test_a_new_first_step_takes_the_head(self):
        length = self.ctrl._initial_shot_length
        self._build("B01", "A01", "A02", "A03")
        self.assertEqual(
            self._layout()[:2],
            [("B01", 1, 1 + length), ("A01", 1 + length, 100 + length)],
        )

    def test_cancel_moves_nothing(self):
        before = self._layout()
        self._build("A01", "B01", "A02", "A03", answer="Cancel")
        self.assertEqual(self._layout(), before)

    def test_appending_after_the_last_shot_asks_nothing(self):
        self._build("A01", "A02", "A03", "B01")
        self.sb.message_box.assert_not_called()
        self.assertEqual(self._layout()[-1][0], "B01")
        self.assertEqual(self._layout()[-1][1], 300)

    def test_the_table_previews_where_build_inserts(self):
        """Where Build will put an unbuilt step is its insert's plan, not the
        animation regions' guess, and a projection is no collision.  An insert
        that moves the shots after it shows no frames -- none on the timeline
        now would hold after Build -- and says where it lands (2026-11-22)."""
        length = self.ctrl._initial_shot_length
        self.ctrl._steps = _make_steps("A01", "A02", "B01", "A03", behaviors=[])
        resolved = {r[0]: r for r in self.ctrl._resolve_ranges()}
        self.assertEqual(resolved["B01"], ("B01", 200, 200 + length, False))
        self.assertEqual(self.ctrl._projected, {"B01": "after shot 'A02'"})
        self.ctrl._populate_table()  # an Assess, an option: a redraw
        self.ctrl._redraw()
        row = self.ctrl._step_items(["B01"])[0]
        self.assertEqual((row.text(COL_START), row.text(COL_END)), ("insert", ""))
        self.assertIn("after shot 'A02'", row.toolTip(COL_START))
        self.assertIn(f"lands at 200-{200 + length:.0f}", row.toolTip(COL_START))

    def test_a_step_whose_shot_was_deleted_is_inserted_not_put_back(self):
        """A load seeds each built step's range from its shot: once the shot
        is gone (and the timeline closed up behind it) that range is no
        place the user chose, and putting the step back there would lay it
        over the next shot."""
        self.ctrl._user_ranges["A02"] = self.ctrl._seeded_ranges["A02"] = (100, 200)
        self.ctrl._user_ranges["A04"] = (900, 950)  # typed
        self.assertEqual(self.ctrl._typed_ranges(), {"A04": (900, 950)})

    def _hide_missing(self, on=True):
        self.addCleanup(self.ctrl._settings.setValue, "hide_missing", False)
        self.ctrl._settings.setValue("hide_missing", on)

    def _preview(self, *ids):
        """The table showing *ids*' steps, Start / End resolved."""
        self.ctrl._steps = _make_steps(*ids, behaviors=[])
        self.ctrl._populate_table()
        self.ctrl._refresh_ranges()

    def test_hidden_steps_mark_no_overlap(self):
        """Bug: with the steps without a shot hidden, their ranges -- never
        previewed -- were still checked, marking built rows as overlapping.
        Fixed: 2026-10-12"""
        self._hide_missing()
        self._preview("A01", "A02", "B01", "B02", "A03")
        self.assertEqual(self.ctrl._range_issues, {})

    def test_after_a_build_the_table_shows_what_was_built(self):
        """Bug: a redraw after the Build re-applied the insert preview: the
        new shot's Start still said "Build inserts this step's shot after
        ...", and every built row's length tooltip was blanked.
        Fixed: 2026-10-12"""
        length = self.ctrl._initial_shot_length
        self._preview("A01", "A02", "B01", "A03")
        self.assertIn(
            "Build inserts", self.ctrl._step_items(["B01"])[0].toolTip(COL_START)
        )
        self.sb.message_box.return_value = "Insert"
        self.ctrl.build()
        b01 = self.ctrl._step_items(["B01"])[0]
        a01 = self.ctrl._step_items(["A01"])[0]
        self.assertEqual(b01.toolTip(COL_START), f"{length:.0f}f")
        self.assertEqual(a01.toolTip(COL_START), "99f")
        self.assertEqual(self.ctrl._projected, {})

    def test_a_built_rows_tip_names_the_takes_its_shot_holds(self):
        """A shot is its step and holds the takes its rows play: the Start and
        End cells' tip lists each with its frames, and says a step that only
        speaks plays none."""
        self._preview("A01", "A02", "B01", "A03")
        self.sb.message_box.return_value = "Insert"
        self.ctrl.build()
        store = self.ctrl._active_store()
        shots = self.ctrl._pairing().shots
        a01, a02 = shots["A01"], shots["A02"]
        store.set_takes(a01.shot_id, [("A01_1", a01.start, a01.start + 40), ("A01_2", a01.start + 50, a01.end)])
        store.set_takes(a02.shot_id, [])
        self.ctrl._refresh_timing()
        tip = self.ctrl._step_items(["A01"])[0].toolTip(COL_START)
        self.assertEqual(
            tip.splitlines()[1:],
            [f"take A01_1: {a01.start:.0f}-{a01.start + 40:.0f}", f"take A01_2: {a01.start + 50:.0f}-{a01.end:.0f}"],
        )
        self.assertEqual(self.ctrl._step_items(["A01"])[0].toolTip(COL_END), tip)
        self.assertIn("no take: the step only speaks", self.ctrl._step_items(["A02"])[0].toolTip(COL_START))

    def test_a_shot_resized_elsewhere_moves_the_preview(self):
        """Bug: a shot resized in the Shot Sequencer left the unbuilt rows
        previewing the frames from before.
        Fixed: 2026-10-12"""
        self.ctrl._first_shown = True
        self._preview("A01", "A02", "B01", "A03")
        self.assertIn("lands at 200-", self.ctrl._step_items(["B01"])[0].toolTip(COL_START))
        a02 = self.store.shot_by_name("A02")
        self.store.update_shot(a02.shot_id, end=250)
        self.ctrl._follow_store()
        self.assertIn("lands at 250-", self.ctrl._step_items(["B01"])[0].toolTip(COL_START))

    def test_showing_the_steps_without_a_shot_previews_them(self):
        """Bug: Show > Steps Without a Shot (no Assess showing) re-applied the
        ranges resolved while they were hidden: no insert preview.
        Fixed: 2026-10-12"""
        self._hide_missing()
        self._preview("A01", "A02", "B01", "A03")
        self.ctrl._set_hide_missing(False)
        row = self.ctrl._step_items(["B01"])[0]
        self.assertEqual(row.text(COL_START), "insert")
        self.assertIn("after shot 'A02'", row.toolTip(COL_START))

    def test_assess_marks_each_row_once_by_its_own_results(self):
        """Bug: Assess marked the rows from the assessment before it, then
        again from its own -- two or three markings per row per redraw.
        Fixed: 2026-10-12"""
        from pythontk import StepStatus

        self._preview("A01", "A02", "B01", "A03")
        self.ctrl._last_results = [StepStatus(step_id="A01", built=False)]  # stale
        new = [StepStatus(step_id=s.step_id, built=True) for s in self.ctrl._steps]
        engine = self.ctrl._manifest(self.store)
        engine.assess = lambda *a, **k: new
        marks = []
        mark = self.ctrl._mark_step_row

        def spy(item, step_status=None):
            marks.append((item.text(COL_STEP), step_status))
            mark(item, step_status)

        with (
            patch.object(self.ctrl, "_manifest", return_value=engine),
            patch.object(self.ctrl, "_mark_step_row", new=spy),
        ):
            self.ctrl.assess(skip_key_check=True)
        self.assertEqual(
            sorted(name for name, _st in marks), ["A01", "A02", "A03", "B01"]
        )
        for name, status in marks:
            self.assertIs(status, next(r for r in new if r.step_id == name), name)

    def test_a_step_sync_built_after_a_refused_insert_counts_as_built(self):
        """A refused insert leaves the step to the build, which may still
        make its shot: the footer counts what was made."""
        engine = self.ctrl._manifest(self.store)
        engine.insert_planned = lambda plans, typed=None: {
            p.step.step_id: "refused" for p in plans
        }
        with patch.object(self.ctrl, "_manifest", return_value=engine):
            self._build("A01", "A02", "B01", "A03")
        self.assertIsNotNone(self.store.shot_by_name("B01"))
        footer = self.ui.footer.setText.call_args[0][0]
        self.assertIn("1 created", footer)
        self.assertNotIn("not built", footer)

    def test_a_trailing_key_past_the_last_shot_moves_the_preview(self):
        """The preview plans afresh on every redraw: what it reads -- keys
        trailing the last shot, the clips' lengths -- raises no store event.

        Bug: the plan was kept against the store's records, so a key set past
        the last shot left B01 previewed over it.
        Fixed: 2026-10-13"""
        from mayatk.anim_utils.shots.shot_sequencer._shot_sequencer import (
            ShotSequencer as MayaShotSequencer,
        )

        self._preview("A01", "A02", "A03", "B01")
        self.assertEqual(self.ctrl._step_items(["B01"])[0].text(COL_START), "300")
        with patch.object(
            MayaShotSequencer,
            "_trailing_content_extent",
            lambda seq, shot: shot.end + (30 if shot.name == "A03" else 0),
        ):
            self.ctrl._redraw()
        self.assertEqual(self.ctrl._step_items(["B01"])[0].text(COL_START), "330")

    def test_an_audio_file_replaced_on_disk_is_measured_again(self):
        """A clip's length is read once per file as it is on disk: the same
        file is not read again, a replaced one is."""
        import struct
        import wave

        import pythontk as ptk
        from mayatk.anim_utils.shots.shot_manifest._shot_manifest import (
            _ShotManifestInternal,
        )

        tmp = ptk.TempArtifacts("mtk_manifest_clip", policy="scoped")
        self.addCleanup(tmp.cleanup)
        path = tmp.path(".wav")

        def write(seconds):
            with wave.open(path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(4800)
                w.writeframes(struct.pack("<h", 0) * int(4800 * seconds))

        obj = BuilderObject("vo", kind="audio", source_path=path)
        write(1.0)
        self.assertEqual(_ShotManifestInternal._measure_audio_obj(obj, 24.0), 24.0)
        write(2.0)
        self.assertEqual(_ShotManifestInternal._measure_audio_obj(obj, 24.0), 48.0)


class TestAStepWithNoShot(unittest.TestCase, _ControllerHarness):
    """A step that plays no animation has no shot: its frames say "no shot",
    Build makes none and places nothing for it, and a right-click marks a
    step either way as a Local Edit (a redline on its Start cell, the sheet's
    word in its tooltip).  (The user, 2026-11-22: "a way to mark shots that
    have no animation ... and a manual way to mark and unmark as an actual
    shot"; their sheet's 37 page-only steps were projected and counted.)
    Added: 2026-11-22"""

    SHEET = "/some/file.csv"

    def setUp(self):
        self.store = _fresh_store()
        self.setup_controller()
        _mock_undo_info(self)
        self.store.gap = 10.0
        self.store.initial_shot_length = 50
        self.store.define_shot("A01", 0, 50, metadata={"step": "A01"})
        steps = _make_steps("A01", "A02", "A03", behaviors=[])
        for step in steps:
            step.objects = []  # nothing to find: the statuses are the shots'
        steps[1].animated = False  # A02: the sheet names no clip for it
        self.ctrl._load_data(steps, csv_path=self.SHEET)
        self.ctrl._refresh_ranges()  # as a sheet read over a scene with shots does
        self.addCleanup(lambda: self.ctrl._editor.reset(confirm=False))

    def _row(self, step_id):
        return self.ctrl._step_items([step_id])[0]

    def _settle(self):
        for _ in range(4):
            QtWidgets.QApplication.processEvents()

    def _menu(self, step_id, selected=()):
        menu = QtWidgets.QMenu()
        self.addCleanup(menu.deleteLater)
        self.ctrl._editor.add_menu_actions(menu, self._row(step_id), list(selected))
        return {a.text(): a for a in menu.actions() if not a.isSeparator()}

    def test_its_frames_say_no_shot_and_take_no_typed_range(self):
        row = self._row("A02")
        self.assertEqual((row.text(COL_START), row.text(COL_END)), ("no shot", ""))
        self.assertIn("plays no animation", row.toolTip(COL_START))
        with patch.object(self.tree, "editItem") as edit:
            self.ctrl._on_range_double_clicked(row, COL_START)
        edit.assert_not_called()
        self.assertNotIn("A02", self.ctrl._projected, "no insert planned for it")
        self.assertIn("A03", self.ctrl._projected)

    def test_assess_leaves_it_quiet_and_counts_it_apart(self):
        self.ctrl.assess()
        row = self._row("A02")
        self.assertEqual(row.text(COL_STATUS), "", "nothing to do: the frames say it")
        self.assertIsNone((row.data(0, QtCore.Qt.UserRole + 100) or {}).get("icon_name"))
        (a02,) = [r for r in self.ctrl._last_results if r.step_id == "A02"]
        self.assertFalse(a02.needs_build)
        footer = self.ui.footer.setText.call_args[0][0]
        self.assertIn("1/2 steps built", footer)
        self.assertIn("1 with no shot", footer)

    def test_a_right_click_marks_a_step_a_shot_and_back(self):
        from tentacle.slots.tools._shot_manifest.manifest_data import EDIT_COLOR

        self._menu("A02")["Mark 'A02' as a Shot"].trigger()
        self._settle()
        row = self._row("A02")
        self.assertNotEqual(row.text(COL_START), "no shot", "a shot: Build places it")
        self.assertIn("A02", self.ctrl._projected)
        self.assertEqual(row.foreground(COL_START).color().name().lower(), EDIT_COLOR.lower())
        self.assertIn("Sheet: no shot", row.toolTip(COL_START))

        self._menu("A02")["Mark 'A02' as No Shot"].trigger()
        self._settle()
        self.assertEqual(self._row("A02").text(COL_START), "no shot")
        self.assertNotIn("animated", self.ctrl._editor.edits.step_record("A02"), "the sheet's again: no edit")

    def test_the_selection_is_marked_and_a_built_step_keeps_its_shot(self):
        offered = self._menu("A03", selected=["A01", "A03"])
        self.assertIn("Mark 'A03' as No Shot", offered, "A01 is built: its shot stays")
        self._menu("A03")["Mark 'A03' as No Shot"].trigger()
        self._settle()
        self.assertEqual(self._row("A03").text(COL_START), "no shot")
        self.assertEqual(
            self._row("A03").foreground(COL_START).color().name().lower(),
            StepStatus.EDIT_COLOR.lower(),
            "a redline wears every manifest's edit colour",
        )
        built = self._menu("A01")["Mark 'A01' as No Shot"]
        self.assertFalse(built.isEnabled())
        self.assertIn("Build never removes a shot", built.toolTip())


class TestARowsOwnFix(unittest.TestCase, _ControllerHarness):
    """A step row leads its menu with its own fix, the menu's default action:
    "Rebuild from Sheet" where a hand edited its shot (rebuilt though edited,
    every other row left as it is), "Build" where a Build would change its
    built shot (built alone).  The header's Edits mode and the Build button
    decide for every shot at once (the Edits control: the user's own,
    2026-10-12); these are one row's answer beside them.  Added: 2026-11-22"""

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.store.gap = 10.0
        self.store.initial_shot_length = 50
        self.ctrl._csv_path, self.ctrl._source = "/fake.csv", "csv"
        _mock_undo_info(self)
        SettingsManager(namespace="ShotManifest").clear("rebuild_edited")
        self.ctrl._steps = _make_steps("A01", "A02", "A03", behaviors=[])
        self.ctrl._manifest(self.store).update(self.ctrl._steps, initial_shot_length=50)
        for name in ("A01", "A02"):  # A03 stays as the build left it
            shot = self.store.shot_by_name(name)
            self.store.update_shot(shot.shot_id, description="the artist's note")
        self.ctrl._populate_table()
        self.ctrl.assess()

    def _offered(self, step_id, selected=()):
        """The labels of the shot actions *step_id*'s row offers."""
        menu = QtWidgets.QMenu()
        self.addCleanup(menu.deleteLater)
        step = next(s for s in self.ctrl._steps if s.step_id == step_id)
        self.ctrl._add_fix_actions(menu, step, list(selected))
        self._menu = menu
        return [a.text() for a in menu.actions() if not a.isSeparator()]

    def _status(self, step_id):
        for i in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(i)
            if getattr(item.data(0, QtCore.Qt.UserRole), "step_id", None) == step_id:
                return item.text(COL_STATUS)
        raise AssertionError(step_id)

    def test_the_row_offers_it_where_a_hand_edited_the_shot(self):
        self.assertIn("Rebuild 'A01' from Sheet", self._offered("A01"))
        self.assertFalse(
            [label for label in self._offered("A03") if "from Sheet" in label],
            "nothing of a hand's to replace",
        )
        self.assertIn(
            "Rebuild 2 Steps from Sheet",
            self._offered("A01", selected=["A01", "A02", "A03"]),
            "the selection, counting the rows a hand edited",
        )
        shot = self.store.shot_by_name("A01")
        self.store.update_shot(shot.shot_id, locked=True)
        self.assertFalse(
            [label for label in self._offered("A01") if "from Sheet" in label],
            "locked is final: unlock it first",
        )

    def test_it_rebuilds_that_shot_and_no_other(self):
        self.assertEqual(self._status("A01"), "edited by hand")
        self.ctrl._rebuild_from_sheet(["A01"])
        self.assertEqual(self.store.shot_by_name("A01").description, "Content for A01")
        self.assertEqual(self.store.shot_by_name("A02").description, "the artist's note")
        # Judged like any built row again (here: its object is not in the scene).
        self.assertNotEqual(self._status("A01"), "edited by hand")
        self.assertEqual(self._status("A02"), "edited by hand")
        self.assertIn("Rebuilt 1 shot from the sheet", self.ui.footer.setText.call_args[0][0])
        self.assertFalse(self.ctrl._rebuild_edited, "the Edits mode is not touched")

    def test_a_step_with_no_shot_is_not_built_by_it(self):
        self.ctrl._steps = _make_steps("A01", "A02", "A03", "A04", behaviors=[])
        self.ctrl._populate_table()
        self.ctrl._rebuild_from_sheet(["A01", "A04"])
        self.assertIsNone(self.store.shot_by_name("A04"), "Build places a new shot, not this")
        self.assertEqual(self.store.shot_by_name("A01").description, "Content for A01")

    def test_comparing_to_the_original_sheet_refuses_it(self):
        self.ctrl._editor.viewing_original = True
        self.assertEqual(self._offered("A01"), [], "a view: nothing is built there")
        self.ctrl._rebuild_from_sheet(["A01"])
        self.assertEqual(self.store.shot_by_name("A01").description, "the artist's note")

    def test_the_fix_leads_the_menu_as_its_default_action(self):
        labels = self._offered("A01")
        self.assertEqual(labels[0], "Rebuild 'A01' from Sheet")
        self.assertEqual(self._menu.defaultAction().text(), labels[0])
        self.assertEqual(self._offered("A03"), [], "nothing to fix: the menu is as it was")

    def test_a_built_row_a_build_would_change_is_built_alone(self):
        self.ctrl._steps[2].description = "Reworded in the sheet"  # A03
        self.ctrl._populate_table()
        self.ctrl.assess()
        self.assertEqual(self._offered("A03"), ["Build 'A03'"])
        self.assertEqual(
            self._offered("A03", selected=["A01", "A02", "A03"]),
            ["Build 'A03'", "Rebuild 2 Steps from Sheet"],
            "each kind takes its own rows of the selection",
        )
        self.ctrl._build_rows(["A03"])
        self.assertEqual(self.store.shot_by_name("A03").description, "Reworded in the sheet")
        self.assertEqual(self.store.shot_by_name("A01").description, "the artist's note")
        self.assertIn("Built 1 step", self.ui.footer.setText.call_args[0][0])
        self.assertEqual(self._offered("A03"), [], "built: nothing left to fix")

    def test_a_step_with_no_shot_has_no_row_build(self):
        self.ctrl._steps = _make_steps("A01", "A02", "A03", "A04", behaviors=[])
        self.ctrl._populate_table()
        self.ctrl.assess()
        self.assertEqual(self._offered("A04"), [], "Build places a new shot among the others")

    def test_under_rebuild_hand_edited_the_rows_build_is_the_one_entry(self):
        self.addCleanup(self.ctrl._settings.clear, "rebuild_edited")
        self.ctrl._set_rebuild_edited(True)
        self.ctrl.assess()
        self.assertEqual(self._offered("A01"), ["Build 'A01'"])


class TestTypedRangesRideTheInserts(unittest.TestCase, _ControllerHarness):
    """A range typed for an unbuilt step is in the timeline's current frames:
    Build moves it with every shot an earlier insert moves (maintainer
    2026-10-12), and the table shows and checks it there.

    Bug: Build placed the typed A04 (220, 270) as typed, over A03, which
    A02's insert had moved to [170, 270].
    Fixed: 2026-10-12
    """

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.store.gap = 10.0
        self.store.initial_shot_length = 50
        self.store.define_shot("A01", 0, 100, ["obj_A01"])
        self.store.define_shot("A03", 110, 210, ["obj_A03"])
        self.ctrl._csv_path, self.ctrl._source = "/fake.csv", "csv"
        _mock_undo_info(self)

    def _layout(self):
        return [(s.name, s.start, s.end) for s in self.store.sorted_shots()]

    def _load(self, *ids, typed):
        self.ctrl._steps = _make_steps(*ids, behaviors=[])
        self.ctrl._user_ranges.update(typed)
        self.ctrl._populate_table()

    def test_build_moves_it_with_the_shots_an_insert_moves(self):
        self._load("A01", "A02", "A03", "A04", typed={"A04": (220.0, 270.0)})
        self.sb.message_box.return_value = "Insert"
        self.ctrl.build()
        self.assertEqual(
            self._layout(),
            [("A01", 0, 100), ("A02", 110, 160), ("A03", 170, 270), ("A04", 280, 330)],
        )

    def test_the_table_shows_it_where_build_puts_it(self):
        self._load("A01", "A02", "A03", "A04", typed={"A04": (220.0, 270.0)})
        resolved = {r[0]: r for r in self.ctrl._refresh_ranges()}
        self.assertEqual(resolved["A04"], ("A04", 280, 330, True), "checked where Build leaves it")
        row = self.ctrl._step_items(["A04"])[0]
        # Shown as typed: the frames hold on the timeline as it is now
        # (changed 2026-11-22: it showed where Build moves it).
        self.assertEqual((row.text(COL_START), row.text(COL_END)), ("220", "270"))
        self.assertIn("to 280-330", row.toolTip(COL_START))
        self.assertEqual(self.ctrl._range_issues, {})
        self.assertEqual(self.ctrl._user_ranges["A04"], (220.0, 270.0), "kept as typed")

    def test_an_edit_reads_the_cell_it_changed_and_keeps_the_other(self):
        """Both cells show the range as typed, so the one not edited reads
        back as it stands (never moved twice)."""
        self._load("A01", "A02", "A03", "A04", typed={"A04": (220.0, 270.0)})
        self.ctrl._refresh_ranges()
        row = self.ctrl._step_items(["A04"])[0]
        row.setText(COL_END, "300")  # committed; its start cell reads 220, as typed
        self.assertEqual(self.ctrl._user_ranges["A04"], (220.0, 300.0))

    def test_a_typed_range_over_a_projected_insert_is_an_overlap(self):
        """B01 appends after A03 at [220, 270] and moves B02's typed range
        (205, 260) 60 frames, to (265, 320): still over B01 -- the projection
        is checked, not passed by."""
        self._load("A01", "A03", "B01", "B02", typed={"B02": (205.0, 260.0)})
        self.ctrl._refresh_ranges()
        self.assertEqual(set(self.ctrl._range_issues), {"B01", "B02"})

    def test_build_drops_the_typed_range_of_a_step_it_gave_a_shot(self):
        """The shot carries the placement once built: a typed range left over
        would place the step again, where it was, once the shot is gone.

        Bug: typed ranges were never re-based after a Build.
        Fixed: 2026-10-13"""
        self._load("A01", "A02", "A03", "A04", typed={"A04": (220.0, 270.0)})
        self.sb.message_box.return_value = "Insert"
        self.ctrl.build()
        self.assertNotIn("A04", self.ctrl._user_ranges)

    def test_build_moves_the_typed_range_of_a_step_it_could_not_build(self):
        """A step the store refuses keeps its typed range -- moved with the
        shots the inserts moved, or the next preview places it 60 frames early.
        """
        self.store.define_shot("a05", 900, 950)  # A05 ignoring case: refused
        self._load("A01", "A02", "A03", "A05", typed={"A05": (220.0, 270.0)})
        self.sb.message_box.return_value = "Insert"
        self.ctrl.build()
        self.assertIsNone(self.store.shot_by_name("A05"))
        self.assertEqual(self.ctrl._user_ranges["A05"], (280.0, 330.0))

    def test_undoing_the_build_puts_the_typed_ranges_back(self):
        from pythontk import NativeStepFollowed

        self._load("A01", "A02", "A03", "A04", typed={"A04": (220.0, 270.0)})
        self.sb.message_box.return_value = "Insert"
        self.ctrl.build()
        self.assertNotIn("A04", self.ctrl._user_ranges)
        for name in ("A02", "A04"):  # the undo takes the shots it made
            self.store.remove_shot(self.store.shot_by_name(name).shot_id)
        self.ctrl._on_native_step_followed(
            NativeStepFollowed(redo=False, applied=1, store=self.store)
        )
        self.assertEqual(self.ctrl._user_ranges["A04"], (220.0, 270.0))

    def test_a_built_steps_shot_removed_later_is_placed_like_an_unbuilt_one(self):
        self._load("A01", "A02", "A03", "A04", typed={"A04": (220.0, 270.0)})
        self.sb.message_box.return_value = "Insert"
        self.ctrl.build()
        self.store.remove_shot(self.store.shot_by_name("A04").shot_id)
        self.ctrl._refresh_ranges()
        self.assertIn("A04", self.ctrl._projected, "inserted, not put back")
        self.assertNotIn("A04", self.ctrl._typed_shift)


class TestEveryFrameShownHoldsNow(unittest.TestCase, _ControllerHarness):
    """Start / End show only frames that hold on the timeline as it is now:
    a shot's own (solid: its keys are there), a typed range as typed, and
    where Build places a new shot without moving one (dim, italic).  A new
    shot that needs room made shows "insert" and no frames -- any number
    would be wrong now or after Build -- and where it lands, and how far the
    shots after it move, is said in the tooltips.

    Two displays came before: a new row at its landing frames beside built
    rows at their current ones (read as overlapping shots), then every moved
    row at its landing frames too (a real shot then looked like one Build
    would make: the user, 2026-11-22, "now it doesn't designate between shots
    with actual keys that exist and ones that would be built").
    Added: 2026-11-22"""

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.store.gap = 10.0
        self.store.initial_shot_length = 50
        self.store.define_shot("A01", 0, 100, ["obj_A01"])
        self.store.define_shot("A03", 110, 210, ["obj_A03"])
        self.store.define_shot("Extra", 220, 260, [])  # a shot no step lists
        self.ctrl._csv_path, self.ctrl._source = "/fake.csv", "csv"
        _mock_undo_info(self)
        self.ctrl._steps = _make_steps("A01", "A02", "A03", "A04", behaviors=[])
        self.ctrl._populate_table()
        self.ctrl._refresh_ranges()

    def _row(self, key):
        tree = self.tree
        for i in range(tree.topLevelItemCount()):
            item = tree.topLevelItem(i)
            data = item.data(0, QtCore.Qt.UserRole)
            if key in (getattr(data, "step_id", None), getattr(data, "name", None)):
                return item
        raise AssertionError(key)

    def _cells(self, key):
        row = self._row(key)
        return row.text(COL_START), row.text(COL_END)

    def test_a_real_shot_shows_its_own_frames_and_says_where_build_moves_it(self):
        a03 = self._row("A03")
        self.assertEqual(self._cells("A03"), ("110", "210"), "its keys are there now")
        self.assertFalse(a03.font(COL_START).italic())
        self.assertIn("60 frames later, to 170-270", a03.toolTip(COL_START))
        self.assertIn("60 frames later, to 280-320", self._row("Extra").toolTip(COL_START))
        self.assertNotIn("later", self._row("A01").toolTip(COL_START), "not moved")

    def test_a_new_shot_that_needs_room_shows_no_frames_and_says_where_it_lands(self):
        a02 = self._row("A02")
        self.assertEqual(self._cells("A02"), ("insert", ""))
        self.assertTrue(a02.font(COL_START).italic())
        self.assertIn("lands at 110-160", a02.toolTip(COL_START))
        self.assertIn("moves the shots after it 60 frames later", a02.toolTip(COL_START))

    def test_a_new_shot_that_moves_nothing_shows_its_frames(self):
        a04 = self._row("A04")
        before = self._cells("A04")
        self.assertTrue(before[0].isdigit() and a04.font(COL_START).italic())
        self.assertIn("no shot moves", a04.toolTip(COL_START))
        self.sb.message_box.return_value = "Insert"
        self.ctrl.build()
        self.assertEqual(self._cells("A04"), before, "the frames shown were the result")

    def test_what_the_tips_said_is_what_build_does(self):
        self.sb.message_box.return_value = "Insert"
        self.ctrl.build()
        self.assertEqual(self._cells("A02"), ("110", "160"))
        self.assertEqual(self._cells("A03"), ("170", "270"))
        self.assertEqual(self._cells("Extra"), ("280", "320"))
        self.assertNotIn("later", self._row("A03").toolTip(COL_START), "built: nothing moves now")

    def test_a_typed_start_reads_back_as_shown_beside_a_row_with_no_frames(self):
        row = self._row("A02")
        row.setText(COL_START, "300")  # typed over "insert": the End cell is read as empty
        self.assertEqual(self.ctrl._user_ranges["A02"], (300.0, None))


class TestTypedRangesOnTheTimelineFrames(unittest.TestCase, _ControllerHarness):
    """Q [1, 100], R [200, 300], S [400, 500], gap 10; N inserted after Q
    moves the rest 60 frames; P typed at (510, 550) shows at (570, 610)."""

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.store.gap = 10.0
        self.store.initial_shot_length = 50
        for name, start, end in (("Q", 1, 100), ("R", 200, 300), ("S", 400, 500)):
            self.store.define_shot(name, start, end, [f"obj_{name}"])
        self.ctrl._csv_path, self.ctrl._source = "/fake.csv", "csv"
        _mock_undo_info(self)
        self.ctrl._steps = _make_steps("Q", "N", "R", "S", "P", "X", behaviors=[])
        self.ctrl._user_ranges["P"] = (510.0, 550.0)
        self.ctrl._populate_table()
        self.resolved = {r[0]: r for r in self.ctrl._refresh_ranges()}

    def _layout(self):
        return [(s.name, s.start, s.end) for s in self.store.sorted_shots()]

    def test_a_new_step_after_a_typed_one_follows_it(self):
        """Bug: X appended after the last SHOT, previewed at (570, 620) over
        P's (570, 610), and Build made both.
        Fixed: 2026-10-13"""
        self.assertEqual(self.resolved["P"], ("P", 570, 610, True))
        self.assertEqual(self.resolved["X"], ("X", 620, 670, False))
        self.assertEqual(self.ctrl._range_issues, {})
        self.sb.message_box.return_value = "Insert"
        self.ctrl.build()
        self.assertEqual(
            self._layout(),
            [
                ("Q", 1, 100),
                ("N", 110, 160),
                ("R", 260, 360),
                ("S", 460, 560),
                ("P", 570, 610),
                ("X", 620, 670),
            ],
        )

    def test_a_typed_start_is_checked_where_build_puts_it(self):
        """X typed at 560 lands at 620, after P's 610: accepted.

        Bug: the start, in the timeline's current frames, was checked against
        P's end where Build puts it (610): silently reverted, so the user
        typed 610 -- which then moved too, to 670.
        Fixed: 2026-10-13"""
        row = self.ctrl._step_items(["X"])[0]
        row.setText(COL_START, "560")
        self.assertEqual(self.ctrl._user_ranges["X"][0], 560.0)


class TestAnEditOfAMovedTypedRange(unittest.TestCase, _ControllerHarness):
    """A01 [0, 50], A02 [60, 90], gap 10; N (40 frames) inserted after A01
    moves the rest 50 frames: B typed at (100, 150) shows at (150, 200)."""

    def test_an_end_edit_reads_the_start_as_typed(self):
        """Bug: an End edit read the Start cell's moved frame (150), so End
        140 -- (100, 140) as typed -- was refused.
        Fixed: 2026-10-13"""
        self.setup_controller()
        self.store = _fresh_store()
        self.store.gap = 10.0
        self.store.initial_shot_length = 40
        self.store.define_shot("A01", 0, 50, ["obj_A01"])
        self.store.define_shot("A02", 60, 90, ["obj_A02"])
        self.ctrl._csv_path, self.ctrl._source = "/fake.csv", "csv"
        self.ctrl._steps = _make_steps("A01", "N", "A02", "B", behaviors=[])
        self.ctrl._user_ranges["B"] = (100.0, 150.0)
        self.ctrl._populate_table()
        resolved = {r[0]: r for r in self.ctrl._refresh_ranges()}
        self.assertEqual(resolved["B"], ("B", 150, 200, True))
        row = self.ctrl._step_items(["B"])[0]
        row.setText(COL_END, "140")
        self.assertEqual(self.ctrl._user_ranges["B"], (100.0, 140.0))


class TestTreeStateSaveRestore(unittest.TestCase, _ControllerHarness):
    """Verify expand/scroll state survives table rebuilds."""

    def setUp(self):
        self.setup_controller()

    def test_expansion_preserved_across_populate(self):
        """Expanded rows stay expanded after _populate_table."""
        self.ctrl._populate_table()
        tree = self.tree
        # Expand first step, leave others collapsed
        tree.topLevelItem(0).setExpanded(True)
        self.assertTrue(tree.topLevelItem(0).isExpanded())
        self.assertFalse(tree.topLevelItem(1).isExpanded())

        state = self.ctrl._save_tree_state()
        self.ctrl._populate_table()
        self.ctrl._restore_tree_state(state)

        self.assertTrue(tree.topLevelItem(0).isExpanded())
        self.assertFalse(tree.topLevelItem(1).isExpanded())

    def test_save_returns_step_ids(self):
        """Saved state uses step-ID strings, not indices."""
        self.ctrl._populate_table()
        self.tree.topLevelItem(1).setExpanded(True)
        expanded = self.ctrl._save_tree_state()[0]
        self.assertIn("A02", expanded)
        self.assertNotIn("A01", expanded)


class TestLongNamesToggle(unittest.TestCase, _ControllerHarness):
    """Verify the _use_short_names property and long-names setting."""

    def setUp(self):
        self.setup_controller()
        # Clear any persisted value so tests start from a known state
        self.ctrl._settings.clear("long_names")

    def tearDown(self):
        self.ctrl._settings.clear("long_names")

    def test_default_uses_short_names(self):
        """Short names enabled by default (long_names setting absent)."""
        self.assertTrue(self.ctrl._use_short_names)

    def test_long_names_setting_disables_short(self):
        """Setting long_names=True disables short name display."""
        self.ctrl._settings.setValue("long_names", True)
        self.assertFalse(self.ctrl._use_short_names)

    def test_long_names_false_keeps_short(self):
        """Explicitly setting long_names=False keeps short names on."""
        self.ctrl._settings.setValue("long_names", False)
        self.assertTrue(self.ctrl._use_short_names)

    def test_child_rows_show_short_names_by_default(self):
        """Child row text uses leaf name when short names is on."""
        # Add an object with a long DAG path
        self.ctrl._steps[0].objects[0].name = "|group1|subgrp|obj_A01"
        self.ctrl._populate_table()
        parent = self.tree.topLevelItem(0)
        child = parent.child(0)
        self.assertEqual(child.text(COL_DESC), "obj_A01")
        self.assertIsNone(child.data(COL_DESC, self.tree.TAIL_ROLE), "a leaf alone reads plain")
        # Its tooltip names the leaf and the whole path (on one line: a word
        # joiner after each "|" keeps Qt from breaking it there).
        tip = child.toolTip(COL_DESC).replace(chr(0x2060), "")
        self.assertIn("<b>obj_A01</b>", tip)
        self.assertIn("|group1|subgrp|obj_A01", tip)

    def test_child_rows_show_long_names_when_toggled(self):
        """Child row text uses full path when long names enabled: the
        parents faded, the leaf the tail (``TreeWidget.set_cell_tail``)."""
        self.ctrl._settings.setValue("long_names", True)
        self.ctrl._steps[0].objects[0].name = "|group1|subgrp|obj_A01"
        self.ctrl._populate_table()
        parent = self.tree.topLevelItem(0)
        child = parent.child(0)
        self.assertEqual(child.text(COL_DESC), "|group1|subgrp|obj_A01")
        self.assertEqual(child.data(COL_DESC, self.tree.TAIL_ROLE), len("|group1|subgrp|"))


class TestColorOverrideRestore(unittest.TestCase, _ControllerHarness):
    """Verify _restore_color_overrides applies persisted colours."""

    def setUp(self):
        self.setup_controller()

    def test_restore_mutates_palette(self):
        """Persisted fg override is applied to PASTEL_STATUS."""
        from uitk.managers.settings_manager import SettingsManager
        from tentacle.slots.tools._shot_manifest.manifest_data import PASTEL_STATUS

        settings = SettingsManager(namespace=self.ctrl._COLOR_SETTINGS_NS)
        orig_fg = str(PASTEL_STATUS["missing_object"][0])
        try:
            settings.setValue("missing_object/fg", "#FF0000")
            self.ctrl._restore_color_overrides()
            self.assertEqual(str(PASTEL_STATUS["missing_object"][0]), "#FF0000")
        finally:
            # Restore original to avoid polluting other tests
            settings.clear("missing_object/fg")
            PASTEL_STATUS["missing_object"] = (
                orig_fg,
                str(PASTEL_STATUS["missing_object"][1]),
            )

    def test_a_colour_for_a_key_since_split_carries_over_once(self):
        """Bug: the dropped behaviors' keys and a shot's updates got their own
        status keys (``dropped_behavior``, ``shot_update``), so a colour a
        user had set for the ones they were drawn in (``missing_behavior``,
        ``missing_shot``) stopped applying to them. Fixed: 2026-11-23 -- it
        is carried over once, saved, so the Colors editor shows it too; a
        choice made since is the user's."""
        from uitk.managers.settings_manager import SettingsManager
        from tentacle.slots.tools._shot_manifest.manifest_data import PASTEL_STATUS

        settings = SettingsManager(namespace=self.ctrl._COLOR_SETTINGS_NS)
        keys = ("missing_behavior/fg", "dropped_behavior/fg", "dropped_behavior/bg", "shot_update/fg")
        saved = {k: PASTEL_STATUS[k] for k in ("missing_behavior", "dropped_behavior", "shot_update")}
        for key in keys:
            self.addCleanup(settings.clear, key)
        self.addCleanup(self.ctrl._settings.clear, self.ctrl._COLOR_SPLIT_SETTING)
        self.addCleanup(PASTEL_STATUS.update, saved)
        self.ctrl._settings.clear(self.ctrl._COLOR_SPLIT_SETTING)
        for key in keys:
            settings.clear(key)
        settings.setValue("missing_behavior/fg", "#AA0000")
        self.ctrl._restore_color_overrides()
        self.assertEqual(str(PASTEL_STATUS["dropped_behavior"][0]), "#AA0000")
        self.assertEqual(settings.value("dropped_behavior/fg"), "#AA0000", "saved: the editor shows it")
        self.assertIsNone(settings.value("shot_update/fg"), "nothing set for the old key: nothing")
        settings.clear("dropped_behavior/fg")  # the user resets it in the editor
        PASTEL_STATUS.update(saved)
        self.ctrl._restore_color_overrides()
        self.assertIsNone(settings.value("dropped_behavior/fg"), "once: a reset stays")


class TestRowStatus(unittest.TestCase, _ControllerHarness):
    """Each row carries one status signal: its icon in the Step column, in
    its worst issue's colour, and a row tooltip listing the issues, a
    coloured glyph before each -- nothing tinted (2026-10-12: "the error
    color coding overlaps and is confusing ... format and color code (can
    just be newline text with a prefixed color coded icon)")."""

    def setUp(self):
        self.store = _fresh_store()
        self.setup_controller()
        self.store.define_shot("A01", 1, 40, ["obj_A01", "stray"])
        self.ctrl._steps = _make_steps("A01", "A02")
        self.ctrl._populate_table()

    def _assess(self):
        from pythontk import ObjectStatus, StepStatus

        missing = ObjectStatus(
            name="obj_A01", exists=False, status="missing_object", behaviors=[]
        )
        self.ctrl._last_results = [
            StepStatus(step_id="A01", built=True, objects=[missing]),
            StepStatus(step_id="A02", built=False),
        ]
        self.ctrl._apply_assessment(self.ctrl._last_results)

    def _row(self, step_id):
        return self.ctrl._step_items([step_id])[0]

    def test_a_missing_objects_row_says_the_engines_words(self):
        """Bug: the panel restated pythontk's sentence for a missing object, and
        both said "Build never creates objects" though Build makes its helpers,
        channels and audio nodes. Fixed: 2026-11-27 -- one sentence, the
        engine's (``StepStatus.HELP``), saying what Build never makes."""
        from pythontk import StepStatus

        self._assess()
        tip = self.tree.row_tooltip(self._row("A01").child(0))
        self.assertIn(StepStatus.HELP["missing_object"], tip)
        self.assertNotIn("never creates objects", StepStatus.HELP["missing_object"])

    def _tinted(self, item):
        return [
            c
            for c in range(self.tree.columnCount())
            if item.background(c).style() != QtCore.Qt.NoBrush
            or item.foreground(c).style() != QtCore.Qt.NoBrush
        ]

    def test_a_row_says_its_issues_in_its_tooltip_never_in_a_tint(self):
        from tentacle.slots.tools._shot_manifest.manifest_data import (
            ManifestData,
        )

        self._assess()
        a01, a02 = self._row("A01"), self._row("A02")
        tip = self.tree.row_tooltip(a01)
        self.assertIn(ManifestData.glyph_html("missing_object"), tip)
        self.assertIn("obj_A01", tip)
        self.assertIn(ManifestData.LEVEL_GLYPHS["info"], self.tree.row_tooltip(a02))
        for row in (a01, a02, a01.child(0), a01.child(1)):
            self.assertEqual(self._tinted(row), [], row.text(COL_DESC))
        missing = a01.child(0)
        self.assertIn("Not found", self.tree.row_tooltip(missing))
        self.assertFalse(missing.icon(COL_STEP).isNull(), "its status icon")

    def test_a_row_shows_what_the_sheets_check_found_before_and_after_an_assess(self):
        """The reader kept each row's issues and the panel read none: a sheet with a word no
        template has, or a needed cell left empty, loaded with nothing said but a log line.
        Added: 2026-11-25"""
        from pythontk import StepStatus
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_STATUS, ManifestData

        steps = _make_steps("A01", "A02")
        steps[0].rows = [{"issues": [("Clip", "use needs its Clip: write the take it plays")], "warnings": []}]
        steps[1].rows = [{"issues": [], "warnings": [("Clip", "the take OPEN is not named for its step: A02 says it")]}]
        self.ctrl._steps = steps
        self.ctrl._populate_table()
        a01, a02 = self._row("A01"), self._row("A02")
        # As the sheet loads, with no Assess: the sheet's own problems need no scene to be known.
        self.assertEqual(a01.text(COL_STATUS), StepStatus.LABELS["sheet"])
        self.assertIn("row 1 (Clip): use needs its Clip: write the take it plays", self.tree.row_tooltip(a01))
        self.assertIn(ManifestData.glyph_html("sheet"), self.tree.row_tooltip(a01))
        self.assertEqual(a02.text(COL_STATUS), StepStatus.LABELS["sheet_warning"])
        self.assertEqual(self.ctrl._sheet_issue_note(), "The sheet has 1 issue and 1 warning: hover a marked step.")
        # And in the assessment, where the step's status is the sheet's.
        results = [
            StepStatus(step_id="A01", built=True, sheet=steps[0].sheet_issues()),
            StepStatus(step_id="A02", built=True, sheet=steps[1].sheet_issues()),
        ]
        self.ctrl._last_results = results
        self.ctrl._apply_assessment(results)
        a01, a02 = self._row("A01"), self._row("A02")
        self.assertEqual(a01.text(COL_STATUS), StepStatus.LABELS["sheet"])
        tip = self.tree.row_tooltip(a01)
        self.assertIn(StepStatus.HELP["sheet"], tip)
        self.assertIn("row 1 (Clip): use needs its Clip", tip)
        self.assertIn("the take OPEN is not named for its step", self.tree.row_tooltip(a02))

    def test_a_row_says_its_cause_in_words_without_a_hover(self):
        """The cause was in the tooltip alone: a row had to be hovered to learn
        why its icon was red. Added: 2026-11-22"""
        from pythontk import StepStatus
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_STATUS

        self._assess()
        a01, a02 = self._row("A01"), self._row("A02")
        self.assertEqual(a01.text(COL_STATUS), StepStatus.LABELS["missing_object"])
        self.assertEqual(a02.text(COL_STATUS), StepStatus.LABELS["missing_shot"])
        self.assertEqual(a01.child(0).text(COL_STATUS), StepStatus.LABELS["missing_object"])
        header = self.tree.header()
        self.assertEqual(header.visualIndex(COL_STATUS), 1, "drawn beside the step it marks")
        self.assertEqual(self._tinted(a01), [], "in plain words: still nothing tinted")

    def test_a_users_own_column_order_survives_a_redraw(self):
        """The Status column's place is a default: once the user drags it,
        a redraw leaves it where they put it. (Its first form moved the
        section on every redraw, and the move saved itself over the user's
        order.) Fixed: 2026-11-22"""
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_STATUS

        config = self.tree._column_settings
        self.addCleanup(config.clear, "column_order")
        self._assess()
        header = self.tree.header()
        self.assertEqual(header.visualIndex(COL_STATUS), 1)
        header.moveSection(1, 4)  # the user drags Status further right
        self.ctrl._redraw()
        self.assertEqual(header.visualIndex(COL_STATUS), 4)

    def test_a_hand_edited_step_is_not_drawn_as_a_locked_one(self):
        """Edited-by-hand and locked shared the lock's glyph and grey.
        Fixed: 2026-11-22"""
        from pythontk import StepStatus
        from tentacle.slots.tools._shot_manifest.manifest_data import (
            COL_STATUS,
            ManifestData,
        )

        self.ctrl._last_results = [
            StepStatus(step_id="A01", built=True, edited=True),
            StepStatus(step_id="A02", built=True, locked=True),
        ]
        self.ctrl._apply_assessment(self.ctrl._last_results)
        self.assertEqual(self._row("A01").text(COL_STATUS), StepStatus.LABELS["edited"])
        self.assertEqual(self._row("A02").text(COL_STATUS), StepStatus.LABELS["locked"])
        self.assertNotEqual(ManifestData.level("edited"), ManifestData.level("locked"))
        self.assertNotEqual(ManifestData.glyph_html("edited"), ManifestData.glyph_html("locked"))
        self.assertNotEqual(ManifestData.status_color("edited"), ManifestData.status_color("locked"))

    def test_a_step_rows_icon_is_its_state(self):
        """Every step row wore the same staircase, its colour the one sign of
        its state: a shape that said "step" sixty times (and stepped keys, to
        an animator) while the tooltips and Build's plan had a shape per
        state.  The icon is the row's state now: none before an Assess, then
        one shape each.  Changed: 2026-11-22 (the user: "the icons that look
        like step for each shot main row seem a bit awkward")."""
        from pythontk import ObjectStatus, StepStatus

        ids = ("A01", "A02", "A03", "A04", "A05")

        def icons():
            # Each row's icon by its uitk name: what TreeWidget.set_item_icon
            # keeps to draw it again on a theme change (uitk has no public
            # reader; the panel's own role for it is gone, 2026-11-23).
            def name(item):
                record = item.data(0, QtCore.Qt.UserRole + 100)
                return record.get("icon_name") if isinstance(record, dict) else None

            return {sid: name(self._row(sid)) for sid in ids}

        def obj(name, status):
            return ObjectStatus(name=name, exists=status != "missing_object", status=status, behaviors=[])

        self.ctrl._load_data(_make_steps(*ids), csv_path="/some/file.csv")
        self.assertEqual(set(icons().values()), {None}, "not assessed: no state to show")
        self.assertFalse(
            self._row("A01").icon(COL_STEP).isNull(), "a blank keeps the step's text in line"
        )
        self.ctrl._last_results = [
            StepStatus(step_id="A01", built=True, objects=[obj("obj_A01", "valid")]),
            StepStatus(step_id="A02", built=False),
            StepStatus(step_id="A03", built=True, objects=[obj("obj_A03", "missing_object")]),
            StepStatus(step_id="A04", built=True, edited=True),
            StepStatus(step_id="A05", built=True, objects=[obj("obj_A05", "not_in_shot")]),
        ]
        self.ctrl._apply_assessment(self.ctrl._last_results)
        self.assertEqual(
            icons(),
            {"A01": "check", "A02": "info", "A03": "error", "A04": "edit", "A05": "warning"},
        )
        self.ctrl._last_results = []  # the assessment dropped: the states go with it
        self.ctrl._populate_table()
        self.assertEqual(set(icons().values()), {None})

    def test_the_build_button_says_how_many_steps_it_changes_and_its_plan(self):
        """Build said nothing of what it would do until pressed.
        Added: 2026-11-22"""
        self.ui.b003.toolTip.return_value = "Build the shots."
        self._assess()
        self.ctrl._update_build_button()
        self.ui.b003.setText.assert_called_with("Build (1)")
        said = self.ui.b003.setToolTip.call_args[0][0]
        self.assertIn("1 to create", said)
        self.assertIn("1 needs you", said, "the object no Build can supply")
        self.ctrl._last_results = []
        self.ctrl._update_build_button()
        self.ui.b003.setText.assert_called_with("Build")
        self.ui.b003.setToolTip.assert_called_with("Build the shots.")

    def test_the_issues_view_hides_what_needs_nothing_and_builds_the_same(self):
        """Hide > Steps With Nothing to Do: only the rows that need something
        show; a view, so Assess and Build still take every step.
        Added: 2026-11-22"""
        from pythontk import ObjectStatus, StepStatus

        self.addCleanup(self.ctrl._settings.clear, "issues_only")
        self.ctrl._steps = _make_steps("A01", "A02", "A03")
        self.ctrl._populate_table()
        missing = ObjectStatus(name="obj_A01", exists=False, status="missing_object", behaviors=[])
        fine = ObjectStatus(name="obj_A03", exists=True, status="valid", behaviors=[])
        self.ctrl._last_results = [
            StepStatus(step_id="A01", built=True, objects=[missing]),
            StepStatus(step_id="A02", built=False),
            StepStatus(step_id="A03", built=True, objects=[fine]),
        ]
        self.ctrl._apply_assessment(self.ctrl._last_results)
        def rows():
            return {sid: self._row(sid).isHidden() for sid in ("A01", "A02", "A03")}

        self.assertEqual(rows(), {"A01": False, "A02": False, "A03": False})
        self.ctrl._set_issues_only(True)
        self.assertEqual(rows(), {"A01": False, "A02": False, "A03": True}, "in sync: out of the way")
        self.assertEqual(len(self.ctrl._shown_steps()), 3, "a view: Build still takes every step")
        hide = dict((label.split(" (")[0], on) for label, _a, on, _t in self.ctrl._hide_actions())
        show = dict((label.split(" (")[0], on) for label, _a, on, _t in self.ctrl._show_actions())
        self.assertEqual((hide["Steps With Nothing to Do"], show["Steps With Nothing to Do"]), (False, True))
        self.ctrl._redraw()
        self.assertTrue(self._row("A03").isHidden(), "kept across a redraw")
        self.ctrl._set_issues_only(False)
        self.assertEqual(rows(), {"A01": False, "A02": False, "A03": False})

    def test_the_search_shows_the_steps_whose_words_match(self):
        """The view row's search field, as the Unity manifest's: only the
        steps whose words match every word typed show (a step's ID, an
        object's name); a view, so Build still takes every step.
        Added: 2026-11-23"""
        self.ctrl._steps = _make_steps("A01", "A02", "A03")
        self.ctrl._populate_table()
        def rows():
            return {sid: self._row(sid).isHidden() for sid in ("A01", "A02", "A03")}

        self.ctrl._search_field.setText("a02")
        self.assertEqual(rows(), {"A01": True, "A02": False, "A03": True})
        self.assertEqual(len(self.ctrl._shown_steps()), 3, "a view: Build still takes every step")
        self.ctrl._search_field.setText("obj_a03")
        self.assertEqual(rows(), {"A01": True, "A02": True, "A03": False}, "an object's name finds its step")
        self.ctrl._redraw()
        self.assertTrue(self._row("A01").isHidden(), "kept across a redraw")
        self.ctrl._search_field.clear()
        self.assertEqual(rows(), {"A01": False, "A02": False, "A03": False})

    def test_the_detail_shows_the_selected_rows_words_and_issues(self):
        """The detail of the selection, under the table, as the Unity
        manifest's: a step's ID and words, an object's name and step, and the
        issues its tooltips list, kept in view.
        Added: 2026-11-23"""
        from pythontk import ObjectStatus, StepStatus

        self.ctrl._steps = _make_steps("A01", "A02")
        self.ctrl._populate_table()
        missing = ObjectStatus(name="obj_A01", exists=False, status="missing_object", behaviors=[])
        self.ctrl._last_results = [
            StepStatus(step_id="A01", built=True, objects=[missing]),
            StepStatus(step_id="A02", built=False),
        ]
        self.ctrl._apply_assessment(self.ctrl._last_results)
        tree = self.ctrl.ui.tbl_steps
        tree.clearSelection()
        self.assertIn("Select a row", self.ctrl._detail.toPlainText())
        self._row("A01").setSelected(True)
        said = self.ctrl._detail.toPlainText()
        self.assertIn("A01", said)
        self.assertIn("Content for A01", said, "the step's words")
        self.assertIn("obj_A01", said, "its issue, as its tooltip lists it")
        tree.clearSelection()
        self._row("A01").setExpanded(True)
        tree.setCurrentItem(self._row("A01").child(0))
        self.ctrl._show_detail()
        said = self.ctrl._detail.toPlainText()
        self.assertIn("obj_A01", said)
        self.assertIn("Step: A01", said, "an object says its step (its header, a property grid)")

    def test_the_detail_says_what_the_selected_row_says_now(self):
        """Bug: the detail was filled on a selection change alone, so a row
        marked again under it (its range colliding, a new assessment) kept its
        old words there; and a redraw dropped the selection, emptying it.
        Fixed: 2026-11-23 -- filled again after each marking, and a redraw
        keeps the rows selected (by what they show)."""
        from pythontk import StepStatus

        self.ctrl._steps = _make_steps("A01", "A02")
        self.ctrl._populate_table()
        self._row("A02").setSelected(True)
        self.assertNotIn("overlaps", self.ctrl._detail.toPlainText())
        self.ctrl._user_ranges.update({"A01": (1.0, 40.0), "A02": (30.0, 60.0)})
        self.ctrl._validate_range_collisions(
            [("A01", 1.0, 40.0, True), ("A02", 30.0, 60.0, True)]
        )
        self.assertIn("overlaps", self.ctrl._detail.toPlainText(), "marked under it")
        self.ctrl._user_ranges.clear()
        self.ctrl._range_issues.clear()
        self.ctrl._last_results = [StepStatus(step_id="A02", built=False)]
        self.ctrl._redraw()
        self.assertTrue(self._row("A02").isSelected(), "a redraw keeps the selection")
        said = self.ctrl._detail.toPlainText()
        self.assertIn("A02", said)
        self.assertIn(StepStatus.HELP["missing_shot"], said, "the new assessment's words")
        child = self._row("A02").child(0)
        self.tree.clearSelection()
        child.setSelected(True)
        self.ctrl._redraw()
        self.assertTrue(self._row("A02").child(0).isSelected(), "an object row too")

    def test_the_issues_view_keeps_every_row_that_says_something(self):
        """A step whose only finding is an object the sheet does not list, and
        a step a Local Edit changed, are not "nothing to do": the view goes by
        what the row says, not by whether Build has work. Added: 2026-11-22"""
        from pythontk import ObjectStatus, StepStatus

        self.addCleanup(self.ctrl._settings.clear, "issues_only")
        self.ctrl._load_data(_make_steps("A01", "A02", "A03"), csv_path="/some/file.csv")
        self.ctrl._editor.edits.set_step("A02", "description", "Reworded", sheet="")
        self.ctrl._editor.refresh()
        def fine(n):
            return ObjectStatus(name=n, exists=True, status="valid", behaviors=[])

        self.ctrl._last_results = [
            StepStatus(step_id="A01", built=True, objects=[fine("obj_A01")], additional_objects=["stray"]),
            StepStatus(step_id="A02", built=True, objects=[fine("obj_A02")]),
            StepStatus(step_id="A03", built=True, objects=[fine("obj_A03")]),
        ]
        self.ctrl._apply_assessment(self.ctrl._last_results)
        self.ctrl._set_issues_only(True)
        self.assertEqual(
            {sid: self._row(sid).isHidden() for sid in ("A01", "A02", "A03")},
            {"A01": False, "A02": False, "A03": True},
            "an unlisted object and a Local Edit both say something",
        )

    def test_a_shots_member_the_step_does_not_list_is_marked_not_tinted(self):
        member = self._row("A01").child(1)
        self.assertEqual(member.text(COL_DESC), "stray")
        self.assertEqual(self._tinted(member), [])
        self.assertIn("not listed", self.tree.row_tooltip(member))

    def test_a_cells_own_tooltip_follows_the_rows(self):
        self._assess()
        a01 = self._row("A01")
        a01.setToolTip(COL_DESC, "Sheet: Open the lid")
        index = self.tree.indexFromItem(a01, COL_DESC)
        tip = self.tree.item_tooltip(index, a01.toolTip(COL_DESC))
        self.assertTrue(tip.endswith("Sheet: Open the lid"), tip)
        self.assertIn("obj_A01", tip)

    def test_overlapping_ranges_are_a_row_status(self):
        self.ctrl._user_ranges.update({"A01": (1.0, 40.0), "A02": (30.0, 60.0)})
        self.ctrl._validate_range_collisions(
            [("A01", 1.0, 40.0, True), ("A02", 30.0, 60.0, True)]
        )
        a02 = self._row("A02")
        self.assertIn("overlaps 'A01'", self.tree.row_tooltip(a02))
        self.assertEqual(self._tinted(a02), [])


class TestPanelPalette(unittest.TestCase):
    """Bug: the panel's palette WAS the engine's (``PASTEL_STATUS =
    SHOT_PALETTE``), so the Colors... editor recoloured the Shot Sequencer too.
    Fixed: 2026-10-12"""

    def test_recolouring_the_panel_leaves_the_engines_palette(self):
        from pythontk import SHOT_PALETTE
        from tentacle.slots.tools._shot_manifest.manifest_data import (
            PASTEL_STATUS,
            ManifestData,
        )

        orig = PASTEL_STATUS["missing_behavior"]
        self.addCleanup(PASTEL_STATUS.__setitem__, "missing_behavior", orig)
        PASTEL_STATUS["missing_behavior"] = ("#AABBCC", None)
        self.assertNotEqual(str(SHOT_PALETTE["missing_behavior"][0]), "#AABBCC")
        self.assertIn("#AABBCC", ManifestData.glyph_html("missing_behavior"))


class TestEditsMode(unittest.TestCase, _ControllerHarness):
    """Header menu > Edits: Keep All Edits, Rebuild Hand-Edited Shots or
    Compare to Original Sheet, Reset beside it -- one control for what View
    Original Sheet, Reset Local Edits and Rebuild Edited Shots each did
    (2026-10-12: "view original sheet should be renamed ... its not only a
    view. and it feels redundant with reset local edits. perhaps rebuild
    edited shots can also be collapsed into this option")."""

    SHEET = "/some/file.csv"

    def setUp(self):
        self.store = _fresh_store()
        SettingsManager(namespace="ShotManifest").clear("rebuild_edited")
        self.setup_controller()
        self.addCleanup(self.ctrl._settings.clear, "rebuild_edited")
        from uitk.widgets.menu import Menu

        self.menu = Menu()
        self.addCleanup(self.menu.deleteLater)
        self.ctrl._editor.add_header_options(self.menu)
        self.cmb = self.ctrl._editor._cmb_edits
        self.btn = self.ctrl._editor._btn_reset
        self.ctrl._load_data(_make_steps("A01", "A02"), csv_path=self.SHEET)

    def _pick(self, mode):
        self.cmb.setCurrentIndex(self.cmb.findData(mode))
        for _ in range(3):
            QtWidgets.QApplication.processEvents()

    def test_its_modes_and_the_mode_in_force(self):
        self.assertEqual(
            [self.cmb.itemText(i) for i in range(self.cmb.count())],
            [
                "Keep All Edits",
                "Rebuild Hand-Edited Shots",
                "Compare to Original Sheet",
            ],
        )
        self.assertEqual(self.cmb.currentData(), "keep")
        self.assertEqual(self.btn.text(), "Reset")
        self.assertFalse(self.btn.isEnabled(), "nothing to reset")

    def test_rebuild_is_kept_per_user(self):
        self._pick("rebuild")
        self.assertTrue(self.ctrl._rebuild_edited)
        self.assertTrue(self.ctrl._manifest(self.store).rebuild_edited)
        self._pick("keep")
        self.assertFalse(self.ctrl._rebuild_edited)

    def test_an_edited_cell_reads_as_a_redline(self):
        """Italic alone marked an edit, an audio row and a shot's member alike.
        Added: 2026-11-22"""
        from tentacle.slots.tools._shot_manifest.manifest_data import EDIT_COLOR

        self.ctrl._editor.edits.set_step("A01", "name", "Renamed", sheet="A01")
        self.ctrl._editor.refresh()
        edited, plain = self.tree.topLevelItem(0), self.tree.topLevelItem(1)
        self.assertEqual(edited.text(COL_STEP), "Renamed")
        self.assertEqual(edited.foreground(COL_STEP).color().name().lower(), EDIT_COLOR.lower())
        self.assertIn("Sheet: A01", edited.toolTip(COL_STEP))
        self.assertEqual(plain.foreground(COL_STEP).style(), QtCore.Qt.NoBrush)

    def test_compare_shows_the_sheet_refuses_build_and_returns_to_the_mode(self):
        self._pick("rebuild")
        self.ctrl._editor.edits.set_step("A01", "name", "Renamed", sheet="A01")
        self.ctrl._editor.refresh()
        self.assertEqual(self.btn.text(), "Reset (1)")
        self.assertTrue(self.btn.isEnabled())
        self._pick("compare")
        self.assertTrue(self.ctrl._editor.viewing_original)
        self.assertFalse(self.btn.isEnabled(), "the edits are not in force")
        self.assertEqual(self.tree.topLevelItem(0).text(COL_STEP), "A01")
        with patch.object(self.ctrl, "_ensure_steps") as ensure:
            self.ctrl.build()
        ensure.assert_not_called()
        self._pick("rebuild")
        self.assertFalse(self.ctrl._editor.viewing_original)
        self.assertTrue(self.ctrl._rebuild_edited, "Compare kept the mode")
        self.assertEqual(self.tree.topLevelItem(0).text(COL_STEP), "Renamed")

    def test_the_original_view_keeps_its_mark_in_the_footer_and_the_mark_returns(self):
        """The view's only sign was the footer's message, which an assessment's summary
        replaced within half a second (scripts-a6's review of the demo, 2026-11-28): a
        mark beside it stays while the sheet as delivered shows. Added: 2026-11-28"""
        from uitk.widgets.footer import Footer

        self.ui.footer = Footer()
        self.ctrl._editor.view_original(True)
        mark = self.ui.footer.findChild(QtWidgets.QPushButton, "btn_original_sheet")
        self.assertIsNotNone(mark, "a mark in the footer")
        self.assertFalse(mark.isHidden(), "shown while the sheet as delivered shows")
        self.ctrl._set_footer("Assessment: 3/3 steps built")
        self.assertFalse(mark.isHidden(), "the footer's message replaced, the mark stays")
        mark.click()
        self.assertFalse(self.ctrl._editor.viewing_original, "pressing it returns to the manifest")
        self.assertTrue(mark.isHidden())
        self.assertEqual(self.cmb.currentData(), "keep", "the Edits mode in force again")

    def test_the_combo_follows_a_view_set_elsewhere(self):
        self.ctrl._editor.view_original(True)
        self.assertEqual(self.cmb.currentData(), "compare")
        self.ctrl._editor.view_original(False)
        self.assertEqual(self.cmb.currentData(), "keep")


class TestViewCombos(unittest.TestCase, _ControllerHarness):
    """The row above the table: Select, Expand, Collapse, Hide and Show, a
    combobox each covering every action of its kind -- the header menu's
    Expand All Missing / Expand All Extra and Hide Missing Shots folded in
    (2026-10-12: "add a select, expand, collapse, hide, show comboboxes and
    remove the existing individual buttons for these actions. they should
    cover all perceived actions including expand and collapse all")."""

    def setUp(self):
        from uitk.widgets.comboBox import ComboBox

        self.store = _fresh_store()
        self.setup_controller()
        self.addCleanup(self.ctrl._settings.setValue, "hide_missing", False)
        self.ctrl._settings.setValue("hide_missing", False)
        self.store.define_shot("A01", 1, 40, ["obj_A01", "stray"])
        self.ctrl._steps = _make_steps("A01", "A02", "A03")
        self.ctrl._source, self.ctrl._csv_path = "csv", "X:/sheet.csv"
        self.ctrl._populate_table()
        self.combos = {}
        for name, _title, _lister in self.ctrl.VIEW_COMBOS:
            cmb = ComboBox()
            self.addCleanup(cmb.deleteLater)
            setattr(self.ui, name, cmb)
            self.combos[name] = cmb
        self.ctrl._setup_view_combos()

    def _labels(self, name):
        cmb = self.combos[name]
        return [cmb.itemText(i) for i in range(cmb.count())]

    def _pick(self, name, label):
        """Open the combo (its rows listed afresh) and pick *label*."""
        cmb = self.combos[name]
        cmb.before_popup_shown.emit()
        index = next(i for i in range(cmb.count()) if cmb.itemText(i).startswith(label))
        self.assertTrue(cmb.model().item(index).isEnabled(), label)
        cmb.setCurrentIndex(index)
        self.assertEqual(cmb.currentIndex(), -1, "its title again")

    def _expanded(self):
        return [
            self.tree.topLevelItem(i).text(COL_STEP)
            for i in range(self.tree.topLevelItemCount())
            if self.tree.topLevelItem(i).isExpanded()
        ]

    def test_each_shows_its_title_and_lists_its_actions(self):
        for name, title, _lister in self.ctrl.VIEW_COMBOS:
            cmb = self.combos[name]
            self.assertEqual(cmb.currentIndex(), -1)
            self.assertEqual(cmb.header_text, title)
        self.assertEqual(
            self._labels("cmb_expand"),
            [
                "All",
                "Rows with Issues",
                "Rows with Objects Not in the Manifest",
                "Selected Rows",
            ],
        )
        self.assertEqual(
            self._labels("cmb_collapse"),
            ["All", "Rows Without Issues", "Selected Rows"],
        )

    def test_expand_and_collapse_all(self):
        self._pick("cmb_expand", "All")
        self.assertEqual(self._expanded(), ["A01", "A02", "A03"])
        self._pick("cmb_collapse", "All")
        self.assertEqual(self._expanded(), [])

    def test_expand_the_rows_with_objects_not_in_the_manifest(self):
        self._pick("cmb_expand", "Rows with Objects Not in the Manifest")
        self.assertEqual(self._expanded(), ["A01"])

    def test_an_action_with_nothing_to_act_on_is_disabled(self):
        cmb = self.combos["cmb_expand"]
        cmb.before_popup_shown.emit()
        issues = self._labels("cmb_expand").index("Rows with Issues")
        self.assertFalse(cmb.model().item(issues).isEnabled(), "not assessed")
        self.assertIn("Assess first", cmb.itemData(issues, QtCore.Qt.ToolTipRole))

    def test_select_rows_then_their_objects_in_the_scene(self):
        self._pick("cmb_select", "Unbuilt Steps")
        selected = sorted(i.text(COL_STEP) for i in self.tree.selectedItems())
        self.assertEqual(selected, ["A02", "A03"])
        with patch.object(self.ctrl, "_show_in_outliner") as reveal:
            self._pick("cmb_select", "Scene: Objects of Selected Rows")
        reveal.assert_called_once_with(["obj_A02", "obj_A03"])

    def test_hide_and_show_the_steps_without_a_shot(self):
        self.assertFalse(self.ctrl._hide_missing)
        self._pick("cmb_hide", "Steps Without a Shot")
        self.assertTrue(self.ctrl._hide_missing)
        self.assertEqual([s.step_id for s in self.ctrl._shown_steps()], ["A01"])
        self._pick("cmb_show", "Steps Without a Shot")
        self.assertFalse(self.ctrl._hide_missing)

    def test_hide_the_selected_steps_as_a_local_edit(self):
        self.ctrl._editor.load()
        self.ctrl._step_items(["A03"])[0].setSelected(True)
        with patch.object(self.ctrl._editor, "_commit") as commit:
            self._pick("cmb_hide", "Selected Steps")
        commit.assert_called_once()
        self.assertEqual(self.ctrl._editor.edits.hidden_steps(), ["A03"])
        self._pick_show_hidden()

    def _pick_show_hidden(self):
        with patch.object(self.ctrl._editor, "_commit"):
            self._pick("cmb_show", "Hidden Steps")
        self.assertEqual(self.ctrl._editor.edits.hidden_steps(), [])

    def test_a_wheel_over_a_closed_combo_runs_nothing(self):
        """Bug: a wheel turned over the closed Hide combo stepped to its first
        enabled row and ran it: Steps Without a Shot hidden, unseen.
        Fixed: 2026-10-12"""
        from qtpy import QtGui

        cmb = self.combos["cmb_hide"]
        for delta in (-120, 120):
            event = QtGui.QWheelEvent(
                QtCore.QPointF(5, 5),
                QtCore.QPointF(5, 5),
                QtCore.QPoint(0, 0),
                QtCore.QPoint(0, delta),
                QtCore.Qt.NoButton,
                QtCore.Qt.NoModifier,
                QtCore.Qt.NoScrollPhase,
                False,
            )
            QtWidgets.QApplication.sendEvent(cmb, event)
        self.assertFalse(self.ctrl._hide_missing)
        self.assertEqual(cmb.currentIndex(), -1)

    def test_a_pick_acts_on_the_rows_drawn_since_the_list_opened(self):
        """Bug: an action held the rows listed when its combo opened; a
        redraw while it was open (a store edit, the deferred Assess) deleted
        them, and the pick raised "Internal C++ object already deleted".
        Fixed: 2026-10-12"""
        cmb = self.combos["cmb_select"]
        cmb.before_popup_shown.emit()
        self.ctrl._populate_table()  # a redraw while it is open
        index = next(
            i for i in range(cmb.count()) if cmb.itemText(i).startswith("All Steps")
        )
        cmb.setCurrentIndex(index)
        selected = sorted(i.text(COL_STEP) for i in self.tree.selectedItems())
        self.assertEqual(selected, ["A01", "A02", "A03"])

    def test_show_hidden_objects_leaves_a_locked_steps_hidden(self):
        """A locked step takes no Local Edit until it is unlocked; Show >
        Hidden Objects showed its objects all the same.
        Fixed: 2026-10-12"""
        editor = self.ctrl._editor
        editor.load()
        editor.edits.set_object("A01", "obj_A01", "hidden", True)
        editor.edits.set_object("A02", "obj_A02", "hidden", True)
        self.store.update_shot(self.store.shot_by_name("A01").shot_id, locked=True)
        cmb = self.combos["cmb_show"]
        cmb.before_popup_shown.emit()
        self.assertIn("Hidden Objects (1)", self._labels("cmb_show"))
        with patch.object(editor, "_commit"):
            self._pick("cmb_show", "Hidden Objects")
        self.assertEqual(editor.edits.hidden_objects(), [("A01", "obj_A01")])


class TestTheTableFollowsEveryShotEdit(unittest.TestCase, _ControllerHarness):
    """Every shot edit, made in any panel, reaches the table (2026-10-07:
    "the manifest doesn't refresh properly on many actions").  The engine's
    bound edits write the shots directly -- no ShotUpdated -- so a sheet's
    built rows used to keep their old Start / End, and only after a Build in
    this session did any event refresh them."""

    def setUp(self):
        self.store = _fresh_store()
        self.setup_controller()
        self.store.define_shot("A01", 10, 50, metadata={"step": "A01"})
        self.ctrl._source, self.ctrl._csv_path = "csv", "X:/sheet.csv"
        self.ctrl._first_shown = True
        self.ctrl._populate_table()

    def _cells(self, step_id):
        from tentacle.slots.tools._shot_manifest.manifest_data import (
            COL_END,
            COL_START,
        )

        for i in range(self.tree.topLevelItemCount()):
            row = self.tree.topLevelItem(i)
            if row.text(0) == step_id:
                return row.text(COL_START), row.text(COL_END)
        return None

    def test_a_built_row_shows_its_shot_from_the_start(self):
        self.assertEqual(self._cells("A01"), ("10", "50"))

    def test_a_bound_edit_made_elsewhere_reaches_the_built_row(self):
        shot = self.store.shot_by_name("A01")
        with self.store.scene_edit("trim"):
            shot.end = 40.0  # as the engine's trim writes it: no ShotUpdated
            self.store.mark_dirty()
        self.assertEqual(self._cells("A01"), ("10", "40"))

    def test_a_shot_deleted_or_added_elsewhere_reshapes_a_sheet(self):
        """Bug: with a sheet loaded, only Start / End followed the store -- a
        step whose shot was deleted elsewhere still read as built (its range
        locked), and a shot added elsewhere never showed as "not in doc".
        Fixed: 2026-10-07"""
        from qtpy.QtCore import Qt

        a01 = self.store.shot_by_name("A01")
        self.store.remove_shot(a01.shot_id)
        self.assertEqual(self._cells("A01"), ("", ""), "no shot, no range")
        row = next(
            self.tree.topLevelItem(i)
            for i in range(self.tree.topLevelItemCount())
            if self.tree.topLevelItem(i).text(0) == "A01"
        )
        self.assertTrue(row.flags() & Qt.ItemIsEditable, "an unbuilt row takes a range")
        extra = self.store.define_shot("Extra", 300, 340)
        self.assertEqual(self._cells("Extra"), ("300", "340"), "listed, not in doc")
        with self.store.scene_edit("trim"):
            extra.end = 330.0
        self.assertEqual(self._cells("Extra")[1], "330", "its range follows too")
        self.assertEqual(self._cells("A01"), ("", ""))  # the table was redrawn

    def test_an_unbuilt_row_keeps_its_own_range(self):
        self.ctrl._user_ranges["A02"] = (60.0, 90.0)
        self.ctrl._populate_table()
        with self.store.scene_edit("trim"):
            self.store.shot_by_name("A01").end = 40.0
        self.assertEqual(self._cells("A02"), ("60", "90"))

    def test_a_showing_assessment_is_run_again_once_edits_settle(self):
        from pythontk import StepStatus
        from mayatk.anim_utils.shots._shots import (
            ActiveShotChanged,
            BatchComplete,
            ShotRemoved,
            ShotsEdited,
            ShotUpdated,
        )

        shot = self.store.shot_by_name("A01")
        for event in (
            ShotUpdated(shot=shot),
            ShotRemoved(shot_id=99),
            BatchComplete(),
            ShotsEdited(label="trim"),
        ):
            with self.subTest(event=event.name):
                sentinel = [StepStatus(step_id="A01", built=True)]
                self.ctrl._last_results = sentinel
                with patch.object(self.ctrl, "_reassess_soon") as soon:
                    self.ctrl._on_store_event(event)
                soon.assert_called_once_with()
                self.assertIs(self.ctrl._last_results, sentinel, "kept until re-run")
        with patch.object(self.ctrl, "_reassess_soon") as soon:
            self.ctrl._on_store_event(ActiveShotChanged(shot_id=shot.shot_id))
        soon.assert_not_called()

    def test_with_no_assessment_showing_none_is_run(self):
        from mayatk.anim_utils.shots._shots import ShotsEdited

        self.ctrl._last_results = []
        with patch.object(self.ctrl, "_reassess_soon") as soon:
            self.ctrl._on_store_event(ShotsEdited(label="trim"))
        soon.assert_not_called()

    def test_a_hidden_panel_re_assesses_when_shown(self):
        self.ctrl.ui.isVisible = MagicMock(return_value=False)
        with patch.object(self.ctrl, "assess") as assess:
            self.ctrl._reassess()
            assess.assert_not_called()
            self.ctrl.ui.isVisible.return_value = True
            self.ctrl._on_show()
            assess.assert_called_once_with(skip_key_check=True, note="")
            self.ctrl._on_show()
            assess.assert_called_once_with(skip_key_check=True, note="")


class TestBuildOptions(unittest.TestCase, _ControllerHarness):
    """The header menu's Build options reach the engine: the Edits mode's
    Keep / Rebuild Hand-Edited Shots (Keep by default) and a Key / Marker /
    Off choice per behavior type (Off by default), both kept per user."""

    _KEYS = ("rebuild_edited", "keyed_behaviors", "marked_behaviors")

    def setUp(self):
        self.store = _fresh_store()
        for key in self._KEYS + ("disabled_behaviors",):
            SettingsManager(namespace="ShotManifest").clear(key)
        self.setup_controller()
        for key in self._KEYS + ("disabled_behaviors",):
            self.addCleanup(self.ctrl._settings.clear, key)

    def test_edited_shots_are_kept_by_default(self):
        self.assertFalse(self.ctrl._rebuild_edited)
        self.assertFalse(self.ctrl._manifest(self.store).rebuild_edited)

    def test_behaviors_are_off_until_chosen(self):
        """("behaviors should default to off")"""
        every = frozenset(Behaviors.list_behaviors())
        self.assertEqual({self.ctrl._behavior_mode(n) for n in every}, {"off"})
        self.assertEqual(self.ctrl._manifest(self.store).disabled_behaviors, every)

    def test_a_behavior_a_sheet_in_cells_names_by_its_word_starts_at_key(self):
        """A sheet written in cells asks for a highlight with the word ``highlight``, and a new
        scene still started it Off: the first Build keyed nothing the sheet asked for and every
        chip showed struck. A behavior a sentence only implies stays Off. Added: 2026-11-25"""
        from pythontk import BuilderStep

        asks = BuilderStep("A01", "A", "t", "", [])
        asks.rows = [{"cells": True, "word": "hide"}, {"cells": True, "word": "use"}]
        implied = BuilderStep("A02", "A", "The door is highlighted", "", [])
        implied.rows = [{"text": "The door is highlighted"}]
        self.ctrl._loaded_sheet = lambda: "O:/docs/service.csv"
        self.ctrl._active_store = lambda: self.store
        self.ctrl._sheet_steps = [asks, implied]
        self.ctrl._behavior_sets.clear()
        modes = {name: self.ctrl._behavior_mode(name) for name in ("show", "hide", "highlight", "set_clip")}
        self.assertEqual(modes, {"show": "key", "hide": "key", "highlight": "off", "set_clip": "off"})
        # The Audio option gives a step its clip: chosen for the sheet, so keyed with the rest.
        from pythontk import BuilderObject

        asks.celled = True
        asks.objects.append(BuilderObject("A01_Welcome", behaviors=["set_clip"], kind="audio"))
        self.ctrl._behavior_sets.clear()
        self.assertEqual(self.ctrl._behavior_mode("set_clip"), "key")
        asks.objects.pop()
        self.ctrl._behavior_sets.clear()
        self.assertEqual(self.ctrl._manifest(self.store).disabled_behaviors,
                         frozenset(Behaviors.list_behaviors()) - {"show", "hide"})
        # The user's own seed marks the Visibility family instead: theirs.
        self.ctrl._settings.setValue("marked_behaviors", ["show", "hide"])
        self.ctrl._behavior_sets.clear()
        self.assertEqual(self.ctrl._behavior_mode("hide"), "marker")
        # And a mode chosen for this scene is the scene's from then on: Off stays Off.
        self.ctrl._settings.clear("marked_behaviors")
        self.ctrl._behavior_sets.clear()
        self.ctrl._set_behavior_mode("hide", "off")
        self.ctrl._behavior_sets.clear()
        self.assertEqual(self.ctrl._behavior_mode("show"), "off")

    def test_the_modes_in_force_are_the_one_rule_every_builder_reads(self):
        """Bug: the modes a scene that keeps none starts with were the panel's own
        (it read the reader's rows), so a build from code keyed what the panel left
        Off. Fixed: 2026-11-26 -- one call, ``ManifestEdits.modes_in_force``."""
        import pythontk as ptk
        from pythontk import BuilderStep

        asks = BuilderStep("A01", "A", "t", "", [])
        asks.rows = [{"cells": True, "word": "highlight"}]
        sheet = "O:/docs/service.csv"
        self.ctrl._loaded_sheet = lambda: sheet
        self.ctrl._active_store = lambda: self.store
        self.ctrl._sheet_steps = [asks]
        self.ctrl._settings.setValue("marked_behaviors", ["set_clip"])
        self.ctrl._behavior_sets.clear()
        real = ptk.ManifestEdits.modes_in_force
        with patch.object(ptk.ManifestEdits, "modes_in_force", side_effect=real) as rule:
            self.assertEqual(self.ctrl._behavior_mode("highlight"), "key")
            self.assertEqual(self.ctrl._behavior_mode("set_clip"), "marker")
        rule.assert_called_once_with(
            self.store, sheet, [asks], frozenset(Behaviors.list_behaviors()), frozenset(), frozenset({"set_clip"})
        )
        for gone in ("_asked_behaviors", "_default_modes", "_scene_behavior_modes"):
            self.assertFalse(hasattr(self.ctrl, gone), f"{gone}: the panel holds no domain rule")

    def test_a_choice_keeps_only_itself_as_the_users_own(self):
        """Bug: in a scene that keeps no modes, a choice wrote the modes in force --
        the user's own plus what the sheet asks for by its word -- into the user's
        own: Set Clip set to Key on a sheet whose rows ask for highlight, and
        highlight started at Key on every later sheet that never asked. Fixed:
        2026-11-26 -- the user's own list takes the choice alone; the scene keeps
        the modes in force."""
        import pythontk as ptk
        from pythontk import BuilderStep

        asks = BuilderStep("A01", "A", "t", "", [])
        asks.rows = [{"cells": True, "word": "highlight"}]
        sheet = "O:/docs/service.csv"
        self.ctrl._loaded_sheet = lambda: sheet
        self.ctrl._active_store = lambda: self.store
        self.ctrl._sheet_steps = [asks]
        self.ctrl._behavior_sets.clear()
        self.ctrl._set_behavior_mode("set_clip", "key")
        self.assertEqual(self.ctrl._settings.value("keyed_behaviors", []), ["set_clip"], "their choice alone")
        self.assertEqual(
            ptk.ManifestEdits.behavior_modes(self.store, sheet),
            {"key": ["highlight", "set_clip"], "marker": []},
            "the scene keeps the modes in force",
        )
        self.ctrl._set_behavior_mode("highlight", "marker")
        self.assertEqual(self.ctrl._settings.value("marked_behaviors", []), ["highlight"])
        self.assertEqual(self.ctrl._settings.value("keyed_behaviors", []), ["set_clip"])
        self.assertEqual(ptk.ManifestEdits.behavior_modes(self.store, sheet), {"key": ["set_clip"], "marker": ["highlight"]})

    def test_a_behaviors_mode_is_read_once_per_scene_and_sheet(self):
        """Review (2026-11-26): every chip's tooltip and colour asked its behavior's
        mode, each a ``Behaviors.families`` over every type (a template read per
        type): 0.58 ms a chip, ~1.75 s for 3000. Read once with the lists, and
        at once again after a choice."""
        with patch.object(self.ctrl.behaviors, "families", side_effect=Behaviors.families) as families:
            for _ in range(5):
                for name in ("show", "visibility", "highlight"):
                    self.ctrl._behavior_mode(name)
            self.assertLessEqual(families.call_count, 1)
            self.ctrl._set_behavior_mode("show", "key")
            self.assertEqual(self.ctrl._behavior_mode("hide"), "key", "a choice is read at once")
            self.assertEqual(self.ctrl._behavior_mode("visibility"), "key")

    def test_the_options_reach_the_engine(self):
        every = frozenset(Behaviors.list_behaviors())
        self.ctrl._set_rebuild_edited(True)
        self.ctrl._set_behavior_mode("highlight", "key")
        self.ctrl._set_behavior_mode("show", "marker")  # the whole Visibility family
        visibility = {"show", "hide"}
        mani = self.ctrl._manifest(self.store)
        self.assertTrue(mani.rebuild_edited)
        self.assertEqual(mani.disabled_behaviors, every - {"highlight"} - visibility)
        self.assertEqual(mani.marked_behaviors, frozenset(visibility))
        self.ctrl._set_behavior_mode("highlight", "off")
        self.ctrl._set_behavior_mode("hide", "key")
        mani = self.ctrl._manifest(self.store)
        self.assertEqual(mani.disabled_behaviors, every - visibility)
        self.assertEqual(mani.marked_behaviors, frozenset())

    def test_the_modes_are_the_scenes_and_the_users_own_seed_a_scene_without(self):
        """Maintainer 2026-11-23 ("with the scene"): a scene that keeps modes for
        its sheet builds by them whatever the user's own are; a change is
        kept with the scene, and stays the user's default for the next."""
        every = frozenset(Behaviors.list_behaviors())
        self.ctrl._loaded_sheet = lambda: "O:/docs/task.csv"
        self.ctrl._active_store = lambda: self.store
        self.ctrl._set_behavior_mode("highlight", "key")
        self.assertEqual(
            __import__("pythontk").ManifestEdits.behavior_modes(self.store, "O:/docs/task.csv"),
            {"key": ["highlight"], "marker": []},
            "kept with the scene",
        )
        self.ctrl._settings.setValue("keyed_behaviors", ["show"])  # someone else's preferences
        self.ctrl._behavior_sets.clear()
        mani = self.ctrl._manifest(self.store)
        self.assertEqual(mani.disabled_behaviors, every - {"highlight"}, "the scene's modes, not the user's")
        other = _fresh_store()
        self.ctrl._active_store = lambda: other
        self.assertEqual(self.ctrl._keyed_behaviors(), frozenset({"show"}), "a scene with none: the user's own seed it")

    def test_a_users_old_choices_carry_over(self):
        """Before Off became the default, the settings named the types turned
        Off and every other type was keyed: those stay keyed.

        Bug: the carry-over deleted the old list from the store Maya and
        Blender share, so an older blendertk read no list and keyed every
        behavior the user had Off.  It stays for an older release to read.
        Fixed: 2026-10-12
        """
        settings = self.ctrl._settings
        settings.setValue("disabled_behaviors", ["highlight"])
        settings.setValue("marked_behaviors", ["set_clip"])
        self.ctrl._behavior_sets.clear()
        self.ctrl._migrate_behavior_modes()
        modes = {n: self.ctrl._behavior_mode(n) for n in Behaviors.list_behaviors()}
        self.assertEqual(modes["highlight"], "off")
        self.assertEqual(modes["set_clip"], "marker")
        self.assertEqual(modes["show"], "key")
        self.assertEqual(settings.value("disabled_behaviors", None), ["highlight"])

    def test_the_carry_over_runs_once(self):
        """The old list stays, so the carry-over must not run again over the
        choices the user makes since."""
        settings = self.ctrl._settings
        settings.setValue("disabled_behaviors", ["highlight"])
        self.ctrl._behavior_sets.clear()
        self.ctrl._migrate_behavior_modes()
        self.assertEqual(self.ctrl._behavior_mode("show"), "key")
        for name in Behaviors.list_behaviors():  # the user turns every one Off
            self.ctrl._set_behavior_mode(name, "off")
        self.ctrl._behavior_sets.clear()
        self.ctrl._migrate_behavior_modes()  # the next open
        modes = {self.ctrl._behavior_mode(n) for n in Behaviors.list_behaviors()}
        self.assertEqual(modes, {"off"})

    def test_each_behavior_picks_key_marker_or_off_in_the_header_menu(self):
        """Acting on the menu's choice: it opens on the kept mode, and a pick
        is kept per user (2026-10-11: "a third option (maybe using a
        combobox) of adding a marker in the sequencer instead of keying")."""
        from uitk.widgets.menu import Menu

        self.ctrl._set_behavior_mode("highlight", "marker")
        menu = Menu()
        self.addCleanup(menu.deleteLater)
        self.ctrl._add_build_options(menu)
        modes = self.ctrl._behavior_modes
        # A family is one choice (show and hide: Visibility).
        self.assertEqual(sorted(modes), sorted(Behaviors.families(Behaviors.list_behaviors())))
        self.assertIn("visibility", modes)
        cmb = modes["highlight"]
        self.assertEqual(
            [cmb.itemText(i) for i in range(cmb.count())], ["Key", "Marker", "Off"]
        )
        self.assertEqual(cmb.currentData(), "marker")
        self.assertEqual(modes["visibility"].currentData(), "off")
        modes["visibility"].setCurrentIndex(modes["visibility"].findData("key"))
        self.assertEqual({self.ctrl._behavior_mode(n) for n in ("show", "hide")}, {"key"}, "both set")
        cmb.setCurrentIndex(cmb.findData("off"))
        self.ctrl._behavior_sets.clear()  # read back from the settings
        self.assertEqual(self.ctrl._behavior_mode("highlight"), "off")
        self.assertEqual(self.ctrl._marked_behaviors(), frozenset())

    def test_the_menus_modes_follow_the_scene_a_sheet_reads(self):
        """Bug: the header menu's Behaviors were set once, when the menu was
        built, so after a scene or sheet that keeps other modes was loaded
        they showed another sheet's (or the user's) while Assess and Build
        went by the scene's. Fixed: 2026-11-23 -- set again with every draw,
        without setting a mode."""
        import pythontk as ptk
        from uitk.widgets.menu import Menu

        sheet = "O:/docs/task.csv"
        self.ctrl._loaded_sheet = lambda: sheet
        self.ctrl._active_store = lambda: self.store
        menu = Menu()
        self.addCleanup(menu.deleteLater)
        self.ctrl._add_build_options(menu)
        modes = self.ctrl._behavior_modes
        self.assertEqual(modes["highlight"].currentData(), "off")
        other = _fresh_store()  # a scene that keeps Key for highlight on this sheet
        ptk.ManifestEdits.set_behavior_modes(other, sheet, ["highlight"], [])
        self.ctrl._active_store = lambda: other
        with patch.object(self.ctrl, "_set_behavior_mode") as chosen:
            self.ctrl._populate_table()
        self.assertEqual(modes["highlight"].currentData(), "key", "the scene's, shown")
        chosen.assert_not_called()  # shown, not set
        self.assertEqual(self.ctrl._settings.value("keyed_behaviors", []), [], "the user's own untouched")

    def test_a_typed_range_never_moves_a_built_shot(self):
        """A built row cannot be typed in, so a range for it was typed before
        it was built; a rebuild applied it over the shot's own bounds."""
        steps = _make_steps("A01", behaviors=[])
        self.ctrl._steps = steps
        self.store.define_shot("A01", 10, 70, metadata={"step": "A01"})
        self.ctrl._user_ranges = {"A01": (10.0, 50.0)}
        seen = {}
        engine = self.ctrl._manifest(self.store)

        def sync(build_steps, ranges=None, **_kw):
            seen.update(ranges or {})
            return {}, {}, []

        engine.sync = sync
        with (
            patch.object(self.ctrl, "_manifest", return_value=engine),
            patch.object(self.ctrl, "_apply_post_build"),
        ):
            _mock_undo_info(self)
            self.ctrl.build()
        self.assertEqual(seen.get("A01"), (10, 70))


class TestDetectRegionsHonoursMode(unittest.TestCase, _ControllerHarness):
    """_detect_regions must use the store's detection_mode even when
    _steps is empty (first detection).

    Bug: _detect_regions guarded the selected-keys path with
    ``_is_detection_mode`` which requires non-empty _steps.  On the
    very first detection (empty steps) the mode was forced to "auto",
    silently ignoring skip_zero / all / zero_as_end.
    Fixed: 2026-04-07
    """

    def setUp(self):
        self.setup_controller()
        self.ctrl._steps = []  # simulate first detection (no steps yet)
        self.ctrl._csv_path = ""
        self.store = _fresh_store()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys"
    )
    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_skip_zero_calls_selected_keys_with_empty_steps(self, mock_auto, mock_sel):
        """With skip_zero mode and empty steps, _detect_regions must call
        regions_from_selected_keys, NOT detect_shot_regions."""
        self.store.detection_mode = "skip_zero"
        mock_sel.return_value = [
            {"name": "Shot 1", "start": 10.0, "end": 50.0, "objects": ["ctrl"]},
        ]
        mock_auto.return_value = []

        regions = self.ctrl._detect_regions(5.0)

        mock_sel.assert_called_once_with(gap_threshold=5.0, key_filter="skip_zero")
        mock_auto.assert_not_called()
        self.assertEqual(len(regions), 1)

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys"
    )
    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_auto_mode_still_calls_detect_shot_regions(self, mock_auto, mock_sel):
        """With auto mode, _detect_regions must call detect_shot_regions."""
        self.store.detection_mode = "auto"
        mock_auto.return_value = [
            {"name": "Shot 1", "start": 10.0, "end": 50.0, "objects": ["ctrl"]},
        ]

        self.ctrl._detect_regions(5.0)

        mock_auto.assert_called_once()
        mock_sel.assert_not_called()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys"
    )
    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_csv_mode_respects_store_detection_mode(self, mock_auto, mock_sel):
        """When a CSV is loaded and detection_mode is skip_zero,
        _detect_regions must use selected-keys detection, not auto."""
        self.store.detection_mode = "skip_zero"
        self.ctrl._csv_path = "/some/file.csv"
        mock_sel.return_value = []

        self.ctrl._detect_regions(5.0)

        mock_sel.assert_called_once()
        mock_auto.assert_not_called()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys"
    )
    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_settings_changed_triggers_detect_after_first_show(
        self, mock_auto, mock_sel
    ):
        """SettingsChanged event must trigger detect() after first-show,
        even when _steps is empty, so that changing to skip_zero mode
        after a failed initial detect works."""
        from mayatk.anim_utils.shots._shots import SettingsChanged

        self.store.detection_mode = "skip_zero"
        mock_sel.return_value = [
            {"name": "Shot 1", "start": 10.0, "end": 50.0, "objects": ["ctrl"]},
        ]

        # Mark as shown (simulates _on_first_show having run)
        self.ctrl._first_shown = True

        # Simulate SettingsChanged event
        self.ctrl._on_store_event(SettingsChanged())

        # Should have triggered detect → regions_from_selected_keys
        mock_sel.assert_called_once()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys"
    )
    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_settings_changed_skipped_before_first_show(self, mock_auto, mock_sel):
        """SettingsChanged before _on_first_show must NOT trigger detect(),
        avoiding spurious message boxes when the widget isn't visible yet.

        Bug: Removing the _steps guard from the SettingsChanged handler
        without a visibility check let detection fire during construction.
        Fixed: 2026-04-07
        """
        from mayatk.anim_utils.shots._shots import SettingsChanged

        self.store.detection_mode = "skip_zero"
        # _first_shown defaults to False on fresh controller
        self.assertFalse(self.ctrl._first_shown)

        self.ctrl._on_store_event(SettingsChanged())

        mock_sel.assert_not_called()
        mock_auto.assert_not_called()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys"
    )
    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    def test_settings_changed_refreshes_ranges_in_csv_mode(self, mock_auto, mock_sel):
        """SettingsChanged in CSV mode must refresh ranges (not replace
        CSV steps with detected steps).

        Bug: The SettingsChanged handler skipped CSV mode entirely,
        so changing detection_mode had no effect for CSV users.
        Fixed: 2026-04-07
        """
        from mayatk.anim_utils.shots._shots import SettingsChanged

        self.store.detection_mode = "skip_zero"
        mock_sel.return_value = [
            {"name": "Shot 1", "start": 10.0, "end": 50.0, "objects": ["ctrl"]},
        ]

        # Simulate CSV mode with loaded steps
        self.ctrl._csv_path = "/some/file.csv"
        self.ctrl._steps = _make_steps("A01", "A02", "A03")
        self.ctrl._first_shown = True

        # Fire SettingsChanged
        self.ctrl._on_store_event(SettingsChanged())

        # Steps should still be from CSV (not replaced)
        self.assertEqual(len(self.ctrl._steps), 3)
        self.assertEqual(self.ctrl._steps[0].step_id, "A01")
        # detect() should NOT have been called (would replace CSV steps)
        # Instead _refresh_ranges ran, which calls _detect_regions
        # through _resolve_ranges — so selected-keys detection should
        # have fired (store mode is skip_zero).
        mock_sel.assert_called()
        mock_auto.assert_not_called()


class TestRecipeChangeKeepsTheTable(unittest.TestCase, _ControllerHarness):
    """A store setting that is no detection input leaves the table alone.

    Bug: ``ShotStore.update_effect_recipe`` fires the same bare
    ``SettingsChanged`` a detection setting does, so every Render Effects
    spinbox tick re-ran ``detect()`` -- the steps regenerated, a typed range
    gone -- while the last Assess, judged under the old recipe, still drove
    the Build button.
    Fixed: 2026-10-04
    """

    _DETECT = (
        "mayatk.anim_utils.shots.shot_manifest.manifest_host"
        ".Detection.detect_shot_regions"
    )
    _REGIONS = [{"name": "Shot 1", "start": 10.0, "end": 50.0, "objects": ["ctrl"]}]

    def setUp(self):
        # The store first: the controller listens to the one active when built.
        self.store = _fresh_store()
        self.setup_controller()
        self.addCleanup(self.ctrl.remove_callbacks)
        self.ctrl._first_shown = True
        with patch(self._DETECT, return_value=self._REGIONS):
            self.ctrl.detect()
        self.ctrl._user_ranges["Shot 1"] = (12.0, 60.0)  # typed by the user

    def test_a_recipe_change_keeps_the_steps_and_typed_ranges(self):
        steps = list(self.ctrl._steps)
        with patch(self._DETECT, return_value=self._REGIONS) as detect:
            self.store.update_effect_recipe(fade_frames=20)
        detect.assert_not_called()
        self.assertEqual(self.ctrl._steps, steps)
        self.assertEqual(self.ctrl._user_ranges["Shot 1"], (12.0, 60.0))

    def test_a_recipe_change_stales_the_last_assess(self):
        self.ctrl._last_results = [StepStatus(step_id="Shot 1", built=False)]
        with (
            patch(self._DETECT, return_value=self._REGIONS),
            patch.object(self.ctrl, "_reassess_soon") as soon,
        ):
            self.store.update_effect_recipe(fade_frames=20)
        self.assertEqual(self.ctrl._last_results, [])
        self.ui.b003.setEnabled.assert_called_with(False)
        soon.assert_called_once_with()  # ...and runs again by itself

    def test_a_detection_setting_still_redetects_once(self):
        with patch(self._DETECT, return_value=self._REGIONS) as detect:
            self.store.detection_threshold = 9.0
            self.store.notify_settings_changed()
            self.store.notify_settings_changed()  # nothing changed since
        detect.assert_called_once()


class TestAssessSelectedKeysGuard(unittest.TestCase, _ControllerHarness):
    """assess() must re-verify selected-keys exist and skip full-scene
    discovery when using a selected-keys detection mode.

    Bug: assess() had no selected-keys guard — it always ran full scene
    assessment including _discover_scene_objects(), adding all animated
    scene objects even in skip_zero mode.  No warning was shown when
    no keys were selected.
    Fixed: 2026-04-07
    """

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.store.detection_mode = "skip_zero"
        self.store.detection_threshold = 5.0
        self.store.gap = 0.0
        self.ui.spn_gap = MagicMock(value=MagicMock(return_value=5.0))
        self.ui.txt_csv_path = MagicMock()
        # Steps from detection (no CSV)
        self.ctrl._csv_path = ""

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
        return_value=[],
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_assess_aborts_no_keys_selected(
        self, mock_active, mock_manifest_cls, _mock_sel
    ):
        """assess() must abort when skip_zero mode is active and no keys
        are selected, instead of running full scene assessment."""
        mock_active.return_value = self.store
        mock_builder = MagicMock()
        mock_manifest_cls.return_value = mock_builder

        self.ctrl._first_shown = True
        self.ctrl.assess()

        mock_builder.assess.assert_not_called()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_assess_proceeds_when_keys_selected(
        self, mock_active, mock_manifest_cls, mock_sel
    ):
        """assess() proceeds normally when selected keys are found."""
        mock_sel.return_value = [
            {"name": "Shot 1", "start": 10.0, "end": 50.0, "objects": ["ctrl"]},
        ]
        self.store.define_shot("A01", 10, 50, ["ctrl"])
        mock_active.return_value = self.store
        mock_builder = MagicMock()
        mock_builder.assess.return_value = []
        mock_manifest_cls.return_value = mock_builder

        self.ctrl._first_shown = True
        self.ctrl.assess()

        mock_builder.assess.assert_called_once()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_assess_auto_mode_no_guard(self, mock_active, mock_manifest_cls, mock_auto):
        """assess() in auto mode runs without selected-keys guard."""
        self.store.detection_mode = "auto"
        self.store.define_shot("A01", 10, 50, ["ctrl"])
        mock_active.return_value = self.store
        mock_builder = MagicMock()
        mock_builder.assess.return_value = []
        mock_manifest_cls.return_value = mock_builder

        self.ctrl._first_shown = True
        self.ctrl.assess()

        mock_builder.assess.assert_called_once()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_assess_passes_skip_discovery_in_selected_keys_mode(
        self, mock_active, mock_manifest_cls, mock_sel
    ):
        """assess() must pass skip_scene_discovery=True when in selected-keys mode."""
        mock_sel.return_value = [
            {"name": "Shot 1", "start": 10.0, "end": 50.0, "objects": ["ctrl"]},
        ]
        self.store.define_shot("A01", 10, 50, ["ctrl"])
        mock_active.return_value = self.store
        mock_builder = MagicMock()
        mock_builder.assess.return_value = []
        mock_manifest_cls.return_value = mock_builder

        self.ctrl._first_shown = True
        self.ctrl.assess()

        # Verify skip_scene_discovery was passed as True
        call_kwargs = mock_builder.assess.call_args
        self.assertTrue(
            (
                call_kwargs[1].get("skip_scene_discovery", False)
                if call_kwargs[1]
                else False
            ),
            "assess() must pass skip_scene_discovery=True in selected-keys mode",
        )

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_assess_no_skip_discovery_in_auto_mode(
        self, mock_active, mock_manifest_cls, mock_auto
    ):
        """assess() in auto mode should NOT skip scene discovery."""
        self.store.detection_mode = "auto"
        self.store.define_shot("A01", 10, 50, ["ctrl"])
        mock_active.return_value = self.store
        mock_builder = MagicMock()
        mock_builder.assess.return_value = []
        mock_manifest_cls.return_value = mock_builder

        self.ctrl._first_shown = True
        self.ctrl.assess()

        call_kwargs = mock_builder.assess.call_args
        skip = (
            call_kwargs[1].get("skip_scene_discovery", False)
            if call_kwargs[1]
            else False
        )
        self.assertFalse(skip)


class TestMessageBoxOnUserActions(unittest.TestCase, _ControllerHarness):
    """User-initiated actions (detect, assess, build) must show a message
    box popup when selected-keys mode is active and no keys are selected.

    Bug: Only detect() showed the message box; assess() and build() used
    footer-only feedback which was too subtle for user-initiated actions.
    Fixed: 2026-04-07 — added message_box to assess() and build() as well.
    """

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.store.detection_mode = "skip_zero"
        self.store.detection_threshold = 5.0
        self.ctrl._csv_path = ""

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
        return_value=[],
    )
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_detect_shows_message_box_when_no_keys(self, mock_active, mock_sel):
        """detect() in selected-keys mode with no keys must show a message box."""
        mock_active.return_value = self.store
        self.ctrl._first_shown = True
        self.ctrl.detect()
        self.ctrl.sb.message_box.assert_called_once()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
        return_value=[],
    )
    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_assess_shows_message_box_when_no_keys(
        self, mock_active, mock_manifest_cls, mock_sel
    ):
        """assess() in selected-keys mode with no keys must show a message box."""
        mock_active.return_value = self.store
        self.ctrl._first_shown = True
        self.ctrl.assess()
        self.ctrl.sb.message_box.assert_called_once()

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.regions_from_selected_keys",
        return_value=[],
    )
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_build_shows_message_box_when_no_keys(self, mock_active, mock_sel):
        """build() in selected-keys mode with no keys must show a message box."""
        mock_active.return_value = self.store
        self.ctrl._store = self.store
        self.ctrl._first_shown = True
        # Pre-load steps so _ensure_steps passes and build reaches its guard
        self.ctrl._steps = _make_steps("A01", "A02")
        self.ctrl.build()
        self.ctrl.sb.message_box.assert_called_once()


class TestSceneChangeCallback(unittest.TestCase, _ControllerHarness):
    """_on_scene_changed must rebind the store listener and re-populate
    the table when the user opens or creates a new Maya scene.
    """

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.ctrl._store = self.store
        self.ctrl._first_shown = True

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_scene_change_re_detects_in_detection_mode(self, mock_active, mock_detect):
        """Opening a new scene (no CSV) must trigger detect() to refresh."""
        new_store = _fresh_store()
        mock_active.return_value = new_store
        mock_detect.return_value = [
            {"name": "Shot 1", "start": 1.0, "end": 50.0, "objects": ["ctrl"]},
        ]
        self.ctrl._csv_path = ""

        self.ctrl._on_scene_changed()

        mock_detect.assert_called_once()
        # Old cached store should be cleared
        self.assertIsNone(self.ctrl._store)

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_scene_change_reloads_the_scenes_manifest(self, mock_active, mock_detect):
        """Opening a scene built from a CSV must reload that CSV."""
        new_store = _fresh_store()
        new_store.source_csv = "/some/manifest.csv"
        mock_active.return_value = new_store
        self.ctrl.ui.txt_csv_path.text.return_value = "/some/manifest.csv"

        with patch.object(self.ctrl, "_load_csv") as mock_load:
            self.ctrl._on_scene_changed()
            mock_load.assert_called_once_with("/some/manifest.csv")

        # detect should NOT have run (CSV takes priority)
        mock_detect.assert_not_called()

    def test_a_reassessment_owed_to_the_old_scene_is_dropped(self):
        """Bug: a re-assessment pending (or owed to a hidden panel) when the
        scene changed ran on the next scene, which opens unassessed.
        Fixed: 2026-10-12"""
        self.ctrl._first_shown = False  # no repopulate: only the drop is under test
        self.ctrl._reassess_soon(note="Hid 2 steps.")
        self.ctrl._reassess_on_show = True

        self.ctrl._on_scene_changed()

        self.assertFalse(self.ctrl._reassess_timer.isActive(), "timer still pending")
        self.assertFalse(self.ctrl._reassess_on_show)
        self.assertEqual(self.ctrl._reassess_note, "")

    @patch(
        "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions"
    )
    @patch("mayatk.anim_utils.shots._shots.ShotStore.active")
    def test_scene_change_skipped_before_first_show(self, mock_active, mock_detect):
        """Scene change before _on_first_show must not trigger detect.

        The widget isn't visible yet — avoid premature detection and
        message boxes during construction.
        """
        self.ctrl._first_shown = False

        self.ctrl._on_scene_changed()

        mock_detect.assert_not_called()

    def test_scene_change_rebinds_store_listener(self):
        """_on_scene_changed must unbind the old store and bind the new one."""
        old_store = self.store
        old_store.add_listener(self.ctrl._on_store_event)
        self.ctrl._bound_store = old_store
        self.ctrl._store_listener_bound = True

        new_store = _fresh_store()
        with (
            patch(
                "mayatk.anim_utils.shots._shots.ShotStore.active",
                return_value=new_store,
            ),
            patch(
                "mayatk.anim_utils.shots.shot_manifest.manifest_host.Detection.detect_shot_regions",
                return_value=[],
            ),
        ):
            self.ctrl._on_scene_changed()

        # Should be bound to the new store
        self.assertIs(self.ctrl._bound_store, new_store)
        self.assertTrue(self.ctrl._store_listener_bound)

    def test_remove_callbacks_clears_scene_jobs(self):
        """remove_callbacks must reset scene job IDs."""
        self.ctrl._scene_opened_job = 999
        self.ctrl._new_scene_job = 998

        self.ctrl.remove_callbacks()

        # Without Maya, _remove_scene_jobs won't call cmds.scriptJob
        # but the IDs should be None-able for GC safety.
        self.assertFalse(self.ctrl._store_listener_bound)


class TestSceneShotsSource(unittest.TestCase, _ControllerHarness):
    """An empty source field shows the store's shots -- descriptions and all --
    instead of re-detecting animation that throws them away.

    Bug: with no CSV the manifest re-detected animation regions and built
    blank steps from them, so a scene whose shots carry descriptions showed an
    empty Description column.
    Fixed: 2026-10-01
    """

    _DETECT = (
        "mayatk.anim_utils.shots.shot_manifest.manifest_host"
        ".Detection.detect_shot_regions"
    )

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.store.define_shot(
            "intro", 1, 40, objects=["|rig|arm"], description="Arm reaches out"
        )
        self.store.define_shot(
            "lever", 50, 90, objects=["|rig|hand"], description="Hand pulls lever"
        )
        self._active = patch(
            "mayatk.anim_utils.shots._shots.ShotStore.active",
            return_value=self.store,
        )
        self._active.start()
        self.addCleanup(self._active.stop)
        self.ctrl._steps = []

    def test_empty_field_shows_the_scenes_shots_with_descriptions(self):
        with patch(self._DETECT) as detect:
            self.ctrl._on_first_show()
        detect.assert_not_called()
        self.assertEqual(self.ctrl._source, "scene")
        self.assertEqual(
            [(s.step_id, s.description) for s in self.ctrl._steps],
            [("intro", "Arm reaches out"), ("lever", "Hand pulls lever")],
        )
        top = self.tree.topLevelItem(0)
        self.assertEqual(top.text(COL_ABOUT), "Arm reaches out", "a shot's description: the Description column")
        self.assertEqual(self.ctrl._user_ranges["lever"], (50, 90))

    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    def test_a_scene_source_build_never_removes_or_records_a_sheet(self, mock_cls):
        """Built from the scene's shots (here: the sheet in the field failed),
        a build neither removes shots nor stamps the unused sheet as the
        scene's source -- or the scene would re-open on a sheet never used."""
        self.ctrl.ui.txt_csv_path.text.return_value = "X:/no/such/sheet.csv"
        with patch(self._DETECT):
            self.ctrl._populate_from_source()
        self.assertEqual(self.ctrl._source, "scene")
        builder = MagicMock()
        builder.sync.return_value = ({}, {"applied": [], "skipped": []}, [])
        builder.plan_insertions.return_value = []
        mock_cls.return_value = builder
        _mock_undo_info(self)

        self.ctrl.build()

        builder.sync.assert_called_once()
        self.assertFalse(builder.sync.call_args.kwargs["remove_missing"])
        self.assertEqual(self.store.source_csv, "")

    def test_a_store_without_shots_falls_back_to_detection(self):
        empty = _fresh_store()
        with (
            patch(
                "mayatk.anim_utils.shots._shots.ShotStore.active", return_value=empty
            ),
            patch(self._DETECT, return_value=[]) as detect,
        ):
            self.ctrl._on_first_show()
        detect.assert_called_once()

    def test_a_failed_manifest_still_shows_the_scenes_shots(self):
        self.ctrl.ui.txt_csv_path.text.return_value = "X:/no/such/sheet.csv"
        with patch(self._DETECT) as detect:
            self.ctrl._populate_from_source()
        detect.assert_not_called()
        self.assertEqual([s.step_id for s in self.ctrl._steps], ["intro", "lever"])
        self.ctrl.ui.txt_csv_path.set_action_color.assert_called_with("invalid")
        self.assertIn(
            "Manifest not loaded", self.ctrl.ui.footer.setText.call_args.args[0]
        )

    def test_a_failed_manifest_on_an_empty_scene_clears_the_table(self):
        self.ctrl._steps = _make_steps("OLD1")
        self.ctrl.ui.txt_csv_path.text.return_value = "X:/no/such/sheet.csv"
        with (
            patch(
                "mayatk.anim_utils.shots._shots.ShotStore.active",
                return_value=_fresh_store(),
            ),
            patch(self._DETECT) as detect,
        ):
            self.ctrl._populate_from_source()
        detect.assert_not_called()
        self.assertEqual(self.ctrl._steps, [])

    def test_clearing_the_field_returns_to_the_scenes_shots(self):
        self.ctrl._csv_path = "X:/sheet.csv"
        self.ctrl._source = "csv"
        self.ctrl.ui.txt_csv_path.text.return_value = ""
        self.ctrl._on_csv_path_edited()
        self.assertEqual(self.ctrl._source, "scene")
        self.assertEqual(self.ctrl._csv_path, "")

    def test_a_store_edit_refreshes_the_scene_source(self):
        from mayatk.anim_utils.shots._shots import ShotUpdated

        self.ctrl._first_shown = True
        self.ctrl._load_scene_shots()
        shot = self.store.sorted_shots()[0]
        shot.description = "Arm reaches for the lever"
        self.ctrl._on_store_event(ShotUpdated(shot=shot))
        self.assertEqual(self.ctrl._steps[0].description, "Arm reaches for the lever")

    def test_detection_settings_leave_the_scene_source_alone(self):
        from mayatk.anim_utils.shots._shots import SettingsChanged

        self.ctrl._first_shown = True
        self.ctrl._load_scene_shots()
        with patch(self._DETECT) as detect:
            self.ctrl._on_store_event(SettingsChanged())
        detect.assert_not_called()
        self.assertEqual(self.ctrl._source, "scene")

    def test_shots_deleted_elsewhere_empty_the_table_without_asking(self):
        """Bug: the scene's shots all deleted in another panel (Shots' Delete
        All), the store event reloaded them, found none and fell through to
        the interactive ``detect()`` -- whose selected-keys mode pops a modal
        "No keys selected" for an action taken elsewhere.
        Fixed: 2026-10-04
        """
        from mayatk.anim_utils.shots._shots import ShotRemoved

        self.store.detection_mode = "skip_zero"  # a selected-keys mode
        self.ctrl._first_shown = True
        self.ctrl._load_scene_shots()
        for shot in list(self.store.shots):
            self.store.remove_shot(shot.shot_id)
        selected = (
            "mayatk.anim_utils.shots.shot_manifest.manifest_host"
            ".Detection.regions_from_selected_keys"
        )
        with (
            patch(selected, return_value=[]) as by_keys,
            patch(self._DETECT, return_value=[]) as detect,
        ):
            self.ctrl._on_store_event(ShotRemoved(shot_id=1))
        self.ctrl.sb.message_box.assert_not_called()
        by_keys.assert_not_called()
        detect.assert_not_called()
        self.assertEqual(self.ctrl._steps, [])
        self.assertEqual(self.ctrl._source, "scene")  # still following the store
        footer = self.ctrl.ui.footer.setText.call_args.args[0]
        self.assertIn("no shots", footer.lower())

    def test_the_field_opens_on_the_scenes_recorded_manifest(self):
        self.store.source_csv = "X:/sheets/build_sheet.csv"
        with patch.object(self.ctrl, "_load_csv", return_value=True) as load:
            self.ctrl.ui.txt_csv_path.text.return_value = "X:/sheets/build_sheet.csv"
            self.ctrl._on_first_show()
        self.ctrl.ui.txt_csv_path.setText.assert_called_with(
            "X:/sheets/build_sheet.csv"
        )
        load.assert_called_once_with("X:/sheets/build_sheet.csv")


class TestAutoFillAssetsController(unittest.TestCase, _ControllerHarness):
    """A sheet's asset-less steps take the scene's objects -- and Export
    hands them on with their steps (Copy Asset Names, which pasted them back
    over the sheet's asset column, gave way to Export on 2026-10-10)."""

    CSV = (
        "Step,Step Contents,Asset Names\n"
        "A01.),Door opens,\n"
        ",Handle turns,\n"
        "A02.),Lid lifts,lid_geo\n"
    )
    _DETECT = (
        "mayatk.anim_utils.shots.shot_manifest.manifest_host"
        ".Detection.detect_shot_regions"
    )

    def setUp(self):
        import pythontk as ptk

        self.setup_controller()
        self.store = _fresh_store()
        self.store.define_shot("A01", 1, 40, objects=["|grp|door_geo", "|grp|handle"])
        for p in (
            patch(
                "mayatk.anim_utils.shots._shots.ShotStore.active",
                return_value=self.store,
            ),
            patch(self._DETECT, return_value=[]),
            # The shot's members exist and are assets: this module's own claim,
            # not an accident of which maya.cmds a conftest left in place (in a
            # real Maya, the scene holds none of them).
            *(
                patch(
                    "mayatk.anim_utils.shots.shot_manifest._shot_manifest"
                    f".ShotManifest.{check}",
                    return_value=True,
                )
                for check in ("_object_exists", "_is_asset_candidate")
            ),
            # Nothing else animates in the shot's range: the scene's animation
            # is this test's claim too, not what an earlier module left keyed
            # in the shared Maya (render effects' ``slot_cube`` was filled in).
            patch(
                "mayatk.anim_utils.shots.shot_manifest._shot_manifest"
                ".ShotManifest._discover_scene_objects",
                return_value=[],
            ),
        ):
            p.start()
            self.addCleanup(p.stop)
        tmp = ptk.TempArtifacts("mtk_manifest_autofill", policy="scoped")
        self.addCleanup(tmp.cleanup)
        self.csv = os.path.join(tmp.dir_path(), "sheet.csv")
        with open(self.csv, "w", encoding="utf-8", newline="") as fh:
            fh.write(self.CSV)
        self.ctrl._steps = []
        self.addCleanup(self.ctrl._settings.setValue, "export_options", "")
        use_memory_clipboard(self)

    def _load(self, enabled):
        # The template's option, applied: what its Auto-fill row sets.
        self.ctrl._active_mapping = {"fill_missing_assets": enabled}
        self.assertTrue(self.ctrl._load_csv(self.csv))
        return {s.step_id: s for s in self.ctrl._steps}

    def test_an_asset_less_step_takes_its_shots_members(self):
        steps = self._load(True)
        self.assertEqual(
            [(o.name, o.origin) for o in steps["A01"].objects],
            [("door_geo", "shot"), ("handle", "shot")],
        )
        self.assertEqual(
            [(o.name, o.origin) for o in steps["A02"].objects],
            [("lid_geo", "column")],
        )
        child = self.tree.topLevelItem(0).child(0)
        self.assertIn("Auto-filled from the scene", child.toolTip(COL_DESC))

    def test_off_by_default_the_sheet_is_read_as_written(self):
        steps = self._load(False)
        self.assertEqual(steps["A01"].objects, [])

    def test_the_filled_names_export_with_their_steps(self):
        self._load(True)
        self.ctrl._set_export_option("objects", "cell")
        self.ctrl._set_export_option("columns", ["step", "objects"])
        self.ctrl._export_copy()  # the Export preview's Copy
        mime = QtWidgets.QApplication.clipboard().mimeData()
        self.assertEqual(
            mime.text(), 'Step\tObjects\nA01\t"door_geo\nhandle"\nA02\tlid_geo'
        )
        self.assertIn("<td>door_geo<br>handle</td>", mime.html())


class TestExportButton(unittest.TestCase, _ControllerHarness):
    """Export hands the manifest on as the table has it -- its rows in its
    order, Local Edits applied, the scene's shot names and the status -- as
    CSV, JSON or Markdown, copied or saved to a file, the way its preview's
    options say; it never writes the loaded sheet.

    2026-10-10 (user: "the copy asset names action ... doesn't seem very
    useful ... Let's just have an export button with option menu that gives
    options for format, etc"); 2026-10-11 the option menu became a live
    preview (user: "remove the options altogether from the export button and
    just launch a real-time popup preview of the output where the user can
    adjust the output params with real time feedback before exporting").
    """

    def setUp(self):
        import pythontk as ptk

        self.setup_controller()
        self.store = _fresh_store()
        p = patch(
            "mayatk.anim_utils.shots._shots.ShotStore.active", return_value=self.store
        )
        p.start()
        self.addCleanup(p.stop)
        for key in ("export_options", "export_dir", "hide_missing"):
            self.addCleanup(
                self.ctrl._settings.setValue, key, self.ctrl._settings.value(key)
            )
        self.ctrl._settings.setValue("export_options", "")
        self.ctrl._store = self.store
        self.ctrl._active_mapping = None
        self.store.define_shot(
            "A01_1", 0, 111, objects=["|g|KEYS", "|g|LOCK"], metadata={"step": "A01"}
        )
        self.store.define_shot("A01_2", 121, 231, objects=["|g|LOCK_B"])
        self.store.define_shot("A02", 241, 321, objects=["|g|obj_A02"])
        tmp = ptk.TempArtifacts("mtk_manifest_export", policy="scoped")
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.dir_path()
        self.sheet = os.path.join(self.dir, "sheet.csv")
        with open(self.sheet, "w", encoding="utf-8", newline="") as fh:
            fh.write("Step,Step Contents,Asset Names\n")
        use_memory_clipboard(self)

    def _load(self):
        self.ctrl._load_data(_make_steps("A01", "A02", "A03"), csv_path=self.sheet)
        for _ in range(3):
            QtWidgets.QApplication.processEvents()

    def _row(self, text):
        tree = self.tree
        return next(
            tree.topLevelItem(i)
            for i in range(tree.topLevelItemCount())
            if tree.topLevelItem(i).text(COL_STEP) == text
        )

    def _footer(self):
        return self.ui.footer.setText.call_args.args[0]

    def _copy(self, **options):
        """Copy the export with *options* (the preview's Copy); the copied
        text."""
        for key, value in options.items():
            self.ctrl._set_export_option(key, value)
        self.ctrl._export_copy()
        return QtWidgets.QApplication.clipboard().text()

    def test_the_rows_go_as_the_table_has_them(self):
        """The shot split off in the Sequencer sits after A01, as in the
        table; A01's shot keeps the scene's name; A03 has none yet."""
        self._load()
        text = self._copy(columns=["step", "name", "shot", "status"])
        self.assertEqual(
            text.splitlines(),
            [
                "Step\tShot Name\tShot\tStatus",  # its shot name; the table Name is its Step Name
                "A01\tA01\tA01_1\tbuilt",
                "\t\tA01_2\tnot in sheet",
                "A02\tA02\tA02\tbuilt",
                "A03\tA03\t\tnot built",
            ],
        )
        self.assertEqual(
            self._footer(), "Copied 4 rows as CSV -- paste it into a spreadsheet."
        )

    def test_the_status_is_the_words_the_table_shows(self):
        """Bug: the export wrote the assessment's status, so a step with a
        Build pending (a Local Edit's rename) went as "valid" while the table
        read "to update" (scripts-a6's review, 2026-11-28). It writes the
        words the table's Status column shows; a row with none, its status."""
        from pythontk import StepStatus

        self._load()
        self.ctrl._last_results = [StepStatus(step_id=s.step_id, built=True) for s in self.ctrl._steps]
        self.ctrl._last_results[1].updates = ["name"]
        self.ctrl._mark_step_rows()
        self.assertEqual(self._row("A02").text(COL_STATUS), "to update", "the table's words")
        lines = self._copy(columns=["step", "status"]).splitlines()
        self.assertEqual(
            lines,
            ["Step\tStatus", "A01\tno objects", "\tnot in sheet", "A02\tto update", "A03\tno objects"],
            "each row in the words its Status cell shows",
        )

    def test_a_local_edit_and_hidden_missing_shots_are_what_goes(self):
        self._load()
        row = self._row("A02")
        self.assertTrue(self.ctrl._editor.begin_edit(row, COL_STEP))
        row.setText(COL_STEP, "Lid_Up")
        for _ in range(3):
            QtWidgets.QApplication.processEvents()
        self.ctrl._settings.setValue("hide_missing", True)
        self.ctrl._redraw()
        text = self._copy(columns=["step", "name", "shot"])
        self.assertEqual(
            text.splitlines()[1:],
            ["A01\tA01\tA01_1", "\t\tA01_2", "A02\tLid_Up\tA02"],
        )

    def test_the_selected_rows_an_object_row_selecting_its_step(self):
        self._load()
        self._row("A02").child(0).setSelected(True)
        text = self._copy(rows="selected", columns=["step", "objects"])
        self.assertEqual(text.splitlines(), ["Step\tObjects", "A02\tobj_A02"])

    def test_nothing_selected_says_so_and_copies_nothing(self):
        self._load()
        QtWidgets.QApplication.clipboard().setText("before")
        self.assertEqual(self._copy(rows="selected"), "before")
        self.assertIn("select the rows to export", self._footer())

    def test_json_and_markdown_go_as_their_text(self):
        self._load()
        out = json.loads(self._copy(format="json", columns=["step", "start", "end"]))
        self.assertEqual(out[0], {"step": "A01", "start": 0.0, "end": 111.0})
        self.assertIsNone(out[1]["step"])
        md = self._copy(format="markdown", columns=["step", "status"])
        self.assertEqual(
            md.splitlines()[:3],
            ["| Step | Status |", "| --- | --- |", "| A01 | built |"],
        )

    def test_a_file_in_the_chosen_format_beside_the_sheet(self):
        self._load()
        self.ctrl._set_export_option("format", "json")
        self.sb.save_file_dialog.return_value = os.path.join(self.dir, "out")
        self.ctrl._export_save()
        kwargs = self.sb.save_file_dialog.call_args.kwargs
        self.assertEqual(
            kwargs["start_dir"], os.path.join(self.dir, "sheet_manifest.json")
        )
        with open(os.path.join(self.dir, "out.json"), encoding="utf-8") as fh:
            self.assertEqual(len(json.load(fh)), 4)
        self.assertEqual(self._footer(), "Exported 4 rows to out.json.")
        self.assertEqual(self.ctrl._settings.value("export_dir"), self.dir)

    def test_the_loaded_sheet_is_never_written(self):
        self._load()
        self.sb.save_file_dialog.return_value = self.sheet
        self.ctrl._export_save()
        with open(self.sheet, encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "Step,Step Contents,Asset Names\n")
        self.assertIn("never writes it", self._footer())

    def test_an_option_that_is_no_longer_a_choice_falls_back(self):
        self.ctrl._settings.setValue(
            "export_options",
            {"format": "xlsx", "rows": "selected", "columns": ["end", "x", "step"]},
        )
        options = self.ctrl._export_options()
        self.assertEqual(options["format"], "csv")
        self.assertEqual(options["rows"], "selected")
        self.assertEqual(options["columns"], ["step", "end"])

    def _open_preview(self):
        """Click Export, as a user does: a real preview window opens."""
        from uitk import Switchboard

        real = Switchboard()
        self.sb.preview_dialog = lambda *a, **k: real.preview_dialog(
            *a, **dict(k, parent=None)
        )
        self.ctrl.export()
        preview = self.ctrl._export_preview
        self.addCleanup(preview.close)
        return preview

    def test_export_opens_a_preview_that_renders_as_options_are_set(self):
        """The preview acted on, as a user does: pick JSON, untick a column --
        the text follows each at once, and each is kept."""
        self._load()
        preview = self._open_preview()
        self.assertTrue(preview.isVisible())
        self.assertTrue(preview.text_edit.toPlainText().startswith("Step,Name,Shot"))
        self.assertEqual(preview.footer.text(), "4 rows as CSV.")
        fmt = preview.preview_widgets["format"]
        fmt.setCurrentIndex(fmt.findData("json"))
        self.assertEqual(json.loads(preview.text_edit.toPlainText())[0]["step"], "A01")
        self.assertEqual(self.ctrl._export_options()["format"], "json")
        self.assertFalse(preview.preview_widgets["objects"].isEnabled())
        columns = preview.preview_widgets["columns"]
        columns.item(0).setCheckState(QtCore.Qt.Unchecked)  # Step
        self.assertNotIn('"step"', preview.text_edit.toPlainText())
        self.assertNotIn("step", self.ctrl._export_options()["columns"])

    def test_the_preview_follows_the_tables_selection(self):
        self._load()
        self.ctrl._set_export_option("rows", "selected")
        self.ctrl._set_export_option("columns", ["step"])
        preview = self._open_preview()
        self.assertIn("select the rows", preview.text_edit.toPlainText())
        self._row("A02").setSelected(True)
        self.assertEqual(preview.text_edit.toPlainText().splitlines(), ["Step", "A02"])

    def test_the_preview_follows_a_shot_moved_in_the_sequencer(self):
        """Bug: an open preview kept the frames it opened with when a shot
        moved (``_refresh_timing``) or a range was typed (``_refresh_ranges``).
        Fixed: 2026-10-12"""
        self._load()
        self.ctrl._set_export_option("columns", ["step", "start"])
        preview = self._open_preview()
        self.assertIn("A02,241", preview.text_edit.toPlainText())
        shot = next(s for s in self.store.shots if s.name == "A02")
        self.store.update_shot(shot.shot_id, start=251, end=331)
        self.ctrl._refresh_timing()
        self.assertIn("A02,251", preview.text_edit.toPlainText())

    def test_the_previews_copy_copies_and_leaves_it_open(self):
        self._load()
        self.ctrl._set_export_option("columns", ["step"])
        preview = self._open_preview()
        copy = next(b for b in preview.button_box.buttons() if b.text() == "Copy")
        copy.click()
        self.assertEqual(
            QtWidgets.QApplication.clipboard().text().splitlines()[:2], ["Step", "A01"]
        )
        self.assertTrue(preview.isVisible())
        self.assertIn("Copied 4 rows as CSV", preview.footer.text())

    def test_a_second_click_brings_up_the_open_preview(self):
        self._load()
        preview = self._open_preview()
        self.ctrl.export()
        self.assertIs(self.ctrl._export_preview, preview)

    def test_the_button_has_no_option_menu(self):
        from uitk.widgets.pushButton import PushButton

        host = QtWidgets.QWidget()
        self.addCleanup(host.deleteLater)
        btn = PushButton(host, setText="Export")
        self.ui.b004 = btn
        self.ctrl._setup_export_button()
        self.assertIsNone(getattr(btn, "_option_box_manager", None))
        self.assertIn("Preview the export", btn.toolTip())


class TestReconcilePanel(unittest.TestCase, _ControllerHarness):
    """The panel reads pairing from the engine, never removes a shot in bulk,
    builds as one undoable edit, and asks before guessing placement."""

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        p = patch(
            "mayatk.anim_utils.shots._shots.ShotStore.active", return_value=self.store
        )
        p.start()
        self.addCleanup(p.stop)
        self.ctrl._store = self.store
        self.ctrl._active_mapping = None
        self.ctrl._source = "csv"
        self.ctrl._csv_path = "X:/sheet.csv"

    def test_order_matching_pairs_a_differently_named_shot(self):
        self.store.define_shot("Step_2_1", 1, 40)
        self.ctrl._steps = _make_steps("IN_01")
        self.assertFalse(self.ctrl._step_is_built("IN_01"))
        self.ctrl._active_mapping = {"match": "name_then_order"}
        self.assertTrue(self.ctrl._step_is_built("IN_01"))

    def test_a_shot_no_step_pairs_with_is_a_row_and_build_keeps_it(self):
        self.store.define_shot("A01", 1, 40)
        self.store.define_shot("OLD", 50, 90)
        self.ctrl._steps = _make_steps("A01")
        self.ctrl._populate_table()
        names = [
            self.tree.topLevelItem(i).text(0)
            for i in range(self.tree.topLevelItemCount())
        ]
        self.assertEqual(names, ["A01", "OLD"])
        self.assertEqual([s.name for s in self.ctrl._orphan_shots()], ["OLD"])

    def test_removing_an_orphan_is_explicit_and_recorded_for_undo(self):
        orphan = self.store.define_shot("OLD", 50, 90)
        self.ctrl._steps = _make_steps("A01")
        before = len(self.store._boundary_undo)
        self.ctrl._remove_orphan(orphan)
        self.assertIsNone(self.store.shot_by_name("OLD"))
        self.assertEqual(len(self.store._boundary_undo), before + 1)

    def test_removing_an_orphan_keeps_the_tables_expansion(self):
        """Bug: Remove Shot redrew the table with a bare ``_populate_table``
        -- every expanded row collapsed and a showing assessment's colours
        went -- where every other store edit made from a row's menu redraws
        through ``_redraw``.
        Fixed: 2026-10-10"""
        self.store.define_shot("A01", 1, 40)
        orphan = self.store.define_shot("OLD", 50, 90)
        self.ctrl._steps = _make_steps("A01")
        self.ctrl._populate_table()
        self.ctrl._step_items(["A01"])[0].setExpanded(True)
        self.ctrl._remove_orphan(orphan)
        self.assertIsNone(self.store.shot_by_name("OLD"))
        self.assertTrue(self.ctrl._step_items(["A01"])[0].isExpanded())

    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    def test_build_never_removes_and_is_one_undoable_edit(self, mock_cls):
        self.store.define_shot("OLD", 50, 90)
        self.ctrl._steps = _make_steps("A01")
        self.ctrl._user_ranges = {"A01": (1.0, 40.0)}
        builder = MagicMock()

        def _sync(*_args, **_kwargs):
            # What a build writes.  One that changes nothing records no
            # restore point (``ShotStore.scene_edit``, 2026-10-11).
            self.store.define_shot("A01", 1, 40)
            return {}, {"applied": [], "skipped": []}, []

        builder.sync.side_effect = _sync
        mock_cls.return_value = builder
        _mock_undo_info(self)
        before = len(self.store._boundary_undo)
        self.ctrl.build()
        self.assertFalse(builder.sync.call_args.kwargs["remove_missing"])
        self.assertEqual(len(self.store._boundary_undo), before + 1)

    def test_placement_asks_only_when_steps_and_regions_disagree(self):
        self.ctrl._steps = _make_steps("A01", "A02", "A03")
        self.ctrl._user_ranges = {}
        self.ctrl._cached_gaps = [1.0, 50.0, 100.0]
        self.assertTrue(self.ctrl._placement_on_regions())
        self.ctrl.sb.message_box.assert_not_called()

        self.ctrl._cached_gaps = [1.0, 50.0]
        for answer, expected in (("Yes", True), ("No", False), ("Cancel", None)):
            self.ctrl.sb.message_box.return_value = answer
            self.assertIs(self.ctrl._placement_on_regions(), expected)

    def test_placing_sequentially_ignores_the_regions(self):
        self.ctrl._steps = _make_steps("A01", "A02")
        self.ctrl._user_ranges = {}
        self.ctrl._cached_gaps = [500.0]
        self.ctrl._cached_gap_ends = {}
        on_regions = self.ctrl._resolve_ranges()
        sequential = self.ctrl._resolve_ranges(regions=False)
        self.assertEqual(on_regions[0][1], 500.0)
        self.assertNotEqual(sequential[0][1], 500.0)


class TestShotsTheDocDoesNotList(unittest.TestCase, _ControllerHarness):
    """A sheet whose scene was edited in the Shot Sequencer (the production
    case, a production scene 2026-10-10: eight shots split off there, 37 of
    57 steps never animated): every shot shows its members, sits where the
    timeline has it, and its row offers what a shot needs -- open, reveal,
    add to the manifest, pair with a step, remove; steps lock by row or by
    section; steps with no shot can be hidden, and Build follows the table."""

    SHEET = "X:/split.csv"

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        p = patch(
            "mayatk.anim_utils.shots._shots.ShotStore.active", return_value=self.store
        )
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.ctrl._settings.setValue, "hide_missing", False)
        self.ctrl._store = self.store
        self.ctrl._active_mapping = None
        self.store.define_shot(
            "A01_1", 0, 111, objects=["|g|KEYS", "|g|LOCK"], metadata={"step": "A01"}
        )
        self.store.define_shot("A01_2", 121, 231, objects=["|g|LOCK_B"])
        self.store.define_shot("A02", 241, 321, objects=["|g|obj_A02"])

    def _load(self, original=False):
        """Load the sheet; *original* views it as delivered."""
        steps = _make_steps("A01", "A02", "A03")
        steps[2].section = "B"
        self.ctrl._load_data(steps, csv_path=self.SHEET)
        self.ctrl._editor.view_original(original)

    def _rows(self):
        return [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]

    def _row(self, text):
        return next(r for r in self._rows() if r.text(COL_STEP) == text)

    @staticmethod
    def _children(row):
        return [row.child(j).text(COL_DESC) for j in range(row.childCount())]

    def _menu(self, item, pick=None):
        """Right-click *item*; trigger the entry whose text starts with
        *pick* (submenus searched).  Returns ``{text: enabled}``."""
        from qtpy.QtWidgets import QMenu

        seen = {}

        def run(menu, *_args):
            found = []

            def walk(m):
                for a in m.actions():
                    if a.text():
                        seen[a.text()] = a.isEnabled()
                    if a.menu():
                        walk(a.menu())
                    elif pick and a.text().startswith(pick) and not found:
                        found.append(a)

            walk(menu)
            if found:
                found[0].trigger()
            return None

        with patch.object(self.tree, "itemAt", return_value=item):
            with patch.object(QMenu, "exec_", run):
                self.ctrl._show_item_menu(self.tree.visualItemRect(item).center())
        for _ in range(3):
            QtWidgets.QApplication.processEvents()
        return seen

    def test_a_split_shot_sits_beside_the_shot_it_was_split_from(self):
        """Bug: a shot no step pairs with was listed after the last step, its
        members not shown ("added shots are appended to the end of the
        manifest instead of shown in shot order"; "all shots ... should
        display their members").
        Fixed: 2026-10-10"""
        self._load()
        self.assertEqual(
            [r.text(COL_STEP) for r in self._rows()], ["A01", "A01_2", "A02", "A03"]
        )
        self.assertEqual(self._children(self._row("A01_2")), ["LOCK_B"])
        # A step's shot shows its members the step does not list, too.
        self.assertEqual(self._children(self._row("A01")), ["obj_A01", "KEYS", "LOCK"])
        self.assertEqual(self._children(self._row("A02")), ["obj_A02"])

    def test_a_member_sharing_a_listed_names_leaf_is_its_own_row(self):
        """Bug: a step's names and its shot's members were compared by their
        leaves (``ShotStore.member_key``), so a step listing ``PANEL|LATCH``
        hid the shot's other latch, ``DOOR|LATCH``: from its rows, from
        Assess's extras and from the objects no step lists. Fixed: 2026-11-26
        -- ``ShotStore.name_pairs``: a path's tail names the members it ends."""
        from qtpy.QtCore import Qt

        panel, door = "|rig|PANEL|LATCH", "|rig|DOOR|LATCH"
        self.store.define_shot("B01", 400, 500, objects=[panel, door], metadata={"step": "B01"})
        steps = _make_steps("A01", "A02", "A03", "B01")
        steps[3].objects[0].name = "PANEL|LATCH"
        self.ctrl._load_data(steps, csv_path=self.SHEET)

        def names(row):
            return [row.child(j).data(0, Qt.UserRole).name for j in range(row.childCount())]

        self.assertEqual(names(self._row("B01")), ["PANEL|LATCH", door], "the other latch: a member row")
        self.assertIn(door, self.ctrl._unlisted_object_names())
        self.assertNotIn(panel, self.ctrl._unlisted_object_names())
        # Assess's extras: what animates in the shot without being listed.
        self.store.define_shot("B02", 600, 700, objects=[], metadata={"step": "B02"})
        steps = _make_steps("A01", "A02", "A03", "B02")
        steps[3].objects[0].name = "PANEL|LATCH"
        self.ctrl._load_data(steps, csv_path=self.SHEET)
        self.ctrl._apply_assessment(
            [StepStatus(step_id="B02", built=True, objects=[], additional_objects=[panel, door])]
        )
        self.assertEqual(self._row("B02").childCount(), 2, "the step's latch, and the door's an extra")

    def test_a_split_shot_shows_the_section_of_the_step_it_was_split_from(self):
        """Bug: a split-off shot had no relation to its step, so its row (and
        its export) had no section.  The pairing links it
        (``ShotPairing.links``: here by its ``A01_2`` name) and its row shows
        the step's section; it stays a shot the doc does not list.
        Fixed: 2026-10-11"""
        import pythontk as ptk
        from qtpy.QtCore import Qt
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_SECTION

        self._load()
        self.assertEqual(self._row("A01_2").text(COL_SECTION), "A: Section A")
        self.assertNotIsInstance(
            self._row("A01_2").data(0, Qt.UserRole), ptk.BuilderStep
        )
        self.assertEqual(self._row("A02").text(COL_SECTION), "A: Section A")

    def test_a_shot_not_in_the_doc_has_the_menu_a_shot_needs(self):
        self._load()
        seen = self._menu(self._row("A01_2"))
        for text, enabled in (
            ("Open 'A01_2' in Shot Sequencer", True),
            ("Open 'A01_2' in Shots", True),
            ("Show 'LOCK_B' in Outliner", True),
            ("Add 'A01_2' to the Manifest", True),
            ("Pair 'A01_2' with Step", True),  # A03 has no shot
            ("Remove Shot 'A01_2'", True),
        ):
            self.assertEqual(seen.get(text), enabled, text)
        member = self._row("A01_2").child(0)
        self.assertIn("Copy 'LOCK_B' to Clipboard", self._menu(member))
        self.ctrl._editor.view_original(True)  # read-only: nothing joins
        seen = self._menu(self._row("A01_2"))
        self.assertFalse(seen["Add 'A01_2' to the Manifest"])

    def test_adding_a_shot_makes_it_a_step_where_it_sits(self):
        self._load()
        self._menu(self._row("A01_2"), pick="Add 'A01_2'")
        self.assertEqual(
            self.store.manifest_edits[self.SHEET]["added"],
            [{"step_id": "A01_2", "after": "A01"}],
        )
        self.assertEqual(self.store.shot_by_name("A01_2").metadata["step"], "A01_2")
        from qtpy.QtCore import Qt

        row = self._row("A01_2")
        self.assertIsInstance(row.data(0, Qt.UserRole), BuilderStep)
        self.assertEqual(
            [r.text(COL_STEP) for r in self._rows()], ["A01", "A01_2", "A02", "A03"]
        )
        self.assertEqual(self._children(row), ["LOCK_B"])
        self.assertTrue(self.ctrl._step_is_built("A01_2"))
        self.assertEqual(self.ctrl._orphan_shots(), [])

    def test_pairing_a_shot_with_a_step_binds_it(self):
        self._load()
        before = len(self.store._boundary_undo)
        self._menu(self._row("A01_2"), pick="A03")
        self.assertEqual(len(self.store._boundary_undo), before + 1, "one undo")
        self.assertEqual(self.store.shot_by_name("A01_2").metadata["step"], "A03")
        self.assertEqual(self.ctrl._pairing().shots["A03"].name, "A01_2")
        self.assertEqual(
            [r.text(COL_STEP) for r in self._rows()], ["A01", "A02", "A03"]
        )
        self.assertEqual(self._children(self._row("A03")), ["obj_A03", "LOCK_B"])

    def test_a_step_with_no_shot_pairs_with_a_free_shot(self):
        self._load()
        self._menu(self._row("A03"), pick="A01_2")
        self.assertEqual(self.ctrl._pairing().shots["A03"].name, "A01_2")

    def test_a_section_locks_and_its_rows_take_no_edits_until_unlocked(self):
        self._load()
        self._menu(self._row("A01"), pick="Lock Section 'A'")
        self.assertTrue(self.store.shot_by_name("A01_1").locked)
        self.assertTrue(self.store.shot_by_name("A02").locked)
        self.assertFalse(self.store.shot_by_name("A01_2").locked, "not a step's")
        self.assertTrue(self.ctrl._editor.begin_edit(self._row("A01"), COL_STEP))
        self.assertIsNone(self.ctrl._editor._pending, "no editor opened")
        self.assertIn("locked", self.ui.footer.setText.call_args[0][0])
        self.assertNotIn("Hide 'obj_A01'", self._menu(self._row("A01").child(0)))
        self._menu(self._row("A01"), pick="Unlock 'A01'")
        self.assertFalse(self.store.shot_by_name("A01_1").locked)
        self.assertTrue(self.ctrl._editor.begin_edit(self._row("A01"), COL_STEP))
        self.assertIsNotNone(self.ctrl._editor._pending)

    def test_a_shots_members_take_no_local_edits(self):
        self._load()
        keys = self._row("A01").child(1)
        self.assertEqual(keys.text(COL_DESC), "KEYS")
        self.assertFalse(self.ctrl._editor.begin_edit(keys, COL_DESC))
        self.assertNotIn("Hide 'KEYS'", self._menu(keys))

    def test_hiding_waits_for_a_step_to_have_a_shot(self):
        """Kept on per user, Hide Missing Shots would empty the table of a
        fresh sheet -- every step is still to build; it applies once one has a
        shot."""
        for shot in list(self.store.shots):
            self.store.remove_shot(shot.shot_id)
        self.ctrl._settings.setValue("hide_missing", True)
        self._load()
        self.assertEqual(
            [r.text(COL_STEP) for r in self._rows()], ["A01", "A02", "A03"]
        )
        self.assertEqual(len(self.ctrl._shown_steps()), 3)

    @patch("mayatk.anim_utils.shots.shot_manifest.manifest_host.ShotManifest")
    def test_hidden_missing_shots_are_neither_shown_nor_built(self, mock_cls):
        """("we should be able to hide missing shots in the manifest")"""
        self._load()
        self.ctrl._set_hide_missing(True)
        self.assertEqual(
            [r.text(COL_STEP) for r in self._rows()], ["A01", "A01_2", "A02"]
        )
        builder = MagicMock()
        builder.sync.return_value = ({}, {"applied": [], "skipped": []}, [])
        builder.plan_insertions.return_value = []
        mock_cls.return_value = builder
        _mock_undo_info(self)
        self.ctrl.build()
        built = [s.step_id for s in builder.sync.call_args.args[0]]
        self.assertEqual(built, ["A01", "A02"], "A03 has no shot: hidden, not built")


class TestReapplyReportsWhatItDid(unittest.TestCase, _ControllerHarness):
    """An object row's Apply -- and Render Effects' focused Key, which runs
    it -- says when nothing was re-applied.

    Bug: ``_reapply_behavior`` ignored ``reapply_object``'s ``False`` (the
    object missing or ambiguous) and re-assessed as if it had worked, so the
    user got no message; the focused Key's ``apply`` then reported
    "Re-applied ..." whatever happened, leaving Render Effects' error branch
    dead.
    Fixed: 2026-10-04
    """

    def setUp(self):
        self.setup_controller()
        self.store = _fresh_store()
        self.store.define_shot("A01", 1, 40)
        self.ctrl._store = self.store
        self.ctrl._steps = _make_steps("A01")
        self.obj = BuilderObject(name="ghost", behaviors=["show"])
        self.builder = MagicMock()
        for p in (
            patch.object(self.ctrl, "_manifest", return_value=self.builder),
            patch.object(self.ctrl, "assess"),
        ):
            p.start()
            self.addCleanup(p.stop)
        _mock_undo_info(self)

    def _footer(self) -> str:
        return self.ctrl.ui.footer.setText.call_args.args[0]

    def test_nothing_reapplied_is_said_and_not_reassessed(self):
        self.builder.reapply_object.return_value = False
        with patch.object(
            self.store, "resolve_member", return_value=("ghost", "missing")
        ):
            self.assertIs(self.ctrl._reapply_behavior("A01", self.obj), False)
        self.ctrl.assess.assert_not_called()
        self.assertIn("'ghost' is not in the scene", self._footer())

    def test_an_ambiguous_object_is_named_as_such(self):
        self.builder.reapply_object.return_value = False
        with patch.object(
            self.store, "resolve_member", return_value=("ghost", "ambiguous")
        ):
            self.assertIs(self.ctrl._reapply_behavior("A01", self.obj), False)
        self.assertIn("several scene objects are named 'ghost'", self._footer())

    def test_a_reapply_reassesses_and_says_it_did(self):
        self.builder.reapply_object.return_value = True
        self.assertIs(self.ctrl._reapply_behavior("A01", self.obj), True)
        self.ctrl.assess.assert_called_once_with(skip_key_check=True)

    def test_an_unbuilt_step_says_build_first(self):
        self.assertIs(self.ctrl._reapply_behavior("A02", self.obj), False)
        self.assertIn("build first", self._footer())
        self.builder.reapply_object.assert_not_called()

    def test_the_focused_key_raises_when_nothing_was_reapplied(self):
        focus = self.ctrl.sb.get_slots_instance.return_value.focus
        self.ctrl._open_effect("A01", self.obj, "opacity")
        apply = focus.call_args.kwargs["apply"]

        self.builder.reapply_object.return_value = False
        with self.assertRaises(RuntimeError) as ctx:
            apply()
        self.assertIn("ghost", str(ctx.exception))

        self.builder.reapply_object.return_value = True
        self.assertEqual(apply(), "Re-applied ghost's behaviors in A01.")


class TestEffectPages(unittest.TestCase, _ControllerHarness):
    """The Render Effects page an object row's Edit entry opens is the channel
    its behavior's effect keys, as the recipe declares it
    (``ptk.EffectRecipe.channel_of``), named with the panel's own verb for
    that channel (``CHANNEL_VERBS``). Added: 2026-11-28 -- the panel kept an
    effect table of its own, which said each effect's channel a second time."""

    def setUp(self):
        self.setup_controller()

    def test_each_behaviors_page_is_its_effects_channel(self):
        self.assertEqual(self.ctrl._effect_page("show"), ("opacity", "Fade"))
        self.assertEqual(self.ctrl._effect_page("hide"), ("opacity", "Fade"))
        self.assertEqual(self.ctrl._effect_page("highlight"), ("highlight", "Highlight"))
        self.assertIsNone(self.ctrl._effect_page("set_clip"), "the clip's audio has no Render Effects page")
        self.assertIsNone(self.ctrl._effect_page("no_such_behavior"))

    def test_a_page_is_offered_once_in_behavior_order(self):
        obj = BuilderObject(name="door", behaviors=["highlight", "show", "hide"])
        self.assertEqual(
            self.ctrl._effect_pages(obj), [("highlight", "Highlight"), ("opacity", "Fade")]
        )

    def test_every_render_channel_a_recipe_effect_keys_has_a_verb(self):
        import pythontk as ptk

        channels = {ptk.EffectRecipe.channel_of(e) for e in ptk.EffectRecipe.effect_names()}
        self.assertEqual(channels - {"audio"}, set(self.ctrl.CHANNEL_VERBS))


class TestShowInOutliner(unittest.TestCase):
    """The context menu's Show in Outliner selects every node a doc name
    answers to, in a real scene."""

    def setUp(self):
        import maya.cmds as cmds

        cmds.file(new=True, force=True)
        ShotStore._active = None
        self.store = ShotStore()

    def tearDown(self):
        ShotStore._active = None

    @staticmethod
    def _cube(name: str, parent: str = "") -> str:
        """A cube named *name* under world group *parent* (or the world); its
        long name -- spelled out, since a short name may now be shared."""
        import maya.cmds as cmds

        cmds.polyCube(name="tmp_geo")
        path = "|tmp_geo"
        if parent:
            if not cmds.objExists(f"|{parent}"):
                cmds.group(empty=True, world=True, name=parent)
            cmds.parent(path, f"|{parent}")
            path = f"|{parent}|tmp_geo"
        cmds.rename(path, name)
        return f"{path.rpartition('|')[0]}|{name}"

    def test_show_in_outliner_selects_every_node_a_shared_name_answers_to(self):
        """Regression: a name two nodes share raised ``More than one object
        matches name`` from the context menu's Show in Outliner -- the very
        nodes the user needs selected to fix the duplicate."""
        from types import SimpleNamespace

        import maya.cmds as cmds

        Ctrl = ShotManifestController
        lids = [
            self._cube("lid_geo", parent="setA"),
            self._cube("lid_geo", parent="setB"),
        ]
        door = self._cube("door_geo")
        # An audio row's node is no transform: found by its name.
        sound = cmds.ls(cmds.createNode("audio", name="click_snd"), long=True)[0]
        footers = []
        stub = SimpleNamespace(
            manifest_host=mayatk.ManifestHost,
            _active_store=lambda: self.store,
            _set_footer=lambda text, **_kw: footers.append(text),
        )
        stub._reveal_targets = Ctrl._reveal_targets
        Ctrl._show_in_outliner(stub, ["lid_geo", "door_geo", "click_snd", "hinge_geo"])
        self.assertEqual(
            sorted(cmds.ls(selection=True, long=True)), sorted(lids + [door, sound])
        )
        self.assertIn("'lid_geo' (2)", footers[-1])
        self.assertIn("'hinge_geo' not found", footers[-1])


class TestControllerColumnLayout(unittest.TestCase):
    """Verify the unified layout and manifest data constants."""

    @classmethod
    def setUpClass(cls):
        from tentacle.slots.tools._shot_manifest.manifest_data import (
            ManifestData,
            HEADERS,
            COL_STEP,
            COL_SECTION,
            COL_DESC,
            COL_BEHAVIORS,
            COL_START,
            COL_END,
            PASTEL_STATUS,
        )

        cls.HEADERS = HEADERS
        cls.COL_STEP = COL_STEP
        cls.COL_SECTION = COL_SECTION
        cls.COL_DESC = COL_DESC
        cls.COL_BEHAVIORS = COL_BEHAVIORS
        cls.COL_START = COL_START
        cls.COL_END = COL_END
        cls.PASTEL_STATUS = PASTEL_STATUS
        cls.fmt_behavior = staticmethod(ManifestData.fmt_behavior)

    def test_headers_count(self):
        """Six data columns, the row's cause in words (Status, 2026-11-22), and the
        sheet's Notes (revision 4.2, 2026-11-27; hidden until shown), and a step's Description beside its Name (2026-12-01)."""
        self.assertEqual(len(self.HEADERS), 9)

    def test_headers_names(self):
        self.assertEqual(
            self.HEADERS,
            ["Step", "Section", "Name", "Behaviors", "Start", "End", "Status", "Notes", "Description"],
        )

    def test_no_objects_column(self):
        """Objects column was removed -- should not appear in headers."""
        self.assertNotIn("Objects", self.HEADERS)

    def test_column_indices(self):
        """Fixed column indices should match header positions."""
        self.assertEqual(self.COL_STEP, 0)
        self.assertEqual(self.COL_SECTION, 1)
        self.assertEqual(self.COL_DESC, 2)
        self.assertEqual(self.COL_BEHAVIORS, 3)
        self.assertEqual(self.COL_START, 4)
        self.assertEqual(self.COL_END, 5)

    def test_column_indices_match_headers(self):
        """Each COL_* constant should match its header's index."""
        h = self.HEADERS
        self.assertEqual(h[self.COL_STEP], "Step")
        self.assertEqual(h[self.COL_DESC], "Name")
        from tentacle.slots.tools._shot_manifest.manifest_data import COL_ABOUT

        self.assertEqual(h[COL_ABOUT], "Description")
        self.assertEqual(h[self.COL_BEHAVIORS], "Behaviors")
        self.assertEqual(h[self.COL_START], "Start")
        self.assertEqual(h[self.COL_END], "End")

    def test_fmt_behavior(self):
        self.assertEqual(self.fmt_behavior("show"), "Show")
        self.assertEqual(self.fmt_behavior("hide"), "Hide")
        self.assertEqual(self.fmt_behavior("set_clip"), "Set Clip")
        self.assertEqual(self.fmt_behavior(""), "")

    def test_pastel_status_keys(self):
        """All expected status keys should be present."""
        expected = {
            "valid",
            "missing_shot",
            "missing_object",
            "missing_behavior",
            "user_animated",
            "locked",
            "additional",
        }
        self.assertTrue(
            expected.issubset(set(self.PASTEL_STATUS.keys())),
            f"Missing keys: {expected - set(self.PASTEL_STATUS.keys())}",
        )

    def test_valid_status_no_color(self):
        """'valid' status should apply no color changes."""
        fg, bg = self.PASTEL_STATUS["valid"]
        self.assertIsNone(fg)
        self.assertIsNone(bg)

    def test_missing_shot_has_bg(self):
        """'missing_shot' should have both fg and bg colors."""
        fg, bg = self.PASTEL_STATUS["missing_shot"]
        self.assertIsNotNone(fg)
        self.assertIsNotNone(bg)

    def test_missing_object_has_bg(self):
        """'missing_object' should have both fg and bg colors."""
        fg, bg = self.PASTEL_STATUS["missing_object"]
        self.assertIsNotNone(fg)
        self.assertIsNotNone(bg)


class TestRenderedRowColors(unittest.TestCase):
    """Pixel-level + model-level tests: verify all color coding is correct.

    Uses two verification strategies:
    - **Model-level** (item.foreground/background): reliable for text colors
      because pixel-sampling background areas misses foreground entirely.
    - **Pixel-level** (grab -> QImage): reliable for composite backgrounds
      where the delegate composites column tints, row tints, and per-item bg.

    Covers:
    - Column tints darken Step and Behaviors columns
    - Parent row tint (subtle lighten) vs child row tint (darken)
    - Assessment pastels with status backgrounds:
      missing_shot (gold+amber), missing_object (rose+rose),
      missing_behavior (sky+blue), user_animated (lavender+purple),
      locked (grey, no bg)
    - Behavior text colors: show (teal), hide (amber)
    - Valid rows retain default appearance
    """

    _app = None
    _BASE_BG = "#393939"
    _DEFAULT_FG = "#cccccc"

    @classmethod
    def setUpClass(cls):
        try:
            from qtpy.QtWidgets import QApplication
            from qtpy.QtGui import QColor, QBrush
        except ImportError:
            raise unittest.SkipTest("Qt bindings not available")

        cls._app = QApplication.instance() or QApplication([])
        cls.QColor = QColor

        from uitk.widgets.treeWidget import TreeWidget
        from tentacle.slots.tools._shot_manifest.manifest_data import (
            ManifestData,
            HEADERS,
            COL_STEP,
            COL_DESC,
            COL_BEHAVIORS,
            PASTEL_STATUS,
        )

        cls._HEADERS = HEADERS
        cls._COL_STEP = COL_STEP
        cls._COL_DESC = COL_DESC
        cls._COL_BEHAVIORS = COL_BEHAVIORS
        cls._PASTEL_STATUS = PASTEL_STATUS
        cls._fmt_behavior = staticmethod(ManifestData.fmt_behavior)

        # ---- build a tree with rows for each status ---------------------
        tree = TreeWidget()
        tree.setHeaderLabels(HEADERS)
        tree.setColumnCount(len(HEADERS))
        tree.setStyleSheet(
            f"QTreeWidget {{ background: {cls._BASE_BG}; color: {cls._DEFAULT_FG}; }}"
            f"QTreeWidget::item {{ background: transparent; color: {cls._DEFAULT_FG}; }}"
        )

        # Row 0: valid parent (A01)
        p_valid = tree.create_item(
            ["A01", "Sec", "Valid step", "1 behaviors", "1\u201330"]
        )
        c_valid = tree.create_item(["", "", "OBJ_VALID", "Show", ""], parent=p_valid)

        # Row 2: missing_shot parent (A02)
        p_mshot = tree.create_item(["A02", "Sec", "Missing shot", "", "31\u201360"])

        # Row 3: missing_object parent (A03) with affected child
        p_mobj = tree.create_item(
            ["A03", "Sec", "Missing obj step", "1 behaviors", "61\u201390"]
        )
        c_mobj = tree.create_item(["", "", "GONE_OBJ", "Show", ""], parent=p_mobj)

        # Row 5: missing_behavior parent (A04) with affected child
        p_mbeh = tree.create_item(
            ["A04", "Sec", "Missing beh step", "1 behaviors", "91\u2013120"]
        )
        c_mbeh = tree.create_item(
            ["", "", "NO_KEYS_OBJ", "Hide", ""], parent=p_mbeh
        )

        # Row 7: user_animated parent (A05) with affected child
        p_uanim = tree.create_item(
            ["A05", "Sec", "User animated step", "1 behaviors", "121\u2013150"]
        )
        c_uanim = tree.create_item(
            ["", "", "ANIM_OBJ", "Show, Hide", ""], parent=p_uanim
        )

        # Row 9: locked parent (A06)
        p_locked = tree.create_item(["A06", "Sec", "Locked step", "", "151\u2013180"])

        # ---- apply base formatting (column tints + row tints) -----------
        tree.setChildRowColor(QColor(0, 0, 0, 55))
        tree.setParentRowColor(QColor(255, 255, 255, 12))

        # Column tints - darken Step and Behaviors columns
        tree.set_column_tint(COL_STEP, QColor(0, 0, 0, 45))
        tree.set_column_tint(COL_BEHAVIORS, QColor(0, 0, 0, 45))

        # Behavior column formatter
        display_colors = {
            ManifestData.fmt_behavior(k).lower(): v
            for k, v in {}  # BEHAVIOR_COLORS removed.items()
        }
        formatter = tree.make_color_map_formatter(display_colors)
        tree.set_column_formatter(COL_BEHAVIORS, formatter)

        tree.apply_formatting()

        # ---- apply assessment colors (simulating _apply_assessment) -----
        status_items = {
            "missing_shot": (p_mshot, []),
            "missing_object": (p_mobj, [c_mobj]),
            "missing_behavior": (p_mbeh, [c_mbeh]),
            "user_animated": (p_uanim, [c_uanim]),
            "locked": (p_locked, []),
        }
        col_count = tree.columnCount()
        for status, (parent, children) in status_items.items():
            fg_hex, bg_hex = PASTEL_STATUS[status]
            if fg_hex:
                fg_brush = QBrush(QColor(fg_hex))
                for c in range(col_count):
                    parent.setForeground(c, fg_brush)
            if bg_hex:
                bg_brush = QBrush(QColor(bg_hex))
                for c in range(col_count):
                    parent.setBackground(c, bg_brush)
            for child in children:
                if fg_hex:
                    for c in range(col_count):
                        child.setForeground(c, QBrush(QColor(fg_hex)))
                if bg_hex:
                    for c in range(col_count):
                        child.setBackground(c, QBrush(QColor(bg_hex)))

        # ---- render -----------------------------------------------------
        tree.expandAll()
        tree.resize(900, 500)
        tree.show()
        # A single processEvents is not enough to guarantee the view has laid
        # out — how many cycles it takes depends on what else is on the event
        # queue, so it varies with which tests ran first.  Until it has,
        # visualItemRect returns an EMPTY rect for every row, every sample
        # lands on the same y (the header), and the colour assertions compare
        # a pixel to itself.  Wait for real geometry instead of hoping.
        for _ in range(50):
            if tree.visualItemRect(c_valid).height() > 0:
                break
            cls._app.processEvents()
        else:
            raise unittest.SkipTest("tree never laid out — cannot sample pixels")

        cls._image = tree.grab().toImage()
        cls._tree = tree

        # Store item references for model-level tests
        cls._items = {
            "valid_parent": p_valid,
            "valid_child": c_valid,
            "missing_shot_parent": p_mshot,
            "missing_object_parent": p_mobj,
            "missing_object_child": c_mobj,
            "missing_behavior_parent": p_mbeh,
            "missing_behavior_child": c_mbeh,
            "user_animated_parent": p_uanim,
            "user_animated_child": c_uanim,
            "locked_parent": p_locked,
        }

        # Freeze the geometry that matches ``_image``.  Sampling the cached
        # frame while asking the LIVE tree where its rows are only agrees
        # until some other test collapses, sorts or resizes it — after which
        # a child's rect can come back empty and two different rows sample
        # the same pixels.  Capturing rects with the frame keeps every
        # pixel-level assertion self-consistent regardless of test order.
        cls._header_h = tree.header().height()
        cls._rects = {k: tree.visualItemRect(v) for k, v in cls._items.items()}
        cls._sections = {
            c: (tree.header().sectionPosition(c), tree.header().sectionSize(c))
            for c in range(tree.columnCount())
        }
        # ``grab()`` renders at the device pixel ratio, so on any scaled
        # display the image is LARGER than the widget and widget coordinates
        # address the wrong pixels — measured 1.25x here, which put the child
        # row's sample inside the parent row's band and made the two compare
        # equal.  Derive the factor from the image itself rather than assume.
        cls._dpr = cls._image.width() / float(max(tree.width(), 1))

        # Visual row indices (expanded order)
        cls._rows = {
            "valid_parent": 0,
            "valid_child": 1,
            "missing_shot_parent": 2,
            "missing_object_parent": 3,
            "missing_object_child": 4,
            "missing_behavior_parent": 5,
            "missing_behavior_child": 6,
            "user_animated_parent": 7,
            "user_animated_child": 8,
            "locked_parent": 9,
        }

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "_tree") and cls._tree:
            cls._tree.hide()
            cls._tree.deleteLater()

    # ---- helpers --------------------------------------------------------

    def _item_fg_hex(self, key, col=None):
        """Get foreground color hex from the item model."""
        col = col if col is not None else self._COL_DESC
        return self._items[key].foreground(col).color()

    def _item_bg_hex(self, key, col=None):
        """Get background color hex from the item model."""
        col = col if col is not None else self._COL_DESC
        return self._items[key].background(col).color()

    def _sample_bg(self, item_key, col_index):
        """Average (R,G,B) from the rendered image at the cell center of *item_key* / *col*.

        Geometry comes from the snapshot taken with ``_image`` (see
        ``setUpClass``), not from the live tree, so the coordinates always
        describe the frame actually being sampled.
        """
        rect = self._rects[item_key]
        # visualItemRect is relative to the viewport (excludes header),
        # but grab() captures the full widget (includes header) — and at the
        # device pixel ratio, so widget coordinates must be scaled into
        # image space (see ``_dpr`` in setUpClass).
        y = int((rect.center().y() + self._header_h) * self._dpr)

        pos, size = self._sections[col_index]
        x_start = int((pos + 4) * self._dpr)
        x_end = int((pos + size - 4) * self._dpr)

        r_total = g_total = b_total = count = 0
        for x in range(x_start, x_end + 1, 4):
            if 0 <= x < self._image.width() and 0 <= y < self._image.height():
                px = self.QColor(self._image.pixel(x, y))
                r_total += px.red()
                g_total += px.green()
                b_total += px.blue()
                count += 1
        if count == 0:
            return (0, 0, 0)
        return (r_total / count, g_total / count, b_total / count)

    def _brightness(self, rgb):
        return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]

    # ==== PIXEL-LEVEL: parent vs child background brightness ==============

    def test_parent_row_lighter_than_child(self):
        """Parent rows should render brighter than child rows (white vs dark overlay)."""
        col = self._COL_DESC
        parent_b = self._brightness(self._sample_bg("valid_parent", col))
        child_b = self._brightness(self._sample_bg("valid_child", col))
        self.assertGreater(
            parent_b,
            child_b,
            f"Parent bg ({parent_b:.1f}) should exceed child bg ({child_b:.1f})",
        )

    def test_child_rows_uniform_brightness(self):
        """Valid child rows (no status bg) should have no custom BackgroundRole,
        letting the delegate's childRowColor tint render uniformly.
        """
        col = self._COL_DESC
        valid_bg = self._items["valid_child"].background(col)
        # style() returns NoBrush enum when no per-item override was applied
        from qtpy.QtCore import Qt

        self.assertEqual(
            valid_bg.style(),
            Qt.NoBrush,
            "Valid child should have NoBrush (delegate handles tint)",
        )

    def test_missing_object_bg_redder_than_valid(self):
        """missing_object parent bg (#3D2828) should have more red than valid parent."""
        col = self._COL_DESC
        mobj_bg = self._items["missing_object_parent"].background(col).color()
        valid_bg = self._items["valid_parent"].background(col).color()
        # #3D2828: R=61 > G=B=40;  valid parent: no bg override
        self.assertGreater(
            mobj_bg.red() - mobj_bg.blue(),
            valid_bg.red() - valid_bg.blue(),
            f"missing_object bg should be redder: mobj=({mobj_bg.red()},{mobj_bg.green()},{mobj_bg.blue()}) "
            f"valid=({valid_bg.red()},{valid_bg.green()},{valid_bg.blue()})",
        )

    def test_no_row_is_black_or_white(self):
        """Sanity: no row should render pure black or pure white."""
        col = self._COL_DESC
        for label in self._items:
            rgb = self._sample_bg(label, col)
            b = self._brightness(rgb)
            self.assertGreater(b, 10, f"{label} too dark: {rgb}")
            self.assertLess(b, 240, f"{label} too bright: {rgb}")

    # ==== MODEL-LEVEL: foreground assessment colors =======================

    def test_missing_shot_fg_blue(self):
        """missing_shot parent should have cool blue foreground (#88B8D0)."""
        fg = self._item_fg_hex("missing_shot_parent")
        c = self.QColor(fg)
        self.assertGreater(c.blue(), c.green(), f"Blue: B should exceed G: {fg}")

    def test_missing_object_fg_rose(self):
        """missing_object items should have pastel rose foreground (#E0A0A0)."""
        fg = self._item_fg_hex("missing_object_parent")
        c = self.QColor(fg)
        self.assertGreater(c.red(), c.green(), f"Rose: R > G: {fg}")
        self.assertGreater(c.red(), c.blue(), f"Rose: R > B: {fg}")

    def test_missing_object_child_fg_matches_parent(self):
        """missing_object child should have the same fg as its parent."""
        parent_fg = self._item_fg_hex("missing_object_parent")
        child_fg = self._item_fg_hex("missing_object_child")
        self.assertEqual(parent_fg, child_fg)

    def test_missing_behavior_fg_gold(self):
        """missing_behavior should have warm gold fg (#D4B878): R > B."""
        fg = self._item_fg_hex("missing_behavior_parent")
        c = self.QColor(fg)
        self.assertGreater(c.red(), c.blue(), f"Gold: R > B: {fg}")

    def test_user_animated_fg_blue(self):
        """user_animated should have cool blue fg (#88B8D0): B > G."""
        fg = self._item_fg_hex("user_animated_parent")
        c = self.QColor(fg)
        self.assertGreater(c.blue(), c.green(), f"Blue: B > G: {fg}")

    def test_locked_fg_grey(self):
        """locked parent should have low-saturation grey fg (#888888)."""
        fg = self._item_fg_hex("locked_parent")
        c = self.QColor(fg)
        self.assertLess(
            c.saturation(), 15, f"Locked should be grey: {fg} sat={c.saturation()}"
        )

    def test_locked_fg_dimmer_than_default(self):
        """locked fg should be dimmer than the default #cccccc."""
        locked_c = self.QColor(self._item_fg_hex("locked_parent"))
        default_c = self.QColor(self._DEFAULT_FG)
        self.assertLess(locked_c.lightness(), default_c.lightness())

    def test_valid_parent_has_no_custom_fg(self):
        """Valid parent should not have assessment foreground applied."""
        fg = self._item_fg_hex("valid_parent")
        # Compare hex strings: PySide6 QColor isn't hashable in all builds.
        fg_hex = fg.name() if hasattr(fg, "name") else str(fg)
        problem_fgs = {
            (v[0].name() if hasattr(v[0], "name") else str(v[0]))
            for v in self._PASTEL_STATUS.values()
            if v[0]
        }
        self.assertNotIn(
            fg_hex,
            problem_fgs,
            f"Valid parent should not have a problem color: {fg_hex}",
        )

    # ==== MODEL-LEVEL: background assessment colors =======================

    def test_missing_object_bg_set(self):
        """missing_object parent should have dark reddish bg (#3D2828)."""
        bg = self._item_bg_hex("missing_object_parent")
        c = self.QColor(bg)
        self.assertGreater(c.red(), c.green(), f"Dark rose bg: R > G: {bg}")
        self.assertGreater(c.red(), c.blue(), f"Dark rose bg: R > B: {bg}")

    def test_missing_shot_has_status_bg(self):
        """missing_shot parent should have a cool-tinted background (#28323D)."""
        bg = self._item_bg_hex("missing_shot_parent")
        c = self.QColor(bg)
        self.assertGreater(c.blue(), c.red(), f"Cool bg: B > R: {bg}")

    def test_missing_behavior_has_status_bg(self):
        """missing_behavior parent should have a warm-tinted background (#3D3528)."""
        bg = self._item_bg_hex("missing_behavior_parent")
        c = self.QColor(bg)
        self.assertGreater(c.red(), c.blue(), f"Warm bg: R > B: {bg}")

    def test_user_animated_has_status_bg(self):
        """user_animated parent should have a purple-tinted background."""
        bg = self._item_bg_hex("user_animated_parent")
        c = self.QColor(bg)
        self.assertGreater(c.blue(), c.green(), f"Purple bg: B > G: {bg}")

    def test_column_tint_darkens_step_column(self):
        """Step column (tinted) should render darker than Content column (untinted)."""
        parent_step = self._sample_bg("valid_parent", self._COL_STEP)
        parent_content = self._sample_bg("valid_parent", self._COL_DESC)
        self.assertLess(
            self._brightness(parent_step),
            self._brightness(parent_content),
            f"Step col ({parent_step}) should be darker than Content ({parent_content})",
        )

    # ==== MODEL-LEVEL: behavior column text colors ========================

    def test_all_status_fgs_are_pastel(self):
        """All defined foreground status colors should be soft pastels."""
        for status, (fg_hex, _) in self._PASTEL_STATUS.items():
            if fg_hex is None:
                continue
            c = self.QColor(fg_hex)
            self.assertLess(
                c.saturation(),
                200,
                f"{status} fg too saturated: {fg_hex} sat={c.saturation()}",
            )
            self.assertGreater(
                c.lightness(),
                50,
                f"{status} fg too dark: {fg_hex} L={c.lightness()}",
            )


class TestHelperRows(unittest.TestCase, _ControllerHarness):
    """Under each step, the object each placing row happens at -- a viewpoint,
    an arrow's tip, a picture's camera -- with its state, and the verbs both
    manifests share: Select, Swap, Place Again and Accept; Next to Check walks
    what a build placed.  Before (2026-11-26) a helper a build made was found
    and moved only through the Outliner, and a placing row showed no row."""

    def setUp(self):
        import maya.cmds as cmds

        self.cmds = cmds
        cmds.file(new=True, force=True)
        self.store = _fresh_store()
        self.setup_controller()
        root = cmds.group(empty=True, name="DELIVERY")
        body = cmds.polyCube(name="BODY", width=100, height=200, depth=60)[0]
        cmds.xform(body, translation=(0, 100, 0))
        latch = cmds.polyCube(name="LATCH", width=10, height=10, depth=4)[0]
        cmds.xform(latch, translation=(20, 110, 32))
        cmds.parent(body, latch, root)
        self.spot = cmds.spaceLocator(name="SPOT")[0]
        cmds.select(clear=True)
        step = BuilderStep(step_id="A01", section="A", section_title="Section A", description="Open the latch")
        step.rows = [
            {"word": "travel", "places": "stand", "assets": ["BODY"], "settings": {}},  # its own: VIEW_A01_BODY
            {"word": "picture", "places": "view", "assets": ["LATCH"], "settings": {}},  # its own: CAM_A01_LATCH
            {"word": "point", "places": "point", "assets": ["GONE"], "settings": {}},
        ]
        self.ctrl._sheet_steps = [step]
        self.ctrl._steps = self.ctrl._editor.apply([step])
        self.ctrl._populate_table()

    def _settle(self):
        for _ in range(4):
            QtWidgets.QApplication.processEvents()

    def _helpers(self):
        """``{name: (state words, chip text, data)}`` of A01's helper rows."""
        from pythontk import HelperRow

        parent = self.ctrl._step_items(["A01"])[0]
        out = {}
        for j in range(parent.childCount()):
            child = parent.child(j)
            data = child.data(0, QtCore.Qt.UserRole)
            if isinstance(data, HelperRow):
                chips = self.tree.itemWidget(child, 3)
                out[data.name] = (child.text(COL_STATUS), [c.text for c in chips.shown], data, child)
        return out

    def _build_helpers(self):
        with self.store.scene_edit("test_place"):
            self.ctrl._manifest(self.store).place_helpers(self.ctrl._steps)
        self.ctrl._redraw()

    def test_each_placing_row_shows_its_object_and_what_it_owes(self):
        rows = self._helpers()
        self.assertEqual(sorted(rows), ["CAM_A01_LATCH", "POINT_A01_GONE", "VIEW_A01_BODY"])
        self.assertEqual(rows["VIEW_A01_BODY"][0], "to place", "Build makes it")
        self.assertEqual(rows["POINT_A01_GONE"][0], "can't place")
        self.assertIn("GONE", self.tree.row_tooltip(rows["POINT_A01_GONE"][3]), "said, with why")
        self.assertTrue(any("Travel" in text for text in rows["VIEW_A01_BODY"][1]), "its word, as its chip")
        self.assertFalse(self.ctrl._quiet_rows(), "a step whose helper owes something is never hidden as quiet")

    def test_a_build_says_what_to_check_and_next_to_check_walks_them(self):
        self._build_helpers()
        rows = self._helpers()
        self.assertEqual([rows[n][0] for n in ("VIEW_A01_BODY", "CAM_A01_LATCH")], ["to check", "to check"])
        note = self.ctrl._helpers_note({"made": ["VIEW_A01_BODY", "CAM_A01_LATCH"], "kept": [], "skipped": [("POINT_A01_GONE", "")]})
        self.assertEqual(note, "Made 2 helpers; 1 not placed (see its row); 2 to check: Next to Check walks them.")

        first = self.ctrl.next_to_check()
        self.assertEqual(first, "VIEW_A01_BODY")
        self.assertEqual(self.cmds.ls(selection=True), ["VIEW_A01_BODY"], "selected and framed")
        second = self.ctrl.next_to_check()
        self.assertEqual(second, "CAM_A01_LATCH", "pressed again: the one shown accepted, the next one shown")
        self.assertEqual(self._helpers()["VIEW_A01_BODY"][0], "", "looked at: it owes nothing")
        self.cmds.xform("CAM_A01_LATCH", worldSpace=True, translation=(60.0, 120.0, 90.0))
        self.ctrl._redraw()
        self.assertIsNone(self.ctrl.next_to_check(), "moving it is looking at it: none left")

    def test_place_again_and_accept_are_one_undo_step_each(self):
        self._build_helpers()
        before = self.cmds.xform("CAM_A01_LATCH", query=True, worldSpace=True, translation=True)
        self.cmds.xform("CAM_A01_LATCH", worldSpace=True, translation=(60.0, 120.0, 90.0))
        self.ctrl._redraw()
        helper = self._helpers()["CAM_A01_LATCH"][2]
        self.assertTrue(helper.placeable)
        self.assertTrue(self.ctrl.place_helper_again(helper))
        again = self.cmds.xform("CAM_A01_LATCH", query=True, worldSpace=True, translation=True)
        self.assertTrue(all(abs(a - b) < 1e-3 for a, b in zip(before, again)), "where Placement places it")
        self.assertEqual(self._helpers()["CAM_A01_LATCH"][0], "to check")
        self.cmds.undo()
        self.assertEqual([round(c, 3) for c in self.cmds.xform("CAM_A01_LATCH", query=True, worldSpace=True, translation=True)],
                         [60.0, 120.0, 90.0], "one undo puts the move back")

    def test_swap_makes_the_selected_object_the_rows_and_gives_the_sheets_fix(self):
        helper = self._helpers()["CAM_A01_LATCH"][2]
        self.cmds.select(self.spot, replace=True)
        menu = QtWidgets.QMenu()
        self.addCleanup(menu.deleteLater)
        self.ctrl._add_helper_actions(menu, helper)
        texts = [a.text() for a in menu.actions() if a.text()]
        self.assertIn("Use Selected: 'SPOT'", texts)
        self.assertFalse(next(a for a in menu.actions() if a.text() == "Place Again").isEnabled(),
                         "nothing to place again before it is made")
        self.assertTrue(self.ctrl.swap_helper(helper, "SPOT"))
        self._settle()
        rows = self._helpers()
        self.assertIn("SPOT", rows, "the row happens at the chosen object")
        swapped = rows["SPOT"][2]
        self.assertTrue(swapped.swapped and swapped.sheet_where == "")
        self.assertEqual(rows["SPOT"][0], "", "it is in the scene: nothing owed")
        self.assertIn("Sheet: its own helper", rows["SPOT"][3].toolTip(COL_DESC), "a redline, the sheet's object beside it")
        self.assertEqual(self.ctrl.helper_fix(swapped), "where=SPOT")
        self.assertFalse(swapped.placeable, "a person's choice stands where they put it")
        self.assertEqual(self.ctrl._manifest(self.store).place_helpers(self.ctrl._steps)["made"], ["VIEW_A01_BODY"],
                         "a build makes no camera for a row that happens at the chosen object")
        self.assertTrue(self.ctrl.revert_helper_swap(swapped))
        self._settle()
        self.assertIn("CAM_A01_LATCH", self._helpers(), "back to its own helper")


class TestTheStepsRows(unittest.TestCase, _ControllerHarness):
    """A selected step's detail lists its sheet rows: each as its sentence, with its
    settings and who builds it.  What this Build makes reads in the theme's text; what
    the tool that runs the steps builds, in a dark state of its own -- never struck
    through, which is a behavior a person turned off.  Before (2026-11-27) the panel
    showed none of a row's own words or settings, nor which tool builds it."""

    def setUp(self):
        self.store = _fresh_store()
        self.setup_controller()
        step = BuilderStep(step_id="A01", section="A", section_title="Section A", description="Open it")
        step.rows = [
            {"cells": True, "word": "highlight", "says": "The latch glows", "settings": {}, "shot": [["LATCH", ["highlight"]]],
             "looks": [], "left": False},
            {"cells": True, "word": "highlight", "says": "The lid glows red", "settings": {"color": "#FF0000"},
             "shot": [["LID", []]], "looks": ["color"], "left": True},
            {"cells": True, "word": "highlight", "says": "The pin glows steady", "settings": {"style": "steady"},
             "shot": [["PIN", ["highlight"]]], "looks": ["style"], "left": False},  # a linear sheet's: keyed, its style said
            {"cells": True, "word": "show", "says": "The door fades in", "settings": {"fade": "2"},
             "shot": [["DOOR", ["show"]]], "looks": ["fade"], "left": False},  # a linear sheet's own fade: keyed by the recipe
            {"cells": True, "word": "travel", "says": "The user is brought to the door", "settings": {}, "places": "stand", "shot": []},
            {"cells": True, "word": "set", "says": "The LED turns amber", "settings": {"state": "amber"}, "shot": []},
            {"cells": True, "word": "button", "says": "A Next button", "settings": {}, "shot": []},
        ]
        self.step = step
        self.ctrl._sheet_steps = [step]
        self.ctrl._steps = [step]
        self.ctrl._behavior_sets.clear()  # as a sheet's load does: the modes are read again, Key for what its cells name

    def test_each_row_says_who_builds_it_and_the_ones_built_elsewhere_are_dark_never_struck(self):
        from tentacle.slots.tools._shot_manifest.manifest_data import ELSEWHERE_COLOR

        self.ctrl._settings.setValue(self.ctrl.ROWS_ELSEWHERE, True)
        lines = self.ctrl._row_lines(self.step)
        self.assertEqual(lines[0], "<b>Rows</b>")
        here = [line for line in lines[1:] if ELSEWHERE_COLOR not in line]
        there = [line for line in lines[1:] if ELSEWHERE_COLOR in line]
        self.assertEqual(len(here), 5, "the latch, pin and door keyed, the viewpoint placed, the state given: %s" % here)
        self.assertTrue(any("its style is not keyed" in line for line in here), "what a keyed row's look loses is said")
        door = [line for line in here if "fade=2" in line]
        self.assertEqual(len(door), 1, here)
        self.assertIn("keyed here", door[0])
        self.assertNotIn("not keyed", door[0], "a row's own fade is keyed by the recipe (EffectRecipe.for_row): nothing lost")
        self.assertEqual(len(there), 2, "the red lid and the button: %s" % there)
        self.assertTrue(any("color=#FF0000" in line and "its color is its own" in line for line in there),
                        "a look of its own: built whole by the tool that runs the steps, and why")
        self.assertFalse(any("line-through" in line for line in lines), "a dark state, never the struck one")

    def test_the_rows_built_elsewhere_can_be_left_out(self):
        self.ctrl._settings.setValue(self.ctrl.ROWS_ELSEWHERE, False)
        lines = self.ctrl._row_lines(self.step)
        self.assertEqual(len(lines), 6, "the heading and the five rows built here")
        self.ctrl._settings.setValue(self.ctrl.ROWS_ELSEWHERE, True)

    def test_a_chip_and_its_edit_say_how_build_keys_it_now(self):
        """Before (2026-11-27) a chip's Edit said only "Render Effects' Fade page, on 'X' alone"."""
        self.store.update_effect_recipe(fade_frames=12)
        self.ctrl._behavior_sets.clear()
        tip = self.ctrl._chip_tip("show", "Show", None, "")
        self.assertIn("12 frames, the scene's", tip, "its keys, from the scene's recipe")
        edit = self.ctrl._effect_tip("show", "Fade", "DOOR")
        self.assertIn("Edit Fade: DOOR", edit)
        self.assertIn("12 frames, the scene's", edit)
        self.assertIn("every object's", edit, "its timing is the scene's")
        self.assertNotIn("Keys", self.ctrl._chip_tip("set_clip", "Clip", None, ""), "a behavior the recipe does not time says no keys")

    def test_a_build_says_the_states_it_gave(self):
        report, failed = ShotManifestController._build_report(
            {}, {"states": {"given": [("LED", "amber"), ("LAMP", "on")], "kept": [], "skipped": [("PANEL", "red", "no group")]}}
        )
        self.assertIn("2 states given", report)
        self.assertIn("1 state left to the tool that runs the steps", report)
        self.assertFalse(failed, "a state left is no failure")


if __name__ == "__main__":
    unittest.main()
