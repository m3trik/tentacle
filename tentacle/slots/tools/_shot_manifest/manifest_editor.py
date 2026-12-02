# !/usr/bin/python
# coding=utf-8
"""Local Edits for the Shot Manifest panel: change the table, never the sheet.

Qt glue over :class:`pythontk.ManifestEdits`, where the rules live: steps
renamed, re-described, hidden or added; objects renamed, hidden, moved or
re-behaviored -- each recorded against the sheet's own identities and saved on
the scene's ``ShotStore.manifest_edits``, one layer per source.  The edits are
the manifest's own revision of its sheet, so they always apply and Build
follows them.  The header menu's **Edits** says how a Build treats them -- Keep
All Edits (a shot edited by hand stays as the hand left it), Rebuild
Hand-Edited Shots, or Compare to Original Sheet: the sheet as delivered, shown
for comparison, read-only and Build off -- with **Reset** beside it.

The controller drives it at five seams: loading steps (:meth:`load` +
:meth:`apply`), a double-click (:meth:`begin_edit`), a committed cell
(:meth:`commit_edit`), its context menu (:meth:`add_menu_actions`) and the
header menu (:meth:`add_header_options`); the table calls :meth:`decorate`
after it is drawn. Removing the feature is removing this module and those
calls.

Host protocol (the panel controller): ``ui.tbl_steps``, ``sb``, ``logger``,
``_settings``, ``_steps`` / ``_sheet_steps``, ``_source`` / ``_csv_path``,
``_active_store()``, ``_pairing()``, ``_manifest()``, ``_edit_store()``,
``_step_is_built()``, ``_step_is_locked()`` / ``_locked_step_ids()``,
``_populate_table()``,
``_save_tree_state()`` / ``_restore_tree_state()``, ``_refresh_ranges()``,
``_apply_assessment()``, ``_last_results``, ``_reassess_soon()``,
``_hide_missing`` / ``_set_hide_missing()``, ``_rebuild_edited`` /
``_set_rebuild_edited()``, ``_update_build_button()``,
``_record_sheet_options()`` and ``_set_footer()``.

A locked step (its shot locked: final) takes no edit until it is unlocked; a
shot's member shown under its step (origin ``"member"``) is the scene's, never
an edit's.
"""

from typing import Callable, List, Optional, Tuple

import pythontk as ptk

from .manifest_data import COL_DESC, COL_NOTES, COL_START, COL_STEP, EDIT_COLOR, ERROR_COLOR


class ManifestEditor:
    """One panel's Local Edits: its edit layer, its cell editors, and the
    original-sheet view."""

    #: Settings key of the retired Local Edits on/off option (2026-10-10: the
    #: edits always apply); the controller drops it from the user's settings.
    RETIRED_SETTING = "local_edits"

    #: The header menu's Edits modes: (label, mode, tooltip).  Keep and
    #: Rebuild are kept per user (``rebuild_edited``); Compare is a view of
    #: this session.
    EDITS_MODES = (
        (
            "Keep All Edits",
            "keep",
            "Your local edits apply, and Build keeps a shot edited by hand\n"
            "since its last Build -- renamed, resized, its members or\n"
            "description changed -- as it is, its behaviors not re-keyed.",
        ),
        (
            "Rebuild Hand-Edited Shots",
            "rebuild",
            "Your local edits apply, and Build rebuilds a shot edited by hand\n"
            "since its last Build from the manifest like any other.",
        ),
        (
            "Compare to Original Sheet",
            "compare",
            "Show the sheet as it was delivered, without your local edits, to\n"
            "compare it with your manifest. Read-only: nothing edits and Build\n"
            "is off. Pick another mode to return; nothing is lost.",
        ),
    )

    def __init__(self, host):
        self.host = host
        self.edits = ptk.ManifestEdits()
        #: Showing the sheet as delivered (:meth:`view_original`): a view of
        #: this session, never saved -- a panel opens on the manifest.
        self.viewing_original = False
        self._original_mark = None  # the footer's mark of that view (_mark_original)
        self._edits_row = None
        self._cmb_edits = None
        self._btn_reset = None
        # The cell editor begin_edit opened: {"data", "column", "item", "shown", "field"}.
        self._pending: Optional[dict] = None
        tree = host.ui.tbl_steps
        tree.itemDelegate().closeEditor.connect(self._on_editor_closed)

    # ---- the original-sheet view ---------------------------------------------

    @property
    def enabled(self) -> bool:
        """Whether the edits are in force -- applied and editable: always,
        but while the original sheet is viewed (:meth:`view_original`)."""
        return not self.viewing_original

    def add_header_options(self, menu) -> None:
        """Add the Local Edits row to *menu*: the Edits combo
        (:attr:`EDITS_MODES`) and Reset beside it."""
        from qtpy import QtCore, QtWidgets
        ComboBox = self.host.sb.ComboBox

        menu.add("Separator", setTitle="Local Edits")
        row = QtWidgets.QWidget()
        hbox = QtWidgets.QHBoxLayout(row)
        hbox.setContentsMargins(0, 0, 0, 0)
        hbox.setSpacing(2)
        cmb = ComboBox(row)
        cmb.setObjectName("cmb_edits")
        cmb.restore_state = False  # its modes are kept (or not) by name
        cmb.setCurrentTextPrefix("Edits:  ")
        # As wide as its widest mode and the prefix: the menu sizes to its rows,
        # and a combo sized to no contents was cut to "Keep All Ec".
        cmb.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToContents)
        cmb.setToolTip(
            "How Build treats your edits: keep a shot edited by hand, rebuild\n"
            "it, or compare the manifest with the sheet as delivered."
        )
        for i, (label, mode, tip) in enumerate(self.EDITS_MODES):
            cmb.addItem(label, mode)
            cmb.setItemData(i, tip, QtCore.Qt.ToolTipRole)
        btn = QtWidgets.QPushButton("Reset", row)
        btn.setObjectName("btn_reset_local_edits")
        btn.setToolTip(
            "Drop every local edit of this sheet: the manifest returns to the\n"
            "sheet as delivered. Shots already built keep their changes until\n"
            "the next Build."
        )
        hbox.addWidget(cmb, 1)
        hbox.addWidget(btn)
        menu.add(row)
        self._edits_row = row  # held: a mocked menu (logic tests) parents nothing
        self._cmb_edits, self._btn_reset = cmb, btn
        self._sync_header()
        cmb.currentIndexChanged.connect(self._on_edits_mode)
        btn.released.connect(self.reset)

    def _on_edits_mode(self, index: int) -> None:
        """Apply the Edits mode picked (:attr:`EDITS_MODES`)."""
        mode = self._cmb_edits.itemData(index)
        if mode == "compare":
            self.view_original(True)
            return
        rebuild = mode == "rebuild"
        changed = rebuild != self.host._rebuild_edited
        leaving = self.viewing_original  # its redraw and re-assess judge it
        if changed:
            self.host._set_rebuild_edited(rebuild, judge=not leaving)
        self.view_original(False)

    @property
    def edits_mode(self) -> str:
        """The Edits mode in force: ``"keep"``, ``"rebuild"`` or ``"compare"``."""
        if self.viewing_original:
            return "compare"
        return "rebuild" if self.host._rebuild_edited else "keep"

    def _sync_header(self) -> None:
        """Show the Edits mode in force, and enable Reset while there are
        edits to drop and they are in force."""
        cmb = self._cmb_edits
        if cmb is not None:
            index = cmb.findData(self.edits_mode)
            if cmb.currentIndex() != index:
                cmb.blockSignals(True)
                cmb.setCurrentIndex(index)
                cmb.blockSignals(False)
        if self._btn_reset is None:
            return
        n = self.edits.count()
        self._btn_reset.setEnabled(self.enabled and n > 0)
        self._btn_reset.setText(f"Reset ({n})" if n else "Reset")

    def view_original(self, on: bool = True) -> None:
        """Show the sheet as delivered (*on*), or the manifest with its edits.

        A view for comparing, not a mode to work in: while it shows, nothing
        edits and Build is off; turning it off restores every edit -- nothing
        was dropped.  A showing assessment is judged again over the steps now
        shown.
        """
        on = bool(on)
        if on == self.viewing_original:
            return
        self.viewing_original = on
        host = self.host
        self._mark_original(on)
        self.refresh()  # the rows it now shows, drawn whatever Assess can reach
        if host._last_results:
            host._reassess_soon()  # it judged the other steps
        host._update_build_button()
        n = self.edits.count()
        if on:
            hidden = f" ({ptk.StrUtils.counted(n, 'local edit')} hidden)" if n else ""
            host._set_footer(
                f"Comparing to the original sheet{hidden}: read-only, and Build "
                "is off until you pick another Edits mode."
            )
        else:
            applied = f": {ptk.StrUtils.counted(n, 'local edit')} applied" if n else ""
            host._set_footer(f"Back to your manifest{applied}.")

    def _mark_original(self, on: bool) -> None:
        """Show the footer's mark of the original-sheet view while it shows (*on*): it stays
        whatever the footer says meanwhile (an assessment's summary replaces a message), and
        pressing it returns to the manifest. Made on first use; none without a footer to
        hold it (a harness's)."""
        from qtpy import QtWidgets

        if self._original_mark is None and on:
            footer = getattr(self.host.ui, "footer", None)
            if not isinstance(footer, QtWidgets.QWidget) or not hasattr(footer, "add_widget"):
                return
            mark = QtWidgets.QPushButton("Original Sheet  \u2715")
            mark.setObjectName("btn_original_sheet")
            mark.setToolTip(
                "Showing the sheet as delivered, without your local edits: read-only,\n"
                "and Build is off. Press to return to your manifest; nothing was lost."
            )
            mark.clicked.connect(lambda _checked=False: self.view_original(False))
            footer.add_widget(mark, side="left", background=True)
            self._original_mark = mark
        if self._original_mark is not None:
            self._original_mark.setVisible(on)

    def refuse_viewing(self, to: str = "edit") -> bool:
        """Say so and return ``True`` while the original sheet is viewed:
        nothing edits or builds there (*to*: what was asked)."""
        if not self.viewing_original:
            return False
        self.host._set_footer(
            "Comparing to the original sheet: pick another Edits mode (header "
            f"menu) to {to}.",
            color=ERROR_COLOR,
        )
        return True

    def reset(self, confirm: bool = True) -> None:
        """Drop every edit of the current source, after asking."""
        n = self.edits.count()
        if not n:
            return
        if confirm:
            answer = self.host.sb.message_box(
                f"<b>Reset {ptk.StrUtils.counted(n, 'local edit')}?</b><br>The manifest returns to "
                "the sheet as delivered; the next Build applies it.",
                "Yes",
                "No",
            )
            if answer != "Yes":
                return
        self.edits.clear()
        self._commit(f"Reset {ptk.StrUtils.counted(n, 'local edit')}: the sheet as delivered.")

    # ---- the layer -----------------------------------------------------------

    @property
    def source_key(self) -> str:
        """The source the edits belong to: the sheet's path, or ``""`` for
        the scene's own shots and detected steps.  Its layer is found by
        ``ManifestEdits.layer_key`` (the path, else the file name)."""
        return self.host._loaded_sheet()

    def load(self) -> None:
        """Read the current source's edits from the scene -- a sheet moved
        or opened through another mount finds its layer by file name."""
        self.edits = ptk.ManifestEdits.read(self.host._active_store(), self.source_key)
        self._sync_header()

    def save(self) -> None:
        """Write the current source's edits to the scene, under the sheet's
        path as it is now (``ManifestEdits.write`` re-keys a moved one), and
        how the sheet was read with them: their keys are its object names as
        that read spells them (``_record_sheet_options``)."""
        store = self.host._active_store()
        if store is None:
            return
        if self.edits.write(store, self.source_key) and self.source_key:
            self.host._record_sheet_options(store)

    def apply(self, steps: List[ptk.BuilderStep]) -> List[ptk.BuilderStep]:
        """*steps* with the edits applied -- as delivered while the original
        sheet is viewed."""
        return self.edits.apply(steps) if self.enabled else steps

    def stale(self) -> List[str]:
        """The edits the loaded sheet gives no place to (``ManifestEdits.stale``)."""
        return self.edits.stale(self.host._sheet_steps)

    def refresh(self) -> None:
        """Re-apply the edits to the loaded steps and redraw the table."""
        host = self.host
        state = host._save_tree_state()
        host._steps = self.apply(host._sheet_steps)
        host._populate_table()
        if host._steps:
            host._refresh_ranges()
        if host._last_results:
            host._apply_assessment(host._last_results)
        host._restore_tree_state(state)
        self._sync_header()

    def _commit(self, footer: str = "", then: Optional[Callable] = None) -> None:
        """Save the edits; redraw on the next event-loop turn (an edit commits
        from inside the tree's own signal), then run *then*.  A showing
        assessment is run again once the edits settle -- it judged the steps
        before the edit, and is what says whether Build has work -- with
        *footer* leading its summary."""
        from qtpy.QtCore import QTimer

        self.save()
        self._sync_header()

        def _redraw():
            host = self.host
            self.refresh()
            if footer:
                host._set_footer(footer)
            if host._last_results:
                host._reassess_soon(note=footer)
            if then is not None:
                then()

        QTimer.singleShot(0, _redraw)

    def refuse(self, problem: str) -> None:
        """Say why an edit was not taken (on the footer), and redraw the table as it was."""
        self._refuse(problem)

    def _refuse(self, problem: str) -> None:
        """Say why an edit was not taken, and redraw the cell as it was."""
        from qtpy.QtCore import QTimer

        self.host._set_footer(problem, color=ERROR_COLOR)
        QTimer.singleShot(0, self.refresh)

    def _locked(self, step) -> bool:
        """Whether *step* (a ``BuilderStep``) is locked: its shot is final, so
        its row takes no edit until it is unlocked."""
        return isinstance(step, ptk.BuilderStep) and self.host._step_is_locked(
            step.step_id
        )

    def refuse_locked(self, step) -> bool:
        """Say so and return ``True`` when *step* is locked (:meth:`_locked`)."""
        if not self._locked(step):
            return False
        self.host._set_footer(
            f"'{step.shot_name}' is locked: unlock it (right-click) to edit it.",
            color=ERROR_COLOR,
        )
        return True

    @staticmethod
    def _editable(obj) -> bool:
        """Whether *obj* is an object row Local Edits may change: one the
        sheet lists (or an edit put there) -- a shot's member shown under its
        step (origin ``"member"``) is the scene's, not the sheet's."""
        return isinstance(obj, ptk.BuilderObject) and obj.origin != "member"

    # ---- cell editing --------------------------------------------------------

    def begin_edit(self, item, column: int) -> bool:
        """Open an editor on a step's name or description, or an object's
        name; ``False`` when the cell is not Local Edits'.  ``True`` with no
        editor while the original sheet is viewed (the footer says why)."""
        from qtpy.QtCore import Qt

        data = item.data(0, Qt.UserRole)
        if isinstance(data, ptk.BuilderStep) and column == COL_STEP:
            field = "step"
        elif isinstance(data, ptk.BuilderStep) and column == COL_DESC:
            field = "title" if data.pass_through.get("step_name") else "description"  # what the cell shows
        elif self._editable(data) and column == COL_DESC:
            field = "name"  # the full name, whatever the display form
        elif column == COL_NOTES and (isinstance(data, ptk.BuilderStep) or self._editable(data)):
            field = "notes"
        else:
            return False
        obj = None if isinstance(data, ptk.BuilderStep) else data
        text = self.cell_value(data if obj is None else item.parent().data(0, Qt.UserRole), obj, field)
        step = (
            data
            if isinstance(data, ptk.BuilderStep)
            else item.parent().data(0, Qt.UserRole)
        )
        if self.refuse_viewing() or self.refuse_locked(step):
            return True
        tree = self.host.ui.tbl_steps
        self._pending = {
            "data": data,
            "column": column,
            "item": item,
            "shown": item.text(column),
            "field": field,
        }
        tree.blockSignals(True)
        try:
            item.setFlags(item.flags() | Qt.ItemIsEditable)
            item.setText(column, text)
        finally:
            tree.blockSignals(False)
        tree.editItem(item, column)
        return True

    def _on_editor_closed(self, *_args) -> None:
        """A cancelled editor: put the cell's display form back."""
        pending, self._pending = self._pending, None
        if pending is None:
            return
        tree = self.host.ui.tbl_steps
        tree.blockSignals(True)
        try:
            pending["item"].setText(pending["column"], pending["shown"])
        except RuntimeError:
            pass  # the table was redrawn meanwhile
        finally:
            tree.blockSignals(False)

    def commit_edit(self, item, column: int) -> bool:
        """Record the edit a cell editor committed; ``False`` when the change
        was not one :meth:`begin_edit` opened (a range, a repaint)."""
        from qtpy.QtCore import Qt

        pending = self._pending
        data = item.data(0, Qt.UserRole)
        if pending is None or pending["data"] is not data:
            return False
        if pending["column"] != column:
            return False
        text = item.text(column)
        field = pending["field"]
        obj = None if isinstance(data, ptk.BuilderStep) else data
        step = data if obj is None else item.parent().data(0, Qt.UserRole)
        trimmed = field in ("step", "title", "name")
        if (text.strip() if trimmed else text) == self.cell_value(step, obj, field):
            return True  # a repaint of the open cell, not the commit
        self._pending = None
        self.set_cell(step, obj, field, text)
        return True

    #: The cells a line writes over the sheet's: a step's (``step``: the shot's name; ``title``: its sheet's Step Name;
    #: ``description``; ``notes``), an object's (``name``; ``notes``).
    STEP_CELLS = ("step", "title", "description", "notes")
    OBJECT_CELLS = ("name", "notes")

    @staticmethod
    def cell_value(step, obj, field: str) -> str:
        """The cell *field* of *step* (or of its object *obj*) as the line shows it now."""
        if obj is not None:
            return obj.name if field == "name" else obj.notes
        return {"step": step.shot_name, "title": step.pass_through.get("step_name", ""), "description": step.description,
                "notes": step.notes}[field]

    def set_cell(self, step, obj, field: str, text: str) -> bool:
        """Write *text* as the cell *field* of *step* (:attr:`STEP_CELLS`) or of its object *obj* (:attr:`OBJECT_CELLS`) over
        the sheet's: a Local Edit, the one path the table's in-place editor and the detail's fields share (the Unity
        Manifest's ``SetCell``). The sheet's own value drops the edit. ``False`` (nothing recorded) while the original sheet
        is viewed, for a locked step, an empty name, or no change."""
        if field not in (self.STEP_CELLS if obj is None else self.OBJECT_CELLS):
            raise ValueError(f"'{field}' is no cell of {'a step' if obj is None else 'an object'}: one of "
                             f"{', '.join(self.STEP_CELLS if obj is None else self.OBJECT_CELLS)}")
        if self.refuse_viewing() or self.refuse_locked(step):
            return False
        now = self.cell_value(step, obj, field)
        if field in ("step", "title", "name"):
            text = text.strip()
            sheets = field == "title" and text == (step.sheet.get("title", now) or "")  # Sheet's on a name the sheet leaves empty
            if not text and not sheets:
                self._refuse(f"{'A step' if obj is None else 'An object'} needs a {'name' if field != 'step' else 'shot name'}: "
                             "write one, or Sheet's for the sheet's.")
                return False
        if text == now:
            return False
        if obj is None and field == "step":
            return self._rename_step(step, text)
        elif obj is None:
            self.edits.set_step(step.step_id, field, text, sheet=step.sheet.get(field, now))
            self._commit(f"Edited the {'name' if field == 'title' else field} of '{step.shot_name}'.")
        elif field == "name":
            return self._rename_object(step, obj, text)
        else:
            home, sheet_name = ptk.ManifestEdits.anchor(step, obj)
            self.edits.set_object(home, sheet_name, "notes", text, sheet=obj.sheet.get("notes", obj.notes))
            self._commit(f"Edited the notes of '{obj.name}'.")
        return True

    def _name_problem(self, step, name: str) -> Optional[str]:
        """Why *step* cannot be named *name*, or ``None``."""
        if not name:
            return "A step needs a name."
        folded = name.casefold()
        for other in self.host._steps + self.host._sheet_steps:
            if other.step_id == step.step_id:
                continue
            if folded in (other.step_id.casefold(), other.shot_name.casefold()):
                return f"'{name}' already names step '{other.shot_name}'."
        store = self.host._active_store()
        if store is not None:
            shot = self.host._pairing().shots.get(step.step_id)
            refused = store.name_error(
                name, shot_id=shot.shot_id if shot is not None else None
            )
            if refused:
                return refused
        return None

    def _rename_step(self, step, name: str) -> bool:
        problem = self._name_problem(step, name)
        if problem:
            self._refuse(f"Not renamed: {problem}")
            return False
        old = step.shot_name
        self.edits.set_step(
            step.step_id, "name", name, sheet=step.sheet.get("name", step.shot_name)
        )
        built = self.host._step_is_built(step.step_id)
        self._commit(
            f"Renamed '{old}' to '{name}'"
            + (" -- Build renames its shot." if built else ".")
        )
        return True

    def _rename_object(self, step, obj, name: str) -> bool:
        if any(o is not obj and o.name == name for o in step.objects):
            self._refuse(f"Not renamed: '{step.shot_name}' already lists '{name}'.")
            return False
        home, sheet_name = ptk.ManifestEdits.anchor(step, obj)
        self.edits.set_object(home, sheet_name, "name", name)
        self._commit(
            f"'{step.shot_name}' now lists '{name}' (was '{obj.name}')"
            f"{self._scene_note(name)}."
        )
        return True

    def _scene_note(self, name: str) -> str:
        """`` -- not in the scene`` (or ambiguous) for a name the store cannot
        resolve to one object; empty when it can."""
        store = self.host._active_store()
        state = store.resolve_member(name)[1] if store is not None else "found"
        if state == "missing":
            return " -- not in the scene"
        if state == "ambiguous":
            return " -- several scene objects have that name"
        return ""

    def set_behaviors(self, step_id: str, obj, behaviors: List[str], settings=None) -> bool:
        """Record *obj*'s ticked *behaviors* in step *step_id*, and with *settings*
        (``{behavior: {name: value}}``: a child the + added) each one's own look over the
        sheet's; ``False`` (nothing recorded) while the original sheet is viewed.  A behavior
        taken away takes its own settings with it.  The table redraws on the next event-loop
        turn, after the behavior menu that asked has closed."""
        step = next((s for s in self.host._steps if s.step_id == step_id), None)
        if step is None or self.refuse_viewing() or self.refuse_locked(step):
            return False
        home, sheet_name = ptk.ManifestEdits.anchor(step, obj)
        sheet = obj.sheet.get("behaviors", obj.behaviors)
        self.edits.set_object(home, sheet_name, "behaviors", behaviors, sheet=sheet)
        record = self.edits.object_record(home, sheet_name) or {}
        own = {b: s for b, s in dict(record.get("settings") or {}, **(settings or {})).items() if b in behaviors}
        if own or record.get("settings"):
            looks = obj.sheet.get("settings") or {b: dict(step.look_settings.get((obj.name, b)) or {}) for b in own}
            self.edits.set_object(home, sheet_name, "settings", own, sheet=looks)
        self._commit(f"Edited the behaviors of '{obj.name}' in '{step.shot_name}'.")
        return True

    def add_object(self, step_id: str, name: str, behaviors: List[str], settings=None) -> bool:
        """Give step *step_id* the object *name*, which the sheet does not list there, with *behaviors* (and *settings*,
        ``{behavior: {name: value}}``: a child the list added): Add Object, a Local Edit (``ManifestEdits.add_object``).
        ``False`` (nothing recorded) while the original sheet is viewed, for a locked step, or a name it lists already."""
        step = next((s for s in self.host._steps if s.step_id == step_id), None)
        if step is None or not behaviors or self.refuse_viewing() or self.refuse_locked(step):
            return False
        leaf = self.host.manifest_host.leaf_name(name)
        if any(o.name == name for o in step.objects):
            self._refuse(f"'{leaf}' is in '{step.shot_name}' already: give it more with its +.")
            return False
        self.edits.add_object(step_id, name, behaviors)
        own = {b: s for b, s in (settings or {}).items() if b in behaviors and s}
        if own:
            self.edits.set_object(step_id, name, "settings", own, sheet={})
        self._commit(f"Added '{leaf}' to '{step.shot_name}'.")
        return True

    def _placing_row(self, step_id: str, index: int):
        """``(step, row)``: step *step_id* of the table and its row *index*, or
        ``(step, None)``; ``(None, None)`` for no such step, said when it is
        locked or the original sheet is viewed."""
        step = next((s for s in self.host._steps if s.step_id == step_id), None)
        if step is None or self.refuse_viewing("swap") or self.refuse_locked(step):
            return None, None
        rows = step.rows or []
        return step, (rows[index] if 0 <= index < len(rows) else None)

    def set_swap(self, step_id: str, index: int, where: str) -> bool:
        """Make *where* the object step *step_id*'s placing row *index* happens
        at (``ManifestEdits.set_swap``): this scene's alone, marked, until the
        sheet's row names it -- the footer says the sheet's fix.  ``False``
        where nothing was recorded."""
        step, row = self._placing_row(step_id, index)
        where = str(where or "").strip()
        if row is None or not where:
            return False
        sheet = ptk.ManifestEdits.row_identity(row)[2]
        self.edits.set_swap(step_id, row, where)
        if where == sheet:
            footer = f"Back to the sheet's '{where}' in '{step.shot_name}'."
        else:
            footer = (
                f"'{where}' is where its row of '{step.shot_name}' happens now, in this scene alone: "
                f"for every tool to use it, add 'where={where}' to that row's Settings in the sheet "
                "(its menu: Copy the Sheet's Fix)."
            )
        self._commit(footer)
        return True

    def revert_swap(self, step_id: str, index: int) -> bool:
        """Drop the swap of step *step_id*'s placing row *index*: the sheet's
        object, or the row's own helper, again."""
        step, row = self._placing_row(step_id, index)
        if row is None or not self.edits.revert_swap(step_id, row):
            return False
        self._commit(f"Reverted its row of '{step.shot_name}' to the sheet's object.")
        return True

    # ---- the context menu ----------------------------------------------------

    def add_menu_actions(self, menu, item, selected: List[str] = ()) -> None:
        """Add Local Edits' actions for the row at *item* (``None``: empty
        space) to *menu*; *selected* is the selected steps' IDs. Nothing while
        the original sheet is viewed."""
        if not self.enabled:
            return
        from qtpy.QtCore import Qt

        data = item.data(0, Qt.UserRole) if item is not None else None
        self.host._menu_section(menu, "Local Edits")
        if isinstance(data, ptk.BuilderObject):
            step = item.parent().data(0, Qt.UserRole)
            if self._editable(data) and not self._locked(step):
                self._object_actions(menu, step, data)
        elif isinstance(data, ptk.BuilderStep) and not self._locked(data):
            # The selection when the clicked step is in it, else that step.
            chosen = list(selected) if data.step_id in selected else [data.step_id]
            self._step_actions(menu, data, chosen)
        if isinstance(data, ptk.BuilderStep):
            after = data
        elif isinstance(data, ptk.BuilderObject):
            after = item.parent().data(0, Qt.UserRole)
        else:
            after = self.host._steps[-1] if self.host._steps else None
        menu.addAction(
            f"Add Step After '{after.shot_name}'" if after else "Add Step",
            lambda: self.add_step(after.step_id if after else ""),
        )
        hidden = self.edits.hidden_steps()
        if hidden:
            sub = menu.addMenu(f"Show Hidden Steps ({len(hidden)})")
            for sid in hidden:
                label = self.edits.step_record(sid).get("name", sid)
                sub.addAction(label, lambda s=sid: self.hide_steps([s], False))

    def _step_actions(self, menu, step, selected: List[str]) -> None:
        name = step.shot_name
        self._hide_flyout(menu, step, selected)
        self._shot_mark(menu, step, selected)
        if self.edits.is_added(step.step_id):
            menu.addAction(f"Remove '{name}'", lambda: self.remove_step(step))
        if self.edits.step_record(step.step_id):
            menu.addAction(f"Revert '{name}'", lambda: self.revert_step(step))
        hidden = self.edits.hidden_objects(step.step_id)
        if hidden:
            sub = menu.addMenu(f"Show Hidden Objects ({len(hidden)})")
            for home, sheet_name in hidden:
                label = self.edits.object_record(home, sheet_name).get(
                    "name", sheet_name
                )
                sub.addAction(
                    label,
                    lambda h=home, n=sheet_name: self.hide_object(h, n, False),
                )

    def _shot_mark(self, menu, step, selected: List[str]) -> None:
        """A step row's "Mark as No Shot" (or, on a step that plays no
        animation, "Mark as a Shot"): a Local Edit of whether the step gets a
        shot, over the steps of *selected* in the same state (the clicked one
        alone when it is not among them).  A built step keeps its shot: Build
        never removes one, so it is never marked as none."""
        host = self.host
        built = host._pairing().shots
        to = not step.animated  # what the clicked step becomes
        by_id = {s.step_id: s for s in host._steps}
        targets = [
            sid
            for sid in selected
            if sid in by_id and by_id[sid].animated != to and not (not to and sid in built)
        ]
        label = f"'{by_id[targets[0]].shot_name}'" if len(targets) == 1 else (
            f"{len(targets)} Steps" if targets else f"'{step.shot_name}'"
        )
        act = menu.addAction(
            f"Mark {label} as {'a Shot' if to else 'No Shot'}",
            lambda: self.mark_shots(targets, to),
        )
        act.setEnabled(bool(targets))
        if not targets:
            act.setToolTip("Its shot stays: Build never removes a shot.")
        elif to:
            act.setToolTip(
                "Give the step a shot: Build places one, though the sheet names no\n"
                "animation clip for it -- a Local Edit (a redline on its Start cell)."
            )
        else:
            act.setToolTip(
                "The step plays no animation: Build makes no shot for it and places\n"
                "nothing -- a Local Edit (a redline on its Start cell)."
            )

    def mark_shots(self, step_ids: List[str], animated: bool) -> None:
        """Mark *step_ids* as steps that get a shot (*animated*) or none, each
        a Local Edit against the sheet's own reading (``BuilderStep.animated``):
        marked back to the sheet's, the edit goes."""
        by_id = {s.step_id: s for s in self.host._steps}
        for sid in step_ids:
            step = by_id.get(sid)
            if step is None:
                continue
            sheet = step.sheet.get("animated", step.animated)
            self.edits.set_step(sid, "animated", animated, sheet=sheet)
        if step_ids:
            what = "a shot" if animated else "no shot"
            self._commit(f"Marked {ptk.StrUtils.counted(len(step_ids), 'step')} as {what}.")

    def _hide_flyout(self, menu, step, selected: List[str]) -> None:
        """A step row's Hide flyout: the step, the selected steps, the steps
        of its section -- Local Edits, the built ones left out (Build never
        removes a shot) -- and the view's Steps Without a Shot."""
        host = self.host
        built = host._pairing().shots
        sub = menu.addMenu("Hide")
        sub.setToolTipsVisible(True)

        def add(label: str, step_ids: List[str], tip: str) -> None:
            hideable = [s for s in step_ids if s not in built]
            if len(step_ids) > 1 and len(hideable) < len(step_ids):
                label = f"{label} ({len(hideable)} not built)"
            act = sub.addAction(label, lambda: self.hide_steps(hideable))
            act.setEnabled(bool(hideable))
            act.setToolTip(
                tip if hideable else "A built step stays: Build never removes a shot."
            )

        add(f"'{step.shot_name}'", [step.step_id], "Leave this step out.")
        if len(selected) > 1:
            add(
                f"{len(selected)} Selected Steps",
                selected,
                "Leave the selected steps out.",
            )
        if step.section:
            section = [s.step_id for s in host._steps if s.section == step.section]
            if len(section) > 1:
                title = f"{step.section}: {step.section_title}".rstrip(": ")
                add(
                    f"Section '{title}'",
                    section,
                    f"Leave out the {len(section)} steps of section {step.section}.",
                )
        sub.addSeparator()
        act = sub.addAction("Steps Without a Shot")
        act.setCheckable(True)
        act.setChecked(host._hide_missing)
        act.setToolTip(
            "Leave out every step that has no shot, once any step has one\n"
            "(also Hide / Show above the table). A view, not an edit: Assess\n"
            "and Build skip them, and turning it off shows them again."
        )
        act.toggled.connect(host._set_hide_missing)

    def _object_actions(self, menu, step, obj) -> None:
        name = obj.name
        leaf = self.host.manifest_host.leaf_name(name)  # what the labels say; the edits keep the name
        home, sheet_name = ptk.ManifestEdits.anchor(step, obj)
        menu.addAction(
            f"Hide '{leaf}'", lambda: self.hide_object(home, sheet_name, True)
        )
        sub = menu.addMenu(f"Move '{leaf}' To")
        locked = self.host._locked_step_ids()  # final: nothing moves into one
        for target in self.host._steps:
            if target is step:
                continue
            act = sub.addAction(
                target.shot_name,
                lambda t=target: self.move_object(step, obj, t),
            )
            if target.step_id in locked or any(o.name == name for o in target.objects):
                act.setEnabled(False)
        menu.addAction(f"Rename All '{leaf}'…", lambda: self.rename_all(name))
        if obj.sheet or self.edits.object_record(home, sheet_name):
            menu.addAction(
                f"Revert '{leaf}'",
                lambda: self.revert_object(home, sheet_name, name),
            )

    # ---- the actions ---------------------------------------------------------

    def add_step(self, after: str) -> str:
        """Add a step after step *after* (``""``: at the top) and open its
        name for editing. Returns its ID."""
        taken = [s.step_id for s in self.host._sheet_steps]
        taken += [s.shot_name for s in self.host._steps]
        step_id = self.edits.add_step(after, taken=taken)
        self._commit(
            f"Added step '{step_id}': name it, then move objects into it.",
            then=lambda: self._edit_step_name(step_id),
        )
        return step_id

    def add_shot(self, shot, after: str) -> Optional[str]:
        """Take a shot no step pairs with into the manifest: a step of its own
        right after step *after*, its ID the shot's name (numbered when a
        step has it), bound to the shot -- a shot split off or added in the
        Shot Sequencer becomes part of the plan without touching the sheet.
        Its members stay (Build keeps a shot's members it never built).  One
        undo step for the binding.  Returns the step's ID, ``None`` while
        the original sheet is viewed."""
        host = self.host
        if self.refuse_viewing():
            return None
        taken = [s.step_id for s in host._sheet_steps]
        taken += [n for s in host._steps for n in (s.step_id, s.shot_name)]
        step_id = self.edits.add_step(after, taken=taken, step_id=shot.name)
        with host._edit_store("manifest_add_shot") as store:
            host._manifest(store).bind(shot, step_id)
        self._commit(f"Added '{shot.name}' to the manifest as step '{step_id}'.")
        return step_id

    def _edit_step_name(self, step_id: str) -> None:
        items = self.host._step_items([step_id])
        if items:
            tree = self.host.ui.tbl_steps
            tree.scrollToItem(items[0])
            tree.setCurrentItem(items[0])
            self.begin_edit(items[0], COL_STEP)

    def remove_step(self, step) -> None:
        """Remove an added step; objects moved into it go back where the
        sheet lists them. Its shot, if built, stays (Build never removes one)."""
        if not self.edits.remove_step(step.step_id):
            return
        built = self.host._step_is_built(step.step_id)
        self._commit(
            f"Removed step '{step.shot_name}'"
            + ("; its shot stays -- remove it from the list below." if built else ".")
        )

    def hide_steps(self, step_ids: List[str], hidden: bool = True) -> None:
        """Hide (or show) steps. Only an unbuilt step hides: Build never
        removes a shot, so a built step stays listed."""
        if hidden:
            built = self.host._pairing().shots
            step_ids = [s for s in step_ids if s not in built]
        for sid in step_ids:
            self.edits.set_step(sid, "hidden", hidden)
        if step_ids:
            verb = "Hid" if hidden else "Showed"
            self._commit(f"{verb} {ptk.StrUtils.counted(len(step_ids), 'step')}.")

    def unlocked_hidden_objects(self) -> List[Tuple[str, str]]:
        """The hidden objects :meth:`show_hidden_objects` shows, as
        ``[(home, sheet_name)]``: every one but those sitting in a locked
        step, which takes no edit until it is unlocked."""
        held = {
            pair
            for step_id in self.host._locked_step_ids()
            for pair in self.edits.hidden_objects(step_id)
        }
        return [pair for pair in self.edits.hidden_objects() if pair not in held]

    def show_hidden_objects(self) -> None:
        """Show every object the edits hide, wherever it sits -- but in a
        locked step (:meth:`unlocked_hidden_objects`)."""
        hidden = self.unlocked_hidden_objects()
        for home, sheet_name in hidden:
            self.edits.set_object(home, sheet_name, "hidden", False)
        if hidden:
            self._commit(f"Showed {ptk.StrUtils.counted(len(hidden), 'object')}.")

    def hide_object(self, home: str, sheet_name: str, hidden: bool = True) -> None:
        """Hide (or show) an object: a hidden one leaves its step, and Build
        takes it out of the step's shot along with the keys Build gave it."""
        self.edits.set_object(home, sheet_name, "hidden", hidden)
        verb = "Hid" if hidden else "Showed"
        self._commit(f"{verb} '{sheet_name}'.")

    def move_object(self, step, obj, target) -> None:
        """Move *obj* from *step* to *target* (to the end of its objects)."""
        if any(o.name == obj.name for o in target.objects):
            self._refuse(f"Not moved: '{target.shot_name}' already lists '{obj.name}'.")
            return
        home, sheet_name = ptk.ManifestEdits.anchor(step, obj)
        self.edits.set_object(home, sheet_name, "step", target.step_id)
        self._commit(
            f"Moved '{obj.name}' from '{step.shot_name}' to '{target.shot_name}'."
        )

    def rename_all(self, name: str, new: Optional[str] = None) -> int:
        """Point every step listing *name* at *new* (asked for when
        ``None``). Returns how many objects were renamed."""
        if new is None:
            new = self.host.sb.input_dialog(
                title="Rename All",
                label=f"Every step listing '{name}' will list:",
                text=name,
                parent=self.host.ui.tbl_steps,
                validate=lambda text: bool(text.strip()),
                error_text="An object needs a name.",
            )
        new = (new or "").strip()
        if not new or new == name:
            return 0
        locked = self.host._locked_step_ids()  # final: renamed nowhere
        steps = [s for s in self.host._steps if s.step_id not in locked]
        clashes = [
            s.shot_name
            for s in steps
            if any(o.name == name for o in s.objects)
            and any(o.name == new for o in s.objects)
        ]
        if clashes:
            self._refuse(f"Not renamed: {', '.join(clashes)} already list{'s' if len(clashes) == 1 else ''} '{new}'.")
            return 0
        n = self.edits.rename_all(steps, name, new)
        self._commit(
            f"Renamed '{name}' to '{new}' in {ptk.StrUtils.counted(n, 'place')}{self._scene_note(new)}."
        )
        return n

    def revert_step(self, step) -> None:
        """Drop *step*'s own edits (name, description); an added step stays."""
        if self.edits.revert_step(step.step_id):
            self._commit(f"Reverted '{step.shot_name}' to the sheet.")

    def revert_object(self, home: str, sheet_name: str, name: str = "") -> None:
        """Drop an object's edits: the sheet's name, step and behaviors."""
        if self.edits.revert_object(home, sheet_name):
            self._commit(f"Reverted '{name or sheet_name}' to the sheet.")

    # ---- the marks -----------------------------------------------------------

    def decorate(self) -> None:
        """Mark the edited cells as redlines -- italic and amber, the sheet's value in the tooltip --
        while the edits are in force. Idempotent: the table and the assessment
        both call it after they draw."""
        if not self.enabled:
            return
        from qtpy.QtCore import Qt

        tree = self.host.ui.tbl_steps
        names = {s.step_id: s.shot_name for s in self.host._steps}
        tree.blockSignals(True)
        try:
            for i in range(tree.topLevelItemCount()):
                parent = tree.topLevelItem(i)
                step = parent.data(0, Qt.UserRole)
                if not isinstance(step, ptk.BuilderStep):
                    continue
                for col, note in self._step_notes(step):
                    if col is None:  # an edit the Description cell does not show (it shows the step's name): its tooltip says it
                        tip = parent.toolTip(COL_DESC)
                        if note not in tip:
                            parent.setToolTip(COL_DESC, f"{tip}\n{note}" if tip else note)
                    else:
                        self._mark(parent, col, note)
                for j in range(parent.childCount()):
                    child = parent.child(j)
                    obj = child.data(0, Qt.UserRole)
                    if isinstance(obj, ptk.HelperRow) and obj.swapped:
                        sheet = f"where={obj.sheet_where}" if obj.sheet_where else "its own helper"
                        self._mark(child, COL_DESC, f"Sheet: {sheet}")
                    if not isinstance(obj, ptk.BuilderObject):
                        continue
                    for note in self._object_notes(obj, names):
                        self._mark(child, COL_NOTES if note.startswith("Sheet notes:") else COL_DESC, note)
        finally:
            tree.blockSignals(False)

    def is_edited(self, step) -> bool:
        """Whether Local Edits changed anything of *step* or its objects while
        they are in force: what :meth:`decorate` marks as a redline."""
        if not self.enabled or not isinstance(step, ptk.BuilderStep):
            return False
        return (
            bool(self._step_notes(step))
            or any(self._object_notes(obj, {}) for obj in step.objects)
            or bool(self.edits.swaps.get(step.step_id))
        )

    def _step_notes(self, step) -> List[Tuple[int, str]]:
        notes = []
        if self.edits.is_added(step.step_id):
            notes.append((COL_STEP, "Added in Local Edits -- not in the sheet."))
        if "name" in step.sheet:
            notes.append((COL_STEP, f"Sheet: {step.sheet['name']}"))
        shows_title = bool(step.pass_through.get("step_name"))  # the Description cell shows the step's name where it has one
        if "title" in step.sheet:
            notes.append((COL_DESC, f"Sheet: {step.sheet['title'] or '(empty)'}"))
        if "description" in step.sheet:  # an edit always (the Issues view keeps the step); redlined where the cell shows it
            sheet = step.sheet["description"] or "(empty)"
            notes.append((None if shows_title else COL_DESC, f"Sheet's description: {sheet}" if shows_title else f"Sheet: {sheet}"))
        if "animated" in step.sheet:
            notes.append((COL_START, "Sheet: a shot" if step.sheet["animated"] else "Sheet: no shot"))
        if "notes" in step.sheet:
            notes.append((COL_NOTES, f"Sheet: {step.sheet['notes'] or '(empty)'}"))
        hidden = self.edits.hidden_objects(step.step_id)
        if hidden:
            listed = ", ".join(name for _home, name in hidden)
            notes.append((COL_STEP, f"Hidden here: {listed}"))
        return notes

    @staticmethod
    def _object_notes(obj, names: dict) -> List[str]:
        notes = []
        if "name" in obj.sheet:
            notes.append(f"Sheet: {obj.sheet['name']}")
        if "step" in obj.sheet:
            home = obj.sheet["step"]
            notes.append(f"Moved here from '{names.get(home, home)}'.")
        if "behaviors" in obj.sheet:
            sheet = ", ".join(obj.sheet["behaviors"]) or "none"
            notes.append(f"Sheet behaviors: {sheet}")
        for behavior, settings in (obj.sheet.get("settings") or {}).items():
            said = ", ".join(f"{k}={v}" for k, v in settings.items()) or "none"
            notes.append(f"Sheet settings of {behavior}: {said}")
        if "notes" in obj.sheet:
            notes.append(f"Sheet notes: {obj.sheet['notes'] or '(empty)'}")
        return notes

    @staticmethod
    def _mark(item, column: int, note: str) -> None:
        from qtpy.QtGui import QBrush, QColor

        font = item.font(column)
        if not font.italic():
            font.setItalic(True)
            item.setFont(column, font)
        # A redline: italic alone also marks an audio row and a shot's member.
        item.setForeground(column, QBrush(QColor(EDIT_COLOR)))
        tip = item.toolTip(column)
        if note not in tip:
            item.setToolTip(column, f"{tip}\n{note}" if tip else note)
