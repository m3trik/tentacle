#!/usr/bin/python
# coding=utf-8
"""The Blendshape Animator panel's one Slots class, shared by both hosts.

It reaches its host only through ``self.tk`` (the toolkit the entry point set),
so a fake toolkit stands in for ``mtk`` / ``btk`` here and records what the
panel asks of it: plain pytest, no DCC, no widgets loaded. In Maya, the same
class drives the real ``mtk``. The engine API it reads (``has_setup``,
``selected_base``, ``tween_topology``, ``apply_tweens``, ``delete_tweens``,
``select_tweens``) is the libraries': mayatk's ``test_blendshape_animator.py``
(``TestPanelApi``), blendertk's ``test_blendshape_animator.py``.
"""

import inspect
import re
import types
import unittest
from types import SimpleNamespace
from unittest import mock

from _host import MAYA_AVAILABLE, maya_module
from tentacle.slots._slots import Slots
from tentacle.slots.tools.blendshape_animator import (
    COL_STATUS,
    COL_TOPOLOGY,
    BlendshapeAnimatorSlots,
)


def _status(value):
    """A ``ptk.TweenStatus``-like result (both hosts' enum carries ``.value``)."""
    return SimpleNamespace(value=value)


def _tween(mesh, weight=0.5, frame=None):
    return SimpleNamespace(mesh=mesh, weight=weight, target_frame=frame)


def _panel(tk=None, has_setup=True):
    """A Slots instance over a mock ui and a mock toolkit (or *tk*, handed over
    before the panel is built, as ``Slots.tk`` is); the mock toolkit's animator
    is bound to ``base`` -> ``target`` unless *has_setup* is False."""
    sb = mock.MagicMock()
    if tk is not None:
        sb.tk = tk
    else:
        cls = sb.tk.BlendshapeAnimator
        cls.TWEEN_GROUP = "_morphInbetweens_GRP"
        cls.selected_base.return_value = None
        engine = cls.return_value
        engine.has_setup.return_value = has_setup
        engine.base_mesh, engine.target_mesh, engine.blendshape = (
            "base",
            "target",
            "morph_BS",
        )
        # a setup loaded with from_existing is the same kind of engine
        for animator in (engine, cls.from_existing.return_value):
            animator.tween_topology.return_value = (None, [])
            animator.apply_tweens.return_value = []
            animator.results, animator.unapplied = [], []
            animator.target_differs, animator.left_in_view = False, []
            animator.strays, animator.guesses, animator.kept = [], [], []
            animator.displaced, animator.unclaimed, animator.remarks = [], [], []
            animator.guessed.side_effect = lambda tweens: [False for _t in tweens]
            animator.flaw = None
            animator.frame_range.return_value = (1, 100)
            animator.worked_on.return_value = []
    return BlendshapeAnimatorSlots(sb), sb


def _option_box(**values):
    """A button whose option-box menu holds *values* (``count`` -> value,
    the line edits -> text, the check boxes -> state)."""
    widget = mock.MagicMock()
    menu = widget.option_box.menu
    for name, value in values.items():
        child = getattr(menu, name)
        child.value.return_value = value
        child.text.return_value = value
        child.isChecked.return_value = value
    return widget


class _PanelCase(unittest.TestCase):
    def setUp(self):
        migrated = Slots._legacy_repeat_last_migrated
        Slots._legacy_repeat_last_migrated = True  # no migration under test
        self.addCleanup(setattr, Slots, "_legacy_repeat_last_migrated", migrated)

    @staticmethod
    def status(sb):
        """The last footer message and its level."""
        call = sb.loaded_ui.blendshape_animator.footer.setText.call_args
        return call.args[0], call.kwargs.get("level", "info")


class TestBlendshapeSetup(_PanelCase):
    def test_the_panel_holds_one_host_animator(self):
        slots, sb = _panel()
        sb.tk.BlendshapeAnimator.assert_called_once_with()
        self.assertIs(slots.animator, sb.tk.BlendshapeAnimator.return_value)

    def test_the_first_bind_waits_for_the_window(self):
        """The selection is read when the window is ready, never while the
        panel loads (a load without a scene, as Blender's handler test does)."""
        slots, sb = _panel()
        sb.loaded_ui.blendshape_animator.run_when_ready.assert_called_once_with(
            slots._on_first_show
        )
        sb.tk.BlendshapeAnimator.selected_base.assert_not_called()

    def test_first_show_follows_the_selection(self):
        slots, sb = _panel(has_setup=False)
        slots._on_first_show()
        mgr = sb.tk.ScriptJobManager.instance.return_value
        self.assertEqual(
            mgr.subscribe.call_args_list,
            [
                mock.call("SelectionChanged", slots._on_selection_changed, owner=slots),
                mock.call("Undo", slots._on_undo, owner=slots),
                mock.call("Redo", slots._on_undo, owner=slots),
            ],
        )
        mgr.connect_cleanup.assert_called_once_with(
            sb.loaded_ui.blendshape_animator, owner=slots
        )
        self.assertIn("Ready.", self.status(sb)[0])

    def test_the_gated_groups_follow_the_setup(self):
        for bound in (True, False):
            with self.subTest(bound=bound):
                slots, sb = _panel(has_setup=bound)
                slots._update_setup_active()
                ui = sb.loaded_ui.blendshape_animator
                for group in ("edit_group", "diagnostics_group", "export_group"):
                    getattr(ui, group).setEnabled.assert_called_once_with(bound)

    def test_a_selected_base_loads_its_setup_once(self):
        slots, sb = _panel()
        cls = sb.tk.BlendshapeAnimator
        self.assertFalse(slots._try_bind_from_selection())  # nothing selected

        cls.selected_base.return_value = "base"  # the setup already bound
        self.assertFalse(slots._try_bind_from_selection())
        cls.from_existing.assert_not_called()

        cls.selected_base.return_value = "other"
        self.assertTrue(slots._try_bind_from_selection())
        cls.from_existing.assert_called_once_with("other")
        self.assertIs(slots.animator, cls.from_existing.return_value)

    def test_a_load_says_how_many_tweens_to_look_at(self):
        """An older file's: the list has none of those that are of no morph. And whether the
        morph itself plays wrong, which keeps every one of them out."""
        for strays, guesses, flaw, told, *remarks in (
            ([], [], None, None),
            (["a", "b"], [], None, "2 tween(s) of no morph"),
            ([], ["c"], None, "1 tween(s) taken by a guess"),
            (["a"], ["b", "c"], None, "1 tween(s) of no morph, 2 tween(s) taken by a guess"),
            ([], [], "it plays wrong", "other: its morph plays wrong (see the log)"),
            (["a"], [], "it plays wrong", "its morph plays wrong, 1 tween(s) of no morph"),
            (["a"], [], None, "other: 1 remark(s) on its morph, 1 tween(s) of no morph", "no driver"),
        ):
            for how in ("first shown", "base selected", "loaded"):
                with self.subTest(told=told, how=how):
                    slots, sb = _panel(has_setup=False)
                    cls = sb.tk.BlendshapeAnimator
                    loaded = cls.from_existing.return_value
                    loaded.base_mesh, loaded.strays, loaded.guesses = "other", strays, guesses
                    loaded.flaw, loaded.remarks = flaw, remarks
                    cls.selected_base.return_value = "other"
                    {
                        "first shown": slots._on_first_show,
                        "base selected": slots._on_selection_changed,
                        "loaded": slots._action_from_existing,
                    }[how]()
                    said, level = self.status(sb)
                    self.assertTrue(said.startswith("Loaded existing setup on other"), said)
                    self.assertEqual(level == "warning", bool(told))
                    self.assertEqual("see the log" in said, bool(told))
                    self.assertIn(told or "", said)

    def test_a_failed_load_keeps_the_bound_setup(self):
        slots, sb = _panel()
        bound = slots.animator
        sb.tk.BlendshapeAnimator.selected_base.return_value = "other"
        sb.tk.BlendshapeAnimator.from_existing.return_value = None
        self.assertFalse(slots._try_bind_from_selection())
        self.assertIs(slots.animator, bound)

    def test_a_tree_click_does_not_rebind_the_panel(self):
        """Selecting a row selects its tween mesh, which fires the selection
        sync: it must not rebind to the tween (a target, not a base)."""
        slots, sb = _panel()
        seen = []
        sb.tk.BlendshapeAnimator.select_tweens.side_effect = lambda tweens: (
            seen.append(slots._syncing_selection),
            slots._on_selection_changed(),
        )
        tree = sb.loaded_ui.blendshape_animator.tree000
        row = mock.MagicMock()
        row.data.return_value = _tween("tween_w500")
        tree.selectedItems.return_value = [row]
        slots._on_tree_selection_changed()
        self.assertEqual(seen, [True])
        sb.tk.BlendshapeAnimator.selected_base.assert_not_called()
        self.assertFalse(slots._syncing_selection)

    def test_create_setup_reads_the_page(self):
        slots, sb = _panel()
        ui = sb.loaded_ui.blendshape_animator
        ui.s000.value.return_value = 1
        ui.s001.value.return_value = 40
        ui.le000.text.return_value = ""
        slots.animator.create.return_value = True
        slots.b000(None)
        slots.animator.create.assert_called_once_with(
            start_frame=1, end_frame=40, name="morph", test_setup=False
        )
        self.assertEqual(self.status(sb), ("Setup created: base -> target", "success"))

    def test_a_create_says_what_of_the_target_the_morph_has_not(self):
        """Created again after the target was sculpted on, it keeps the shape it had."""
        slots, sb = _panel()
        slots.animator.create.return_value = True
        slots.animator.target_differs = True
        slots.b000(None)
        said, level = self.status(sb)
        self.assertEqual(level, "warning")
        self.assertIn("base -> target", said)
        self.assertIn("does not hold the shape target has now", said)

    def test_an_undo_reads_the_scene_again(self):
        """What an undo took back is no longer applied, and its rows' meshes are others."""
        slots, sb = _panel()
        slots._row_status["a"] = "applied"
        ui = sb.loaded_ui.blendshape_animator
        slots.animator.has_setup.return_value = False
        slots._on_undo()
        self.assertEqual(slots._row_status, {})
        ui.tree000.clear.assert_called_once_with()
        ui.export_group.setEnabled.assert_called_once_with(False)

    def test_an_undo_writes_again_what_tells_the_tweens(self):
        """Before the rows are read: a load is no undo step of its own in Blender, so an
        undo takes back what it wrote."""
        slots, _ = _panel()
        asked = slots.animator
        asked.mock_calls.clear()
        slots._on_undo()
        names = [call[0] for call in asked.mock_calls]
        self.assertLess(names.index("relink"), names.index("tween_topology"))

    def test_a_tween_sculpted_again_is_pending(self):
        """The morph has its shape no more; asked only of a row shown as applied whose mesh
        is or was selected, and the rows are read again only where one is stale."""
        slots, sb = _panel()
        tree = sb.loaded_ui.blendshape_animator.tree000
        a, b, c = (_tween(name) for name in "abc")
        slots.animator.tween_topology.return_value = (8, [(a, 8), (b, 8), (c, 8)])
        slots.animator.in_morph.side_effect = lambda tweens: [t is not b for t in tweens]
        asked, worked_on = slots.animator.in_morph, slots.animator.worked_on
        worked_on.return_value = ["a", "b", "c"]
        slots._on_selection_changed()
        slots.animator.tween_topology.assert_not_called()

        slots._row_status = {"a": "applied", "b": "applied", "c": "error"}
        worked_on.return_value = []  # they were until now
        slots._on_selection_changed()
        asked.assert_called_once_with([a, b])
        self.assertEqual(slots._row_status, {"a": "applied", "c": "error"})
        rows = [call.args[0] for call in tree.addTopLevelItem.call_args_list]
        self.assertEqual(
            [row.text(COL_STATUS) for row in rows], ["Applied", "Pending", "Error"]
        )
        tree.clear.reset_mock()
        asked.reset_mock()
        slots._row_status["b"] = "applied"
        slots._on_selection_changed()  # nor was one since: none is read
        slots._refresh_tree()
        asked.assert_not_called()
        self.assertEqual(slots._row_status["b"], "applied")

        worked_on.return_value = ["b"]
        slots._refresh_tree()
        asked.assert_called_once_with([b])
        self.assertEqual(slots._row_status, {"a": "applied", "c": "error"})

    def test_a_row_clicked_away_from_is_still_asked_for(self):
        """The panel's own click selects another mesh: the one until now was sculpted."""
        slots, _sb = _panel()
        a, b = (_tween(name) for name in "ab")
        slots.animator.tween_topology.return_value = (8, [(a, 8), (b, 8)])
        slots.animator.in_morph.side_effect = lambda tweens: [t is not a for t in tweens]
        slots._row_status = {"a": "applied", "b": "applied"}
        slots.animator.worked_on.return_value = ["a"]
        slots._syncing_selection = True
        slots._on_selection_changed()
        slots.animator.worked_on.return_value = ["b"]
        slots._on_selection_changed()
        slots._syncing_selection = False
        slots.animator.in_morph.assert_not_called()
        slots.animator.worked_on.return_value = []
        slots._on_selection_changed()
        self.assertEqual(slots._row_status, {"b": "applied"})

    def test_the_base_worked_on_asks_for_every_applied_row(self):
        """A corrective may have been muted there, or the morph's own key sculpted."""
        for before, after in ((["base"], []), ([], ["base"]), (["base"], ["mine"])):
            with self.subTest(before=before, after=after):
                slots, _sb = _panel()
                a, b = (_tween(name) for name in "ab")
                slots.animator.tween_topology.return_value = (8, [(a, 8), (b, 8)])
                slots.animator.worked_on.return_value = before
                slots._on_selection_changed()
                slots._row_status = {"a": "applied", "b": "applied"}
                slots.animator.in_morph.side_effect = lambda tweens: [t is a for t in tweens]
                slots.animator.worked_on.return_value = after
                slots._on_selection_changed()
                self.assertEqual(slots._row_status, {"a": "applied"})
                slots.animator.in_morph.reset_mock()
                slots.animator.worked_on.return_value = ["mine"]
                slots._on_selection_changed()
                slots.animator.in_morph.reset_mock()
                slots._on_selection_changed()  # what is no part of the setup
                slots.animator.in_morph.assert_not_called()

    def test_a_setup_that_is_bound_has_every_applied_row_asked_for(self):
        """Its tweens may have been sculpted while another was."""
        for how in ("selected", "loaded", "created", "recovered"):
            with self.subTest(how=how):
                slots, sb = _panel()
                cls = sb.tk.BlendshapeAnimator
                other = cls.from_existing.return_value
                cls.recover_setup.return_value = other
                a, b = (_tween(name) for name in "ab")
                for animator in (slots.animator, other):
                    animator.tween_topology.return_value = (8, [(a, 8), (b, 8)])
                    animator.in_morph.side_effect = lambda tweens: [t is a for t in tweens]
                slots._row_status = {"a": "applied", "b": "applied"}
                if how == "selected":
                    cls.selected_base.return_value = "other"
                    slots._on_selection_changed()
                else:
                    {
                        "loaded": slots._action_from_existing,
                        "created": lambda: slots.b000(None),
                        "recovered": slots._action_recover_setup,
                    }[how]()
                self.assertEqual(slots._row_status, {"a": "applied"})

    def test_the_trees_refresh_asks_for_every_applied_row(self):
        """What a person did to the morph itself (muted it, say) shows by no selection."""
        slots, sb = _panel()
        a, b = (_tween(name) for name in "ab")
        slots.animator.tween_topology.return_value = (8, [(a, 8), (b, 8)])
        slots.animator.in_morph.side_effect = lambda tweens: [False] * len(tweens)
        slots._row_status = {"a": "applied", "b": "applied"}
        actions = sb.loaded_ui.blendshape_animator.tree000.header_actions
        (refresh,) = [
            call.kwargs["callback"]
            for call in actions.add.call_args_list
            if call.args[0] == "refresh"
        ]
        refresh()
        self.assertEqual(slots._row_status, {})

    def test_load_from_existing_replaces_the_animator(self):
        slots, sb = _panel()
        loaded = sb.tk.BlendshapeAnimator.from_existing.return_value
        slots._action_from_existing()
        sb.tk.BlendshapeAnimator.from_existing.assert_called_once_with()
        self.assertIs(slots.animator, loaded)

    def test_recover_setup_is_offered_only_where_the_host_has_it(self):
        slots, sb = _panel()
        for host_has_it in (True, False):
            with self.subTest(host_has_it=host_has_it):
                if not host_has_it:
                    del (
                        sb.tk.BlendshapeAnimator.recover_setup
                    )  # Blender: no node to rebuild
                widget = mock.MagicMock()
                slots.b000_init(widget)
                names = [
                    c.kwargs["setObjectName"]
                    for c in widget.option_box.menu.add.call_args_list
                ]
                expected = ["btn_from_existing"] + (
                    ["btn_recover_setup"] if host_has_it else []
                )
                self.assertEqual(names, expected)


class TestBlendshapeEdit(_PanelCase):
    def test_the_tween_group_default_is_the_hosts(self):
        slots, sb = _panel()
        widget = mock.MagicMock()
        slots.b001_init(widget)
        group = next(
            c
            for c in widget.option_box.menu.add.call_args_list
            if c.kwargs.get("setObjectName") == "group_name"
        )
        self.assertEqual(group.kwargs["setText"], "_morphInbetweens_GRP")

    def test_weights_from_the_csv_field(self):
        slots, sb = _panel()
        ui = sb.loaded_ui.blendshape_animator
        ui.cmb000.currentText.return_value = "Weight-based"
        ui.le001.text.return_value = "0.25, 0.5"
        slots.animator.edit_weight_based.return_value = [_tween("a"), _tween("b")]
        slots.b001(_option_box(group_name="", name_prefix="morph_ib", count=5))
        slots.animator.edit_weight_based.assert_called_once_with(
            weights=[0.25, 0.5], count=3, group_name=None, name_prefix="morph_ib"
        )
        self.assertEqual(
            self.status(sb), ("Added 2/2 weight-based tween(s).", "success")
        )

    def test_an_empty_csv_takes_the_count(self):
        slots, sb = _panel()
        ui = sb.loaded_ui.blendshape_animator
        ui.cmb000.currentText.return_value = "Weight-based"
        ui.le001.text.return_value = ""
        slots.animator.edit_weight_based.return_value = []
        slots.b001(_option_box(group_name="grp", name_prefix="", count=5))
        slots.animator.edit_weight_based.assert_called_once_with(
            weights=None, count=5, group_name="grp", name_prefix=None
        )
        self.assertEqual(self.status(sb)[1], "error")

    def test_an_invalid_csv_warns_and_adds_nothing(self):
        slots, sb = _panel()
        ui = sb.loaded_ui.blendshape_animator
        ui.cmb000.currentText.return_value = "Weight-based"
        ui.le001.text.return_value = "0.25, half"
        slots.b001(_option_box())
        slots.animator.edit_weight_based.assert_not_called()
        self.assertEqual(self.status(sb)[1], "warning")

    def test_a_frame_based_tween(self):
        slots, sb = _panel()
        ui = sb.loaded_ui.blendshape_animator
        ui.cmb000.currentText.return_value = "Frame-based"
        ui.s003.value.return_value = 12
        slots.animator.edit_frame_based.return_value = [_tween("f", frame=12)]
        slots.b001(_option_box(group_name="", name_prefix=""))
        slots.animator.edit_frame_based.assert_called_once_with(
            target_frame=12, group_name=None, name_prefix=None
        )
        self.assertEqual(self.status(sb)[0], "Added frame-based tween at frame 12")

    def test_every_operation_needs_a_setup(self):
        slots, sb = _panel(has_setup=False)
        for name in ("b001", "b003", "b004", "b005", "b006", "b007", "b008"):
            with self.subTest(button=name):
                getattr(slots, name)(_option_box())
                self.assertEqual(
                    self.status(sb),
                    ("Setup not complete: Create or Load first.", "warning"),
                )
        for method in (
            "edit_weight_based",
            "edit_frame_based",
            "diagnose_topology_issues",
            "cleanup_topology_mismatches",
            "recover_animation",
            "apply_tweens",
            "remove_target_for_export",
            "finalize_for_export",
        ):
            getattr(slots.animator, method).assert_not_called()


class TestBlendshapeExport(_PanelCase):
    #: Two tweens the morph has not the shape of, as the engine tells them.
    LEFT = [
        (_tween("b"), _status("skipped_duplicate")),
        (_tween("c"), _status("error")),
    ]

    def test_a_finalize_that_is_not_whole_names_what_stays(self):
        slots, sb = _panel()
        flags = _option_box()
        slots.animator.finalize_for_export.return_value = True
        slots.b008(flags)
        self.assertEqual(self.status(sb), ("Finalized for export.", "success"))

        slots.animator.finalize_for_export.return_value = False
        slots.animator.results = [(_tween(None), _status("applied")), *self.LEFT]
        slots.animator.unapplied = self.LEFT
        slots.b008(flags)
        said, level = self.status(sb)
        self.assertEqual(level, "warning")
        self.assertIn("not whole", said)
        self.assertIn("b, c", said)
        self.assertEqual(slots._row_status, {"b": "skipped_duplicate", "c": "error"})

        slots.animator.results = slots.animator.unapplied = []
        slots.animator.target_differs = True  # sculpted since the morph was made of it
        slots.b008(flags)
        said, level = self.status(sb)
        self.assertEqual(level, "warning")
        self.assertIn("not whole", said)
        self.assertIn("kept: target", said)
        self.assertNotIn("delete", said.lower())  # it may be the only copy: the log says

        slots.animator.target_differs = False
        slots.b008(flags)
        self.assertEqual(self.status(sb)[1], "error")

    def test_a_finalize_names_what_it_could_not_put_away(self):
        """It is in the morph, so the export is whole, but the mesh is in the way."""
        slots, sb = _panel()
        slots.animator.finalize_for_export.return_value = True
        slots.animator.left_in_view = ["a"]
        slots.b008(_option_box())
        said, level = self.status(sb)
        self.assertEqual(level, "warning")
        self.assertIn("Finalized for export. Still in view: a", said)
        slots.b004(_option_box())  # the finalize's, not a cleanup's
        self.assertEqual(self.status(sb), ("Cleanup complete.", "success"))

    def test_a_finalize_names_the_target_of_nobody_knows_which_morph(self):
        slots, sb = _panel()
        slots.animator.finalize_for_export.return_value = True
        slots.animator.unclaimed = ["smile"]
        slots.b008(_option_box())
        self.assertEqual(
            self.status(sb),
            ("Finalized for export. Target of an unknown morph: smile. See the log.", "warning"),
        )

    def test_a_finalize_names_the_meshes_it_kept(self):
        """Their morph was a guess: the person says when they can go."""
        slots, sb = _panel()
        slots.animator.finalize_for_export.return_value = True
        slots.animator.kept = ["a", "b"]
        slots.b008(_option_box())
        said, level = self.status(sb)
        self.assertEqual(level, "warning")
        self.assertEqual(said, "Finalized for export. Kept, hidden: a, b. See the log.")
        slots.b004(_option_box())  # the finalize's, not a cleanup's
        self.assertEqual(self.status(sb), ("Cleanup complete.", "success"))

    def test_every_edit_counts_the_shapes_it_replaced(self):
        """Each is kept as a mesh on no object, which only the log names."""
        slots, sb = _panel()
        applied = slots.animator.apply_tweens.return_value = [(_tween("a"), _status("applied"))]
        slots.animator.finalize_for_export.return_value = True
        slots.animator.displaced = ["morph_tween_w500_before", "morph_tween_w750_before"]
        kept = "Replaced 2 shape(s), each kept as a mesh. See the log."
        for act, done in (
            (slots.b008, "Finalized for export."),
            (slots.b004, "Cleanup complete."),
            (slots.b006, f"Applied {len(applied)}/1, skipped 0, errors 0."),
        ):
            act(_option_box())
            self.assertEqual(self.status(sb), (f"{done} {kept}", "warning"))
        slots.animator.displaced = []
        slots.b006(_option_box())
        self.assertEqual(self.status(sb), ("Applied 1/1, skipped 0, errors 0", "success"))

    def test_every_edit_points_to_what_the_log_says_of_the_morph(self):
        """That an in-between is left out of it, or is driven anew: with no tween too."""
        slots, sb = _panel()
        slots.animator.finalize_for_export.return_value = True
        slots.animator.remarks = ["'morph_tween_w500' is left as it is"]
        came = [(_tween("a"), _status("applied"))]
        for act, results, done in (
            (slots.b008, [], "Finalized for export."),
            (slots.b006, came, "Applied 1/1, skipped 0, errors 0."),
            (slots.b006, [], "No tweens to apply."),
        ):
            slots.animator.apply_tweens.return_value = results
            act(_option_box())
            self.assertEqual(self.status(sb), (f"{done} See the log.", "warning"))

    def test_every_row_shows_what_came_of_it(self):
        """One that was in error and is applied now is, after a cleanup or a recover too."""
        slots, sb = _panel()
        came = [(_tween("a"), _status("applied")), *self.LEFT]
        recovered = sb.tk.BlendshapeAnimator.recover_setup.return_value
        recovered.tween_topology.return_value = (None, [])
        recovered.target_differs = False
        for animator in (slots.animator, recovered):
            animator.in_morph.side_effect = lambda tweens: [True] * len(tweens)
        for act in (
            lambda: slots.b004(_option_box()),
            slots._action_recover_setup,
            lambda: slots.b008(_option_box()),
        ):
            slots._row_status = {"a": "error"}
            for animator in (slots.animator, recovered):
                animator.results, animator.unapplied = came, self.LEFT
            act()
            self.assertEqual(
                slots._row_status,
                {"a": "applied", "b": "skipped_duplicate", "c": "error"},
            )

    def _delete(self, slots, sb, tweens):
        """The row menu's last action, on *tweens*."""
        rows = [mock.MagicMock() for _tween in tweens]
        for row, tween in zip(rows, tweens):
            row.data.return_value = tween
        tree = sb.loaded_ui.blendshape_animator.tree000
        tree.selectedItems.return_value = rows
        slots.animator.delete_tweens.side_effect = lambda ts: [t.mesh for t in ts]
        with mock.patch(
            "tentacle.slots.tools.blendshape_animator.QtWidgets.QMenu"
        ) as menu_class:
            menu = menu_class.return_value
            actions = []
            menu.addAction.side_effect = lambda _text: (
                actions.append(mock.MagicMock()),
                actions[-1],
            )[1]
            menu.exec_.side_effect = lambda _pos: actions[-1]
            slots._show_tree_context_menu(mock.MagicMock())

    def test_delete_asks_for_a_tween_whose_shape_the_morph_has_not(self):
        """Read then, whatever its row says: deleting it loses what was sculpted."""
        a, b = (_tween(name) for name in "ab")
        for answer in (False, True):
            with self.subTest(answer=answer):
                slots, sb = _panel()
                slots._row_status = {"a": "applied", "b": "applied"}
                slots.animator.in_morph.side_effect = lambda ts: [t is a for t in ts]
                sb.confirm.return_value = answer
                self._delete(slots, sb, [a, b])
                question = sb.confirm.call_args.args[0]
                self.assertIn("the shape of b:", question)
                self.assertEqual(sb.confirm.call_args.kwargs["default"], "Cancel")
                if answer:
                    slots.animator.delete_tweens.assert_called_once_with([a, b])
                    self.assertEqual(slots._row_status, {})
                else:
                    slots.animator.delete_tweens.assert_not_called()
                    self.assertEqual(slots._row_status, {"a": "applied"})

    def test_delete_asks_for_a_tween_that_is_the_morphs_by_a_guess(self):
        """This morph has its shape, but it may be another's, which has it not."""
        a, b, c = (_tween(name) for name in "abc")
        for answer in (False, True):
            with self.subTest(answer=answer):
                slots, sb = _panel()
                slots.animator.in_morph.side_effect = lambda ts: [t is not c for t in ts]
                slots.animator.guessed.side_effect = lambda ts: [t is not a for t in ts]
                sb.confirm.return_value = answer
                self._delete(slots, sb, [a, b, c])
                question = sb.confirm.call_args.args[0]
                self.assertIn("the shape of c:", question)
                self.assertIn("the morph of b is a guess", question)
                self.assertEqual(slots.animator.delete_tweens.call_count, int(answer))

    def test_delete_asks_nothing_where_the_morph_has_the_shape(self):
        slots, sb = _panel()
        a = _tween("a")
        slots.animator.in_morph.side_effect = lambda ts: [True for _t in ts]
        self._delete(slots, sb, [a])
        slots.animator.in_morph.assert_called_once_with([a])
        sb.confirm.assert_not_called()
        slots.animator.delete_tweens.assert_called_once_with([a])

    def test_a_cleanup_and_a_recover_name_what_stays(self):
        slots, sb = _panel()
        slots.b004(_option_box())
        self.assertEqual(self.status(sb), ("Cleanup complete.", "success"))
        slots.animator.results = slots.animator.unapplied = self.LEFT
        slots.b004(_option_box())
        self.assertEqual(self.status(sb)[1], "warning")
        self.assertIn("b, c", self.status(sb)[0])

        recovered = sb.tk.BlendshapeAnimator.recover_setup.return_value
        recovered.base_mesh, recovered.target_differs = "base", False
        recovered.results = recovered.unapplied = recovered.remarks = []
        recovered.tween_topology.return_value = (None, [])
        slots._action_recover_setup()
        self.assertEqual(self.status(sb), ("Recovered setup on base.", "success"))
        recovered.results = recovered.unapplied = self.LEFT
        slots._action_recover_setup()
        self.assertEqual(self.status(sb)[1], "warning")
        self.assertIn("b, c", self.status(sb)[0])

    def test_many_that_stay_are_counted_not_all_named(self):
        slots, sb = _panel()
        slots.animator.unapplied = [(_tween(f"t{i}"), _status("error")) for i in range(9)]
        slots.animator.results = slots.animator.unapplied
        slots.b004(_option_box())
        self.assertIn("t0, t1, t2 and 6 more", self.status(sb)[0])

    def test_a_mismatched_tween_is_not_deleted_by_default(self):
        slots, _ = _panel()
        widget = mock.MagicMock()
        slots.b004_init(widget)
        checked = {
            c.kwargs["setObjectName"]: c.kwargs["setChecked"]
            for c in widget.option_box.menu.add.call_args_list
        }
        self.assertEqual(
            checked, {"apply_valid_only": True, "delete_mismatched": False}
        )

    def test_a_target_that_stays_is_said(self):
        slots, sb = _panel()
        slots.animator.remove_target_for_export.return_value = False
        slots.b007(None)
        said, level = self.status(sb)
        self.assertEqual(level, "warning")
        self.assertIn("target stays: see the log", said)
        slots.animator.target_differs = True
        slots.b007(None)
        said, level = self.status(sb)
        self.assertEqual(level, "warning")
        self.assertIn("target stays: the morph does not play the shape it has now", said)
        self.assertNotIn("delete", said.lower())

    def test_a_recovered_range_is_said_as_sure_as_it_is(self):
        """The morph's own keys, a range the tweens give back whole or nearly, and the
        default one, which is none that was lost."""
        for kept, remembered, words, level in (
            ((5, 25), None, "still has its keys (5 to 25)", "info"),
            (None, (5, 25, 0), "recovered: 5 to 25", "success"),
            (None, (5517, 5767, 90), "up to 90 frame(s) off", "warning"),
            (None, None, "default range, 1 to 100", "warning"),
        ):
            with self.subTest(kept=kept, remembered=remembered):
                slots, sb = _panel()
                after = kept or (remembered or (1, 100))[:2]
                slots.animator.frame_range.side_effect = [kept, after]
                slots.animator.remembered_range.return_value = remembered
                slots.animator.recover_animation.return_value = True
                slots.b005(None)
                said, said_level = self.status(sb)
                self.assertIn(words, said)
                self.assertEqual(said_level, level)
                self.assertEqual("recovered" in said.lower(), bool(remembered))
                slots.animator.recover_animation.assert_called_once_with()

    def test_a_recovery_that_fails_is_an_error(self):
        slots, sb = _panel()
        slots.animator.frame_range.return_value = None
        slots.animator.remembered_range.return_value = None
        slots.animator.recover_animation.return_value = False
        slots.b005(None)
        self.assertEqual(self.status(sb)[1], "error")

    def test_apply_all_reports_each_status(self):
        slots, sb = _panel()
        slots.animator.apply_tweens.return_value = slots.animator.results = [
            (_tween("a"), _status("applied")),
            *self.LEFT,
        ]
        slots.animator.unapplied = self.LEFT
        slots.b006(_option_box(skip_duplicates=False, validate_topology=True))
        slots.animator.apply_tweens.assert_called_once_with(
            None, skip_duplicates=False, validate_topology=True
        )
        self.assertEqual(
            self.status(sb),
            (
                "Applied 1/3, skipped 1, errors 1. Not in the morph: b, c. See the log.",
                "warning",
            ),
        )
        self.assertEqual(
            slots._row_status, {"a": "applied", "b": "skipped_duplicate", "c": "error"}
        )

    def test_apply_all_says_that_the_morph_itself_is_why_nothing_was(self):
        slots, sb = _panel()
        slots.animator.apply_tweens.return_value = slots.animator.results = self.LEFT
        slots.animator.unapplied, slots.animator.flaw = self.LEFT, "it plays wrong"
        slots.b006(_option_box(skip_duplicates=False, validate_topology=True))
        self.assertEqual(
            self.status(sb),
            ("Nothing applied: the morph itself plays wrong. See the log.", "error"),
        )
        self.assertEqual(slots._row_status["c"], "error")

    def test_cleanup_and_finalize_take_the_option_box_flags(self):
        slots, _ = _panel()
        slots.b004(_option_box(delete_mismatched=False, apply_valid_only=True))
        slots.animator.cleanup_topology_mismatches.assert_called_once_with(
            delete_mismatched=False, apply_valid_only=True
        )
        slots.b008(
            _option_box(
                cleanup_scene=True,
                delete_construction_history=False,
                hide_target_mesh=True,
                delete_inbetween_meshes=False,
            )
        )
        slots.animator.finalize_for_export.assert_called_once_with(
            cleanup_scene=True,
            delete_construction_history=False,
            hide_target_mesh=True,
            delete_inbetween_meshes=False,
        )


class TestBlendshapeTree(_PanelCase):
    def _rows(self, slots, sb, rows, base_count=8):
        slots.animator.tween_topology.return_value = (base_count, rows)
        tree = sb.loaded_ui.blendshape_animator.tree000
        tree.reset_mock()
        slots._refresh_tree()
        return [c.args[0] for c in tree.addTopLevelItem.call_args_list]

    def test_each_tween_shows_its_topology_and_status(self):
        slots, sb = _panel()
        slots._row_status["c"] = "error"
        items = self._rows(
            slots,
            sb,
            [
                (_tween("a", 0.25), 8),
                (_tween("b", 0.5, 12), 6),
                (_tween("c", 0.75), None),
            ],
        )
        self.assertEqual(
            [(i.text(0), i.text(1), i.text(2)) for i in items],
            [("a", "0.250", ""), ("b", "0.500", "12"), ("c", "0.750", "")],
        )
        self.assertEqual(
            [i.text(COL_TOPOLOGY) for i in items],
            ["Match", "Mismatch (6 vs 8)", "Unknown"],
        )
        self.assertEqual(
            [i.text(COL_STATUS) for i in items], ["Pending", "Pending", "Error"]
        )

    def test_the_filter_shows_only_mismatches(self):
        slots, sb = _panel()
        slots._show_only_mismatches = True
        items = self._rows(slots, sb, [(_tween("a"), 8), (_tween("b"), 6)])
        self.assertEqual([i.text(0) for i in items], ["b"])

    def test_the_tooltip_counts_the_mismatches(self):
        slots, _ = _panel()
        slots.animator.tween_topology.return_value = (
            8,
            [(_tween("a"), 8), (_tween("b"), 6), (_tween("c"), None)],
        )
        self.assertEqual(
            slots._tree_tooltip_provider(), "3 tween(s), 2 topology mismatch(es)"
        )


class TestBlendshapeStatusFooter(unittest.TestCase):
    """``_set_status`` calls uitk Footer's real API (``setText``) with a valid
    level, and never swallows a wrong-API AttributeError (both libraries'
    panels once called a nonexistent ``footer.set_status`` and downgraded the
    error to a log line, so no status message ever reached the panel)."""

    class _RecordingFooter:
        def __init__(self):
            self.calls = []

        def setText(self, text, level=None):
            self.calls.append((text, level))

    @staticmethod
    def _host(footer):
        return types.SimpleNamespace(
            ui=types.SimpleNamespace(footer=footer),
            animator=types.SimpleNamespace(logger=mock.MagicMock()),
        )

    def test_set_status_calls_settext_with_a_valid_level(self):
        from uitk.widgets.footer import Footer

        host = self._host(self._RecordingFooter())
        BlendshapeAnimatorSlots._set_status(host, "hello")
        self.assertEqual(len(host.ui.footer.calls), 1)
        text, level = host.ui.footer.calls[0]
        self.assertEqual(text, "hello")
        self.assertIn(level, Footer.LEVEL_COLORS)

    def test_set_status_forwards_the_level(self):
        host = self._host(self._RecordingFooter())
        BlendshapeAnimatorSlots._set_status(host, "boom", level="error")
        self.assertEqual(host.ui.footer.calls, [("boom", "error")])

    def test_a_wrong_api_attributeerror_is_not_swallowed(self):
        class _NoSetText:
            pass

        with self.assertRaises(AttributeError):
            BlendshapeAnimatorSlots._set_status(self._host(_NoSetText()), "lost")

    def test_a_deleted_footer_falls_back_to_the_log(self):
        class _Dead:
            def setText(self, text, level=None):
                raise RuntimeError("Internal C++ object already deleted.")

        host = self._host(_Dead())
        BlendshapeAnimatorSlots._set_status(host, "teardown")
        host.animator.logger.info.assert_called_once_with("teardown")

    def test_call_site_levels_are_footer_vocabulary(self):
        from uitk.widgets.footer import Footer

        from tentacle.slots.tools import blendshape_animator

        levels = set(
            re.findall(r'level="(\w+)"', inspect.getsource(blendshape_animator))
        )
        self.assertTrue(levels, "no levelled call sites found")
        self.assertTrue(
            levels.issubset(set(Footer.LEVEL_COLORS)),
            f"unknown footer levels: {levels - set(Footer.LEVEL_COLORS)}",
        )
        self.assertNotIn("footer.set_status", inspect.getsource(blendshape_animator))


@unittest.skipUnless(MAYA_AVAILABLE, "drives the real mtk; runs in a fresh Maya")
class TestBlendshapeAnimatorPanelInMaya(_PanelCase):
    def setUp(self):
        super().setUp()
        self.cmds = maya_module("maya.cmds")
        self.cmds.file(new=True, force=True)
        self.mtk = maya_module("mayatk")

    def test_create_add_apply_and_rebind_from_the_selection(self):
        cmds = self.cmds
        base = cmds.polySphere(name="bpBase")[0]
        target = cmds.polySphere(name="bpTarget")[0]
        cmds.move(2, 0, 0, target)
        cmds.select(base, target)

        slots, sb = _panel(tk=self.mtk)
        ui = sb.loaded_ui.blendshape_animator
        ui.s000.value.return_value = 1
        ui.s001.value.return_value = 20
        ui.le000.text.return_value = ""
        slots.b000(None)
        self.assertTrue(slots.animator.has_setup(), self.status(sb))

        ui.cmb000.currentText.return_value = "Weight-based"
        ui.le001.text.return_value = "0.5"
        slots.b001(_option_box(group_name="", name_prefix=""))
        base_count, rows = slots.animator.tween_topology()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], base_count)

        slots.b006(_option_box(skip_duplicates=True, validate_topology=False))
        self.assertNotEqual(self.status(sb)[1], "error")

        # A fresh panel picks the setup up from the selected base mesh.
        cmds.select(base)
        fresh, _ = _panel(tk=self.mtk)
        self.assertTrue(fresh._try_bind_from_selection())
        self.assertEqual(fresh.animator.base_mesh, base)
        self.assertTrue(fresh.animator.has_setup())


if __name__ == "__main__":
    unittest.main()
