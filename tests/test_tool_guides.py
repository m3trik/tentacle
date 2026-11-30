#!/usr/bin/python
# coding=utf-8
"""Gate: what a tool guide prints is what the panel and its engine say.

A guide's Reference shows one example of the engine it drives (DOCS_STANDARD, *A tool guide shares its panel's
help*). pythontk's ``DocAudit`` checks each block against the live objects (every attribute chain resolves, every
keyword binds), with the hosts' roots: a rename in mayatk fails here instead of teaching the old call. A card's
``{term}`` is filled at runtime from the host's engine; its ``HELP_TERMS`` are the words a guide prints (Maya's),
held here to that engine, and each is one the card uses.
"""

import ast
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
GUIDES = sorted((REPO / "docs" / "tools").glob("*.md"))


def _engine_terms():
    """Each class declaring ``HELP_TERMS`` (``module:Class``) -> the Maya engine's values its panel fills them from."""
    import mayatk as mtk

    from tentacle.slots.tools._shot_manifest.manifest_data import ManifestData

    return {
        "tentacle.slots.tools.hierarchy_sync:HierarchySyncSlots": {
            "formats": " / ".join(mtk.HierarchySyncSession.reference_formats())
        },
        "tentacle.slots.tools.texture_combine:TextureCombineSlots": mtk.TextureTransfer.TERMS,
        "tentacle.slots.tools.texture_path_editor:TexturePathEditorSlots": mtk.TexturePathEditor.LABELS,
        "tentacle.slots.tools._shot_manifest.header_menu:HeaderMenuMixin": {
            "marked": ManifestData.MARKED_GLYPH
        },
    }


def _declared_terms():
    """``module:Class`` for every class in ``tentacle/slots`` whose body assigns ``HELP_TERMS``."""
    found = set()
    for path in (REPO / "tentacle" / "slots").rglob("*.py"):
        module = ".".join(path.relative_to(REPO).with_suffix("").parts)
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ClassDef) and any(
                isinstance(item, ast.Assign)
                and any(getattr(t, "id", None) == "HELP_TERMS" for t in item.targets)
                for item in node.body
            ):
                found.add(f"{module}:{node.name}")
    return found


class TestHelpTerms(unittest.TestCase):
    def test_every_declared_term_is_held_to_its_engine(self):
        self.assertEqual(
            _declared_terms(),
            set(_engine_terms()),
            "a HELP_TERMS class with no engine row here",
        )

    def test_each_term_is_the_engines_and_the_card_uses_it(self):
        import importlib
        import json

        for qualified, engine in _engine_terms().items():
            module, name = qualified.split(":")
            cls = getattr(importlib.import_module(module), name)
            spec = json.dumps(cls.HELP_SPEC, ensure_ascii=False)
            for key, word in cls.HELP_TERMS.items():
                with self.subTest(panel=name, term=key):
                    self.assertEqual(
                        word,
                        engine.get(key),
                        "the guide's word drifted from the engine's",
                    )
                    self.assertIn("{%s}" % key, spec, "a term the card never uses")


class TestToolGuideExamples(unittest.TestCase):
    def test_the_guides_are_found(self):
        self.assertGreater(
            len(GUIDES), 1, "no tool guides found: the gate would pass on nothing"
        )

    def test_every_guide_example_binds_to_the_live_api(self):
        import mayatk
        import pythontk
        from pythontk import DocAudit

        roots = {"mtk": mayatk, "mayatk": mayatk, "ptk": pythontk, "pythontk": pythontk}
        for path in GUIDES:
            with self.subTest(guide=path.name):
                problems = DocAudit.audit_markdown(
                    path.read_text(encoding="utf-8"), roots
                )
                self.assertEqual(
                    problems,
                    [],
                    f"{path.name}: stale examples:\n" + "\n".join(problems),
                )


if __name__ == "__main__":
    unittest.main()
