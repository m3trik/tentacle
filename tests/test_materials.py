#!/usr/bin/python
# coding=utf-8
"""Regression tests for tentacle.slots.materials, driving the real ``mtk`` in Maya.

The one Materials Slots class reaches its host only through ``self.tk``; here that is
mayatk, in a fresh Maya (``run_tests.py --in-maya``). The operations themselves are
tested in mayatk (``test_mat_utils.py`` TestNamedMaterialOperations) and blendertk; what
is pinned here is the panel's use of them in a real scene.

Remove Duplicate Materials (``b014``) once handed the finder's ``{kept: [duplicates]}``
to ``MatUtils.reassign_duplicate_materials`` as the materials to scan: the merge saw
only the kept ones, found nothing duplicated among them, and merged nothing.
"""
import os
import unittest
from types import SimpleNamespace
from unittest import mock

import pythontk as ptk

from _host import MAYA_AVAILABLE as _MAYA_AVAILABLE, maya_module
from tentacle.slots._slots import Slots
from tentacle.slots.materials import MaterialsSlots

cmds = maya_module("maya.cmds")
mtk = maya_module("mayatk")


class _MayaCase(unittest.TestCase):
    """The composed class over the real ``mtk``, with no panel window: the
    table's refills are skipped, the messages recorded."""

    def setUp(self):
        migrated = Slots._legacy_repeat_last_migrated
        Slots._legacy_repeat_last_migrated = True  # no migration under test
        self.addCleanup(setattr, Slots, "_legacy_repeat_last_migrated", migrated)
        cmds.file(new=True, force=True)
        self.sb = mock.MagicMock()
        self.sb.tk = mtk
        self.slots = MaterialsSlots(self.sb)
        self.slots.ui = SimpleNamespace()
        self.slots._refresh_material_lists = lambda *a, **k: None

    def tearDown(self):
        cmds.file(new=True, force=True)

    def message(self):
        return self.sb.message_box.call_args.args[0]


@unittest.skipUnless(_MAYA_AVAILABLE, "Requires maya.cmds")
class TestRemoveDuplicateMaterials(_MayaCase):
    """b014 merges every duplicate and reports what went; a baked pair needs no
    lightmap step after."""

    def setUp(self):
        super().setUp()
        store = ptk.TempArtifacts.scoped("tentacle_dup_mats")
        self.addCleanup(store.cleanup, force=True)
        tex = os.path.join(store.dir_path(), "Crate_BaseColor.png").replace("\\", "/")
        with open(tex, "wb") as fh:
            fh.write(b"crate")
        self.cubes = []
        for name in ("dupA", "dupB"):
            cube = cmds.polyCube(name=name)[0]
            mat = cmds.shadingNode("lambert", asShader=True, name=f"{name}_mat")
            node = cmds.shadingNode("file", asTexture=True, name=f"{name}_file")
            cmds.setAttr(f"{node}.fileTextureName", tex, type="string")
            cmds.connectAttr(f"{node}.outColor", f"{mat}.color")
            mtk.MatUtils.assign_mat(cube, mat)
            self.cubes.append(cube)

    def test_b014_merges_every_duplicate(self):
        self.slots.b014()
        mats = {str(m) for cube in self.cubes for m in mtk.MatUtils.get_mats(cube)}
        self.assertEqual(len(mats), 1, mats)
        self.assertEqual(
            len([m for m in ("dupA_mat", "dupB_mat") if cmds.objExists(m)]), 1
        )
        self.assertIn("Removed <hl>1</hl> duplicate material.", self.message())
        self.assertNotIn("lightmap", self.message().lower(), "nothing here is baked")

    def test_b014_on_a_baked_pair_asks_for_no_lightmap_step(self):
        """The Lightmap Baker groups a duplicate's atlas with the one it
        duplicates, so merging the pair splits nothing: no re-pack to ask for.
        Changed: 2026-10-22 (was a "re-bake to pack the pair" note)."""
        store = ptk.TempArtifacts.scoped("tentacle_dup_maps")
        self.addCleanup(store.cleanup, force=True)
        mapping = {}
        for cube in self.cubes:
            mtk.UvUtils.create_lightmap_uvs([cube], map_size=64, quiet=True)
            long = cmds.ls(cube, long=True)[0]
            mapping[long] = os.path.join(store.dir_path(), f"{cube}_Lightmap.exr")
            open(mapping[long], "wb").close()
        mtk.LightmapBaker(resolution=64).commit_lightmap(mapping)
        self.slots.b014()
        self.assertEqual(self.message(), "Removed <hl>1</hl> duplicate material.")
        self.assertEqual(mtk.LightmapBaker(resolution=64).stale_report().repack, {})

    def test_b014_reports_what_it_merged_not_what_it_found(self):
        """An original with no shading engine: the merge skips the pair, so
        nothing was removed and the report says so.
        Added: 2026-10-24 (it reported the finder's count: 1)."""
        for mat in ("dupA_mat", "dupB_mat"):
            cmds.delete(sorted(set(cmds.listConnections(mat, type="shadingEngine"))))
        self.slots.b014()
        self.assertTrue(cmds.objExists("dupA_mat") and cmds.objExists("dupB_mat"))
        self.assertEqual(self.message(), "Removed <hl>0</hl> duplicate materials.")


class _CrateScene(_MayaCase):
    """A scene of four materials: one fine, its duplicate, one unused, one
    missing its texture; nothing selected."""

    def setUp(self):
        super().setUp()
        store = ptk.TempArtifacts.scoped("tentacle_mat_table")
        self.addCleanup(store.cleanup, force=True)
        tex = os.path.join(store.dir_path(), "Crate_BaseColor.png").replace("\\", "/")
        with open(tex, "wb") as fh:
            fh.write(b"crate")
        gone = os.path.join(store.dir_path(), "gone", "Wood_BaseColor.png").replace("\\", "/")
        for name, path in (("crateA", tex), ("crateB", tex), ("wood", gone)):
            cube = cmds.polyCube(name=f"{name}_geo")[0]
            mat = cmds.shadingNode("lambert", asShader=True, name=f"{name}_mat")
            node = cmds.shadingNode("file", asTexture=True, name=f"{name}_file")
            cmds.setAttr(f"{node}.fileTextureName", path, type="string")
            cmds.connectAttr(f"{node}.outColor", f"{mat}.color")
            mtk.MatUtils.assign_mat(cube, mat)
        cmds.shadingNode("lambert", asShader=True, name="old_mat")
        cmds.select(clear=True)


@unittest.skipUnless(_MAYA_AVAILABLE, "Requires maya.cmds")
class TestTheMaterialTableInMaya(_CrateScene):
    """What the panel's material table reads and does in a real scene.
    Added: 2026-10-22"""

    def test_each_material_is_a_row(self):
        names = {row["name"] for row in self.slots._material_rows()}
        self.assertLessEqual({"crateA_mat", "crateB_mat", "wood_mat", "old_mat"}, names)

    def test_the_details_flag_what_needs_attention(self):
        names = ["crateA_mat", "crateB_mat", "wood_mat", "old_mat", "lambert1"]
        details = self.slots._material_details(names)
        issues = {name: (details[name]["issue"] or ("",))[0] for name in names}
        self.assertEqual(
            {k: v for k, v in issues.items() if v},
            {"crateB_mat": "duplicate", "wood_mat": "missing", "old_mat": "unused"},
            "a default material (lambert1) is never unused",
        )
        self.assertEqual(details["crateB_mat"]["issue"][2], "crateA_mat")
        self.assertIn("Wood_BaseColor.png", details["wood_mat"]["issue"][1])
        self.assertEqual(
            (details["crateA_mat"]["users"], details["crateA_mat"]["textures"]), (1, 1)
        )
        self.assertEqual(details["crateA_mat"]["type"], "lambert")

    def test_a_material_inside_an_assigned_layered_network_is_in_use(self):
        """A lambert feeding an assigned layeredShader is used (Maya's Delete
        Unused keeps it): flagged unused, its click deleted it and broke the
        network. Added: 2026-10-24 (only a directly connected shading engine
        counted)."""
        cube = cmds.polyCube(name="layered_geo")[0]
        layer = cmds.shadingNode("lambert", asShader=True, name="layer_mat")
        layered = cmds.shadingNode("layeredShader", asShader=True, name="layered_mat")
        cmds.connectAttr(f"{layer}.outColor", f"{layered}.inputs[0].color")
        mtk.MatUtils.assign_mat(cube, layered)
        details = self.slots._material_details(["layer_mat", "layered_mat", "old_mat"])
        self.assertIsNone(details["layer_mat"]["issue"])
        self.assertEqual(details["layer_mat"]["users"], 1)
        self.assertIsNone(details["layered_mat"]["issue"])
        self.assertEqual(details["old_mat"]["issue"][0], "unused", "still caught")

    def test_a_duplicates_status_merges_it_into_its_original(self):
        self.slots._merge_and_report({"crateB_mat": "crateA_mat"})
        self.assertFalse(cmds.objExists("crateB_mat"))
        self.assertEqual(
            [str(m) for m in mtk.MatUtils.get_mats("crateB_geo")], ["crateA_mat"]
        )

    def test_delete_is_one_undo(self):
        cmds.undoInfo(state=True)
        self.slots._delete_and_report(["old_mat", "wood_mat"])
        self.assertFalse(cmds.objExists("old_mat") or cmds.objExists("wood_mat"))
        cmds.undo()
        self.assertTrue(cmds.objExists("old_mat") and cmds.objExists("wood_mat"))

    def test_an_assign_is_one_undo(self):
        cmds.undoInfo(state=True)
        cmds.select("wood_geo")
        self.slots._assign_named("old_mat")
        self.assertEqual(mtk.MatUtils.get_mat_names(["wood_geo"]), ["old_mat"])
        self.assertEqual(self.slots._current_mat(), "old_mat")
        cmds.undo()
        self.assertEqual(mtk.MatUtils.get_mat_names(["wood_geo"]), ["wood_mat"])

    def test_assigning_a_material_gone_meanwhile_makes_none(self):
        cmds.select("wood_geo")
        self.slots._assign_named("gone_mat")
        self.assertFalse(cmds.objExists("gone_mat"))
        self.assertIn("no longer exists", self.message())

    def test_rename_acts_on_the_current_material(self):
        self.slots._current = "old_mat"
        self.assertEqual(self.slots._rename_current("retired_mat"), "retired_mat")
        self.assertTrue(cmds.objExists("retired_mat"))
        self.assertEqual(self.slots._current_mat(), "retired_mat")

    def test_select_users_of_the_current_material(self):
        self.slots._current = "wood_mat"
        self.slots.select_by_mat(shell=True)
        self.assertEqual(cmds.ls(sl=True), ["wood_geo"])

    def test_the_selections_materials(self):
        cmds.select("crateA_geo", "wood_geo")
        self.assertEqual(sorted(self.slots._selected_mat_names()), ["crateA_mat", "wood_mat"])

    def test_a_random_material_replaces_the_last_one(self):
        cmds.select("wood_geo")
        self.slots.b004()
        first = self.slots._current_mat()
        self.slots.b004()
        second = self.slots._current_mat()
        self.assertFalse(cmds.objExists(first), "nothing used it any more")
        self.assertEqual(mtk.MatUtils.get_mat_names(["wood_geo"]), [second])
        self.assertEqual(cmds.ls(sl=True), ["wood_geo"], "the selection is kept")


@unittest.skipUnless(_MAYA_AVAILABLE, "Requires maya.cmds")
class TestTheScopeInMaya(_CrateScene):
    """The real panel, on a real switchboard: its scope button over the scene.
    Added: 2026-12-22"""

    def setUp(self):
        super().setUp()
        self.panel = self._panel()

    @staticmethod
    def _board():
        """A session's switchboard, a new one each time."""
        from uitk import Switchboard

        import tentacle
        from tentacle.tcl import Tcl

        # The category pages' folder is the launcher's to add (Tcl.build).
        root = os.path.dirname(os.path.abspath(tentacle.__file__))
        sb = Switchboard(ui_source=os.path.join(root, "ui"))
        Tcl.register_shared(sb)
        sb.tk = mtk
        sb.message_box = mock.MagicMock()
        return sb

    def _panel(self):
        """The panel as a session opens it."""
        ui = self._board().get_ui("materials")
        self.addCleanup(ui.close)
        self.addCleanup(self._pick, "scene", ui)  # the choice is saved: hand it back
        ui.show()
        self._settle()
        return ui

    @staticmethod
    def _settle():
        from qtpy import QtWidgets

        for _ in range(4):
            QtWidgets.QApplication.processEvents()

    def _select(self, *objects):
        """Select, and hand the panel the event Maya sends when idle (which it
        never is while a test runs)."""
        cmds.select(*objects, clear=not objects)
        mtk.ScriptJobManager.instance()._dispatch("SelectionChanged")
        self._settle()

    def _pick(self, scope, ui=None):
        """Click the filter field's scope button round to *scope*."""
        from qtpy import QtCore, QtTest

        slots = (ui or self.panel).slots
        for _ in slots._SCOPES:
            if slots._scope() == scope:
                break
            QtTest.QTest.mouseClick(slots._scope_button.widget, QtCore.Qt.LeftButton)
            self._settle()
        self.assertEqual(slots._scope(), scope)

    def _click(self, name, col):
        """Click a row's icon."""
        from qtpy import QtCore, QtTest

        table = self.panel.tbl000
        index = table.model().index(self.panel.slots._row_of(name), col)
        table.scrollTo(index)
        QtTest.QTest.mouseClick(
            table.viewport(),
            QtCore.Qt.LeftButton,
            QtCore.Qt.NoModifier,
            table.visualRect(index).center(),
        )
        self._settle()

    def _listed(self, ui=None):
        table = (ui or self.panel).tbl000
        names = [table.item(r, 0).text() for r in range(table.rowCount())]
        return [n for n in names if n.endswith("_mat")]

    def test_each_scope_lists_its_materials(self):
        everything = ["crateA_mat", "crateB_mat", "old_mat", "wood_mat"]
        self.assertEqual(self._listed(), everything)
        cmds.hide("crateB_geo")
        self._pick("visible")
        self.assertEqual(self._listed(), ["crateA_mat", "wood_mat"])
        cmds.select("wood_geo")
        self._pick("selected")
        self.assertEqual(self._listed(), ["wood_mat"])
        self._pick("scene")
        self.assertEqual(self._listed(), everything)

    def test_a_select_leaves_what_is_out_of_scope(self):
        """The reported fault: Select, from a list held to what is visible, took
        the hidden objects wearing the material too."""
        for name in ("shown", "hidden", "layered"):
            mtk.MatUtils.assign_mat([cmds.polyCube(name=f"{name}_geo")[0]], "wood_mat")
        cmds.hide("hidden_geo")
        cmds.select("layered_geo")
        layer = cmds.createDisplayLayer(name="off_layer", noRecurse=True)
        cmds.setAttr(f"{layer}.visibility", 0)
        select = self.panel.slots.COL_SELECT

        def picked():
            return sorted(n.split("_")[0] for n in cmds.ls(selection=True, objectsOnly=True))

        cmds.select(clear=True)
        self._pick("visible")
        self._click("wood_mat", select)
        self.assertEqual(picked(), ["shown", "wood"])
        self.panel.tbl000.selectRow(self.panel.slots._row_of("wood_mat"))
        cmds.select("wood_geo", "hidden_geo")
        self.panel.slots.b031()
        self.assertEqual(picked(), ["wood"], "Select Within Selection")
        self.panel.slots.b030()
        self.assertEqual(picked(), ["shown", "wood"], "Select Whole Objects")
        cmds.select("hidden_geo", "crateA_geo")
        self._pick("selected")
        self._click("wood_mat", select)
        self.assertEqual(picked(), ["hidden"])
        self._pick("scene")
        self._click("wood_mat", select)
        self.assertEqual(picked(), ["hidden", "layered", "shown", "wood"])

    def _isolate(self, *objects):
        """Isolate *objects* in the viewport in use, as the user's hotkey does."""
        view = mtk.UiUtils.get_model_panel(with_focus=True)
        self.addCleanup(cmds.isolateSelect, view, state=0)
        cmds.select(*objects)
        cmds.isolateSelect(view, state=1)
        cmds.isolateSelect(view, addSelected=1)
        cmds.select(clear=True)
        self._settle()
        return view

    @staticmethod
    def _picked():
        return sorted(n.split("_")[0] for n in cmds.ls(selection=True, objectsOnly=True))

    def test_visible_is_what_isolate_select_leaves(self):
        """The fault reported again: isolated, Select under Visible still took the
        objects the viewport no longer showed. Added: 2026-12-22"""
        mtk.MatUtils.assign_mat(["crateA_geo", "crateB_geo"], "wood_mat")
        view = self._isolate("wood_geo", "crateA_geo")
        self._pick("visible")
        self.assertEqual(self._listed(), ["wood_mat"])
        self._click("wood_mat", self.panel.slots.COL_SELECT)
        self.assertEqual(self._picked(), ["crateA", "wood"])
        cmds.isolateSelect(view, state=0)
        self._click("wood_mat", self.panel.slots.COL_SELECT)
        self.assertEqual(self._picked(), ["crateA", "crateB", "wood"])

    def test_the_table_follows_the_viewport(self):
        """Nobody touches the panel: Maya's own redraw tells it. The reported
        fault (2026-12-22): it took a click in the window to list anew."""
        import time

        from qtpy import QtTest

        self.assertTrue(cmds.getPanel(visiblePanels=True), "no viewport shows here, so none redraws")

        def follows(names, why):
            cmds.refresh()  # the redraw Maya does once idle, which a test never is
            deadline = time.monotonic() + 10.0  # settled 200 ms after it, later on a loaded machine
            while self._listed() != names and time.monotonic() < deadline:
                QtTest.QTest.qWait(self.panel.slots._VIEW_DELAY_MS)
                self._settle()
            self.assertEqual(self._listed(), names, why)

        crates = ["crateA_mat", "crateB_mat"]
        self._pick("visible")
        follows([*crates, "wood_mat"], "all shown")
        view = self._isolate("wood_geo")
        follows(["wood_mat"], "isolated")
        cmds.isolateSelect(view, state=False)
        follows([*crates, "wood_mat"], "no longer isolated")
        cmds.setAttr("wood_geo.visibility", 0)
        follows(crates, "hidden by its attribute")
        layer = cmds.createDisplayLayer("crateA_geo", name="crates", noRecurse=True)
        cmds.setAttr(f"{layer}.visibility", 0)
        follows(["crateB_mat"], "a hidden layer")
        mtk.MatUtils.assign_mat("crateB_geo", "old_mat")
        follows(["old_mat"], "assigned from elsewhere")

    def test_get_and_select_keeps_to_the_scope(self):
        """The marking menu's button too, though the panel was never opened in
        this session: the scope is saved. Added: 2026-12-22"""
        mtk.MatUtils.assign_mat(["crateA_geo", "crateB_geo"], "wood_mat")
        cmds.hide("crateB_geo")
        self._pick("visible")
        submenu = self._board().get_ui("materials#submenu")
        cmds.select("wood_geo")
        submenu.slots.b003()
        self.assertEqual(self._picked(), ["crateA", "wood"])
        self._pick("scene")
        cmds.select("wood_geo")
        self.panel.slots.b003()
        self.assertEqual(self._picked(), ["crateA", "crateB", "wood"])

    def test_it_holds_with_the_text_and_the_list_filters(self):
        field = self.panel.txt000
        self.addCleanup(field.clear)
        cmds.polyCube(name="plain_geo")  # wears a built-in default
        cmds.hide("crateB_geo")

        def shown():
            table = self.panel.tbl000
            return [
                table.item(r, 0).text()
                for r in range(table.rowCount())
                if not table.isRowHidden(r)
            ]

        self._pick("visible")
        self.assertEqual(len(shown()), 3)
        hide_defaults = self.panel.header.menu.chk_hide_defaults
        self.addCleanup(hide_defaults.setChecked, False)
        hide_defaults.setChecked(True)
        self._settle()
        self.assertEqual(shown(), ["crateA_mat", "wood_mat"])
        field.setText("crate")
        self.assertEqual(shown(), ["crateA_mat"])
        self._pick("scene")
        self.assertEqual(shown(), ["crateA_mat", "crateB_mat"])

    def test_each_footer_button_runs_its_verb_once(self):
        from qtpy import QtCore, QtTest

        slots = self.panel.slots
        footer = self.panel.footer
        for name, asked in (
            ("b033", "select_unassigned"),
            ("b014", "find_duplicate_materials"),
            ("b015", "delete_unused_materials"),
            ("b006", "assign_new_mat"),
        ):
            with self.subTest(name=name):
                button = getattr(self.panel, name)
                self.assertTrue(footer.isAncestorOf(button))
                with mock.patch.object(
                    slots.tk.MatUtils, asked, return_value={}
                ) as operation:
                    QtTest.QTest.mouseClick(button, QtCore.Qt.LeftButton)
                    self._settle()
                operation.assert_called_once()

    def test_selected_follows_the_scenes_selection(self):
        self._pick("selected")
        self.assertEqual(self._listed(), [])
        self._select("crateA_geo", "wood_geo")
        self.assertEqual(self._listed(), ["crateA_mat", "wood_mat"])
        self._select()
        self.assertEqual(self._listed(), [])

    def test_an_assign_and_its_undo_keep_the_list_true(self):
        cmds.undoInfo(state=True)
        cmds.select("crateA_geo", "wood_geo")
        self._pick("selected")
        self.panel.slots._assign_named("wood_mat")
        self._settle()
        self.assertEqual(self._listed(), ["wood_mat"])
        cmds.undo()
        self.panel.slots._on_refill_due()  # what the settled Undo event runs
        self._settle()
        self.assertEqual(self._listed(), ["crateA_mat", "wood_mat"])

    def test_remove_duplicates_leaves_what_is_out_of_scope(self):
        cmds.hide("crateB_geo")
        self._pick("visible")
        self.panel.slots.b014()
        self.assertTrue(cmds.objExists("crateB_mat"), "hidden: not in the scope")
        cmds.showHidden("crateB_geo")
        self.panel.slots.b014()
        self.assertEqual(
            len([m for m in ("crateA_mat", "crateB_mat") if cmds.objExists(m)]), 1
        )

    def test_objects_without_material_within_the_scope(self):
        for name in ("bareA_geo", "bareB_geo"):
            cmds.polyCube(name=name)
        cmds.hide("bareB_geo")
        cmds.select(clear=True)
        self._pick("visible")
        self.panel.slots.b033()
        self.assertEqual(cmds.ls(selection=True), ["bareA_geo"])
        cmds.select("wood_geo")
        self._pick("selected")
        self.panel.slots.b033()
        self.assertEqual(cmds.ls(selection=True), ["wood_geo"], "none in the selection")

    def test_the_choice_is_kept_for_the_next_session(self):
        cmds.select("wood_geo")
        self._pick("selected")
        self.panel.close()
        again = self._panel()
        self.assertEqual(again.slots._scope(), "selected")
        self.assertEqual(self._listed(again), ["wood_mat"], "the list agrees with the button")


@unittest.skipUnless(_MAYA_AVAILABLE, "Requires maya.cmds")
class TestColorSwapLimitedToTheSelection(_MayaCase):
    """b036 end to end in Maya: the real Color Swap, opened by name, keeps its swaps to the selected mesh, or
    faces, of two meshes that share one map, and the scene takes the result.

    Each half is tested where it lives (the mask in pythontk, the panel in extapps, the selection's footprint in
    mayatk); pinned here is that they meet. Added: 2026-12-13."""

    SIZE = 64

    def setUp(self):
        super().setUp()
        import numpy as np
        from PIL import Image
        from uitk import ExternalAppHandler, Switchboard

        store = ptk.TempArtifacts.scoped("tentacle_color_swap")
        self.addCleanup(store.cleanup, force=True)
        self.source = os.path.join(store.dir_path(), "tools_BaseColor.png").replace("\\", "/")
        green = np.zeros((self.SIZE, self.SIZE, 3), dtype=np.uint8)
        green[...] = (46, 120, 52)  # one green over the whole map: no color tells the two meshes apart
        Image.fromarray(green).save(self.source)
        # Two meshes on the one map: the left half of it is one's, the right half the other's.
        self.left = cmds.polyPlane(name="left_tool", subdivisionsX=2, subdivisionsY=2, constructionHistory=False)[0]
        self.right = cmds.polyPlane(name="right_tool", subdivisionsX=2, subdivisionsY=2, constructionHistory=False)[0]
        for plane in (self.left, self.right):
            cmds.polyEditUV(f"{plane}.map[*]", pivotU=0, pivotV=0, scaleU=0.5, scaleV=1)
        cmds.polyEditUV(f"{self.right}.map[*]", uValue=0.5, vValue=0, relative=True)
        material = cmds.shadingNode("lambert", asShader=True, name="tools_MAT")
        self.file = cmds.shadingNode("file", asTexture=True, name="tools_file")
        cmds.setAttr(f"{self.file}.fileTextureName", self.source, type="string")
        cmds.connectAttr(f"{self.file}.outColor", f"{material}.color")
        mtk.MatUtils.assign_mat([self.left, self.right], material)
        # The menu's own way in: the app handler opens the panel by its name.
        self.sb.handlers.external_app = Switchboard(handlers={"external_app": ExternalAppHandler}).handlers.external_app

    def _open(self):
        """The panel as b036 opens it, the map open and one swap set: green to orange."""
        from qtpy import QtWidgets

        self.slots.b036()
        self.assertFalse(self.sb.message_box.called, self.sb.message_box.call_args)
        ui = self.sb.handlers.marking_menu.show.call_args.args[0]
        self.addCleanup(ui.close)
        ui.show()  # as the menu shows it: the panel sets itself up when first shown
        QtWidgets.QApplication.processEvents()
        ui.slots.open(self.source)
        ui.slots.add_swap("#2E7834", "#F57C00", 25)
        return ui.slots

    def _changed(self, written):
        import numpy as np
        from PIL import Image

        before = np.asarray(Image.open(self.source).convert("RGB")).astype(int)
        after = np.asarray(Image.open(written).convert("RGB")).astype(int)
        return (before != after).any(axis=-1)

    def test_the_swaps_stop_at_the_selected_mesh_and_the_scene_takes_the_result(self):
        swap = self._open()
        cmds.select(self.left)
        self.assertTrue(swap.limit_to_region(True))
        with mock.patch.object(swap, "_say") as say:
            written = swap.save_output()
        said = f"use box on: {swap.ui.chk_use.isChecked()}; said: {[c.args[0] for c in say.call_args_list]}"
        changed = self._changed(written)
        half = self.SIZE // 2
        self.assertTrue(changed[:, :half].all(), "every texel of the selected mesh's half")
        self.assertFalse(changed[:, half:].any(), "none of the other mesh's, though it is the same green")
        same = lambda p: os.path.normcase(os.path.normpath(p))  # noqa: E731
        self.assertEqual(same(cmds.getAttr(f"{self.file}.fileTextureName")), same(written), f"the scene reads the result ({said})")
        cmds.undo()
        self.assertEqual(same(cmds.getAttr(f"{self.file}.fileTextureName")), same(self.source), "in one undo step")

    def test_selected_faces_alone_take_the_swap(self):
        import numpy as np

        swap = self._open()
        cmds.select(f"{self.left}.f[0]")
        self.assertTrue(swap.limit_to_region(True))
        part, _rest = mtk.UvUtils.get_texture_footprint(self.source)
        (u0, v0), (u1, v1) = part.reshape(-1, 2).min(axis=0), part.reshape(-1, 2).max(axis=0)
        box = np.zeros((self.SIZE, self.SIZE), dtype=bool)  # the face's UV box in the file: V runs down there
        box[round((1 - v1) * self.SIZE) : round((1 - v0) * self.SIZE), round(u0 * self.SIZE) : round(u1 * self.SIZE)] = True
        self.assertEqual(int(box.sum()), self.SIZE * self.SIZE // 8, "one quad of the mesh's four, on half the map")
        changed = self._changed(swap.save_output())
        self.assertTrue(np.array_equal(changed, box), f"{int(changed.sum())} texels changed, {int(box.sum())} are the face's")

    def test_a_result_saved_over_its_source_is_read_again_by_the_scene(self):
        """The output field disabled (its option box's action): Save writes over the source, limited to the
        selection as before, and the scene's file node, its path as it was written, reads the file again with
        no undo step. Added: 2026-12-13."""
        import numpy as np
        from PIL import Image

        def color():
            return [round(c, 2) for c in cmds.colorAtPoint(self.file, output="RGB", u=0.25, v=0.5)]

        swap = self._open()
        self.addCleanup(swap.overwrite_source, False)  # kept between sessions: the next panel starts without it
        before = np.asarray(Image.open(self.source).convert("RGB")).astype(int)
        seen = color()
        cmds.select(self.left)
        self.assertTrue(swap.limit_to_region(True))
        swap.overwrite_source(True)
        last = cmds.undoInfo(query=True, undoName=True)
        with mock.patch.object(swap, "_say") as say:
            written = swap.save_output()
        self.assertEqual(os.path.normcase(os.path.normpath(written)), os.path.normcase(os.path.normpath(self.source)))
        changed = (before != np.asarray(Image.open(self.source).convert("RGB")).astype(int)).any(axis=-1)
        half = self.SIZE // 2
        self.assertTrue(changed[:, :half].all(), "every texel of the selected mesh's half, in the source itself")
        self.assertFalse(changed[:, half:].any(), "none of the other mesh's")
        self.assertEqual(say.call_args.args[0], "Saved over tools_BaseColor.png; 1 texture(s) in the scene read it again.")
        self.assertEqual(cmds.getAttr(f"{self.file}.fileTextureName"), self.source, "its path as it was written")
        self.assertNotEqual(color(), seen, "the scene reads the file again")
        self.assertEqual(cmds.undoInfo(query=True, undoName=True), last, "no undo step: undo would bring nothing back")

    def test_a_selection_that_does_not_read_the_map_limits_nothing(self):
        swap = self._open()
        cube = cmds.polyCube(name="bare")[0]
        cmds.select(cube)
        with mock.patch.object(swap, "_say") as say:
            self.assertFalse(swap.limit_to_region(True))
        self.assertEqual(say.call_args.args[0], "No face of the selection reads this map.")


if __name__ == "__main__":
    unittest.main()
