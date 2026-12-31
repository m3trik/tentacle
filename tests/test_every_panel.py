#!/usr/bin/python
# coding=utf-8
"""Every tool's panel opens unseen with nothing raised and nothing to complain of, over
blendertk with no scene to act on.

``PANELS=bevel,mirror`` keeps the run to those, which is what the affected run sets for
a change to a tool's own files.
"""

import functools
import unittest
from unittest import mock

import blendertk as btk

from uitk.testing import PanelSweep

from tentacle.testing import PanelStage


class TestEveryPanel(unittest.TestCase):
    def test_each_opens_and_complains_of_nothing(self):
        sb = PanelStage.switchboard()  # one for them all: building it is the slow part
        panels = {
            name: functools.partial(sb.handlers.ui.get, name)
            for name in PanelStage.tools()
        }
        # What a tool that previews as it opens finds in a scene: nothing selected.
        with mock.patch.object(btk.Preview.SESSION_CLASS, "selection", return_value=[]):
            report = PanelSweep(panels).run()
        self.assertTrue(report.ok, report)


if __name__ == "__main__":
    unittest.main()
