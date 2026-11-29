# !/usr/bin/python
# coding=utf-8
"""The Shot Manifest's helper rows: under each step, the object each of its
placing rows happens at -- a viewpoint the user stands on, an arrow's tip, a
picture's camera -- with its state and the verbs both manifests share: Select,
Swap, Place Again and Accept; and Next to Check, which walks the helpers a
build placed that nobody has looked at yet.

The rows are pythontk's (``ShotManifest.helper_rows``: one per placing row, the
object its ``where`` names -- a swap applied -- or its own helper, and that
object's state).  The verbs are public calls, so an agent does what the panel
does: ``ShotManifest.place_again`` / ``accept_helpers`` (one undo step each,
through the store's ``scene_edit``) and Local Edits' swap
(``ManifestEditor.set_swap``: kept with the scene, marked as a redline, the
sheet never written).  In the scene the application's own tools move, turn
and snap a helper; saving the scene saves it.

Mixed into ``ShotManifestController``; one copy for both hosts: every host call
goes through the controller's ``manifest_host`` (``find_nodes``, ``frame``,
``selected_names``).
"""

import html
from typing import Dict, List, Optional

import pythontk as ptk
from pythontk import BuilderStep, HelperRow, StepStatus

from .behavior_chips import BehaviorChips, Chip
from .manifest_data import COL_BEHAVIORS, COL_DESC, ERROR_COLOR, ManifestData


class ManifestHelpersMixin:
    """The helper rows, their menu and Next to Check.

    Uses the controller's ``ui`` (``tbl_steps``, ``footer``), ``sb``,
    ``logger``, ``manifest_host``, ``_steps``, ``_editor``,
    ``_active_store()``, ``_manifest()``, ``_edit_store()``, ``_pairing()``,
    ``_show_name()``, ``_set_row_status()``, ``_menu_section()``,
    ``_redraw()`` and ``_set_footer()``.
    """

    #: What a placing row's object is, in a person's words, by its purpose.
    PURPOSE_WORDS = {"stand": "viewpoint", "point": "pointer", "view": "picture's camera"}
    #: A helper row's Status words, by its state.
    HELPER_LABELS = {"to_place": "to place", "to_check": "to check", "unplaceable": "can't place"}
    #: What a chip's click offers, below its state in its tooltip.
    _HELPER_CLICK = "Click: Select it, Swap it, Place Again, Accept."

    # ---- the rows --------------------------------------------------------------

    def _read_helpers(self) -> Dict[str, List[HelperRow]]:
        """The shown steps' helper rows by step (``ShotManifest.helper_rows``),
        read once per table draw; none without a scene."""
        rows: List[HelperRow] = []
        store = self._active_store()
        if store is not None and self._steps and self.manifest_host.available():
            try:
                rows = self._manifest(store).helper_rows(self._steps)
            except Exception as exc:  # a scene it cannot read: the parts' rows still draw
                self.logger.warning("Could not read the placing rows' helpers: %s", exc)
        by_step: Dict[str, List[HelperRow]] = {}
        for row in rows:
            by_step.setdefault(row.step_id, []).append(row)
        self._helpers = by_step
        return by_step

    def _all_helpers(self) -> List[HelperRow]:
        """Every helper row the table shows, in table order."""
        return [row for rows in (getattr(self, "_helpers", None) or {}).values() for row in rows]

    def _add_helper_rows(self, tree, parent, step: BuilderStep) -> None:
        """A child row under *parent* per placing row of *step*: its object's
        name (or what it lacks), one chip -- its word, coloured by its state,
        its menu on a click -- and its state in the Status column."""
        for helper in (getattr(self, "_helpers", None) or {}).get(step.step_id, ()):
            child = tree.create_item(["", "", "", "", "", "", ""], data=helper, parent=parent)
            self._show_name(tree, child, helper.name or "(none)", self._helper_note(helper))
            chips = BehaviorChips()
            chips.chip_clicked.connect(lambda _raw, pos, h=helper, w=chips: self._helper_menu(h, pos, w))
            chips.set_chips([self._helper_chip(helper)], plus=False)
            tree.setItemWidget(child, COL_BEHAVIORS, chips)
            self._mark_helper_row(child, helper)

    def _helper_note(self, helper: HelperRow) -> str:
        """What a helper row's name says in its tooltip: what it is for, and
        where its object came from."""
        what = self.PURPOSE_WORDS.get(helper.purpose, "object")
        about = f" by '{helper.target}'" if helper.target else ""
        if helper.swapped:
            sheet = f"where={helper.sheet_where}" if helper.sheet_where else "its own helper"
            came = f"Swapped here (a Local Edit, this scene only): the sheet's row has {sheet}."
        elif helper.own:
            came = "Its own helper: the sheet's row names none, so every tool gives it this name."
        else:
            came = "Named by the sheet's row (its where)."
        return f"The {what} its '{helper.word}' row happens at{about}. {came}"

    def _helper_chip(self, helper: HelperRow) -> Chip:
        """*helper*'s chip: its word, led by its state's glyph (a pencil when a
        Local Edit swapped its object), its colour its state's, its tooltip
        what it is, its state and what a click offers."""
        state = helper.state or ""
        color, mark, struck = ManifestData.chip_look(state)
        words = helper.why or StepStatus.CHIP_STATES.get(state, (None, ""))[1]
        lead = [mark] if mark else []
        if helper.swapped:
            lead.insert(0, ManifestData.LEVEL_GLYPHS["success"])
        text = " ".join(lead + [ManifestData.fmt_behavior(helper.word)])
        here = html.escape(words) if words else ""
        if color and here:
            here = f"<span style='color:{color}'>{here}</span>"
        tip = ptk.TooltipFormat.fmt(
            title=html.escape(text),
            rows=[
                ("Is", html.escape(self.PURPOSE_WORDS.get(helper.purpose, helper.purpose))),
                ("Object", html.escape(helper.name or "none")),
                ("Here", here),
            ],
            hint=self._HELPER_CLICK,
        )
        return Chip(helper.word, text, state, f"{text}  ({words})" if words else text, tip, struck)

    def _mark_helper_row(self, item, helper: HelperRow) -> None:
        """A helper row's icon, Status words and row tooltip (``_set_row_status``):
        what it owes, none once it is placed and looked at."""
        status = StepStatus.CHIP_STATES.get(helper.state, (None, ""))[0]
        if helper.state in self.HELPER_LABELS and status:
            words = helper.why or StepStatus.CHIP_STATES[helper.state][1]
            self._set_row_status(item, [(status, words)], label=self.HELPER_LABELS[helper.state])
        else:
            self._set_row_status(item, [])

    # ---- the verbs ---------------------------------------------------------------

    def _helper_node(self, helper: HelperRow) -> Optional[str]:
        """*helper*'s object in the scene (``ManifestHost.find_nodes``): one
        node, else ``None`` (and the footer says why)."""
        nodes = self.manifest_host.find_nodes(helper.name, self._active_store()) if helper.name else []
        if len(nodes) == 1:
            return nodes[0]
        why = (
            f"'{helper.name}' is not in the scene: Build places it."
            if not nodes
            else f"Several nodes answer to '{helper.name}': rename the others."
        )
        self._set_footer(why, color=ERROR_COLOR)
        return None

    def _step_frame(self, step_id: str) -> Optional[float]:
        """Where *step_id*'s shot starts: the scene as the step finds it."""
        shot = self._pairing().shots.get(step_id)
        return None if shot is None else shot.start

    def select_helper(self, helper: HelperRow) -> bool:
        """Select *helper*'s object and frame it, the scene at its step's
        first frame (``ManifestHost.frame``).  Returns whether it was there."""
        node = self._helper_node(helper)
        if node is None:
            return False
        notes = self.manifest_host.frame([node], self._step_frame(helper.step_id))
        self._set_footer(
            " ".join(notes)
            or f"'{helper.name}': move and turn it with {self.manifest_host.APP}'s own tools; saving the scene keeps it.",
            color=ERROR_COLOR if notes else "",
        )
        return True

    def place_helper_again(self, helper: HelperRow) -> bool:
        """Have Placement place *helper* anew (``ShotManifest.place_again``):
        where a build first placed it, a person's move of it gone, to check
        again.  One undo step."""
        if self._editor.refuse_viewing("place a helper"):
            return False
        with self._edit_store("manifest_place_again") as store:
            done = self._manifest(store).place_again(self._steps, [helper.name])
        self._redraw()
        if done["placed"]:
            self._set_footer(f"Placed '{helper.name}' anew, where Placement places it: to check again.")
            return True
        self._set_footer(f"'{helper.name}' not placed: {dict(done['skipped']).get(helper.name, '')}.", color=ERROR_COLOR)
        return False

    def accept_helpers(self, helpers: List[HelperRow]) -> List[str]:
        """Mark *helpers* looked at (``ShotManifest.accept_helpers``): no
        longer to check.  One undo step.  Returns the names accepted."""
        names = [h.name for h in helpers if h.state == "to_check"]
        if not names:
            return []
        with self._edit_store("manifest_accept_helpers") as store:
            accepted = self._manifest(store).accept_helpers(names)
        self._redraw()
        self._update_next_check()
        return accepted

    def swap_helper(self, helper: HelperRow, name: str) -> bool:
        """Make *name* the object *helper*'s row happens at: a Local Edit
        (``ManifestEditor.set_swap``), this scene's alone until the sheet's
        row names it -- the footer gives the sheet's fix."""
        return self._editor.set_swap(helper.step_id, helper.index, name)

    def revert_helper_swap(self, helper: HelperRow) -> bool:
        """Drop *helper*'s swap: the sheet's object, or its own helper, again."""
        return self._editor.revert_swap(helper.step_id, helper.index)

    @staticmethod
    def helper_fix(helper: HelperRow) -> str:
        """The sheet's fix for a swapped *helper*: what its row's Settings cell
        gains for every tool to use the chosen object."""
        return f"where={helper.name}"

    def _copy_helper_fix(self, helper: HelperRow) -> None:
        """Put the sheet's fix (:meth:`helper_fix`) on the clipboard, and say
        where it goes."""
        from qtpy.QtWidgets import QApplication

        fix = self.helper_fix(helper)
        QApplication.clipboard().setText(fix)
        self._set_footer(
            f"Copied '{fix}': add it to the Settings cell of step {helper.step_id}'s "
            f"'{helper.word} {helper.target}' row, so every tool uses it."
        )

    # ---- its menu ------------------------------------------------------------------

    def _helper_menu(self, helper: HelperRow, pos, parent) -> None:
        """A helper's menu, on its chip and its row: Select, Swap (the
        selection, or back to the sheet's), Place Again and Accept, each
        offered only where it does something, saying why where it does not."""
        from qtpy import QtWidgets

        menu = QtWidgets.QMenu(parent)
        menu.setToolTipsVisible(True)
        self.sb.StyleSheet.cast_shadow(menu)
        self._add_helper_actions(menu, helper)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(pos)

    def _add_helper_actions(self, menu, helper: HelperRow) -> None:
        """*helper*'s entries in *menu* (its chip's menu, its row's context menu)."""
        what = self.PURPOSE_WORDS.get(helper.purpose, "object").capitalize()
        self._menu_section(menu, f"{what} · {helper.name or 'none'}")
        there = helper.state in ("placed", "to_check")

        def add(text, slot, tip, enabled=True):
            act = menu.addAction(text, slot)
            act.setToolTip(tip)
            act.setEnabled(enabled)
            return act

        add(
            "Select",
            lambda: self.select_helper(helper),
            "Select it and frame it, the scene at its step's first frame.",
            there,
        )
        chosen = [n for n in self.manifest_host.selected_names() if n != helper.name]
        pick = chosen[0] if len(chosen) == 1 else ""
        add(
            f"Use Selected: '{self.manifest_host.leaf_name(pick)}'" if pick else "Use Selected",
            lambda: self.swap_helper(helper, pick),
            "Make the selected object the place this row happens at: a Local Edit, this scene's alone\n"
            "until the sheet's row names it (Copy the Sheet's Fix).",
            bool(pick) and helper.state != "off",
        )
        if helper.swapped:
            back = "its own helper" if not helper.sheet_where else f"'{helper.sheet_where}'"
            add(f"Back to the Sheet's ({back})", lambda: self.revert_helper_swap(helper), "Drop the swap: the sheet's object again.")
            add("Copy the Sheet's Fix", lambda: self._copy_helper_fix(helper), f"'{self.helper_fix(helper)}', for the row's Settings cell.")
        add(
            "Place Again",
            lambda: self.place_helper_again(helper),
            "Have Placement place it anew, where a build first places it: a move of it goes.\n"
            "Only for a helper Placement placed; an object a person or the sheet chose stands where they put it.",
            helper.placeable,
        )
        add(
            "Accept",
            lambda: self.accept_helpers([helper]),
            "Mark it looked at, where it stands. Moving it does the same.",
            helper.state == "to_check",
        )

    # ---- Next to Check -----------------------------------------------------------

    def _setup_next_check(self) -> None:
        """The footer's Next to Check button, shown while a build's helpers wait
        to be looked at: each press selects and frames the next, the scene at
        its step; pressing it again accepts the one shown and moves on."""
        from qtpy import QtWidgets

        self._checking: Optional[str] = None
        self._next_check_button = None
        footer = getattr(self.ui, "footer", None)
        if not isinstance(footer, QtWidgets.QWidget) or not hasattr(footer, "add_widget"):
            return  # no footer to hold it (a headless harness): next_to_check() still walks them
        button = QtWidgets.QPushButton("Next to Check")
        button.setObjectName("btn_next_check")
        button.setToolTip(
            "Select and frame the next helper a build placed that nobody has looked at, the scene at\n"
            "its step. Move it where it belongs, or press again: that accepts it where it stands and\n"
            "goes on to the next."
        )
        button.clicked.connect(lambda _checked=False: self.next_to_check())
        footer.add_widget(button, side="right", background=True)
        button.setVisible(False)
        self._next_check_button = button

    def _to_check(self) -> List[HelperRow]:
        """The helpers still to check, in table order."""
        return [h for h in self._all_helpers() if h.state == "to_check"]

    def _update_next_check(self) -> None:
        """Show Next to Check with its count while there are helpers to check."""
        button = getattr(self, "_next_check_button", None)
        if button is None:
            return
        n = len(self._to_check())
        button.setText(f"Next to Check ({n})")
        button.setVisible(bool(n))

    def next_to_check(self) -> Optional[str]:
        """Accept the helper shown last, where it stands, then select and frame
        the next to check (:meth:`select_helper`).  Returns its name, ``None``
        once none is left."""
        shown = getattr(self, "_checking", None)
        waiting = self._to_check()
        if shown is not None:
            done = [h for h in waiting if h.name == shown]
            if done:
                self.accept_helpers(done)
                waiting = self._to_check()
        self._checking = None
        if not waiting:
            self._set_footer("Every helper is looked at.")
            self._update_next_check()
            return None
        helper = waiting[0]
        if self.select_helper(helper):
            self._checking = helper.name
            left = len(waiting)
            self._set_footer(
                f"'{helper.name}' ({self.PURPOSE_WORDS.get(helper.purpose, 'helper')} of {helper.step_id}): "
                f"move it where it belongs, or press Next to Check to accept it. {left} to check."
            )
        self._update_next_check()
        return self._checking

    def _helpers_note(self, placed: Optional[dict]) -> str:
        """A build's footer note on its helpers: how many it made and kept, how
        many are to check, and what to do next."""
        if not placed:
            return ""
        made, kept = len(placed.get("made") or ()), len(placed.get("kept") or ())
        skipped = len(placed.get("skipped") or ())
        if not (made or skipped):
            return ""
        parts = []
        if made:
            parts.append(f"Made {ptk.StrUtils.counted(made, 'helper')}")
        if kept:
            parts.append(f"{'kept' if parts else 'Kept'} {kept}")
        if skipped:
            parts.append(f"{skipped} not placed (see {'its' if skipped == 1 else 'their'} row{'' if skipped == 1 else 's'})")
        waiting = len(self._to_check())
        if waiting:
            parts.append(f"{waiting} to check: Next to Check walks them")
        return "; ".join(parts) + "."
