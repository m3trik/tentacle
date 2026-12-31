#!/usr/bin/python
# coding=utf-8
"""The ``.ui`` each shared tool's window comes from, read as a file: no Qt, no host.

A tool's own ``ui/tools/<tool>.ui``, or uitk's one parameter-panel layout for a tool
whose Slots class brings its window (a bridge: ``uitk.ParamPanelSlots``).

Underscore-prefixed so ``test_*`` discovery never collects it.
"""

import ast
import importlib.util
from pathlib import Path
from xml.etree import ElementTree as ET

PKG = Path(__file__).resolve().parent.parent / "tentacle"
UI_DIR = PKG / "ui" / "tools"
SLOTS_DIR = PKG / "slots" / "tools"


class ToolWindow:
    """A shared tool's window as files: its name, its layout, its widgets."""

    @staticmethod
    def tools() -> list:
        """Every shared tool: a ``.ui`` under ``ui/tools/`` or a Slots module under
        ``slots/tools/``."""
        stems = {p.stem for p in UI_DIR.glob("*.ui")}
        stems |= {p.stem for p in SLOTS_DIR.glob("*.py") if not p.stem.startswith("_")}
        return sorted(stems)

    @staticmethod
    def brings_window(tool: str) -> bool:
        """Whether *tool*'s Slots class builds its own window: it names one
        (``UI_NAME``) and ships no ``.ui``."""
        module = SLOTS_DIR / f"{tool}.py"
        if (UI_DIR / f"{tool}.ui").is_file() or not module.is_file():
            return False
        return any(
            isinstance(node, ast.Assign)
            and getattr(node.targets[0], "id", None) == "UI_NAME"
            and getattr(node.value, "value", None) == tool
            for node in ast.walk(ast.parse(module.read_text(encoding="utf-8")))
        )

    @classmethod
    def layout(cls, tool: str) -> Path:
        """The ``.ui`` *tool*'s window is loaded from."""
        if not cls.brings_window(tool):
            return UI_DIR / f"{tool}.ui"
        uitk = importlib.util.find_spec("uitk").origin
        return Path(uitk).parent / "bridge" / "param_panel.ui"

    @classmethod
    def names(cls, tool: str) -> set:
        """Every widget and layout name *tool*'s window declares, the text area a
        ``LogPane`` names among them: what ``self.ui.<name>`` reaches."""
        tree = ET.parse(cls.layout(tool))
        names = {n.get("name") for tag in ("widget", "layout") for n in tree.iter(tag)}
        names |= {n.text for n in tree.iterfind(".//property[@name='outputName']/string")}
        return names - {None}
