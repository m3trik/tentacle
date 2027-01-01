"""GUI-level integration tests for the tentacle marking menu.

Drives the gesture pipeline against the real ``Tcl.build("maya")`` instance with
real ``cameras#startmenu`` / ``main#startmenu`` / ``animation#submenu``
.ui files. Verifies the user-facing flow end-to-end: each registered
menu actually loads, becomes visible, and lands on screen.

## Layered coverage

The geometry-persistence-loop primitive that caused the 200x100
cropped-cameras regression is unit-tested in uitk:

* ``uitk/tests/test_mainwindow.py::TestMainWindowGeometry`` — the
  ``restore_window_size=False`` opt-out blocks both save-on-hide and
  restore-on-show.
* ``uitk/tests/test_marking_menu.py::TestStackedMenuPersistenceOptOut``
  — ``MarkingMenu._init_ui`` correctly applies the opt-out for stacked
  startmenu / submenu UIs.

This file stays as the integration smoke test: it confirms the upstream
fix actually wires up correctly when bound to tentacle's Maya's marking menu.

## Skip behavior

Requires both an interactive-Qt context and a Maya runtime, since
Maya's menu (``Tcl.build("maya")``) is built over mayatk and the marking
menu shows real ``QMainWindow`` widgets.

* Plain Python:                      skip — no Maya
* ``mayapy --include-slots`` (batch): skip — Qt is a stub, widgets crash
* ``run_tests.py --in-maya``:        runs — full Qt + Maya GUI

This is the same gating ``test_overlay_safety`` uses.
"""

from __future__ import annotations

import unittest

from _host import MAYA_AVAILABLE


def _can_run_marking_menu_tests() -> bool:
    """True iff Maya's marking menu can be instantiated and shown.

    Needs real-widget Qt (not the mayapy.standalone stub) and a Maya
    runtime — Maya's menu is built over mayatk. ``MAYA_AVAILABLE`` (the suite's
    shared probe) is what routes this module to ``--in-maya``.
    """
    if not MAYA_AVAILABLE:
        return False
    try:
        import maya.cmds as cmds
    except ImportError:
        return False
    try:
        if cmds.about(batch=True):
            return False
    except Exception:
        return False
    return True


_SKIP_REASON = (
    "Marking-menu GUI tests need an interactive-Qt + Maya context "
    "(run via run_tests.py --in-maya, not mayapy.standalone or plain Python)."
)


# Qt button mask values — avoid Qt import at module load so module
# discovery works even without Qt available.
_LEFT = 0x00000001
_RIGHT = 0x00000002
_MIDDLE = 0x00000004


def _delete(window) -> None:
    """Delete *window* and the menu built under it now: ``processEvents`` leaves a deletion
    waiting, and a later module's one pass over the waiting ones then stopped short of its own."""
    from qtpy.QtCore import QCoreApplication, QEvent

    window.hide()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(window, QEvent.DeferredDelete)


@unittest.skipUnless(_can_run_marking_menu_tests(), _SKIP_REASON)
class MarkingMenuGuiTest(unittest.TestCase):
    """Drives the gesture pipeline against real widgets.

    Each test gets a fresh ``QMainWindow`` parent and ``Tcl.build("maya")`` so that
    state (registry-persisted geometry, hover transitions, submenu cache)
    cannot leak between cases.
    """

    LEFT = _LEFT
    RIGHT = _RIGHT
    MIDDLE = _MIDDLE

    @classmethod
    def setUpClass(cls):
        from qtpy import QtWidgets

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        from qtpy import QtWidgets, QtGui
        from tentacle import Tcl

        self.parent = QtWidgets.QMainWindow()
        self.parent.resize(1920, 1080)
        self.parent.show()
        self._process()

        screen = self.parent.screen() if hasattr(self.parent, "screen") else None
        if screen is not None:
            ag = screen.availableGeometry()
            self.screen_geom = (ag.x(), ag.y(), ag.width(), ag.height())
        else:
            self.screen_geom = (0, 0, 1920, 1080)

        # Cursor parked at screen center → menu positioning is deterministic
        # regardless of where the host left the pointer.
        sx, sy, sw, sh = self.screen_geom
        QtGui.QCursor.setPos(sx + sw // 2, sy + sh // 2)
        self._process()
        # Whether a warp lands: on the hidden (private-desktop) Maya the
        # --in-maya leg launches, QCursor.pos() reads garbage, so a test that
        # places or hovers by the cursor cannot run there (_require_cursor).
        landed = QtGui.QCursor.pos()
        self._cursor_warps = (landed.x(), landed.y()) == (sx + sw // 2, sy + sh // 2)

        self.mm = Tcl.build("maya", parent=self.parent)
        self._process()
        self.mm._activation_key_held = True

    def tearDown(self):
        try:
            self.mm._activation_key_held = False
            if self.mm._current_widget is not None:
                self.mm._current_widget.hide()
            self.mm.hide()
        except Exception:
            pass
        _delete(self.parent)
        self._process()

    # ── helpers ─────────────────────────────────────────────────────

    def _process(self, times: int = 3) -> None:
        from qtpy import QtWidgets

        for _ in range(times):
            QtWidgets.QApplication.processEvents()

    def _wait(self, ms: int = 50) -> None:
        from qtpy.QtCore import QEventLoop, QTimer

        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec_()
        self._process()

    def _activate(self, buttons: int = 0, modifiers: int = 0):
        # Re-park the cursor HERE, not just in setUp. The menu centers on the
        # live pointer with no on-screen clamp (nav windows opt out so the flick
        # stays pinned to the gesture origin), so wherever the pointer sits when
        # _sync_menu_to_state runs is where the menu lands. Any gap between
        # parking and using it is a window for the pointer to move — a stray
        # nudge on a shared desktop, or the machine's own pointer settling —
        # and a menu opened near a monitor edge then legitimately clips.
        # Measured: a run that parked in setUp opened cameras#startmenu centered
        # at (924,-191) instead of the parked center, and failed by 109px.
        from qtpy import QtGui

        sx, sy, sw, sh = self.screen_geom
        QtGui.QCursor.setPos(sx + sw // 2, sy + sh // 2)
        self._process(2)

        try:
            self.mm._sync_menu_to_state(buttons=buttons, modifiers=modifiers)
        except Exception as e:
            self.fail(f"_sync_menu_to_state raised: {type(e).__name__}: {e}")
        self._process(5)
        return self.mm._current_widget

    def _find_loaded_ui(self, name: str):
        if name in list(self.mm.sb.loaded_ui.keys()):
            return self.mm.sb.loaded_ui.raw(name)
        return None

    def _find_button(self, ui, accessible_name: str):
        from qtpy import QtWidgets

        for btn in ui.findChildren(QtWidgets.QPushButton):
            if btn.accessibleName() == accessible_name:
                return btn
        return None

    def _find_menu_button(self, ui, target: str):
        """Find a ``MenuButton`` in *ui* by its ``target`` property.

        The type-based nav widget carries no ``accessibleName`` (it reads
        ``target``/``filterTags``), so it can't be found via ``_find_button``.
        """
        from uitk.widgets.menuButton import MenuButton

        for btn in ui.findChildren(MenuButton):
            if btn.target == target:
                return btn
        return None

    def _hover_button(self, button) -> None:
        """Move cursor onto button and dispatch the enterEvent path.

        The reveal is gated on the LIVE pointer: ``_perform_transition`` fires
        ~8ms after the enter and silently aborts unless ``QCursor.pos()`` is
        still within 5px of the trigger widget. A single warp-then-dispatch is
        therefore only as reliable as the pointer staying put for those 8ms —
        and on a desktop that is in use it doesn't. Measured signature of the
        abort: the submenu sits at its unpositioned default with
        ``pending_transition``/``in_transition`` both False.

        So re-establish the precondition and retry, rather than warping once
        and hoping. Each attempt re-reads the button's position (a transition
        repositions menus under the cursor), re-warps, dispatches, and waits for
        the reveal. A genuine product failure still fails — every attempt does.
        """
        from qtpy import QtCore, QtGui

        self._require_cursor()
        target = button.submenu_name() if hasattr(button, "submenu_name") else None

        def _revealed() -> bool:
            if target is None:
                return True
            ui = self._find_loaded_ui(target)
            return ui is not None and ui.isVisible()

        for _ in range(4):
            # Re-read then warp: keep the gap between parking the pointer and
            # the guard reading it as small as possible.
            center = button.mapToGlobal(button.rect().center())
            QtGui.QCursor.setPos(center)
            self._process(2)

            enter_event = QtGui.QEnterEvent(
                QtCore.QPointF(button.rect().center()),
                QtCore.QPointF(button.rect().center()),
                QtCore.QPointF(center),
            )
            self.mm.child_enterEvent(button, enter_event)
            self._process(5)

            # 8ms debounce + 16ms flag clear — poll rather than guess an
            # interval, so a busy host doesn't read as a missing reveal.
            for _ in range(6):
                self._wait(40)
                if _revealed():
                    return

    def _require_cursor(self) -> None:
        """Skip, saying why, where a cursor warp does not land (the hidden,
        private-desktop Maya): a reveal gated on the live pointer, or a menu
        placed at it, cannot be judged there. A visible owned Maya runs them;
        never ``--show`` beside a person's session, which moves their pointer."""
        if not getattr(self, "_cursor_warps", True):
            self.skipTest("the cursor cannot be placed on this desktop (a hidden Maya): run in a visible owned Maya")

    def _cursor_str(self) -> str:
        from qtpy import QtGui

        p = QtGui.QCursor.pos()
        return f"({p.x()},{p.y()})"

    # ── assertions ──────────────────────────────────────────────────

    def _assert_visible(self, name: str):
        ui = self._find_loaded_ui(name)
        self.assertIsNotNone(ui, f"UI not loaded: {name!r}")
        # Built on failure only — assertTrue's message argument is evaluated
        # eagerly, and this one walks the switchboard on every passing call.
        # Report the transition state too: a loaded-and-positioned but hidden
        # submenu means the reveal was scheduled and then canceled (a stray
        # leaveEvent debounce), which reads nothing like "not visible" on its
        # own — that ambiguity is what made this class of failure expensive to
        # diagnose.
        if not ui.isVisible():
            cur = self.mm.sb.current_ui
            self.fail(
                f"{ui.objectName()} not visible "
                f"(geom=({ui.x()},{ui.y()},{ui.width()},{ui.height()}); "
                f"current_ui={cur.objectName() if cur is not None else None}; "
                f"pending_transition={self.mm._pending_transition_ui is not None}; "
                f"in_transition={self.mm._in_transition}; "
                f"cursor={self._cursor_str()})"
            )
        return ui

    def _assert_on_screen(self, ui):
        """Assert the menu is fully within its screen.

        This holds *because the test controls the anchor* — ``_activate`` parks
        the pointer at the screen center immediately before the menu opens, and
        a 640x600 menu centered there fits any of our displays. It is NOT a
        guarantee the product makes in general: nav windows deliberately opt out
        of the on-screen clamp (``ensure_on_screen=False``) so the directional
        flick stays pinned to the gesture origin, which means a menu invoked
        near a monitor edge legitimately clips. If this assertion fails, suspect
        the anchor drifted before the menu opened — do NOT "fix" it by clamping
        the nav windows; that re-breaks the gesture.
        """
        from qtpy import QtCore, QtWidgets

        self._require_cursor()  # the menu opens at the parked pointer
        # Use GLOBAL geometry: the menu UI is a child of the MarkingMenu, so
        # ui.x()/y() are parent-relative, not screen coordinates.
        top_left = ui.mapToGlobal(QtCore.QPoint(0, 0))
        x, y, w, h = top_left.x(), top_left.y(), ui.width(), ui.height()

        # Check against the screen the menu actually opened on, not the host
        # window's screen. On multi-monitor the menu opens on the cursor's
        # screen (which need not match parent.screen()) — so pinning the
        # assertion to parent.screen() made it depend on the physical monitor
        # layout. (The warp itself lands exactly, including on a secondary
        # monitor with a negative origin — measured. Don't re-diagnose a
        # flaky reveal as an unhonored setPos; see _hover_button.)
        center = QtCore.QPoint(x + w // 2, y + h // 2)
        screen = (
            QtWidgets.QApplication.screenAt(center)
            or ui.screen()
            or self.parent.screen()
        )
        ag = screen.availableGeometry()
        sx, sy, sw, sh = ag.x(), ag.y(), ag.width(), ag.height()

        cropped = []
        if y < sy:
            cropped.append(f"top by {sy - y}px")
        if x < sx:
            cropped.append(f"left by {sx - x}px")
        if x + w > sx + sw:
            cropped.append(f"right by {(x + w) - (sx + sw)}px")
        if y + h > sy + sh:
            cropped.append(f"bottom by {(y + h) - (sy + sh)}px")
        if cropped:
            self.fail(
                f"{ui.objectName()} extends off-screen "
                f"({', '.join(cropped)}); geom=({x},{y},{w},{h}) "
                f"screen=({sx}, {sy}, {sw}, {sh})"
            )

    # ── tests ───────────────────────────────────────────────────────

    def test_cameras_lmb_shows_on_screen(self):
        """Activation key + LMB presents cameras#startmenu fully on-screen."""
        self._activate(buttons=self.LEFT)
        ui = self._assert_visible("cameras#startmenu")
        self._assert_on_screen(ui)

    def test_main_rmb_shows_on_screen(self):
        """Activation key + RMB presents main#startmenu fully on-screen."""
        self._activate(buttons=self.RIGHT)
        ui = self._assert_visible("main#startmenu")
        self._assert_on_screen(ui)

    def test_animation_submenu_appears_from_main(self):
        """Hovering 'animation' from main#startmenu reveals animation#submenu."""
        self._activate(buttons=self.RIGHT)
        main_ui = self._find_loaded_ui("main#startmenu")
        self.assertIsNotNone(main_ui, "main#startmenu did not load")

        btn = self._find_menu_button(main_ui, "animation")
        self.assertIsNotNone(
            btn, "no MenuButton with target='animation' in main#startmenu"
        )

        self._hover_button(btn)
        ui = self._assert_visible("animation#submenu")
        self._assert_on_screen(ui)

    def test_default_key_shows_hud(self):
        """The activation key with no mouse button shows hud#startmenu."""
        self._activate(buttons=0)
        ui = self._assert_visible("hud#startmenu")
        self._assert_on_screen(ui)

    # ── chord-release tolerance (real imperfect L+R timing) ─────────────

    def _send_release(self, button_mask: int, buttons_after_mask: int) -> None:
        """Send a REAL mouse release to the MarkingMenu at the live cursor — the
        Maya grab path (``mouseReleaseEvent``). ``button_mask`` is the button just
        released; ``buttons_after_mask`` the buttons still physically held."""
        from qtpy import QtCore, QtGui, QtWidgets

        gp = QtGui.QCursor.pos()
        ev = QtGui.QMouseEvent(
            QtCore.QEvent.MouseButtonRelease,
            QtCore.QPointF(self.mm.mapFromGlobal(gp)),
            QtCore.QPointF(gp),
            QtCore.Qt.MouseButton(button_mask),
            QtCore.Qt.MouseButtons(buttons_after_mask),
            QtCore.Qt.NoModifier,
        )
        QtWidgets.QApplication.sendEvent(self.mm, ev)
        self._process(2)

    def test_imperfect_both_button_release_does_not_switch_menus(self):
        """Real-world imperfect L+R release: the two buttons lift a few ms apart,
        so the first release arrives with the other still held. The chord menu
        must NOT collapse to a single-button menu (the "stays open and shifts
        while the item under the cursor never clicks" regression) — the partial is
        deferred for the tolerance window, and the within-tolerance final release
        completes the both-buttons gesture.

        This is the case the offscreen instant-fire tests missed: it requires a
        real timing gap, so it drives real release events and a real wait.
        """
        self._activate(buttons=self.LEFT | self.RIGHT)
        self._assert_visible("maya#startmenu")
        tol = self.mm.CHORD_RELEASE_TOLERANCE_MS
        # The gap below is real; the window is this menu's own and wide, as a busy machine
        # stalls past the real one and the menu then switches as designed.
        self.mm.CHORD_RELEASE_TOLERANCE_MS = 5000

        # R up first, with L still held — must be deferred (no immediate switch).
        self._send_release(self.RIGHT, self.LEFT)
        self.assertEqual(
            self.mm.sb.current_ui.objectName(),
            "maya#startmenu",
            "a partial chord release must be deferred — the menu must not switch "
            "to the remaining-button menu immediately (the shift)",
        )

        # L up within the tolerance → the both-buttons release completes.
        self._wait(int(tol * 0.4))
        self._send_release(self.LEFT, 0)
        self._process(3)

        cur = self.mm.sb.current_ui
        cur_name = cur.objectName() if cur else ""
        self.assertNotIn(
            cur_name,
            ("cameras#startmenu", "main#startmenu"),
            "an imperfect both-buttons release wrongly collapsed to a single-button "
            "menu — the 'menu stays open and shifts' regression",
        )

    def test_release_one_button_held_past_tolerance_switches(self):
        """Releasing ONE chord button and HOLDING the other past the tolerance is
        an intentional switch → the remaining-button menu appears. The tolerance
        is exactly what separates this from an imperfect both-buttons release."""
        self._activate(buttons=self.LEFT | self.RIGHT)
        self._assert_visible("maya#startmenu")
        tol = self.mm.CHORD_RELEASE_TOLERANCE_MS

        # Release R, keep L held, wait past the tolerance → switch to L (cameras).
        self._send_release(self.RIGHT, self.LEFT)
        self._wait(int(tol * 1.8))
        self._assert_visible("cameras#startmenu")

    def test_both_button_release_over_menu_button_registers_click(self):
        """THE reported bug. In maya#startmenu, hover the 'key' MenuButton (it
        reveals key#submenu and parks the cursor over its 'key' widget), then
        release BOTH buttons over it. The click must REGISTER (dispatch the nav)
        on the FIRST release — it must NOT be lost while the menu 'stays open and
        shifts'. A release over an owned item fires immediately, with NO wait for
        the tolerance window (the tolerance governs navigation over empty overlay
        only). The trailing release is swallowed by the latch, so the click
        dispatches exactly once."""
        self._activate(buttons=self.LEFT | self.RIGHT)
        maya_ui = self._assert_visible("maya#startmenu")

        key_btn = self._find_menu_button(maya_ui, "key")
        self.assertIsNotNone(
            key_btn, "no MenuButton with target='key' in maya#startmenu"
        )

        # Hover reveals key#submenu and centers its 'key' widget under the cursor.
        self._hover_button(key_btn)
        self._assert_visible("key#submenu")

        dispatched = []
        orig = self.mm._handle_widget_action

        def spy(widget, global_pos=None):
            # Record the RESULT, not just the call: `_handle_widget_action`
            # returns False for a non-interactive widget, and on that path
            # `_handle_menu_item_release` UN-LATCHES `_action_dispatched` — so a
            # declined first release lets the trailing one dispatch too. Spying
            # on the call alone cannot tell "fired" from "declined", and the
            # difference only surfaced later as the final count being 2, which
            # reads as a latch bug rather than as the hit-test missing the item.
            #
            # Appended BEFORE dispatching, then filled in: `_handle_widget_action`
            # is re-entrant by design (it pumps events on the nav-show path — see
            # the latch comment in `_handle_menu_item_release`), so recording
            # after the call would order a nested call ahead of its caller and
            # make `dispatched[0]` the INNER one. Order stays call-entry order.
            record = [widget, None]
            dispatched.append(record)
            record[1] = orig(widget, global_pos)
            return record[1]

        self.mm._handle_widget_action = spy

        # R up first (partial), L still held — owned-item release fires NOW.
        self._send_release(self.RIGHT, self.LEFT)
        self.assertTrue(
            dispatched,
            "the click over the 'key' MenuButton was not registered on the "
            "both-button release (the dead-click / 'stays open and shifts' bug)",
        )
        self.assertTrue(
            dispatched[0][1],
            "the first release resolved a NON-INTERACTIVE widget, so nothing "
            "fired: the 'key' MenuButton was not under the cursor when the "
            "release landed. Suspect the hover/submenu reveal not having settled "
            "(this test needs an otherwise idle machine — measured failing only "
            "while other suites ran concurrently), not the dispatch latch.",
        )

        # L up (final) — swallowed by the single-shot latch; no second dispatch.
        self._send_release(self.LEFT, 0)
        self.assertEqual(
            len(dispatched),
            1,
            "the both-button release must dispatch the click exactly once",
        )

    def test_preload_leaves_mayas_own_menus_cold(self):
        """Warming a native-menu page never builds one of Maya's own menus.

        Building one runs Maya's MEL menu builder: it switches the main
        window's menu set mid-build, Arnold and MASH load their plugins (a
        warm-up that built the Arnold menu froze the first key_show press for
        5.4 s), and a stale mapping's error reached the Script Editor at every
        startup (``NucleusCacheMenu.mel``: ``'MayaWindow|mainCacheMenu' not
        found``). The pages are pure navigation with no Slots class, so they
        warm like any other page; Maya's menu builds on its first release, when
        the switchboard resolves the name through ``MayaUiHandler``.
        """
        for name in ("cache", "arnold", "mash"):
            self.mm._warm_menu(f"{name}#submenu")
            page = self.mm.sb.loaded_ui.peek(f"{name}#submenu")
            self.assertTrue(
                page is not None and page.is_initialized, f"{name}#submenu did not warm"
            )
            self.assertIsNone(
                self.mm.sb.loaded_ui.peek(name),
                f"warming {name}#submenu built Maya's {name} menu",
            )

    def test_preload_advances_only_from_mayas_own_loop(self):
        """A tick fired inside a script's processEvents (mayatk's
        test_shot_manifest) built a page mid-test and faulted Maya: Maya's loop
        is native, so the warm-up must wait whenever Python is beneath it."""
        self.assertTrue(self.mm.host.preload_only_from_host_loop)


@unittest.skipUnless(_can_run_marking_menu_tests(), _SKIP_REASON)
class BrowserPolicyGuiTest(unittest.TestCase):
    """Launcher-surface policy + hosted-page launch delegation on real Maya's marking menu.

    The mechanism layers are unit-tested in uitk
    (``test_switchboard_browser.py::EntryFilterStructural``,
    ``test_marking_menu.py::TestMarkingMenuBrowserEntryFilter``,
    ``test_ui_handler.py`` delegation suites); this smoke test confirms they
    wire up when bound to tentacle's Maya's marking menu:

    * the UI Browser built off tentacle's switchboard never lists the
      marking-menu gesture pages (``*#startmenu*`` / ``*#submenu*``), and
    * ``UiHandler.launch`` on a gesture page routes through the marking
      menu (stacked child of the overlay) instead of re-hosting it as a
      standalone window (the "browser-launched startmenu/submenu breaks
      the marking menu" bug).
    """

    @classmethod
    def setUpClass(cls):
        from qtpy import QtWidgets

        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        from qtpy import QtWidgets
        from tentacle import Tcl

        self.parent = QtWidgets.QMainWindow()
        self.parent.resize(1280, 720)
        self.parent.show()
        self._process()
        self.mm = Tcl.build("maya", parent=self.parent)
        self._process()

    def tearDown(self):
        try:
            if self.mm._current_widget is not None:
                self.mm._current_widget.hide()
            self.mm.hide()
        except Exception:
            pass
        _delete(self.parent)
        self._process()

    def _process(self, times: int = 3) -> None:
        from qtpy import QtWidgets

        for _ in range(times):
            QtWidgets.QApplication.processEvents()

    def test_browser_excludes_gesture_pages(self):
        browser = self.mm.sb.editors.get("ui_browser")
        try:
            names = list(browser._model._names)
            self.assertTrue(names, "browser lists no entries at all")
            leaked = [n for n in names if "#startmenu" in n or "#submenu" in n]
            self.assertEqual(
                leaked,
                [],
                "marking-menu gesture pages leaked into the UI Browser",
            )
        finally:
            browser.deleteLater()
            self._process()

    def test_the_icon_editor_loads_a_ui_without_breaking_its_menu_page(self):
        """Picking a UI there builds its panel and its gesture page, unshown."""
        sb = self.mm.sb
        editor = sb.editors.get("icon_editor")
        try:
            editor.show()
            buttons = {}
            for name in editor.ui_names():
                self.assertTrue(editor.show_ui(name), name)
                self._process()
                buttons[name] = editor.table.rowCount()
            self.assertLessEqual({"calculator", "materials", "selection", "shell_xform"}, set(buttons))
            self.assertNotIn(0, buttons.values(), buttons)  # none listed in vain
            self.assertIn("selection#submenu", sb.loaded_ui.keys())
            page = sb.handlers.ui.launch("selection#submenu")
            self._process()
            self.assertIs(page.parent(), self.mm)
            self.assertIs(self.mm._current_widget, page)
        finally:
            editor.deleteLater()
            self.mm.hide()
            self._process()

    def test_launch_routes_gesture_page_through_marking_menu(self):
        page_name = "cameras#startmenu"
        ui = self.mm.sb.handlers.ui.launch(page_name)
        self._process()
        try:
            self.assertIsNotNone(ui, f"launch({page_name!r}) returned None")
            self.assertIs(
                ui.parent(),
                self.mm,
                "gesture page was standalone-hosted instead of delegated "
                "to the marking menu",
            )
            self.assertIs(self.mm._current_widget, ui)
        finally:
            self.mm.hide()
            self._process()

    def test_launch_gives_standalone_window_canonical_chrome(self):
        """A browser-style launch of a standalone tentacle panel must produce
        the marking menu's canonical window: pin chrome (not the launcher's
        hide button), parented to the host app window (not the menu overlay,
        which would drag the window down with it), and the hide-with-menu
        lifecycle wired exactly once. Regression: browser-launched tools got
        a hide button and menu-overlay parenting — whichever path touched
        the shared window first decided its behavior forever."""
        from qtpy import QtWidgets

        ui = self.mm.sb.handlers.ui.launch("symmetry")
        self._process()
        try:
            self.assertIsNotNone(ui, "launch('symmetry') returned None")
            self.assertIs(
                ui.parent(),
                self.parent,
                "standalone window must parent to the host app window, "
                "not the marking-menu overlay",
            )
            header = getattr(ui, "header", None)
            if header is None or not hasattr(header, "buttons"):
                header = ui.findChild(QtWidgets.QWidget, "header")
            self.assertIsNotNone(header, "panel has no header to assert on")
            buttons = set(getattr(header, "buttons", {}).keys())
            self.assertIn(
                "pin",
                buttons,
                f"canonical chrome (pin) missing; header has {sorted(buttons)}",
            )
            self.assertNotIn(
                "hide",
                buttons,
                "launcher-only hide button leaked onto a marking-menu window",
            )
            self.assertTrue(
                getattr(ui, "_uitk_lifecycle_wired", False),
                "hide-with-menu lifecycle was not wired",
            )
        finally:
            ui.hide()
            self._process()

    def test_every_shared_tool_opens_sticky_over_the_host_toolkit(self):
        """Each shared tool (``slots/tools/<tool>.py`` and the window
        ``ToolWindow.layout`` names) Maya serves opens the way its menu opens it, bound
        to its one Slots class over ``mtk``, sticky by the panel tag (the rule
        mayatk's own panels had by their package tag). A Preview panel's preview is
        ``mtk``'s."""
        from pathlib import Path

        import mayatk as mtk
        from _tool_window import ToolWindow
        from tentacle.tcl import Tcl

        unserved = Tcl.unserved_tools(self.mm.sb.context_tags)
        names = [tool for tool in ToolWindow.tools() if tool not in unserved]
        self.assertIn("duplicate_radial", names)
        self.assertIn("marmoset_bridge", names)
        for name in names:
            with self.subTest(tool=name):
                # A Slots class that raises as it is built is only logged (and
                # rebuilt on the next read), so the log is the check.
                with self.assertNoLogs(self.mm.sb.logger, level="ERROR"):
                    self.mm.sb.handlers.marking_menu.show(name)
                    self._process()
                ui = getattr(self.mm.sb.loaded_ui, name)
                try:
                    self.assertTrue(ui.isVisible(), "the panel did not show")
                    filepath = self.mm.sb.registry.ui_registry.get(
                        filename=name, return_field="filepath"
                    )
                    own = None if ToolWindow.brings_window(name) else ToolWindow.layout(name)
                    self.assertEqual(filepath and Path(filepath).resolve(), own)
                    slots = self.mm.sb.get_slots_instance(ui)
                    self.assertEqual(
                        type(slots).__module__, f"tentacle.slots.tools.{name}"
                    )
                    self.assertIs(slots.tk, mtk)
                    if hasattr(slots, "preview"):
                        self.assertIsInstance(slots.preview, mtk.Preview)
                    self.assertEqual(
                        self.mm.sb.handlers.ui.default_persistence(ui),
                        self.mm.sb.handlers.ui.PERSISTENCE_STICKY,
                    )
                finally:
                    ui.hide()
                    self._process()

    def test_a_tool_maya_does_not_serve_is_never_offered(self):
        """A tool ``tentacle.slots.tools.HOSTS`` keeps out of Maya is left out of
        Maya's marking menu's registration, and a former panel name (``RENAMED_FROM``: the
        tool that took it over registers instead) is no tool at all: nothing
        resolves either, so no menu, UI Browser row or ``marking_menu.show`` can
        open it."""
        from tentacle.slots.tools import RENAMED_FROM
        from tentacle.tcl import Tcl

        unserved = Tcl.unserved_tools(self.mm.sb.context_tags)
        former = sorted(name for names in RENAMED_FROM.values() for name in names)
        self.assertIn("workspace_editor", former)
        registered = set(self.mm.sb.registry.ui_registry.get("filename") or [])
        for name in unserved + former:
            with self.subTest(tool=name):
                self.assertNotIn(name, registered)
                self.assertFalse(self.mm.sb.handlers.ui.can_resolve(name))

    def test_a_composed_slots_class_binds_over_the_host_toolkit(self):
        """``slots/normals.py`` (registered by the entry point) is what the normals menu
        binds in Maya: one class for both hosts, reaching Maya through ``mtk``."""
        import mayatk as mtk

        shown = self.mm.show("normals")
        self._process()
        try:
            ui = self.mm.sb.get_ui("normals")
            slots = self.mm.sb.get_slots_instance(ui)
            self.assertEqual(type(slots).__module__, "tentacle.slots.normals")
            self.assertIs(slots.tk, mtk)
        finally:
            if shown is not None:
                shown.hide()
            self.mm.hide()
            self._process()

if __name__ == "__main__":
    unittest.main(verbosity=2)
