# !/usr/bin/python
# coding=utf-8
"""Any of tentacle's tools and menu pages opened unseen, worked and photographed; for tests and agents, no product code imports it.

::

    from tentacle.testing import PanelStage

    with PanelStage.open_tool("bevel") as stage:
        stage.type("Width", "0.2")
        stage.click("Create")
        print(stage.picture())

The steps are :class:`uitk.testing.PanelStage`'s.
"""

import difflib
from pathlib import Path

from uitk import OffscreenApp, Switchboard
from uitk.testing import PanelStage as _PanelStage
from uitk.testing import StageError, TestSandbox

from tentacle.tcl import Tcl


class PanelStage(_PanelStage):
    """uitk's stage, which also opens a tool or a menu page by its name."""

    #: The launcher's pages: one ``.ui`` a category, its buttons' option boxes with it.
    _PAGES = Path(__file__).with_name("ui")

    @classmethod
    def open_tool(cls, name: str, tk=None, answer=None) -> "PanelStage":
        """Open the panel of the tool *name*, or the launcher's page of that name, offscreen,
        as its host opens it.

        Parameters:
            name: One of :meth:`tools` or :meth:`pages`.
            tk: What stands in for the host's library (``Slots.tk``), a test's own.
                Without one it is the library of the host this process runs; in plain
                Python blendertk, which opens every tool and has no scene to act on.
            answer: As in every step, for a dialog it opens with.

        Raises:
            StageError: There is no such tool, or it cannot be opened unseen.
            ImportError: The host's library is not installed.
        """

        def build():
            pages, known = cls.pages(), cls.tools()
            if name not in known + pages:
                near = difflib.get_close_matches(name, known + pages, 3, 0.4) or known
                raise StageError(f"no tool or page {name!r}; there are: {', '.join(near)}")
            sb = cls.switchboard(tk)
            if name in pages:  # registered where one is asked for: a tool's panel needs none
                sb.register(ui_location=str(cls._PAGES))
            return sb.handlers.ui.get(name)

        return cls.open(build, answer=answer)

    @staticmethod
    def switchboard(tk=None) -> Switchboard:
        """What the tools open from (``handlers.ui.get(name)``), wired as the launcher
        wires it, with no menu. *tk*: as :meth:`open_tool` takes it.

        Raises:
            StageError: No stage is open and no ``uitk.testing.TestSandbox`` is active:
                it would read and write the person's settings from then on.
        """
        if not TestSandbox.is_active():
            raise StageError(
                "the tools are not wired over the person's settings: open a stage "
                "(open_tool), or activate uitk.testing.TestSandbox first"
            )
        OffscreenApp.ensure()  # else Qt starts on the desktop, and no stage opens there
        if tk is None:
            host = Tcl.host() or "blender"
            tk = Tcl.toolkit(host)
            handler = Tcl.host_adapter(host, tk).ui_handler
            sb = Switchboard(context_tags={host}, handlers={"ui": handler})
        else:
            sb = Switchboard()
        sb.tk, sb.launcher = tk, Tcl
        Tcl.register_shared(sb)
        return sb

    @classmethod
    def pages(cls) -> list:
        """The name of every page of the launcher's menu that has the buttons of a category.
        Most read the scene as they open, so they open in their host alone. Preferences sets
        up the live menu, and there is none here."""
        stems = {page.stem for page in cls._PAGES.glob("*.ui")} - {"preferences"}
        return sorted(stem for stem in stems if "#" not in stem)

    @staticmethod
    def tools() -> list:
        """The name of every tool."""
        from tentacle.slots.tools import CATEGORIES

        rows = [row for tools in CATEGORIES.values() for row in tools]
        return [row if isinstance(row, str) else row[0] for row in rows]
