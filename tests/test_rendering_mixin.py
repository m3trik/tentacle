#!/usr/bin/python
# coding=utf-8
"""Tests for the rendering panel's shared rules (tentacle.slots.rendering).

The Maya and Blender forks and their ``RenderingMixin`` are one class now
(``RenderingSlots``, both hosts, over ``self.tk``); what the mixin pinned is
pinned here against it: the playblast encoder guard, the default output path
and the output field that shows it without holding it.

And the structural rule the WebXR move was worth doing for: the panel launches
extapps' ``webxr_preview`` app (by name) and never grows its own copy of the
preview again. That rule is checked against the source rather than by running
it, because a re-grown push flow is exactly the drift that is invisible until
the two hosts disagree. The preview's own behavior is tested with it, in
extapps' ``test_webxr_preview_panel.py``.
"""

import ast
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pythontk as ptk  # noqa: E402
from tentacle.slots._slots import Slots  # noqa: E402
from tentacle.slots.rendering import RenderingSlots  # noqa: E402

SLOTS_FILE = ROOT / "tentacle" / "slots" / "rendering.py"
UI_FILE = ROOT / "tentacle" / "ui" / "rendering.ui"
SUBMENU_FILE = ROOT / "tentacle" / "ui" / "rendering#submenu.ui"

#: The preview is a LAUNCH. A slot defining any of these is re-growing the flow
#: the shared panel replaced.
MUST_NOT_DEFINE = (
    "webxr_init",
    "webxr_push",
    "_webxr_push_scene",
    "_webxr_publish_external",
    "_webxr_texture_tool_ready",
)

#: objectNames retired with tentacle's WebXR option box. NEVER reused for a new
#: control in these panels: QSettings is keyed by objectName, so a new row
#: under one of these would silently inherit whatever the old control stored.
#: ``chk062`` was retired earlier still, with the Open In Browser row.
RETIRED_OBJECT_NAMES = (
    "tb002",
    "cmb061",
    "cmb062",
    "chk061",
    "chk062",
    "chk063",
    "chk064",
    "chk065",
    "chk066",
)


def _tree():
    return ast.parse(SLOTS_FILE.read_text(encoding="utf-8"))


def _defined():
    return {n.name for n in ast.walk(_tree()) if isinstance(n, ast.FunctionDef)}


def _slots(answer="Yes", workspace=None, name="ShotA"):
    """The class over a fake switchboard and toolkit: the modal answers
    *answer*; the scene's project is *workspace* and its name *name*."""
    migrated = Slots._legacy_repeat_last_migrated
    Slots._legacy_repeat_last_migrated = True
    try:
        sb = mock.MagicMock()
        slots = RenderingSlots(sb)
    finally:
        Slots._legacy_repeat_last_migrated = migrated
    sb.messages = []

    def message_box(text, *buttons):
        sb.messages.append(text)
        return answer if buttons else None

    sb.message_box.side_effect = message_box
    sb.tk.DataNodes.scene_workspace.return_value = workspace
    sb.tk.PlayblastExporter = _exporter(name)
    return slots


def _exporter(name):
    """The host's ``PlayblastExporter``: pythontk's shared class bound to a
    host whose scene is *name* (``HOST.sequence_name``)."""
    host = ptk.PureSequenceHost()
    host.sequence_name = lambda: name
    return type("PlayblastExporter", (ptk.SequenceExporter,), {"HOST": host})


class TestThePreviewStaysALaunch(unittest.TestCase):
    """The panel never reimplements the preview."""

    def test_no_retired_preview_method_is_defined(self):
        defined = _defined()
        for name in MUST_NOT_DEFINE:
            with self.subTest(method=name):
                self.assertNotIn(name, defined)

    def test_the_preview_slot_uses_the_plain_button_prefix(self):
        """``tb`` means a tool BUTTON -- one that carries an option box. The
        preview has none, so it is ``b000``; a ``tb`` name with no option box
        reads as a control whose menu failed to build."""
        defined = _defined()
        self.assertIn("b000", defined, "the preview slot should be b000")
        self.assertNotIn("tb002", defined, "the tb-prefixed name is retired")
        self.assertNotIn("b000_init", defined)

    def test_the_ui_agrees_with_the_renamed_slot(self):
        # A slot whose objectName is absent from the .ui never fires, and
        # nothing raises: the button simply does nothing when pressed.
        for ui in (UI_FILE, SUBMENU_FILE):
            source = ui.read_text(encoding="utf-8")
            with self.subTest(ui=ui.name):
                self.assertIn('name="b000"', source)
                self.assertNotIn('name="tb002"', source)

    def test_it_launches_the_shared_panel_with_the_hosts_bridge_class(self):
        slots = _slots()
        ui = slots.sb.handlers.external_app.launch.return_value
        slots.b000(None)
        # The entry-point NAME is the contract between the host and the panel;
        # show=False hands the widget back before it is shown, so the bridge
        # can be set.
        slots.sb.handlers.external_app.launch.assert_called_once_with(
            "webxr_preview", show=False
        )
        # The CLASS, not an instance: the port and an open page outlive the panel.
        self.assertIs(ui.slots.engine, slots.tk.WebXrPreview)
        slots.sb.handlers.marking_menu.show.assert_called_once_with(ui)

    def test_retired_object_names_are_not_reused(self):
        source = SLOTS_FILE.read_text(encoding="utf-8")
        for name in RETIRED_OBJECT_NAMES:
            with self.subTest(objectName=name):
                self.assertNotIn(f'"{name}"', source)


class TestFfmpegGate(unittest.TestCase):
    """The encoder guard must OFFER the install, never dead-end in a log line:
    an encoded playblast follows a capture that takes minutes."""

    def test_the_answer_is_the_offers(self):
        for found in ("C:/tools/ffmpeg.exe", None):
            with self.subTest(found=found):
                slots = _slots()
                offer = slots.sb.tool_offer
                offer.return_value.settle.return_value = found
                self.assertIs(slots._ffmpeg_ready(), bool(found))
                offer.assert_called_once_with("FFmpeg")
                offer.return_value.settle.assert_called_once_with(ptk.VidUtils.resolve_ffmpeg)


class TestDefaultPlayblastPath(unittest.TestCase):
    """The playblast default is the scene project's movie folder: the shared
    rule (``ptk.SequenceExporter.default_output_base``, pinned in pythontk's
    ``test_sequence_exporter.py``) over the scene's own workspace."""

    def test_the_panel_asks_for_the_scene_projects_default(self):
        tmp = ptk.TempArtifacts.scoped("tentacle_test_movie")
        self.addCleanup(tmp.cleanup)
        root = tmp.dir_path()
        ws = ptk.Workspace(root, {"movie": "deliver/clips"})
        slots = _slots(workspace=ws, name="v1.test")
        self.assertEqual(
            slots._default_playblast_path(),
            os.path.join(root, "deliver", "clips", "v1.test"),
        )
        self.assertEqual(
            slots._split_output_base(""),
            (os.path.join(root, "deliver", "clips"), "v1.test"),
        )
        desktop = os.path.normpath(os.path.expanduser(os.path.join("~", "Desktop")))
        self.assertEqual(
            _slots()._default_playblast_path(), os.path.join(desktop, "ShotA")
        )


class _Field:
    def __init__(self, text=""):
        self.text, self.placeholder = text, ""

    def setPlaceholderText(self, text):
        self.placeholder = text


class TestPlayblastFieldDefault(unittest.TestCase):
    """The output field shows the default; it never holds it. A value written
    at build time persists, so the panel kept the FIRST scene's path forever."""

    def test_the_default_is_the_placeholder_and_the_text_is_untouched(self):
        field = _Field()
        slots = _slots(name="ShotA")
        slots._show_playblast_default(field)
        self.assertEqual(field.placeholder, slots._default_playblast_path())
        self.assertEqual(field.text, "")
        # A re-show over another scene follows it.
        slots.tk.PlayblastExporter.HOST.sequence_name = lambda: "ShotB"
        slots._show_playblast_default(field)
        self.assertEqual(os.path.basename(field.placeholder), "ShotB")

    def test_the_field_is_built_empty_and_refreshed_on_every_show(self):
        tree = _tree()
        calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and any(
                k.arg == "setObjectName"
                and isinstance(k.value, ast.Constant)
                and k.value.value == "t000"
                for k in node.keywords
            )
        ]
        init = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "tb000_init"
        )
        self.assertEqual(len(calls), 1)
        self.assertNotIn("setText", {k.arg for k in calls[0].keywords})
        init_source = ast.unparse(init)
        self.assertIn("refresh_on_show = True", init_source)
        self.assertIn("_show_playblast_default(menu.t000)", init_source)


if __name__ == "__main__":
    unittest.main()
