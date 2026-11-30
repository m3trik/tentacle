#!/usr/bin/python
# coding=utf-8
"""Gate: every tool guide's code example binds to the live API.

A guide's Reference shows one example of the engine it drives (DOCS_STANDARD, *A tool guide shares its panel's
help*). pythontk's ``DocAudit`` checks each block against the live objects (every attribute chain resolves, every
keyword binds), with the hosts' roots: a rename in mayatk fails here instead of teaching the old call.
"""
import unittest
from pathlib import Path

GUIDES = sorted((Path(__file__).resolve().parents[1] / "docs" / "tools").glob("*.md"))


class TestToolGuideExamples(unittest.TestCase):
    def test_the_guides_are_found(self):
        self.assertGreater(len(GUIDES), 1, "no tool guides found: the gate would pass on nothing")

    def test_every_guide_example_binds_to_the_live_api(self):
        import mayatk
        import pythontk
        from pythontk import DocAudit

        roots = {"mtk": mayatk, "mayatk": mayatk, "ptk": pythontk, "pythontk": pythontk}
        for path in GUIDES:
            with self.subTest(guide=path.name):
                problems = DocAudit.audit_markdown(path.read_text(encoding="utf-8"), roots)
                self.assertEqual(problems, [], f"{path.name}: stale examples:\n" + "\n".join(problems))


if __name__ == "__main__":
    unittest.main()
