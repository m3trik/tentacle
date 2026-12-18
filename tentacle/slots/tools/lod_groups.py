# !/usr/bin/python
# coding=utf-8
"""LOD Groups: make LOD groups and manage the ones the scene holds.

One Slots class for both hosts over the host toolkit's ``LodUtils``
(``self.tk``): a thin driver, holding no LOD logic. **Create** makes groups
two ways, picked on its mode combo: generated from LOD0
(``LodUtils.generate``), each level to the target typed for it and held to
the deviations typed, or of selected meshes as its levels
(``LodUtils.create_group``). Its fields are read, and marked while they
are typed, through one set of rules (``ptk.LodChain.typed_rules``,
``Switchboard.check_fields``);
**Manage** lists the scene's (``LodUtils.groups``: a row's issues and notes
are ``ptk.LodChain``'s sentences), edits a group in its row
(``LodUtils.set_heights``, ``LodUtils.remove_levels``, ``LodUtils.rebuild``)
and acts on the highlighted ones (``LodUtils.rebuild``,
``LodUtils.conform``). The pages are uitk field modes (``FieldVisibility``)
picked on a tab row (``TabBar``).
"""

import html
from typing import Any, Callable, Dict, List, Optional

import pythontk as ptk

from tentacle import DOCS_BASE_URL, Slots


class LodGroupsSlots(Slots, ptk.LoggingMixin):
    """The LOD Groups panel."""

    HELP_SPEC = {
        "title": "LOD Groups",
        "body": (
            "Makes and manages LOD groups, in the names (<i>name_LOD0</i>, <i>_LOD1</i> ...) and switch heights "
            "game engines read."
        ),
        "sections": [
            (
                "Create",
                [
                    "<b>Generate from LOD0</b>: each selected mesh becomes LOD0 over reduced copies.",
                    "<b>Targets</b>: per level, a percent of LOD0 (<i>50%, 25%</i>) or a count "
                    "(<i>5000</i>). Blank: the lightest Mesh Deviation allows.",
                    "<b>Mesh Deviation</b>: how far a level may stray: one value, or one per level. "
                    "Targets past it are raised.",
                    "<b>Part Deviation</b>: how far a small part may stray before a level drops it; the same.",
                    "A red field: hover for why.",
                    "<b>Group Selected as Levels</b>: modeled meshes become one group, detailed first.",
                ],
            ),
            (
                "Manage",
                [
                    "The scene's groups; hover for triangles.",
                    "Double-click: <b>LODs</b> adds or removes levels, <b>Switch %</b> edits; a deleted "
                    "value removes its level.",
                    "Right-click: <b>Rebuild Levels</b>, <b>Conform</b>, <b>Reset Heights</b>.",
                ],
            ),
        ],
        "notes": [
            "The <b>Scene Exporter</b> ships these; its LODs row picks levels.",
            "Skinned, animated or instanced meshes need modeled levels.",
        ],
    }

    DOCS_URL = DOCS_BASE_URL + "docs/tools/lod_groups.md"

    #: The pages, in tab order: ``(mode, tab label, tooltip)``.
    PAGES = (
        ("create", "Create", "Make LOD groups from the selected meshes."),
        ("manage", "Manage", "The LOD groups the scene holds: check them, edit their switch heights, conform them."),
    )

    #: The Targets field: each lower level's target as typed, and its unit
    #: with it (``ptk.MeshReduction.TARGET_UNITS``): a ``%`` anywhere makes the
    #: list percents of LOD0 (``50%, 25%``), a list without one is triangle
    #: counts (``5000, 1000``). One field, so no unit picker and no list per
    #: unit. Create states no switch heights: a group's are Manage's
    #: Switch % cell, their one home.
    TARGETS = "txt000"

    #: The Mesh Deviation field: how far a level may stray from LOD0, one for
    #: every level, one per level, or none (``ptk.LodChain.check_deviation``).
    LIMIT = "txt003"

    #: The lists that take pinned values, ``{field: its settings key}``: a
    #: budget or a limit used again (a platform's, an asset class's) is
    #: pinned on its field. uitk keeps a list per host under one key.
    PINS = {
        "txt000": "lod_groups_targets",
        "txt003": "lod_groups_max_deviation",
        "txt004": "lod_groups_part_deviation",
    }

    #: Part Deviation: how far a small part of a combined mesh may stray
    #: from its own form before a level is left without it
    #: (``LodUtils.generate``'s *part_deviation*, a percent of the part's
    #: size, one for every level or one per level,
    #: ``ptk.MeshReduction.PART_LIMIT`` as the panel opens; blank: ``None``,
    #: no part is left out).
    PARTS = ("part_deviation", "txt004")

    #: Create's mode combo and its modes, in order: ``(mode, label,
    #: tooltip)``. Only the picked mode's fields show (:meth:`_bind_pages`).
    MODE = "cmb000"
    MODES = (
        (
            "generate",
            "Generate from LOD0",
            "Each selected mesh becomes LOD0 over reduced copies, to the targets and deviations below.",
        ),
        (
            "group",
            "Group Selected as Levels",
            "Meshes you made become the levels of one group, most detailed first. Nothing is reduced.",
        ),
    )

    #: The preset row above Generate LODs: uitk's preset template over the
    #: fields :meth:`preset_fields` names.
    PRESET = "cmb001"

    @classmethod
    def preset_fields(cls) -> tuple:
        """What a preset holds (the header menu's Presets): Create's
        settings and nothing else of the panel, by widget name."""
        return (cls.TARGETS, cls.LIMIT, cls.PARTS[1], *cls.OPTIONS.values())

    #: Create's switches, ``{LodUtils.generate keyword: its widget}``. One the
    #: host's generator does not honor (``LodUtils.GENERATE_OPTIONS``) hides
    #: its widget.
    OPTIONS = {
        "preserve_borders": "chk000",
        "preserve_hard_edges": "chk001",
        "preserve_uv_borders": "chk002",
    }

    #: The Manage table's columns (tbl_groups): the group, how many levels it
    #: holds (each one's triangles are on the row's tooltip; edited in place
    #: to remove or add levels), where it switches (edited in place) and its
    #: state.
    COLUMNS = ("Group", "LODs", "Switch %", "State")
    LEVELS_COLUMN, SWITCH_COLUMN = 1, 2

    #: A row's state: ``(cell word, ptk.Palette.status tier)``, worst first.
    STATES = {"issues": ("issue", "error"), "notes": ("note", "warn"), None: ("ok", "valid")}

    #: How long Undo / Redo steps must stop before the table reads the scene
    #: again: a held Ctrl+Z is a step per key repeat.
    UNDO_SETTLE_MS = 300

    def __init__(self, switchboard):
        super().__init__(switchboard)
        self.ui = self.sb.loaded_ui.lod_groups
        self._rows: List[Dict[str, Any]] = []
        self._fields = None
        self._modes = None
        self._timers: Dict[str, Any] = {}
        # The groups live in the scene, so the table follows it. Each
        # subscribe is guarded: an event a host lacks must not block the panel.
        jobs = self.tk.ScriptJobManager.instance()
        handlers = dict.fromkeys(("SceneOpened", "NewSceneOpened"), self._scene_opened)
        handlers.update(Undo=self._scene_undone, Redo=self._scene_undone)
        for event, handler in handlers.items():
            try:
                jobs.subscribe(event, handler, owner=self)
            except Exception as error:  # noqa: BLE001 -- never block the panel
                self.logger.debug(f"scene event {event!r} unavailable ({error})")
        jobs.connect_cleanup(self.ui, owner=self)

    # ------------------------------------------------------------------
    # Header and pages
    # ------------------------------------------------------------------

    def header_init(self, widget) -> None:
        """Configure the header: its refresh button reads the scene's groups
        again."""
        widget.config_buttons("refresh", "collapse", "hide")
        widget.refresh_requested.connect(self.refresh)
        widget.set_help_text(self.HELP_SPEC, url=self.DOCS_URL)

    def cmb000_init(self, widget) -> None:
        """Create's mode combo (:attr:`MODES`); the window restores the mode
        it was left on."""
        if not widget.is_initialized:
            widget.add([(label, mode) for mode, label, _tip in self.MODES])
            for index, (_mode, _label, tip) in enumerate(self.MODES):
                widget.setItemData(index, tip, self.sb.QtCore.Qt.ToolTipRole)

    def cmb001_init(self, widget) -> None:
        """The preset combo: its pick persists through the preset folder's
        ``.active`` pointer, not as a combo index."""
        widget.restore_state = False

    def tabs_init(self, widget) -> None:
        """Fill the tab row (Create first); it restores the page it was left on.

        Re-run on every later show (``refresh_on_show``): the scene moves on
        while the panel is away, so the Manage table is read again then.
        """
        if not widget.is_initialized:
            for mode, label, tip in self.PAGES:
                widget.add_tab(label, mode, tip)
            widget.refresh_on_show = True
        if self._fields is None:
            # This instance's first sight of the row: a reloaded panel keeps
            # its widgets.
            self._bind_pages()
        else:
            self.refresh()

    def _bind_pages(self) -> None:
        """Give each page its fields and bind them to the tab row. Done while
        the panel is built, so its first show is sized for the page it opens
        on, with only the settings this host's generator honors."""
        ui = self.ui
        honored = self.tk.LodUtils.GENERATE_OPTIONS
        for option, name in (self.PARTS, *self.OPTIONS.items()):
            self.hide_unless(getattr(ui, name), option in honored)
        self._fields = self.sb.FieldVisibility(
            own_heights=True, on_change=lambda mode: self._on_mode(mode)
        )
        self._fields.define("create", [ui.page_create]).define("manage", [ui.page_manage]).bind(ui.tabs)
        # Create's presets: the page's preset row, wired once per window (a
        # reloaded panel keeps it). The fields themselves, not the window's
        # registered set: a field registers when it is first reached, and a
        # preset holds them all.
        presets = ui.presets
        if not presets.selector_wired:
            presets.setup(widgets=[getattr(ui, name) for name in self.preset_fields()])
            presets.scope = "explicit"
            presets.wire_combo(getattr(ui, self.PRESET), placeholder="Preset…")
        # Create's modes: only what this host's generator honors shows.
        settings = [ui.txt000, ui.txt003] + [
            getattr(ui, name) for option, name in (self.PARTS, *self.OPTIONS.items()) if option in honored
        ]
        self._modes = (
            self.sb.FieldVisibility()
            .define("generate", settings + [getattr(ui, self.PRESET), ui.b000])
            .define("group", [ui.b001])
            .bind(getattr(ui, self.MODE))
        )
        # Each field marked while it is out of step with the others, by the
        # rules options() reads them through. A part deviation this host does
        # not judge is blank to them.
        option, name = self.PARTS
        parts = name if option in honored else (lambda: "")
        fields = {"targets": self.TARGETS, "deviation": self.LIMIT, "part_deviation": parts}
        self.sb.check_fields(ui, fields, ptk.LodChain.typed_rules().problems)
        # Read once it shows: nothing is read while it is hidden (refresh).
        if not ui.is_initialized:
            ui.on_first_show.connect(self.refresh)

    def _on_mode(self, mode) -> None:
        """A page was picked: the Manage page reads the scene each time it shows."""
        if mode == "manage":
            self.refresh()
        else:
            self.ui.footer.setText("")

    def _managing(self) -> bool:
        return self._fields is not None and self._fields.mode == "manage"

    def show_page(self, mode: str) -> None:
        """Show the page *mode* (``"create"`` or ``"manage"``)."""
        self.ui.tabs.set_current_key(mode)

    # ------------------------------------------------------------------
    # Scene events
    # ------------------------------------------------------------------

    def _scene_opened(self, *_args) -> None:
        """A scene opened or started: read it once the events stop (a host
        may report one load twice)."""
        self._later("scene", 0, self.refresh)

    def _scene_undone(self, *_args) -> None:
        """Undo / Redo: read the scene once the steps stop."""
        self._later("scene", self.UNDO_SETTLE_MS, self.refresh)

    def _later(self, key: str, ms: int, callback: Callable[[], Any]) -> None:
        """Run *callback* *ms* after the last call under *key*, once."""
        timer = self._timers.get(key)
        if timer is None:
            timer = self._timers[key] = self.sb.QtCore.QTimer(self.ui)
            timer.setSingleShot(True)
            timer.timeout.connect(lambda: callback())
        timer.start(ms)

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    def _pin(self, widget) -> None:
        """Give a list its pinned values (:attr:`PINS`)."""
        if not widget.is_initialized:
            widget.option_box.pin(settings_key=self.PINS[widget.objectName()])

    def txt000_init(self, widget) -> None:
        """Targets: its pinned values, percents and counts in one list."""
        self._pin(widget)

    def txt003_init(self, widget) -> None:
        """Mesh Deviation: its pinned values."""
        self._pin(widget)

    def txt004_init(self, widget) -> None:
        """Part deviation: its pinned values."""
        self._pin(widget)

    def options(self) -> Dict[str, Any]:
        """Create's settings as ``LodUtils.generate`` keywords, read through
        the rules that mark the fields (``ptk.LodChain.typed_goals``): each
        level's target as typed (none typed: ``ptk.LodChain.LIGHTEST``, the
        lightest level within each max deviation), the unit it is stated in
        (percent where the field holds a ``%``, triangles otherwise), the
        max deviation (one for every level or one per level; ``None`` for
        none typed: no check), how far a small part may stray before a level
        is left without it (the same; ``None``: no part is left out), and
        the switches this host's generator honors.

        Raises:
            ValueError: Saying what the Targets list, Mesh Deviation or Part
                Deviation takes (``ptk.LodChain.typed_rules``).
        """
        honored = self.tk.LodUtils.GENERATE_OPTIONS
        option, name = self.PARTS
        judged = option in honored
        values = ptk.LodChain.typed_goals(
            targets=getattr(self.ui, self.TARGETS).text(),
            deviation=getattr(self.ui, self.LIMIT).text(),
            part_deviation=getattr(self.ui, name).text() if judged else "",
        )
        if not judged:
            del values[option]
        for option, name in self.OPTIONS.items():
            if option in honored:
                values[option] = getattr(self.ui, name).isChecked()
        return values

    def _options_or_say(self, nothing: str) -> Optional[Dict[str, Any]]:
        """:meth:`options`, or ``None`` once a message box has said, under
        *nothing*, what the Targets list or a deviation field takes. A box, not
        the footer: the fields are on the Create page, and this is asked from
        Manage too."""
        try:
            return self.options()
        except ValueError as error:
            self.sb.message_box(f"<strong>{nothing}</strong>.<br>LOD Groups, Create: {html.escape(str(error))}")
            return None

    def create_lods(self) -> list:
        """Make a LOD group of each selected mesh with the Create page's
        settings (``LodUtils.generate``: one undo step) and say what was made,
        which meshes reduce no further than a count asked, which levels
        were left without small parts that broke, and which had large parts
        made again. What **Generate LODs** runs.

        Returns:
            The groups made.
        """
        if (
            self.require_selection(
                "<strong>Nothing selected</strong>.<br>Select one or more meshes to make LOD groups of."
            )
            is None
        ):
            return []
        options = self._options_or_say("No LOD group made")
        if options is None:
            return []
        ended: List[str] = []
        made = self.tk.LodUtils.generate(None, note=ended.append, **options)
        if made:
            self.sb.message_box(f"Created <hl>{len(made)}</hl> LOD group(s)." + self.noted_lines(ended))
        else:
            self.sb.message_box(
                "<strong>No LOD group made</strong>.<br>Select mesh objects (not "
                "components) that are not already LOD levels, hold no other "
                "objects, are static (not skinned, blend-shaped, animated or "
                "instanced: a level is a static copy), belong to this file (not "
                "referenced or linked), and have enough triangles for a lower "
                "level. The log says why each was left." + self.noted_lines(ended)
            )
        return made

    def b000(self, widget=None) -> None:
        """Generate LODs (:meth:`create_lods`)."""
        self.create_lods()

    def b001(self, widget=None) -> None:
        """Group Selected as Levels: the selected meshes, most detailed first,
        become the levels of one group (``LodUtils.create_group``: one undo
        step). Nothing is reduced."""
        group = self.tk.LodUtils.create_group(None)
        if group is None:
            self.sb.message_box(
                "<strong>Select two or more meshes</strong>, most detailed first, "
                "to group as the levels of one LOD group."
            )
            return
        rows = self.tk.LodUtils.groups([group])
        if rows:
            self.sb.message_box(
                f"Grouped <hl>{len(rows[0]['levels'])}</hl> levels as <hl>{rows[0]['base']}</hl>."
            )

    # ------------------------------------------------------------------
    # Manage
    # ------------------------------------------------------------------

    def tbl_groups_init(self, widget) -> None:
        """The Manage table: one row per LOD group in the scene
        (:meth:`refresh`). Highlighting rows selects their groups; LODs and
        Switch % are edited in place (:meth:`_cell_edited`); the right-click
        menu acts on the highlighted rows (:meth:`rebuild_levels`,
        :meth:`conform_selected`, :meth:`reset_heights`)."""
        if not widget.is_initialized:
            QtWidgets = self.sb.QtWidgets
            widget.setColumnCount(len(self.COLUMNS))
            widget.setHorizontalHeaderLabels(list(self.COLUMNS))
            header = widget.horizontalHeader()
            header.setStretchLastSection(False)
            header.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
            for col in range(1, len(self.COLUMNS)):
                header.setSectionResizeMode(col, QtWidgets.QHeaderView.ResizeToContents)
            widget.verticalHeader().setVisible(False)
            # No sort arrow: it costs each column 20 px of a 240 px panel. A
            # header click still sorts (the table's own), so a row is read by
            # the index its first cell carries (:meth:`_row_at`).
            widget.setSortingEnabled(False)
            widget.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
            widget.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
            # Only the LODs and Switch % cells of a group that can take the
            # edit do (their flags).
            widget.setEditTriggers(
                QtWidgets.QAbstractItemView.DoubleClicked | QtWidgets.QAbstractItemView.EditKeyPressed
            )
            widget.menu.add(
                "QPushButton",
                setText="Rebuild Levels",
                setObjectName="rebuild_levels",
                setToolTip="Remake the highlighted groups' levels under LOD0 from their LOD0, to "
                "the Create page's Targets and Mesh Deviation. Replaces the levels there now; "
                "each level left switches where it did. One undo step.",
            )
            widget.menu.add(
                "QPushButton",
                setText="Conform",
                setObjectName="conform_selected",
                setToolTip="Turn the highlighted LOD_0, LOD_1 ... container groups (Maya's "
                "Generate LOD Meshes, Houdini) into named levels, the form game engines "
                "read. One undo step.",
            )
            widget.menu.add(
                "QPushButton",
                setText="Reset Heights",
                setObjectName="reset_heights",
                setToolTip="Set the highlighted groups' switch heights to the default: "
                "50, then half the last per level. One undo step.",
            )
        # Re-wired on every init: a reloaded panel keeps the widget, not the
        # connection (the Lightmap Baker table's rule).
        prior = getattr(widget, "_lod_handlers", {})
        wired = {
            "itemSelectionChanged": self._select_groups,
            "itemChanged": self._cell_edited,
            "context_menu_about_to_show": self._fit_menu,
        }
        for name, handler in wired.items():
            signal = getattr(widget, name)
            if name in prior:
                try:
                    signal.disconnect(prior[name])
                except (TypeError, RuntimeError):
                    pass
            signal.connect(handler)
        widget._lod_handlers = wired

    def refresh(self, tally: bool = True) -> None:
        """Read the scene's LOD groups onto the Manage table and, with
        *tally*, say how many there are and in what state. Nothing is read
        while the Create page shows or the panel is hidden. The footer's
        sentences are kept short: it is 240 px wide and elides the rest."""
        if not self._managing() or not self.ui.isVisible():
            return
        try:
            rows = self.tk.LodUtils.groups()
        except Exception as error:  # noqa: BLE001 -- a page change never raises
            self.logger.warning(f"Could not read the scene's LOD groups: {error}")
            self.ui.footer.setText("Could not read the LOD groups.", level="error")
            return
        self._fill(rows)
        if tally:
            self.ui.footer.setText(*self._tally(rows))

    def _reread(self) -> None:
        """:meth:`refresh`, leaving the footer's sentence up."""
        self.refresh(tally=False)

    @classmethod
    def _state(cls, row: Dict[str, Any]) -> tuple:
        """``(cell word, palette tier)`` for *row*: its worst condition."""
        return cls.STATES[next((key for key in ("issues", "notes") if row.get(key)), None)]

    @classmethod
    def _tally(cls, rows: List[Dict[str, Any]]) -> tuple:
        """The footer's ``(text, level)`` for *rows*."""
        if not rows:
            return "No LOD groups in the scene.", None
        words = [cls._state(row)[0] for row in rows]
        counts = [
            f"{words.count(word)} {word}{'s' if words.count(word) != 1 else ''}"
            for word in ("issue", "note")
            if word in words
        ]
        text = f"{len(rows)} LOD group{'s' if len(rows) != 1 else ''}"
        level = "error" if "issue" in words else "warning" if "note" in words else None
        return (f"{text}: {', '.join(counts)}." if counts else f"{text}."), level

    @staticmethod
    def _key(row: Dict[str, Any]) -> tuple:
        """What names *row*'s group from one read of the scene to the next."""
        return (row["parent"], row["base"], row["form"])

    @staticmethod
    def _editable(row: Dict[str, Any]) -> bool:
        """Whether *row*'s switch heights can be set: a valid group with a
        node of its own to hold them."""
        return row.get("node") is not None and not row["issues"] and len(row["heights"]) > 1

    @staticmethod
    def _counted(row: Dict[str, Any]) -> bool:
        """Whether *row*'s levels can be removed and added: named levels,
        each present, under a node of their own. One whose levels do not
        fall counts: removing one may be its fix."""
        return row["form"] == "names" and row.get("node") is not None and len(row["nodes"]) > 1 and None not in row["nodes"]

    @staticmethod
    def _switch_text(row: Dict[str, Any]) -> str:
        """*row*'s Switch % cell: where each level but the last hands over,
        in percent of the screen height."""
        if not row["heights"]:
            return "-"
        return ", ".join(f"{percent:g}" for percent in ptk.LodChain.to_fbx_thresholds(row["heights"]))

    def _tooltip(self, row: Dict[str, Any]) -> str:
        """*row*'s tooltip: each level with its triangles, where the group
        switches, and what its state means (``ptk.LodChain``'s sentences)."""
        prefix = f"{row['base']}: "
        lines = [f"<b>{html.escape(row['base'])}</b>"]
        for index, (path, count) in enumerate(zip(row["levels"], row["triangles"])):
            if path is None:
                lines.append(f"LOD{index}: missing")
                continue
            triangles = f"{count:,} triangles" if count is not None else "no mesh of its own"
            lines.append(f"{html.escape(str(path).rsplit('|', 1)[-1])}: {triangles}")
        if row["heights"]:
            cull = row["heights"][-1]
            lines.append(
                f"Switches at {self._switch_text(row)}% of the screen height"
                + (f", culled below {cull * 100:g}%." if cull else ".")
            )
        for key, word in (("issues", "Issue"), ("notes", "Note")):
            for sentence in row[key]:
                sentence = sentence[len(prefix) :] if sentence.startswith(prefix) else sentence
                # Escaped: a sentence names forms in angle brackets (LOD_<n>).
                lines.append(f"<b>{word}</b>: {html.escape(sentence)}")
        return "<br>".join(lines)

    def _fill(self, rows: List[Dict[str, Any]]) -> None:
        """Write *rows* (``LodUtils.groups``) into the Manage table. Written
        with signals blocked: a refill is neither an edit nor a selection, and
        the groups highlighted before are highlighted again."""
        table = self.ui.tbl_groups
        QtWidgets, QtGui, Qt = self.sb.QtWidgets, self.sb.QtGui, self.sb.QtCore.Qt
        colors = ptk.Palette.status()
        kept = {self._key(row) for row in self._selected()}
        blocked = table.blockSignals(True)
        self._rows = list(rows)
        table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            levels = str(sum(1 for level in row["levels"] if level is not None))
            word, tier = self._state(row)
            tip = self._tooltip(row)
            for col, value in enumerate((row["base"], levels, self._switch_text(row), word)):
                item = QtWidgets.QTableWidgetItem(value)
                flags = Qt.ItemIsSelectable | Qt.ItemIsEnabled
                if (col == self.SWITCH_COLUMN and self._editable(row)) or (
                    col == self.LEVELS_COLUMN and self._counted(row)
                ):
                    flags |= Qt.ItemIsEditable
                item.setFlags(flags)
                item.setToolTip(tip)
                if col:
                    item.setTextAlignment(Qt.AlignCenter)
                else:
                    item.setData(Qt.UserRole, r)
                if col == len(self.COLUMNS) - 1 and colors[tier][0]:
                    item.setForeground(QtGui.QColor(colors[tier][0]))
                table.setItem(r, col, item)
        model, select = table.selectionModel(), self.sb.QtCore.QItemSelectionModel
        table.clearSelection()
        for r, row in enumerate(rows):
            if self._key(row) in kept:
                model.select(table.model().index(r, 0), select.Select | select.Rows)
        table.blockSignals(blocked)

    def _row_at(self, table_row: int) -> Optional[Dict[str, Any]]:
        """The group the table's row *table_row* shows, wherever a sort put it."""
        item = self.ui.tbl_groups.item(table_row, 0)
        index = item.data(self.sb.QtCore.Qt.UserRole) if item is not None else None
        return self._rows[index] if isinstance(index, int) and index < len(self._rows) else None

    def _selected(self) -> List[Dict[str, Any]]:
        """The highlighted rows' groups, in table order."""
        picked = sorted({index.row() for index in self.ui.tbl_groups.selectedIndexes()})
        return [row for row in map(self._row_at, picked) if row is not None]

    def _select_groups(self) -> None:
        """Select the highlighted rows' groups in the scene: each group's
        node, or its levels where it has none."""
        rows = self._selected()
        if not rows:
            return
        nodes = []
        for row in rows:
            nodes += [row["node"]] if row["node"] is not None else [n for n in row["nodes"] if n is not None]
        self._act(lambda: self.tk.CoreUtils.select(nodes), refresh=False)

    def _fit_menu(self) -> None:
        """Fit the table menu to the highlighted rows, just before it opens."""
        rows = self._selected()
        menu, QPushButton = self.ui.tbl_groups.menu, self.sb.QtWidgets.QPushButton
        for name, enabled in (
            ("rebuild_levels", any(self._rebuilds(row) for row in rows)),
            ("conform_selected", any(self._conforms(row) for row in rows)),
            ("reset_heights", any(self._editable(row) for row in rows)),
        ):
            item = menu.findChild(QPushButton, name)
            if item is not None:
                item.setEnabled(enabled)

    @staticmethod
    def _rebuilds(row: Dict[str, Any]) -> bool:
        """Whether Rebuild Levels remakes *row*'s levels: named levels under
        a node of their own, with a LOD0 to make them from. One whose levels
        do not fall counts: remaking them is its fix."""
        return row["form"] == "names" and row.get("node") is not None and row["nodes"][:1] not in ([], [None])

    @staticmethod
    def _conforms(row: Dict[str, Any]) -> bool:
        """Whether Conform turns *row*'s group into named levels."""
        return row["form"] == "containers" and not row["issues"] and row.get("node") is not None

    def _act(self, change: Callable[[], Any], refresh: bool = True) -> Any:
        """Run *change* on the scene and read it again. A row can outlive its
        group (an undo, an edit in the outliner): what the host then raises is
        logged and said in the footer, and the table reads the scene as it is."""
        failed = False
        try:
            return change()
        except Exception as error:  # noqa: BLE001 -- said, then re-read
            self.logger.warning(f"LOD Groups: {error}")
            self.ui.footer.setText("Nothing changed (see the log).", level="error")
            failed = True
            return None
        finally:
            if failed:
                self._later("reread", 0, self._reread)
            elif refresh:
                self._later("refresh", 0, self.refresh)

    def _cell_edited(self, item) -> None:
        """A cell was edited: the group's level count (:meth:`_count_edited`)
        or its switch heights (:meth:`_switch_edited`). The table then reads
        the scene, so the cell shows what the scene holds."""
        row = self._row_at(item.row())
        if row is None:
            return
        if item.column() == self.SWITCH_COLUMN:
            self._switch_edited(row, item.text())
        elif item.column() == self.LEVELS_COLUMN:
            self._count_edited(row, item.text())

    def _refuse(self, said: str) -> None:
        """Say why an edit was not taken and put the cell back."""
        self.ui.footer.setText(said, level="error")
        self._later("refill", 0, lambda: self._fill(self._rows))

    def _switch_edited(self, row: Dict[str, Any], typed: str) -> None:
        """A Switch % cell was edited. As many falling numbers as it had set
        the group's switch heights (``LodUtils.set_heights``: one undo
        step); the old list with values deleted removes the levels those
        values were for (:meth:`_remove_levels`); anything else is refused
        with what the cell takes."""
        wanted = len(row["heights"]) - 1
        try:
            percents = ptk.StrUtils.typed_numbers(typed)
        except ValueError:
            percents = None
        example = ptk.LodChain.to_fbx_thresholds(ptk.LodChain.default_heights(wanted + 1))
        takes = f"{wanted} falling number{'s' if wanted != 1 else ''}"
        if percents is not None and len(percents) < wanted:
            try:
                gone = ptk.LodChain.dropped_switches(ptk.LodChain.to_fbx_thresholds(row["heights"]), percents)
            except ValueError:
                self._refuse(f"{row['base']}: delete a value to remove its level, or type {takes}.")
                return
            if len(gone) == wanted:
                self._refuse(f"{row['base']}: a group keeps a level under LOD0.")
            elif not self._counted(row):
                self._refuse(f"{row['base']}: conform it before removing a level.")
            else:
                self._remove_levels(row, gone)
            return
        try:
            if percents is None or len(percents) != wanted:
                raise ValueError
            heights = ptk.LodChain.from_fbx_thresholds(percents, cull=row["heights"][-1])
            ptk.LodChain.check_heights(heights)
        except ValueError:
            self._refuse(f"{row['base']}: {takes}, e.g. {', '.join(f'{percent:g}' for percent in example)}")
            return
        self._act(lambda: self.tk.LodUtils.set_heights(row["node"], heights))

    def _count_edited(self, row: Dict[str, Any], typed: str) -> None:
        """A LODs cell was edited: a lower count removes the group's lowest
        levels (:meth:`_remove_levels`), a higher one adds levels below the
        ones it has (:meth:`_add_levels`); the levels that stay are never
        remade. Anything but a count a group can hold is refused."""
        have = len(row["nodes"])
        try:
            count = int(typed.strip())
        except ValueError:
            count = 0
        if not 2 <= count <= ptk.LodChain.MAX_LEVELS:
            self._refuse(f"{row['base']}: 2 to {ptk.LodChain.MAX_LEVELS} levels.")
        elif count < have:
            self._remove_levels(row, list(range(count, have)))
        elif count > have:
            self._add_levels(row, count - have)
        else:
            self._later("refill", 0, lambda: self._fill(self._rows))

    def _remove_levels(self, row: Dict[str, Any], levels: List[int]) -> None:
        """Remove *row*'s levels numbered *levels* (``LodUtils.remove_levels``:
        one undo step) and say which went."""
        if self._act(lambda: self.tk.LodUtils.remove_levels(row["node"], levels), refresh=False) is None:
            return
        self.ui.footer.setText(f"{row['base']}: {', '.join(f'LOD{level}' for level in levels)} removed.")
        self._later("reread", 0, self._reread)

    def _add_levels(self, row: Dict[str, Any], added: int) -> None:
        """Add *added* levels below the ones *row* has, with Create's
        switches and its Mesh Deviation (``LodUtils.add_levels``: each at
        half the triangles of the level above it, reduced from LOD0; one
        undo step). What the library refuses (a last level too light for
        another) is said as it says it. The footer says how many were made,
        or that a level is not what was asked (raised to hold its shape,
        fewer made than asked, or none): the log says which."""
        options = self._options_or_say("No level added")
        if options is None:
            self._later("refill", 0, lambda: self._fill(self._rows))
            return
        del options["targets"], options["unit"]
        ended: List[str] = []
        refused: List[str] = []

        def add():
            try:
                return self.tk.LodUtils.add_levels(row["node"], added, note=ended.append, **options)
            except ValueError as error:
                refused.append(str(error))
                return None

        rebuilt = self._act(add, refresh=False)
        if refused:
            self._refuse(refused[0])
            return
        if rebuilt is None:
            return
        self.noted_lines(ended)  # logged: the footer points there
        if not rebuilt:
            self.ui.footer.setText(f"{row['base']}: no level added: see the log.", level="warning")
        elif ended:  # a level raised to hold its shape, or fewer made than asked
            self.ui.footer.setText(f"{row['base']}: added, but not as asked: see the log.", level="warning")
        else:
            self.ui.footer.setText(f"{row['base']}: {added} level{'s' if added != 1 else ''} added.")
        self._later("reread", 0, self._reread)

    def rebuild_levels(self, widget=None) -> None:
        """Rebuild Levels: the highlighted groups' levels under LOD0 are
        remade from their LOD0, to Create's targets and max deviation
        (``LodUtils.rebuild``: one undo step), and the footer says how many
        were, and how many ended short of the counts asked."""
        nodes = [row["node"] for row in self._selected() if self._rebuilds(row)]
        if not nodes:
            self.ui.footer.setText("Highlight a group of named levels first.", level="warning")
            return
        options = self._options_or_say("No level rebuilt")
        if options is None:
            return
        ended: List[str] = []
        rebuilt = self._act(lambda: self.tk.LodUtils.rebuild(nodes, note=ended.append, **options), refresh=False)
        if rebuilt is None:
            return
        self.noted_lines(ended)  # logged: the footer counts them
        said = (
            f"Rebuilt {len(nodes)} group{'s' if len(nodes) != 1 else ''}"
            if len(rebuilt) == len(nodes)
            else f"Rebuilt {len(rebuilt)} of {len(nodes)}"
        )
        if ended:
            said += f"; {len(ended)} ended short of the counts asked"
        if ended or len(rebuilt) != len(nodes):
            self.ui.footer.setText(f"{said}: see the log.", level="warning")
        else:
            self.ui.footer.setText(f"{said}.")
        self._later("reread", 0, self._reread)

    def conform_selected(self, widget=None) -> None:
        """Conform: the highlighted container groups become named levels
        (``LodUtils.conform``: one undo step)."""
        nodes = [row["node"] for row in self._selected() if self._conforms(row)]
        if not nodes:
            self.ui.footer.setText("Highlight a container group first.", level="warning")
            return
        self._act(lambda: self.tk.LodUtils.conform(nodes))

    def reset_heights(self, widget=None) -> None:
        """Reset Heights: the highlighted groups switch at the default ladder
        (``ptk.LodChain.default_heights``), as one undo step."""
        rows = [row for row in self._selected() if self._editable(row)]
        if not rows:
            self.ui.footer.setText("Highlight a valid LOD group first.", level="warning")
            return

        def reset():
            with self.tk.CoreUtils.undo_chunk("Reset LOD Heights"):
                for row in rows:
                    self.tk.LodUtils.set_heights(row["node"], ptk.LodChain.default_heights(len(row["heights"])))

        self._act(reset)
