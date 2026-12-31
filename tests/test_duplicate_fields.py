#!/usr/bin/python
# coding=utf-8
"""The translate, rotate and scale fields of Duplicate Linear and Duplicate Radial, on
their real panels over a stand-in for the host's library.

A person's saved values, presets and defaults are kept under these names, so what a
field is called, holds and allows stays; the field itself is uitk's ``TransformSpinBox``.
"""

import functools
import types
import unittest
from unittest import mock

from uitk import PreviewController, SettingsManager

from tentacle.testing import PanelStage

#: Each panel -> the decimals its fields show and the largest amount they take.
PANELS = {"duplicate_linear": (5, 999999999), "duplicate_radial": (4, 9999999)}
#: Each field -> its label, its tooltip's word, its step and its default.
FIELDS = {
    "s000": ("Translate X", "transform X", 1.0, 0.0),
    "s001": ("Translate Y", "transform Y", 1.0, 0.0),
    "s002": ("Translate Z", "transform Z", 1.0, 0.0),
    "s003": ("Rotate X", "rotate X", 1.0, 0.0),
    "s004": ("Rotate Y", "rotate Y", 1.0, 0.0),
    "s005": ("Rotate Z", "rotate Z", 1.0, 0.0),
    "s006": ("Scale X", "scale X", 0.1, 1.0),
    "s007": ("Scale Y", "scale Y", 0.1, 1.0),
    "s008": ("Scale Z", "scale Z", 0.1, 1.0),
}


class Preview(PreviewController):
    """The host's preview, left off: no scene is acted on here."""

    SESSION_CLASS = mock.MagicMock


class TestDuplicateFields(unittest.TestCase):
    def setUp(self):
        tk = types.SimpleNamespace(
            Preview=Preview,
            XformUtils=types.SimpleNamespace(
                get_pivot_options=lambda: [("Object", "object")]
            ),
        )
        self.sb = PanelStage.switchboard(tk)  # one a test: building it is the slow part

    def _open(self, panel):
        return PanelStage.open(functools.partial(self.sb.handlers.ui.get, panel))

    def test_each_field_is_the_one_a_person_knows(self):
        for panel, (decimals, limit) in PANELS.items():
            with self._open(panel) as stage:
                for name, (label, words, step, default) in FIELDS.items():
                    with self.subTest(panel=panel, field=name):
                        field = stage.find(name)
                        self.assertEqual(field.prefix(), f"{label}:\t")
                        self.assertEqual(field.toolTip(), f"Duplicate: {words} amount")
                        self.assertEqual(field.decimals(), decimals)
                        self.assertEqual((field.minimum(), field.maximum()), (-limit, limit))
                        self.assertEqual(field.singleStep(), step)
                        self.assertEqual(field.value(), default)
                        self.assertEqual((field.height(), field.minimumHeight()), (19, 19))

    def test_what_a_person_saved_comes_back_and_resets(self):
        """The keys are written as a release before the shared field stored them."""
        store = SettingsManager(namespace="switchboard")
        for panel, (_decimals, limit) in PANELS.items():
            saved = {name: 2.5 + row for row, name in enumerate(FIELDS)}
            saved["s002"], saved["s008"] = float(-limit), 0.0125
            for name, value in saved.items():
                key = f"{panel}/{name}/valueChanged"
                store.setValue(key, value)
                self.addCleanup(store.remove, key)
            with self.subTest(panel=panel), self._open(panel) as stage:
                self.assertEqual({n: stage.find(n).value() for n in saved}, saved)
                stage.click("Reset to Defaults")
                self.assertEqual(
                    {n: stage.find(n).value() for n in saved},
                    {name: row[-1] for name, row in FIELDS.items()},
                )


if __name__ == "__main__":
    unittest.main()
