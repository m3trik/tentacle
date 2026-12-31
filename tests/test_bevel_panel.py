#!/usr/bin/python
# coding=utf-8
"""The Bevel panel, worked by hand on uitk's stage over a stand-in for the host's
library: what a person types and presses is what the engine is asked for.

Bevel is the smallest tool with a live preview, so what holds for every such panel is
held here on a real one; the preview's own rules are uitk's
(``test_preview_controller.py``).
"""

import contextlib
import types
import unittest

from uitk import PreviewController

from tentacle.testing import PanelStage


class Session:
    """A scene of one cube: runs the panel's operation, and has nothing to undo."""

    def __init__(self, operation):
        self.operation = operation

    def selection(self):
        return ["cube.e[0]"]

    def begin(self, objects):
        self.objects = objects

    def run(self):
        self.operation.perform_operation(self.objects)

    def apply(self, objects):
        self.operation.perform_operation(objects)

    def rollback(self):
        pass

    def discard(self, reselect):
        pass

    def commit(self):
        self.run()

    def undo_step(self, name):
        return contextlib.nullcontext()

    def unrecorded(self):
        return contextlib.nullcontext()

    def select_result(self, checkbox, results, committed):
        pass


class Preview(PreviewController):
    SESSION_CLASS = Session


class TestBevelPanel(unittest.TestCase):
    def setUp(self):
        self.bevels = []

        def bevel(edges, width, segments):
            """As Maya's: a bevel of no width changes nothing, and says so."""
            if not width:
                raise RuntimeError("Bevel produced no change")
            self.bevels.append((round(width, 3), segments))

        tk = types.SimpleNamespace(
            Preview=Preview, Bevel=types.SimpleNamespace(bevel=bevel)
        )
        self.stage = PanelStage.open_tool("bevel", tk)
        self.addCleanup(self.stage.close)

    def test_a_width_typed_with_the_preview_on_is_one_bevel(self):
        """Each key ran the preview: the ``0`` of ``0.2`` failed it, popped "Bevel
        failed" up over the panel and turned the preview off."""
        self.stage.click("Preview")
        self.bevels.clear()
        self.stage.type("s000", "0.2")
        self.assertEqual(self.bevels, [(0.2, 1)])
        self.assertTrue(self.stage.find("Preview").isChecked())
        self.assertEqual(self.stage._windows(), [self.stage.panel], "a message is up")

    def test_create_takes_what_is_typed_and_not_yet_entered(self):
        self.stage.type("s000", "0.3", enter=False)
        self.stage.click("Create")
        self.assertEqual(self.bevels, [(0.3, 1)])


if __name__ == "__main__":
    unittest.main()
