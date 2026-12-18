# !/usr/bin/python
# coding=utf-8
"""Settings: one Slots class for both hosts.

Tentacle's own settings: the header's Package menu (Update Package, Reload
Scripts) and the uitk editor launchers. Every marking-menu binding (the key, the
menu each chord opens) and its reset is the Marking Menu Shortcuts editor's. The
updater drives pip through the host's own interpreter
(``self.tk.EnvUtils.python_executable``: mayapy, or Blender's bundled Python);
Reload Scripts is the launcher's (``Tcl.reload``), which tears tentacle down and
rebuilds it the way its host requires.
"""

import html

import pythontk as ptk

from tentacle import Slots


class SettingsSlots(Slots):
    # The distributions the updater checks and upgrades together. A fix routinely
    # ships as a dependency patch with no tentacletk bump (push.ps1 releases each
    # package independently), and pip's only-if-needed upgrade strategy would leave
    # an already-satisfied pin untouched -- so checking tentacletk alone reports
    # "up to date" while e.g. uitk stays stale.
    #
    # Fallback only. The live list is DERIVED per host by :meth:`ecosystem_dists`
    # from the installed metadata, because the DCC engines are extras: hardcoding
    # both here made a Maya install report the engine it cannot use as
    # "blendertk not installed -> X.Y.Z" and pip-install it on the next update.
    ECOSYSTEM_DISTS = ("pythontk", "uitk", "tentacletk")

    def __init__(self, switchboard):
        super().__init__(switchboard)
        self.ui = self.sb.loaded_ui.settings
        self.submenu = self.sb.loaded_ui.settings_submenu

    @classmethod
    def ecosystem_dists(cls, installed=None):
        """The distributions to check for updates in THIS host.

        Base dependencies + the running host's engine extra + ``tentacletk``, straight
        from the installed metadata (see :meth:`tentacle.Tcl.declared_dists`), so the
        set tracks ``pyproject.toml`` and never reports the other DCC's engine as
        missing. Falls back to :attr:`ECOSYSTEM_DISTS` when metadata is unreadable -- a
        source checkout, or a vendored copy -- where reporting the engine-free base beats
        reporting nothing.

        Parameters:
            installed (dict): ``{dist: version}`` as returned by
                    ``PackageManager.list_packages``. Any OTHER host's engine that is
                    already present is added, so it keeps being maintained: every
                    install made before the engines became extras hard-pinned BOTH,
                    and dropping the other one would freeze it at its installed
                    version forever. Present-only, so a missing engine is still
                    never installed.
        """
        try:
            from tentacle import Tcl

            dists = list(Tcl.declared_dists())
            if not dists:
                return cls.ECOSYSTEM_DISTS
            for host in Tcl.HOSTS:
                for dist in Tcl.engine_dists(host):
                    if dist in (installed or ()) and dist not in dists:
                        dists.append(dist)
            return tuple(dists)
        except Exception:
            return cls.ECOSYSTEM_DISTS

    def header_init(self, widget):
        """Initialize header"""
        if not widget.is_initialized:
            # Every entry is a one-shot action -- dismiss the menu once one is triggered.
            widget.menu.hide_on_trigger = True
            widget.menu.add(
                self.sb.registered_widgets.Separator,
                setTitle="Package",
            )
            widget.menu.add(
                self.sb.registered_widgets.PushButton,
                setText="Update Package",
                setObjectName="tb000",
                setToolTip="Check the Tentacle packages for updates.",
            )
            widget.menu.add(
                self.sb.registered_widgets.PushButton,
                setText="Reload Scripts",
                setObjectName="tb001",
                setToolTip="Reload Tentacle and its dependencies in the current session.",
            )

    def tb000(self):
        """Update Package"""
        self.check_for_update()

    def tb001(self):
        """Reload Scripts: tear tentacle down, reload the ecosystem in place, and
        rebuild it on the host's next idle tick (``Tcl.reload``). The host reports
        the outcome (its adapter's ``report``), never this panel, which the reload
        retires."""
        from tentacle import Tcl

        try:
            Tcl.reload()
        except Exception as error:
            self.sb.logger.error(f"Tentacle reload failed: {error}")
            self.sb.message_box(
                "<b>Reload failed.</b><br><small>{}</small>".format(
                    html.escape(str(error))
                )
            )

    def check_for_update(self):
        """Check the whole ecosystem for updates and upgrade what's outdated."""
        pkg_mgr = ptk.PackageManager(
            python_path=self.tk.EnvUtils.python_executable()
        )
        try:
            installed_all = pkg_mgr.list_packages()  # one pip call for every version
            # Concurrent, and failure-isolating: a lookup that could not reach
            # the index comes back None. Comparing against None would read as
            # "outdated", so an unknown is skipped rather than reported -- but if
            # NONE of them resolved, the check itself failed and must say so
            # instead of quietly claiming everything is current.
            dists = self.ecosystem_dists(installed_all)
            latest_all = pkg_mgr.latest_versions(dists)
            if not any(latest_all.values()):
                raise RuntimeError("could not reach the package index")

            outdated = []
            for dist in dists:
                latest = latest_all.get(dist)
                if not latest:
                    continue
                installed = installed_all.get(dist)
                if installed != latest:
                    outdated.append((dist, installed or "not installed", latest))

            if not outdated:
                this_ver = installed_all.get("tentacletk", "")
                self.sb.message_box(
                    f"<b><hl>{this_ver}</hl> is already the latest version.</b>"
                )
                return

            rows = "<br>".join(
                f"<small>{dist} {installed} → <hl>{latest}</hl></small>"
                for dist, installed, latest in outdated
            )
            # message_box buttons must be Qt StandardButton NAMES -- anything
            # else is dropped and leaves the dialog without its affirmative.
            user_choice = self.sb.message_box(
                f"<b>Update available. Install now?</b><br>{rows}", "Yes", "No"
            )
            if user_choice != "Yes":
                self.sb.message_box("<b>The update was canceled.</b>")
                return

            # One resolver run for the whole set (update() splits on whitespace).
            pkg_mgr.update(" ".join(dist for dist, _installed, _latest in outdated))
            self.sb.message_box(
                "<b>Update <hl>complete</hl>.</b><br>"
                "<small>Run Reload Scripts (or restart) to apply.</small>"
            )
        except Exception as error:
            self.sb.logger.error(f"Update check failed: {error}")
            self.sb.message_box(
                "<b>Update check failed.</b><br><small>{}</small>".format(
                    html.escape(str(error))
                )
            )

    def b020(self):
        """UI Style Editor"""
        self.sb.editors.show("style_editor")

    def b021(self):
        """Shortcut Editor"""
        self.sb.editors.show("shortcut_editor")

    def b022(self):
        """UI Browser: open the tentacle UI browser (search, show/hide registered UIs)."""
        self.sb.editors.show("ui_browser")

    def b023(self):
        """Marking Menu Shortcuts: the shortcut editor focused on the marking menu --
        its key, the menu each chord opens, repeat-last and reopen-last -- with
        Reset to Defaults in its header and a toggle to show every shortcut."""
        self.sb.editors.show("marking_menu_shortcuts")

    def b024(self):
        """Preset Editor: every tool's presets in one window -- lock, group into
        collections, back up, and import/share (uitk ``PresetEditor``)."""
        self.sb.editors.show("preset_editor")


# --------------------------------------------------------------------------------------------
# Notes
# --------------------------------------------------------------------------------------------
