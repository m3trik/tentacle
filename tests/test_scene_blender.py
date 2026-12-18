#!/usr/bin/python
# coding=utf-8
"""tentacle.slots.scene as Blender sees it -- over a toolkit answering like blendertk's.

The Scene panel is one class for both hosts (``slots/scene.py``); what differs is what
the host toolkit answers. A Blender-like fake toolkit stands in for ``btk`` here (no
``bpy``), pinning what a Blender user gets from the shared class:

- the Import list: Blender's own operators (``EnvUtils.get_file_commands``), its FBX
  row through ``btk.SceneImport`` (ALL the file's takes -- the stock operator played the
  first take keying each object), its own scene and Maya's;
- the Export list: both scene files, Blender's own glTF exporter (Export Scene's GLB
  route is Maya's row);
- which scene file is the other DCC's, and Maya named as it (the Maya Bridge);
- the Tools leaves only Maya serves hidden, Blender's Scene Cleanup shown.
The real btk run is ``tests/blender/deepened_slots_check.py``'s scene sections.
"""

import unittest
from types import SimpleNamespace as NS
from unittest import mock

import pythontk as ptk

from tentacle.slots._slots import Slots
from tentacle.slots.scene import SceneSlots

#: What blendertk's ``EnvUtils.get_file_commands`` answers in a Blender with every
#: operator registered (pinned in blendertk's ``test_env_utils.py``).
BLENDER_COMMANDS = {
    "import": ["Import OBJ", "Import Collada"],
    "export": [
        "Export Selection",
        "Export FBX",
        "Export OBJ",
        "Export glTF",
        "Export Collada",
    ],
}


def _blender_toolkit(commands=BLENDER_COMMANDS):
    tk = mock.MagicMock()
    tk.EnvUtils.foreign_scene_bridge.return_value = NS(
        spec=NS(app=NS(name="Maya")), save_extensions=(".ma", ".mb")
    )
    tk.EnvUtils.APP_NAME = "Blender"
    tk.EnvUtils.foreign_scene_import.return_value.SCENE_EXTENSIONS = (".ma", ".mb")
    own = ptk.USD_EXTENSIONS + (".fbx", ".glb", ".gltf")
    tk.EnvUtils.scene_import.return_value.reads.side_effect = lambda src: (
        src.lower().endswith(own)
    )
    tk.EnvUtils.get_file_commands.side_effect = lambda direction: list(
        commands[direction]
    )
    tk.EnvUtils.saved_scene_path.return_value = ""
    tk.EnvUtils.workspace_root.return_value = "W:/proj"
    return tk


class _BlenderCase(unittest.TestCase):
    def setUp(self):
        migrated = Slots._legacy_repeat_last_migrated
        Slots._legacy_repeat_last_migrated = True
        self.addCleanup(setattr, Slots, "_legacy_repeat_last_migrated", migrated)
        self.sb = mock.MagicMock()
        self.sb.tk = _blender_toolkit()
        self.sb.loaded_ui.scene.footer = None
        self.slots = SceneSlots(self.sb)
        self.tk = self.sb.tk

    def _rows(self, table, direction):
        return [label for label, _ in self.slots._list_rows(table, direction)]


class TestImportList(_BlenderCase):
    def test_blender_s_import_list(self):
        self.assertEqual(
            self._rows(SceneSlots._IMPORT_ROWS, "import"),
            [
                "Import FBX",
                "Import OBJ",
                "Import glTF",
                "Import USD",
                "Import CAD",
                "Import BLEND",
                "Import MA/MB",
                "Import Collada",
            ],
        )

    def test_an_operator_this_blender_lacks_is_not_offered(self):
        """Collada left in Blender 5.0: blendertk stops listing it, the row goes."""
        self.tk.EnvUtils.get_file_commands.side_effect = lambda d: [
            c for c in BLENDER_COMMANDS[d] if "Collada" not in c
        ]
        self.assertNotIn(
            "Import Collada", self._rows(SceneSlots._IMPORT_ROWS, "import")
        )

    def test_a_command_row_invokes_the_host_operator_by_name(self):
        rows = dict(self.slots._list_rows(SceneSlots._IMPORT_ROWS, "import"))
        rows["Import OBJ"]()
        self.tk.EnvUtils.run_file_command.assert_called_once_with("Import OBJ")

    def test_import_fbx_goes_through_blender_s_own_reader(self):
        self.sb.file_dialog.return_value = "X:/in/shots.fbx"
        reader = self.tk.EnvUtils.scene_import.return_value.return_value
        reader.import_scene.return_value = ["a", "b", "c"]
        self.slots._import_fbx()
        reader.import_scene.assert_called_once_with("X:/in/shots.fbx")
        self.tk.EnvUtils.foreign_scene_import.return_value.assert_not_called()
        self.assertIn("Imported <hl>3</hl>", self.sb.message_box.call_args.args[0])

    def test_import_blend_brings_blender_s_own_scene_in(self):
        """One row where Append and Link were: append is what an import is, and the
        Reference Manager links."""
        self.sb.file_dialog.return_value = "X:/in/set.blend"
        self.tk.EnvUtils.import_scene_file.return_value = ["cube"]
        self.slots._import_blend()
        self.assertEqual(self.sb.file_dialog.call_args.kwargs["file_types"], ["*.blend"])
        self.tk.EnvUtils.import_scene_file.assert_called_once_with("X:/in/set.blend")
        self.tk.EnvUtils.foreign_scene_import.return_value.assert_not_called()
        self.assertIn("Imported <hl>1</hl>", self.sb.message_box.call_args.args[0])

    def test_import_ma_browses_maya_s_files(self):
        self.sb.file_dialog.return_value = None
        self.slots._import_ma()
        kwargs = self.sb.file_dialog.call_args.kwargs
        self.assertEqual(kwargs["file_types"], ["*.ma", "*.mb"])
        self.assertEqual(kwargs["title"], "Import MA/MB")


class TestExportList(_BlenderCase):
    def test_blender_s_export_list(self):
        self.assertEqual(
            self._rows(SceneSlots._EXPORT_ROWS, "export"),
            [
                "Export Selection",
                "Export FBX",
                "Export OBJ",
                "Export glTF",
                "Export USD",
                "Export BLEND",
                "Export MA",
                "Export Collada",
            ],
        )

    def test_export_gltf_is_blender_s_own_exporter_with_its_dialog(self):
        rows = dict(self.slots._list_rows(SceneSlots._EXPORT_ROWS, "export"))
        rows["Export glTF"]()
        self.tk.EnvUtils.run_file_command.assert_called_once_with("Export glTF")

    def test_maya_s_scene_is_the_foreign_one(self):
        self.assertTrue(self.slots._is_foreign("ma"))
        self.assertFalse(self.slots._is_foreign("blend"))


class TestToolsInBlender(_BlenderCase):
    def setUp(self):
        super().setUp()
        self.sb.tooltip.fmt.return_value = "formatted"
        self.rows = {
            name: (label, requires)
            for entries in self.slots._tools_items().values()
            for label, name, _tip, requires in entries
        }

    def test_maya_only_leaves_are_tagged_and_scene_cleanup_is_blender_s(self):
        for name in ("b014", "b006", "b009", "b018", "b012"):
            with self.subTest(leaf=name):
                self.assertEqual(self.rows[name][1], "maya")
        self.assertEqual(self.rows["b_cleanup"], ("Scene Cleanup", "blender"))

    def test_the_bridge_leaf_is_the_maya_bridge(self):
        self.assertEqual(self.rows["b010"][0].format(app="Maya"), "Maya Bridge")
        self.slots.b010()
        self.sb.handlers.marking_menu.show.assert_called_once_with("dcc_bridge")

    def test_audio_clips_and_blendshape_animator_left_for_animation(self):
        self.assertNotIn("b003", self.rows)
        self.assertNotIn("b015", self.rows)


if __name__ == "__main__":
    unittest.main()
