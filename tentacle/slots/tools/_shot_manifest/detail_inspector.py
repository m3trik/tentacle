# !/usr/bin/python
# coding=utf-8
"""The Shot Manifest's detail as an inspector, the Unity manifest's shape (revision 7): the selected line shown as a
header over a component per behavior, or the Settings panel. The table is the sheet alone.

- **Settings** (the button beside the sheet's path, as the Unity Manifest's toolbar has it): the sheet it reads, its
  template, and each behavior the steps use as a component whose choice is what Build does with it for every row (Key,
  Marker or Off: the header menu's choice too) and whose eye shows or hides its chips in the table. Choosing a line shows
  that line again.
- **A step's line** carries its column rows (its page, its voice, its going on: ``BuilderStep.made``), quiet chips the
  tool that runs the steps builds; its detail is its header (ID, name, words, Notes), a component each column row and
  its sheet rows with who builds each.
- **An object's line**: its header (name, step, Select, Notes), then a component each behavior: a tick that keeps or
  takes it here (a Local Edit), its state, its menu, what it keys, and the look values its recipe takes from a row
  (``EffectRecipe.ROW_SETTINGS``) at this object's level: one it has of its own carries the edit color's bar, its
  menu's Revert taking the sheet's again. Several object lines selected show the behaviors they share, set on each.

Pure Qt over the controller's plain values; every edit is the Local Edits' (:class:`~.manifest_editor.ManifestEditor`).
"""

import html
from typing import Dict, List, Optional, Sequence

import pythontk as ptk
from pythontk import BuilderObject, BuilderStep

from .behavior_chips import BehaviorChips, Chip
from .manifest_data import COL_ABOUT, COL_BEHAVIORS, COL_DESC, COL_STATUS, COL_STEP, EDIT_COLOR, ManifestData

__all__ = ["DetailInspectorMixin", "InspectorPane"]


class InspectorPane:
    """The detail pane: a scroll area of labels and components, read back as text (:meth:`toPlainText`) as the text view
    it replaced was. Made by :meth:`create`, so this module imports no Qt at its top."""

    @staticmethod
    def create():
        from qtpy import QtCore, QtWidgets

        class _Pane(QtWidgets.QScrollArea):
            def __init__(self):
                super().__init__()
                self.setObjectName("txt_detail")
                self.setWidgetResizable(True)
                self.setMinimumHeight(0)
                self.setFrameShape(QtWidgets.QFrame.NoFrame)
                body = QtWidgets.QWidget()
                self._layout = QtWidgets.QVBoxLayout(body)
                self._layout.setContentsMargins(6, 4, 6, 4)
                self._layout.setSpacing(4)
                self._layout.addStretch(1)
                self.setWidget(body)
                self._texts: List[str] = []

            def clear(self) -> None:
                while self._layout.count() > 1:
                    widget = self._layout.takeAt(0).widget()
                    if widget is not None:
                        widget.setParent(None)  # out of the pane at once: a search finds only what it shows
                        widget.deleteLater()
                self._texts = []

            def add(self, widget, text: str = "") -> None:
                self._layout.insertWidget(self._layout.count() - 1, widget)
                if text:
                    self._texts.append(text)

            def label(self, rich: str, plain: Optional[str] = None, parent=None, bold: bool = False):
                label = QtWidgets.QLabel(rich)
                label.setTextFormat(QtCore.Qt.RichText)
                label.setWordWrap(True)
                label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
                if bold:
                    font = label.font()
                    font.setBold(True)
                    label.setFont(font)
                text = plain if plain is not None else _plain(rich)
                if parent is None:
                    self.add(label, text)
                else:
                    parent.addWidget(label)
                    self._texts.append(text)
                return label

            def setHtml(self, rich: str) -> None:  # the empty state, as the text view said it
                self.clear()
                self.label(rich, _plain(rich))

            def toPlainText(self) -> str:
                return "\n".join(self._texts)

        return _Pane()


def _number(text: str):
    """*text* as the number it reads as (an int where whole), else as it is: a look value as the recipe takes it."""
    try:
        number = float(text)
    except (TypeError, ValueError):
        return text
    return int(number) if number.is_integer() else number


def _plain(rich: str) -> str:
    """*rich* as plain text: its tags dropped, its entities read."""
    import re

    return html.unescape(re.sub(r"<[^>]+>", "", rich.replace("<br>", "\n")))


class DetailInspectorMixin:
    """The detail inspector and the Settings panel, mixed into ``ShotManifestController``.

    Uses the controller's ``ui`` (``tbl_steps``), ``_steps``, ``_csv_path``, ``_editor``, ``_last_results``, the header
    menu's ``_behavior_mode`` / ``_set_behavior_mode`` / ``_marked_behaviors``, the chips' ``_behavior_chips`` /
    ``_chip_menu`` / ``_effect_of`` / ``_recipe_line``, the view row's ``_row_lines`` and the helper rows' ``_helper_note``.
    """

    #: The look values a behavior's recipe effect takes from a row (``EffectRecipe.ROW_SETTINGS``), by effect.
    ROW_VALUES = {"fade_in": ("fade",), "fade_out": ("fade",), "ghost": ("opacity", "fade"), "pulse": ("pulses",)}
    #: What a value's field says while the object has none of its own: the level below's.
    _BELOW = "the sheet's, else the scene's"

    # -- setup -------------------------------------------------------------------------------------

    def _setup_detail(self) -> None:
        """The inspector under the table, the two in a splitter, so the detail folds away; Settings beside the sheet's
        path."""
        from qtpy import QtCore, QtWidgets

        tree = self.ui.tbl_steps
        self._settings_open = False
        self._detail = InspectorPane.create()
        self._detail.setToolTip("The selected line: its header and a component each behavior; or Settings.")
        self._settings_button = self._make_settings_button()
        parent = tree.parentWidget() if hasattr(tree, "parentWidget") else None
        layout = parent.layout() if parent is not None else None
        index = layout.indexOf(tree) if layout is not None else -1
        if index >= 0:
            splitter = QtWidgets.QSplitter(QtCore.Qt.Vertical)
            splitter.setObjectName("split_detail")
            stretch = layout.stretch(index)
            layout.insertWidget(index, splitter, stretch)
            splitter.addWidget(tree)  # out of the layout, into the splitter over the detail
            splitter.addWidget(self._detail)
            splitter.setStretchFactor(0, 4)
            splitter.setStretchFactor(1, 2)
            splitter.setCollapsible(1, True)
            splitter.setSizes([600, 260])  # the inspector open enough to read a component (a person drags it after)
        self._detail_only = ""  # the one behavior a chip's click shows of its line; empty: every component
        self._focusing = False
        tree.itemSelectionChanged.connect(self._on_rows_chosen)
        tree.itemClicked.connect(self._on_line_clicked)
        self._show_detail()

    def _make_settings_button(self):
        """Settings: a checkable button at the end of the sheet's row (the Unity Manifest's toolbar has it beside its
        manifest), lit while the detail shows the panel."""
        from qtpy import QtWidgets

        button = QtWidgets.QPushButton("Settings")
        button.setObjectName("b_settings")
        button.setCheckable(True)
        button.setToolTip("The sheet and template it reads, and each behavior's mode for every row (Key, Marker, Off) and "
                          "its eye in the table. Choosing a line shows that line again.")
        button.toggled.connect(self._open_settings)
        row = self.ui.findChild(QtWidgets.QHBoxLayout, "file_layout")  # the sheet's row (.ui): a layout, so found by type
        if row is not None:
            row.addWidget(button)
        return button

    def _open_settings(self, open_: bool = True) -> None:
        """Show the Settings panel in the detail (the table's selection let go), or the chosen lines again."""
        self._settings_open = bool(open_)
        if not self._settings_open:
            self._detail_only = ""  # a line again: its every component
        button = getattr(self, "_settings_button", None)
        if button is not None and button.isChecked() != self._settings_open:
            button.blockSignals(True)
            button.setChecked(self._settings_open)
            button.blockSignals(False)
        if self._settings_open:
            tree = self.ui.tbl_steps
            tree.blockSignals(True)
            tree.clearSelection()
            tree.blockSignals(False)
        self._show_detail()

    def _on_rows_chosen(self) -> None:
        if self.ui.tbl_steps.selectedItems() and getattr(self, "_settings_open", False):
            self._open_settings(False)  # a line chosen: that line again
            return
        if not getattr(self, "_focusing", False):
            self._detail_only = ""  # a line chosen: its every component
        self._show_detail()

    def _on_line_clicked(self, _item, _column) -> None:
        """A click on a line already chosen, past its chips: its every component again."""
        if getattr(self, "_detail_only", ""):
            self._detail_only = ""
            self._show_detail()

    def _focus_chip(self, item, raw: str) -> None:
        """A chip's click: select its line and show its component of *raw* alone (the Unity Manifest's ``Focus``)."""
        tree = self.ui.tbl_steps
        self._settings_open = False  # first: the selection below is the chip's line, its one component kept
        if getattr(self, "_settings_button", None) is not None:
            self._settings_button.blockSignals(True)
            self._settings_button.setChecked(False)
            self._settings_button.blockSignals(False)
        self._detail_only = raw
        self._focusing = True
        try:
            tree.clearSelection()
            item.setSelected(True)
            tree.scrollToItem(item)
        finally:
            self._focusing = False
        self._show_detail()

    def _show_all_button(self, count: int) -> None:
        """Show All, under a chip's one component: the whole line again (its cells, every component)."""
        from qtpy import QtWidgets

        button = QtWidgets.QPushButton(f"Show All {count} Behaviors" if count > 1 else "Show the Whole Line")
        button.setObjectName("show_all")
        button.setToolTip("The whole line: its cells and every behavior.")

        def every():
            self._detail_only = ""
            self._show_detail()

        button.clicked.connect(every)
        self._detail.add(button, button.text())

    # -- Settings ----------------------------------------------------------------------------------

    def _used_behaviors(self) -> List[str]:
        """Every behavior the shown steps give an object, once, in the order first used."""
        seen: Dict[str, None] = {}
        for step in self._steps or ():
            for obj in getattr(step, "objects", None) or ():
                for raw in obj.behaviors:
                    seen.setdefault(raw, None)
        return list(seen)

    def _made_words(self) -> List[str]:
        """The words the shown steps make of their own cells (their page, voice and going on), once, in order."""
        seen: Dict[str, None] = {}
        for step in self._steps or ():
            for row in getattr(step, "made", None) or ():
                if row.get("word"):
                    seen.setdefault(str(row["word"]), None)
        return list(seen)

    def _eye(self, raw: str, parent) -> None:
        """A behavior's eye in Settings: its chips shown in the table, or hidden until one needs a look."""
        from qtpy import QtWidgets

        box = QtWidgets.QCheckBox("Shown in the table")
        box.setObjectName(f"shown_{raw}")
        box.setChecked(self._shows_in_table(raw))
        box.setToolTip("Shown: its chips on the lines. Hidden: until one needs a look (a warning; with Show Edited Hidden "
                       "Behaviors, an edit). A view alone: Build takes them all.")
        box.toggled.connect(lambda on, r=raw: self._set_shown_in_table(r, on))
        parent.addWidget(box)

    def _show_settings(self) -> None:
        """The Settings panel: its sheet and template, and each behavior the steps use as a component whose choice is its
        mode for every row (Key, Marker, Off: kept with the scene, as the header menu's) and whose eye shows its chips."""
        from qtpy import QtWidgets

        pane = self._detail
        pane.label("<b>Settings</b>", "Settings", bold=True)
        source = getattr(self, "_csv_path", "") or ""
        pane.label(f"Sheet: {html.escape(source) if source else 'none: the scene’s own shots'}",
                   f"Sheet: {source or 'none'}")
        mapping = getattr(self, "_mapping_name", None) or ""  # the template it is read with (the mapping picker's)
        if mapping:
            pane.label(f"Template: {html.escape(str(mapping))}", f"Template: {mapping}")
        modes = list(self.BEHAVIOR_MODES)
        for raw in self._used_behaviors():
            frame, body = self._component_frame(ManifestData.fmt_behavior(raw), "" if self._behavior_mode(raw) != "off" else "off")
            choice = QtWidgets.QComboBox()
            choice.setObjectName(f"mode_{raw}")
            for label, value in modes:
                choice.addItem(label, value)
            choice.setCurrentIndex(max(0, [v for _l, v in modes].index(self._behavior_mode(raw))))
            choice.setToolTip(self.BEHAVIOR_MODE_TIPS.get(self._behavior_mode(raw), "").format(label=ManifestData.fmt_behavior(raw)))
            choice.currentIndexChanged.connect(lambda _i, r=raw, c=choice: self._set_behavior_mode(r, c.currentData()))
            body.addWidget(choice)
            self._eye(raw, body)
            keys = self._recipe_line(self._effect_of(raw))
            if keys:
                pane.label(f"<span style='opacity:0.7'>Keys: {html.escape(keys)}</span>", f"Keys: {keys}", parent=body)
            pane.add(frame, f"{ManifestData.fmt_behavior(raw)}: {self._behavior_mode(raw)}")
        for word in self._made_words():  # a step's own rows: built by the tool that runs the steps; an eye each
            name = ptk.ManifestActions.chip(word) if ptk.ManifestActions.built_in().get(word) else word
            frame, body = self._component_frame(name, "", "built by the tool that runs the steps", name=f"task_{word}")
            self._eye(word, body)
            pane.add(frame, f"{name}: built by the tool that runs the steps")

    # -- a component -------------------------------------------------------------------------------

    def _component_frame(self, title: str, state: str, words: str = "", tick: Optional[bool] = None, on_tick=None,
                         menu=None, name: str = ""):
        """A component: a frame edged in its state's color, its tick (where it has one), its name and state, its menu
        button; returns the frame and its body's layout."""
        from qtpy import QtWidgets

        color, mark, _struck = ManifestData.chip_look(state)
        frame = QtWidgets.QFrame()
        frame.setObjectName(name or "component")
        frame.setStyleSheet(
            "QFrame#%s { border-left: 3px solid %s; background: rgba(255,255,255,0.045); border-radius: 4px; }"
            % (frame.objectName(), color or "rgba(136,136,136,0.6)")
        )
        column = QtWidgets.QVBoxLayout(frame)
        column.setContentsMargins(6, 3, 6, 4)
        column.setSpacing(2)
        top = QtWidgets.QHBoxLayout()
        top.setSpacing(6)
        if tick is not None:
            box = QtWidgets.QCheckBox()
            box.setObjectName("tick")
            box.setChecked(tick)
            box.setToolTip("On: built here. Off: taken away here, a Local Edit (the sheet is not changed).")
            if on_tick is not None:
                box.toggled.connect(on_tick)
            top.addWidget(box)
        label = QtWidgets.QLabel(f"<b>{html.escape(title)}</b>")
        top.addWidget(label)
        if words:
            said = QtWidgets.QLabel(f"<i><span style='color:{color}'>{html.escape(words)}</span></i>" if color else f"<i>{html.escape(words)}</i>")
            top.addWidget(said)
        top.addStretch(1)
        if menu is not None:
            button = QtWidgets.QToolButton()
            button.setAutoRaise(True)
            self.sb.IconManager.set_icon(button, "menu")
            button.setToolTip("Its menu: on or off here, its mode for every row, how it is keyed.")
            button.clicked.connect(lambda: menu(button))
            top.addWidget(button)
        column.addLayout(top)
        return frame, column

    # -- the detail --------------------------------------------------------------------------------

    def _show_detail(self) -> None:
        """Fill the detail: Settings (its button on), one line or several lines of one kind."""
        from qtpy.QtCore import Qt

        detail = getattr(self, "_detail", None)
        if detail is None:
            return
        detail.clear()
        if getattr(self, "_settings_open", False):
            self._show_settings()
            return
        tree = self.ui.tbl_steps
        chosen = tree.selectedItems()
        if not chosen:
            detail.setHtml("<span style='color:gray'>Select a row: its header and a component each behavior show here; "
                           "Settings, beside the sheet's path, shows each behavior's mode for every row.</span>")
            return
        item = chosen[0]
        data = item.data(0, Qt.UserRole)
        if isinstance(data, BuilderStep):
            self._show_step(data, item, len(chosen))
        elif isinstance(data, BuilderObject) and all(isinstance(i.data(0, Qt.UserRole), BuilderObject) for i in chosen):
            self._show_objects([i for i in chosen])
        elif isinstance(data, (BuilderObject, ptk.HelperRow)):
            self._show_objects([item])
        else:
            detail.label(html.escape(item.text(COL_ABOUT) or item.text(COL_DESC) or item.text(COL_STEP)))
            self._show_status(item)

    def _show_status(self, item) -> None:
        """The row's status and its issues, as its tooltip lists them."""
        status = item.text(COL_STATUS)
        if status:
            self._detail.label(f"<i>{html.escape(status)}</i>", status)
        issues = self.ui.tbl_steps.row_tooltip(item)
        if issues:
            self._detail.label(str(issues), _plain(str(issues)))

    def _show_step(self, step, item, count: int) -> None:
        """A step's header (its ID and name, its words, its status and issues, its Notes) and a component each column
        row it makes, then its sheet rows with who builds each."""
        pane = self._detail
        name = step.pass_through.get("step_name", "") or ""
        made = list(getattr(step, "made", None) or ())
        groups = self._step_rows(step)
        every = len(made) + len(groups)
        only = getattr(self, "_detail_only", "")
        alone = bool(only) and count == 1 and (only in groups or any(str(r.get("word") or "") == only for r in made))
        if alone:  # a chip's click: its behavior alone, under a line naming it
            self._breadcrumb(f"{step.step_id}  \u2022  {name or step.shot_name}", only)
        else:
            self._step_grid(step)
            self._show_status(item)
            if count == 1 and getattr(self, "_editor", None) is not None and self._editor.enabled:
                self._add_object_button(step)
        if only and count == 1 and only in groups:
            rows = groups[only]
            frame, body = self._component_frame(self._group_chip(only, rows), "", f"{len(rows)} entries, built by the tool that runs the steps",
                                                name=f"rows_{only}")
            for row in rows:
                said = str(row.get("says") or "")
                pane.label(f"• {html.escape(said)}", said, parent=body)
            pane.add(frame, f"{only}: {len(rows)} entries")
            self._show_all_button(every)
            return
        if only and count == 1 and any(str(r.get("word") or "") == only for r in made):
            made = [r for r in made if str(r.get("word") or "") == only]
        else:
            only = ""
        for row in made:
            word = str(row.get("word") or "")
            chip = ptk.ManifestActions.chip(word, settings=row.get("settings") or {}) if ptk.ManifestActions.built_in().get(word) else word
            says = ptk.ManifestActions.sentence(row, ptk.ManifestActions.built_in())  # its word's sentence, filled
            frame, body = self._component_frame(chip, "", "built by the tool that runs the steps", name=f"made_{word}")
            if says:
                pane.label(f"<span style='opacity:0.7'>{html.escape(says)}</span>", says, parent=body)
            if word == "voice":  # the narration it plays: the step's words and file, the row's to show
                for label, value in (("Voice", step.audio), ("Sound", step.pass_through.get("audio_file", ""))):
                    if value and value.strip().upper() != "N/A":
                        pane.label(f"<span style='color:gray'>{label}</span>&nbsp; {html.escape(value)}", f"{label}: {value}", parent=body)
            pane.add(frame, f"{chip}: built by the tool that runs the steps")
        if only:
            self._show_all_button(every)
            return
        for line in self._row_lines(step):
            pane.label(line, _plain(line))
        if count > 1:
            pane.label(f"<span style='color:gray'>(+{count - 1} more selected)</span>", f"(+{count - 1} more selected)")

    # -- a line's header: its cells as a property grid --------------------------------------------------

    #: Why a cell this stage does not change is text, said on a hover.
    _READ_ONLY = {
        "Step": "The step its rows are in.",
    }

    def _breadcrumb(self, where: str, raw: str) -> None:
        """The line a chip's one behavior shows under: its step (or object) and the behavior."""
        name = ptk.ManifestActions.chip(raw) if ptk.ManifestActions.built_in().get(raw) else ManifestData.fmt_behavior(raw)
        label = self._detail.label(f"<b>{html.escape(where)}</b> &nbsp;\u203a&nbsp; {html.escape(name)}", f"{where} > {name}")
        label.setObjectName("breadcrumb")

    def _step_grid(self, step) -> None:
        """*step*'s own cells as a property grid: Step, Name, Description, Notes, each Local Edits may change a field (an
        edit in the edit color, Sheet's to go back). What its rows say (its voice, its page) is their components'."""
        self._cell_grid([
            ("Step", "step", step.shot_name, "name" in step.sheet, step.sheet.get("name"), None, False),
            ("Name", "title", step.pass_through.get("step_name", ""), "title" in step.sheet, step.sheet.get("title"), None, False),
            ("Description", "description", step.description, "description" in step.sheet, step.sheet.get("description"), None, True),
            ("Notes", "notes", step.notes, "notes" in step.sheet, step.sheet.get("notes"), None, True),
        ], step, None)
        editor = getattr(self, "_editor", None)
        if editor is not None and editor.enabled:  # its lock, as the Unity Manifest's header has it
            from qtpy import QtWidgets

            locked = QtWidgets.QCheckBox("Locked")
            locked.setObjectName("locked")
            locked.setChecked(step.step_id in self._locked_step_ids())
            locked.setToolTip("Locked: Build leaves the step's shot as it is.")
            locked.setStyleSheet("QCheckBox { margin-left: 92px; }")
            locked.toggled.connect(lambda on, s=step.step_id: self._set_locked([s], on))
            self._detail.add(locked, f"Locked: {locked.isChecked()}")

    def _object_grid(self, step, obj) -> None:
        """*obj*'s cells as a property grid: Object, Step, Notes."""
        title = step.pass_through.get("step_name", "") or step.shot_name
        self._cell_grid([
            ("Object", "name", obj.name, "name" in obj.sheet, obj.sheet.get("name"), None, False),
            ("Step", None, f"{step.step_id}  \u2022  {title}", False, None, None, False),
            ("Notes", "notes", obj.notes, "notes" in obj.sheet, obj.sheet.get("notes"), None, True),
        ], step, obj)

    def _cell_grid(self, rows, step, obj) -> None:
        """A property grid of *rows*, ``(label, field, value, edited, sheet, _, multiline)``: a muted label column of one
        width and a value column; a row with a field (and Local Edits on) is editable through ``ManifestEditor.set_cell``,
        edited in the edit color with Sheet's to go back; a row with none is text, its tooltip why. An empty text row is
        left out."""
        from qtpy import QtCore, QtWidgets

        editor = getattr(self, "_editor", None)
        locked = step.step_id in self._locked_step_ids()
        editable = editor is not None and editor.enabled and not locked
        box = QtWidgets.QFrame()
        box.setObjectName("line_header")
        grid = QtWidgets.QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 4)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(2)
        grid.setColumnStretch(1, 1)
        texts = []
        r = 0
        for label, field, value, edited, sheet, _unused, multiline in rows:
            value = value or ""
            if field is None and not value.strip():
                continue
            name = QtWidgets.QLabel(label.strip())
            name.setFixedWidth(84)
            name.setStyleSheet("color: gray;")
            name.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)
            grid.addWidget(name, r, 0)
            if field is None or not editable:
                said = QtWidgets.QLabel(html.escape(value).replace("\n", "<br>"))
                said.setWordWrap(True)
                said.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
                said.setToolTip(self._READ_ONLY.get(label, "From the sheet.") if field is None
                                else "Its step is locked: unlock it to edit." if locked else "Local Edits are off.")
                if edited:
                    said.setStyleSheet(f"color: {EDIT_COLOR}; font-style: italic;")
                grid.addWidget(said, r, 1, 1, 2)
            else:
                cell = self._cell_editor(field, value, multiline, edited, step, obj)
                grid.addWidget(cell, r, 1)
                if edited:
                    back = QtWidgets.QToolButton()
                    back.setText("Sheet's")
                    back.setObjectName(f"sheets_{field}")
                    back.setToolTip(f"The sheet's {label.strip().lower()} again: {sheet or '(empty)'}")
                    back.clicked.connect(lambda _c=False, f=field, s=sheet: editor.set_cell(step, obj, f, s or ""))
                    grid.addWidget(back, r, 2, QtCore.Qt.AlignTop)
            texts.append(f"{label.strip()}: {value}")
            r += 1
        self._detail.add(box, "\n".join(texts))

    def _cell_editor(self, field: str, value: str, multiline: bool, edited: bool, step, obj):
        """One cell's field: a line (or a few lines) kept as it is left or Enter is pressed, through ``set_cell``."""
        from qtpy import QtCore, QtWidgets

        editor = self._editor
        look = f"color: {EDIT_COLOR}; font-style: italic;" if edited else ""
        if not multiline:
            line = QtWidgets.QLineEdit(value)
            line.setObjectName(f"cell_{field}")
            line.setStyleSheet(f"QLineEdit {{ {look} }}" if look else "")
            line.editingFinished.connect(lambda: line.text() != value and editor.set_cell(step, obj, field, line.text()))
            return line

        class _Lines(QtWidgets.QPlainTextEdit):
            def focusOutEvent(self, event):  # noqa: N802 -- Qt's name: left, its words are kept
                super().focusOutEvent(event)
                if self.toPlainText() != value:
                    editor.set_cell(step, obj, field, self.toPlainText())

        lines = _Lines(value)
        lines.setObjectName(f"cell_{field}")
        lines.setTabChangesFocus(True)
        lines.setFixedHeight(max(22, min(4, value.count("\n") + 1 + len(value) // 60) * 18 + 6))
        lines.setStyleSheet(f"QPlainTextEdit {{ {look} }}" if look else "")
        lines.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        return lines

    def _add_object_button(self, step) -> None:
        """Add Object, on a step's header: the object selected in the scene, then the list of what it can be given (its
        first behavior); a Local Edit (an object the sheet does not list, added here)."""
        from qtpy import QtWidgets

        button = QtWidgets.QPushButton("Add Object")
        button.setObjectName("add_object")
        button.setToolTip("Give this step an object the sheet does not list: the one selected in the scene, then its "
                          "first behavior. A Local Edit; the sheet is not changed.")
        button.clicked.connect(lambda _checked=False, s=step, b=button: self._add_object_menu(s, b))
        self._detail.add(button, button.text())

    def _add_object_menu(self, step, button) -> None:
        """The object selected in the scene, offered what it can be given (:meth:`_add_menu`); one ticked adds it."""
        names = [n for n in self.manifest_host.selected_names() if n]
        if not names:
            self._editor.refuse("Select the object in the scene first: Add Object gives the step the selection.")
            return
        if any(o.name == names[0] for o in step.objects):
            self._editor.refuse(f"'{self.manifest_host.leaf_name(names[0])}' is in '{step.shot_name}' already: give it more with its +.")
            return
        button.setProperty("choices", list(self.behaviors.list_behaviors(kind="scene")))
        self._add_menu(BuilderObject(name=names[0]), step.step_id, None, button)

    def _show_objects(self, items) -> None:
        """One object line's header and components, or the components several share (set on each)."""
        from qtpy.QtCore import Qt

        pane = self._detail
        tree = self.ui.tbl_steps
        item = items[0]
        data = item.data(0, Qt.UserRole)
        parent = item.parent()
        step = parent.data(0, Qt.UserRole) if parent is not None else None
        only = getattr(self, "_detail_only", "")
        leaf = self.manifest_host.leaf_name(data.name or "")
        has = isinstance(data, BuilderObject) and (only in data.behaviors or only in (data.sheet.get("behaviors") or ()))  # one taken away too
        if only and len(items) == 1 and has and isinstance(step, BuilderStep):
            self._breadcrumb(f"{leaf}  \u2022  {step.step_id}", only)  # a chip's click: its behavior alone
        elif isinstance(data, BuilderObject) and isinstance(step, BuilderStep) and len(items) == 1:
            self._object_grid(step, data)
            self._show_status(item)
        else:
            where = f" &nbsp;<span style='color:gray'>in {html.escape(step.step_id)}</span>" if isinstance(step, BuilderStep) else ""
            more = f" &nbsp;<span style='color:gray'>(+{len(items) - 1} more, set together)</span>" if len(items) > 1 else ""
            pane.label(f"<b>{html.escape(data.name or '')}</b>{where}{more}",
                       f"{data.name or ''}" + (f" in {step.step_id}" if isinstance(step, BuilderStep) else "")
                       + (f" (+{len(items) - 1} more, set together)" if len(items) > 1 else ""))
            if isinstance(data, ptk.HelperRow):
                pane.label(html.escape(self._helper_note(data)), self._helper_note(data))
            if len(items) == 1:
                self._show_status(item)
        lines = [(i.parent().data(0, Qt.UserRole) if i.parent() is not None else None, i.data(0, Qt.UserRole)) for i in items]
        # Every behavior of each line, those hidden in the table too (the detail is the whole line).
        shown = [self._behavior_chips(o, s.step_id) if isinstance(s, BuilderStep) and isinstance(o, BuilderObject)
                 else list(getattr(tree.itemWidget(i, COL_BEHAVIORS), "shown", ()) or ())
                 for i, (s, o) in zip(items, lines)]
        if not shown or not shown[0]:
            return
        if only and len(items) == 1 and any(c.behavior == only for c in shown[0]):
            chip = next(c for c in shown[0] if c.behavior == only)
            self._object_component(chip, lines, [chip])
            self._show_all_button(len(shown[0]))
            return
        for chip in shown[0]:
            if any(not any(c.behavior == chip.behavior for c in others) for others in shown[1:]):
                continue  # several lines: the components they share
            self._object_component(chip, lines, [next(c for c in s if c.behavior == chip.behavior) for s in shown])

    def _object_component(self, chip: Chip, lines, chips: Sequence[Chip]) -> None:
        """One behavior of the object lines: its tick (kept here, or taken away: a Local Edit on each), its state, its
        menu, what it keys, and its look values at the object's level."""
        raw = chip.behavior
        objects = [(s, o) for s, o in lines if isinstance(s, BuilderStep) and isinstance(o, BuilderObject)]
        taken = all(c.struck for c in chips)
        editable = bool(objects) and chip.state != "off"
        words = chip.line.split("(", 1)[1].rstrip(")") if "(" in chip.line else ""
        if len(chips) > 1:
            words = f"{len(chips)} lines"
        step0, obj0 = objects[0] if objects else (None, None)
        menu = (lambda button, o=obj0, s=step0: self._chip_menu(o, s.step_id, raw, button.mapToGlobal(button.rect().bottomLeft()), button)) \
            if objects and len(objects) == 1 else None
        frame, body = self._component_frame(
            ManifestData.fmt_behavior(raw) if raw not in (ptk.ManifestActions.built_in() or {}) else self._chip_name(raw, self._look_of(step0.step_id, obj0, raw) if obj0 else {}),
            chip.state, words, tick=(not taken) if editable else None,
            on_tick=(lambda on, r=raw, objs=objects: self._set_behavior_on(objs, r, on)) if editable else None,
            menu=menu, name=f"behavior_{raw}")
        keys = self._recipe_line(self._effect_of(raw))
        if keys:
            self._detail.label(f"<span style='opacity:0.7'>Keys: {html.escape(keys)}</span>", f"Keys: {keys}", parent=body)
        notes = self._row_notes(step0, obj0, raw) if len(objects) == 1 else ""
        if notes:  # its row's own, one to one with the sheet (the object's line joins those of every row that names it)
            self._detail.label(f"Notes: {html.escape(notes)}", f"Notes: {notes}", parent=body)
        if objects and not taken:
            self._look_values(body, raw, objects)
        self._detail.add(frame, f"{ManifestData.fmt_behavior(raw)}: {words}")

    @staticmethod
    def _row_notes(step, obj, raw: str) -> str:
        """The Notes of *step*'s sheet rows that give *obj* the behavior *raw* (a cell row's text: for people, never read),
        each once, in the sheet's order."""
        said = []
        for row in getattr(step, "rows", None) or ():
            text = str(row.get("text") or "").strip() if row.get("cells") else ""
            if text and any(name == obj.name and raw in (behaviors or ()) for name, behaviors in row.get("shot") or ()):
                said.append(text)
        return "; ".join(dict.fromkeys(said))

    def _set_behavior_on(self, objects, raw: str, on: bool) -> None:
        """Keep *raw* on each object line, or take it away: a Local Edit each (the table redraws after)."""
        for step, obj in objects:
            behaviors = list(obj.behaviors)
            if on and raw not in behaviors:
                behaviors.append(raw)
            elif not on and raw in behaviors:
                behaviors.remove(raw)
            else:
                continue
            self._editor.set_behaviors(step.step_id, obj, behaviors)

    # -- look values: the object's own over the sheet's and the scene's ---------------------------------

    def _own_looks(self, step, obj) -> Dict[str, Dict[str, object]]:
        """*obj*'s own look values in *step*, by behavior: its Local Edit's (none: ``{}``)."""
        home, sheet_name = ptk.ManifestEdits.anchor(step, obj)
        record = self._editor.edits.object_record(home, sheet_name) or {}
        return {b: dict(s or {}) for b, s in dict(record.get("settings") or {}).items()}

    def _look_values(self, body, raw: str, objects) -> None:
        """The look values *raw*'s recipe takes from a row, each a field at the object's level: the value it builds by
        (its own, else its row's), barred in the edit color where its own, its menu's Revert taking the sheet's again;
        a value set is set on each object line."""
        from qtpy import QtCore, QtWidgets

        names = self.ROW_VALUES.get(self._effect_of(raw) or "", ())
        if not names:
            return
        step0, obj0 = objects[0]
        looks = self._look_of(step0.step_id, obj0, raw)
        for name in names:
            row = QtWidgets.QHBoxLayout()
            row.addWidget(QtWidgets.QLabel(ManifestData.fmt_behavior(name)))
            field = QtWidgets.QLineEdit()
            field.setObjectName(f"look_{raw}_{name}")
            values = {str(self._look_of(s.step_id, o, raw).get(name, "")) for s, o in objects}
            field.setText(str(looks.get(name, "")) if len(values) == 1 else "")
            field.setPlaceholderText("differs" if len(values) > 1 else self._BELOW)
            own = any(name in self._own_looks(s, o).get(raw, {}) for s, o in objects)
            if own:  # its bar and its words in the one edit color
                field.setStyleSheet(f"QLineEdit {{ border-left: 2px solid {EDIT_COLOR}; color: {EDIT_COLOR}; font-style: italic; }}")
            field.setToolTip(ptk.TooltipFormat.fmt(
                title=html.escape(ManifestData.fmt_behavior(name)),
                rows=[("Level", "this object's own (a Local Edit)" if own else self._BELOW)],
                hint="Right-click: Revert to the sheet's."))
            field.editingFinished.connect(lambda r=raw, n=name, f=field, objs=objects: self._set_look(objs, r, n, f.text().strip() or None))
            field.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
            field.customContextMenuRequested.connect(
                lambda _pos, r=raw, n=name, f=field, objs=objects: self._look_menu(objs, r, n, f))
            row.addWidget(field, 1)
            body.addLayout(row)
            self._detail._texts.append(f"{name} {looks.get(name, '')}" + (" (own)" if own else ""))

    def _look_menu(self, objects, raw: str, name: str, field) -> None:
        from qtpy import QtWidgets

        menu = QtWidgets.QMenu(field)
        own = any(name in self._own_looks(s, o).get(raw, {}) for s, o in objects)
        action = menu.addAction("Revert to the Sheet's")
        action.setEnabled(own)
        action.triggered.connect(lambda: self._set_look(objects, raw, name, None))
        menu.exec_(field.mapToGlobal(field.rect().bottomLeft()))
        menu.deleteLater()  # closed, picked or not: never kept on the field

    def _set_look(self, objects, raw: str, name: str, value) -> None:
        """Give each object line its own look value *name* of *raw* (``None``: the sheet's again): one Local Edit each."""
        for step, obj in objects:
            looks = self._own_looks(step, obj).get(raw, {})
            if value is None:
                if name not in looks:
                    continue
                looks.pop(name)
            else:
                typed = _number(value)
                if looks.get(name) == typed:
                    continue
                looks[name] = typed
            self._editor.set_behaviors(step.step_id, obj, list(obj.behaviors), settings={raw: looks})

    # -- a step's column rows, on its line -------------------------------------------------------------

    @staticmethod
    def _step_rows(step) -> Dict[str, list]:
        """*step*'s sheet rows no object line of this table shows (Build keys nothing of them: a button, an answer, a
        pointer, a grab, built by the tool that runs the steps), by their behavior in the sheet's order: one chip and one
        component each behavior, its rows the entries."""
        groups: Dict[str, list] = {}
        for row in getattr(step, "rows", None) or ():
            word = str(row.get("word") or "")
            if row.get("cells") and word and not any(names for names in (row.get("shot") or ())):
                groups.setdefault(word, []).append(row)
        return groups

    @staticmethod
    def _row_chip(word: str, row) -> str:
        """A row as both manifests' chips say it (``ptk.ManifestActions.chip``: its block, its key's values)."""
        declared = ptk.ManifestActions.built_in().get(word)
        if declared is None:
            return ManifestData.fmt_behavior(word)
        settings = row.get("settings") if isinstance(row.get("settings"), dict) else {}
        return ptk.ManifestActions.chip(word, declared, settings, row)

    def _group_chip(self, word: str, rows, drawn: bool = False) -> str:
        """A behavior's one chip whose rows are several: its word, then each row's own (Unity's ``GroupText``); *drawn*: as the
        table draws it (Chip Labels: Type Only says ``×N``, Full each row's, else the first and ``+N``)."""
        head = ptk.ManifestActions.chip(word) if ptk.ManifestActions.built_in().get(word) else ManifestData.fmt_behavior(word)
        if drawn and self._chip_label() < 0:
            return self._chip_words(head, head, len(rows))
        own = []
        for row in rows:
            text = self._row_chip(word, row)
            rest = text[len(head):].strip() if text.startswith(head) else text
            if rest and rest not in own:
                own.append(rest)
        if not drawn:
            return f"{head} {', '.join(own)}" if own else head
        own = [self._chip_words(r, r) for r in own]
        if not own:
            return f"{head} \u00d7{len(rows)}"
        return f"{head} {', '.join(own)}" if self._chip_label() == 0 or len(own) == 1 else f"{head} {own[0]} +{len(own) - 1}"

    def _make_step_chips(self, tree, item, step) -> None:
        """*step*'s own rows (its page, its voice, its going on: ``BuilderStep.made``) and its rows that name no object (a
        button, an answer) as quiet chips on its line, a chip each behavior, the tool's that runs the steps; a click shows
        its component."""
        made = getattr(step, "made", None) or ()
        groups = self._step_rows(step)
        if not made and not groups:
            return
        chips = BehaviorChips()
        shown = []
        for word, rows in groups.items():
            if not self._shows_in_table(word):
                continue
            text = self._group_chip(word, rows, drawn=True)
            says = "\n".join(str(r.get("says") or "") for r in rows)
            tip = ptk.TooltipFormat.fmt(title=html.escape(text), body=html.escape(says).replace("\n", "<br>"),
                                        hint="Built by the tool that runs the steps. Click: its component, an entry each row.")
            shown.append(Chip(word, text, "", f"{text}  (built by the tool that runs the steps)", tip))
        for row in made:
            word = str(row.get("word") or "")
            known = ptk.ManifestActions.built_in().get(word)
            if not self._shows_in_table(word) and not row.get("to"):
                continue  # hidden in the table (its word's default, or the person's eye); one going elsewhere shows
            whole = ptk.ManifestActions.chip(word, settings=row.get("settings") or {}) if known else ManifestData.fmt_behavior(word)
            text = self._chip_words(whole, ptk.ManifestActions.chip(word) if known else whole)
            says = ptk.ManifestActions.sentence(row, ptk.ManifestActions.built_in()) if known else ""
            tip = ptk.TooltipFormat.fmt(title=html.escape(text), body=html.escape(says),
                                        hint="Made from the step's own cells; built by the tool that runs the steps.")
            shown.append(Chip(word, text, "", f"{text}  (built by the tool that runs the steps)", tip))
        chips.set_chips(shown, plus=False)
        chips.chip_clicked.connect(lambda raw, _pos, i=item: self._focus_chip(i, raw))
        tree.setItemWidget(item, COL_BEHAVIORS, chips)
