# !/usr/bin/python
# coding=utf-8
"""The Shot Sequencer's Graph view: the shots' animation curves in uitk's graph
editor, one class for both hosts.

:class:`GraphSync` is a collaborator the panel composes beside its controller
(not one more controller mixin): it feeds the sequencer widget's ``"graph"``
editor the visible shots' objects and their curves, and commits the editor's
edits.  The scene is reached as the controller reaches it, through the host
library (``SequencerHost``, ``ShotSequencer``, ``AnimUtils``).

A curve goes by the id its host gives it (``SequencerHost.attribute_curves``:
Maya's anim-curve node name; Blender's object and channel) and is looked up at
every use (``curves_by_id``): a held Blender fcurve dies with an undo, and the
object may play another action by then.  Two objects that share a curve both
list it, and it is one curve, by one id: moved once, claimed once.

A key's TIME goes through the controller's own shot-aware key path
(``_expand_and_compensate`` + ``_commit_curve_moves`` inside one
``store.scene_edit``), so a graph move grows and ripples shot bounds and moves
the system's claims exactly as a track-row key drag does; its VALUE through
``AnimUtils.shift_key_values``, first, at the keys' old times.  Tangents go
through the writers the key menu and the track rows' handle drag use.  The shot
system's claimed samples shape the curves but draw no key, so they cannot be
edited from here.
"""

from typing import Dict, List, Optional, Tuple

import pythontk as ptk
from qtpy import QtCore

__all__ = ["GraphSync"]


class GraphSync:
    """Feeds the sequencer's graph editor and commits its edits (module docstring).

    Parameters:
        controller: The panel's ``ShotSequencerController``.
        widget: Its ``SequencerWidget``.
    """

    #: An object's channels in the outline's order; the rest follow by name.
    CHANNEL_ORDER = tuple(
        f"{base}{axis}"
        for base, axes in (
            ("translate", "XYZ"),
            ("rotate", "XYZ"),
            ("quatRotate", "WXYZ"),
            ("scale", "XYZ"),
        )
        for axis in axes
    ) + ("visibility",)

    def __init__(self, controller, widget):
        self.controller = controller
        self.host = controller.host
        self.widget = widget
        self.editor = widget.editor("graph")
        self._dirty = True
        #: curve id -> the ``(object, attribute)`` rows that list it.
        self._owners: Dict[str, List[Tuple[str, str]]] = {}
        #: Curves an edit here touched since the last read.
        self._edited: set = set()
        self._outline_cache: Optional[list] = None
        self._window: Optional[Tuple[float, float]] = None
        self._follow_queued = False
        #: The curves a Live Update drag shows other values of.
        self._previewed: set = set()
        #: Tells which curves changed, and when the scene selection does.
        self._watch = self.host.watch_curves(self._on_scene_selection)
        host = self.host
        self.editor.set_tangent_types(
            [(tid, label) for label, tid in host.TANGENT_TYPES + host.INTERPOLATIONS]
        )
        self.editor.offers_weighting = host.WEIGHTED_TANGENTS
        self.editor.set_curve_provider(self._provide)
        self._connections: List[Tuple[object, object]] = []
        for signal, slot in (
            (widget.content_rebuilt, self._on_rebuilt),
            (widget.editor_changed, self._on_editor_changed),
            (widget.destroyed, lambda *_: self._on_widget_gone()),
            (self.editor.keys_edited, self.on_keys_edited),
            (self.editor.tangents_edited, self.on_tangents_edited),
            (self.editor.keys_deleted, self.on_keys_deleted),
            (self.editor.keys_inserted, self.on_keys_inserted),
            (self.editor.tangent_type_requested, self.on_tangent_type),
            (self.editor.tangents_broken, self.on_tangents_broken),
            (self.editor.weighted_requested, self.on_weighted),
            (self.editor.infinity_requested, self.on_infinity),
            (self.editor.key_selection_changed, self.on_key_selection),
            (self.editor.key_menu_requested, self.on_key_menu),
            (self.editor.curves_previewed, self._on_preview),
            (self.editor.preview_cancelled, self._end_preview),
        ):
            signal.connect(slot)
            self._connections.append((signal, slot))
        controller.register_key_targets(self.editor.name, self.key_targets)
        controller._store_cls().add_invalidation_listener(self._on_scene_swap)
        if widget.active_editor is self.editor:
            self.sync()

    def _on_widget_gone(self) -> None:
        """Let go of the rest: Qt has dropped a gone widget's connections already, and
        dropping one twice warns."""
        self._connections = []
        self.detach()

    def detach(self) -> None:
        """Disconnect everything (a panel re-init builds a new one)."""
        self._watch.remove()
        ctl = self.controller
        ctl._store_cls().remove_invalidation_listener(self._on_scene_swap)
        if ctl._key_target_sources.get(self.editor.name) == self.key_targets:
            ctl.register_key_targets(self.editor.name, None)
        for signal, slot in self._connections:
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass  # the widget went first
        self._connections = []

    # -- following the scene ------------------------------------------------------

    def _on_scene_swap(self, _event=None) -> None:
        """Another scene reuses curve names: nothing read is still true.  Read
        here: the controller hears of the swap first, and redraws over what
        was read from the last scene."""
        self._watch.refresh()
        self._outline_cache = None
        self._on_rebuilt()

    def _on_scene_selection(self) -> None:
        if self.widget.active_editor is self.editor and not self._follow_queued:
            self._follow_queued = True
            QtCore.QTimer.singleShot(0, self._follow_selection)

    def _follow_selection(self) -> None:
        """Show the selected objects' curves, as Maya's Graph Editor loads them."""
        self._follow_queued = False
        if not self._connections:  # detached while queued
            return
        if self.widget.active_editor is not self.editor or not self.editor.auto_load:
            return  # another view, or the display pinned
        full_name = self.host.full_name
        selected = {
            full_name(getattr(node, "name", node))  # Maya's nodes are names
            for node in self.controller.tk.CoreUtils.selected_objects()
        }
        if not selected:
            return
        ids = [
            entry["id"]
            for entry in self._outline_cache or ()  # what this sync gave the editor
            if full_name(entry["id"]) in selected
        ]
        if ids:
            self.editor.focus_objects(ids)

    # -- feeding the editor -------------------------------------------------------

    def _on_rebuilt(self) -> None:
        if self.widget.active_editor is self.editor:
            self.sync()
        else:
            self._dirty = True  # rebuilt on the next switch to the graph

    def _on_editor_changed(self, name: str) -> None:
        if name == self.editor.name:
            if self._dirty:
                self.sync()
            else:
                self._flush()
            self._follow_selection()

    def sync(self) -> None:
        """Bring the graph in line with the scene.

        The outline is re-derived (cheap) and re-set only when it changed; of
        the curves, only those that changed are read again.
        """
        outline = self.outline()
        if outline != self._outline_cache:
            self._outline_cache = outline
            self.editor.set_outline(outline)
        # What the scope shows is what the graph keeps bright (Dim Outside Range).
        if self.editor.focus_range != self._window:
            self.editor.focus_range = self._window
        self._flush()
        self._dirty = False

    def _flush(self) -> None:
        """Read the changed curves again (every shown one after a scene swap or a
        bake, which the host names no curve of)."""
        changed = self._watch.edited()
        if changed is None:
            self.editor.refresh()
        elif changed or self._edited:
            self.editor.invalidate(changed | self._edited)
        self._edited.clear()

    def _visible(self) -> Tuple[List[str], Optional[Tuple[float, float]]]:
        """The visible shots' members (the active shot's first, hidden ones
        out) and the frame window those shots span.

        Read from the store, not from the track rows: those are not built
        while the graph shows (the panel's ``_rebuild_content``).
        """
        ctl = self.controller
        seq = ctl.sequencer
        active = seq.shot_by_id(ctl.active_shot_id) if seq is not None else None
        if active is None:
            return [], None
        shots = [active] + [s for s in ctl._visible_shots(active) if s is not active]
        members = dict.fromkeys(obj for shot in shots for obj in shot.objects)
        window = (min(s.start for s in shots), max(s.end for s in shots))
        return [obj for obj in members if not seq.is_object_hidden(obj)], window

    def outline(self) -> List[dict]:
        """The visible shots' objects keyed across their window, and their curves."""
        colors = self.widget.attribute_colors
        rank = {attr: i for i, attr in enumerate(self.CHANNEL_ORDER)}
        key_spans = self.controller.tk.AnimUtils.curve_key_spans
        objects, self._window = self._visible()
        self._owners = {}
        ids: dict = {}  # curve -> its id: the first object's that lists it
        entries = []
        for obj in objects:
            _name, channels = self.host.attribute_curves(obj)
            if not channels:
                continue
            # A member whose keys all sit on one side of the shots on screen
            # draws a flat line there: it stays out.  One keyed on both
            # sides animates through them, a key inside or not.
            start, end = self._window
            inside, before, after = key_spans(
                [curve for _attr, curve, _id in channels],
                [(start, end), (None, start), (end, None)],
            )
            if inside is None and (before is None or after is None):
                continue
            children = []
            for attr, curve, cid in sorted(
                channels, key=lambda c: (rank.get(c[0], len(rank)), c[0])
            ):
                cid = ids.setdefault(curve, cid)
                self._owners.setdefault(cid, []).append((obj, attr))
                shown = getattr(attr, "label", attr)  # with its layer's, where it has one
                children.append(
                    {"curve_id": cid, "label": shown, "color": colors.get(attr)}
                )
            label = self.host.leaf_name(obj)
            entries.append({"id": obj, "label": label, "children": children})
        return entries

    def _provide(self, ids) -> list:
        """KeyCurves of *ids*, the shot system's samples drawn keyless."""
        if self.controller.sequencer is None:
            return []
        get_key_curves = self.controller.tk.AnimUtils.get_key_curves
        out = []
        for cid, (source, key) in self.host.curves_by_id(ids).items():
            for curve in get_key_curves([source]):
                curve.curve_id = cid
                if cid in self._owners:
                    obj, attr = self._owners[cid][0]
                    curve.label = f"{obj}.{getattr(attr, 'label', attr)}"
                # A handful per curve; the curve's keys bisected.
                for t in self.controller.sequencer.ledger.key_times(key):
                    i = curve.index_at(t)
                    if i >= 0:
                        curve.keys[i].hidden = True
                self._watch.note(cid, source)
                out.append(curve)
        return out

    # -- commits ------------------------------------------------------------------

    @staticmethod
    def _count(n: int) -> str:
        return f"{n} key{'s' if n != 1 else ''}"

    def _editable(self, ids) -> Tuple[Dict[str, tuple], str]:
        """``({id: (curve, ledger key)}, note)``: those of *ids* whose curve
        takes an edit, and what the footer says of those that do not.

        Asked before the edit: a host raises half way through the curves, or
        writes nothing and says so of none.
        """
        seq = self.controller.sequencer
        live = self.host.curves_by_id(ids)
        takes = seq._open_curves([curve for curve, _key in live.values()])
        kept = {
            cid: seq._curve_label(key, curve)
            for cid, (curve, key) in live.items()
            if curve not in takes
        }
        note = self.controller._not_edited(kept.values())
        return {cid: live[cid] for cid in live if cid not in kept}, note

    def on_keys_edited(self, edits) -> None:
        """Commit a move / scale / typed stat: ``[(id, [(t, dt, dv), ...])]``."""
        ctl = self.controller
        seq = ctl.sequencer
        if seq is None or not edits:
            return
        live, note = self._editable([cid for cid, _rows in edits])
        planned, shot_extents, left, n = seq._plan_key_edits(
            [(*live[cid], rows) for cid, rows in edits if cid in live]
        )
        values = {curve: rows for curve, (rows, _pairs) in planned.items() if rows}
        owners = {
            curve: self._owners.get(cid, [("", "")])[0][0]
            for cid, (curve, _key) in live.items()
        }
        curve_moves = {
            curve: {"curve": curve, "obj": owners[curve], "pairs": pairs}
            for curve, (_rows, pairs) in planned.items()
            if pairs
        }
        if not values and not curve_moves:
            if note:
                self._after(f"Nothing moved{note}", dict(edits))
            else:
                self._end_preview()  # nothing to commit: hand live writes back
                ctl._say_nothing_moved(left)
            return

        def edit(_live) -> str:
            # Values first, at the keys' old times: the time commit's
            # recreate path reads the keys as they then are.
            if values:
                ctl.tk.AnimUtils.shift_key_values(values)
            if curve_moves:
                # The graph records no press modifiers, and Shift there
                # constrains an axis: the shot grows over the move whatever a
                # tracks gesture left in the widget's flags (Shift: free).
                self.widget.record_press_modifiers(QtCore.Qt.NoModifier)
                ctl._expand_and_compensate(curve_moves, shot_extents)
                ctl._commit_curve_moves(curve_moves)
                # Times moved: the system's claims and gap holds follow.  A
                # value-only edit leaves both alone (they are about times),
                # and skipping the reconcile is most of its cost.
                seq.reconcile_system_edits()
            return f"Moved {self._count(n)} in the graph" + (
                f" · {ctl._looks_note(left)}" if left else ""
            )

        self._commit("Graph Keys", dict(edits), edit)

    def on_keys_deleted(self, groups) -> None:
        """Cut keys: ``[(id, [time, ...])]``; their claims go with them."""

        def edit(live) -> str:
            seq = self.controller.sequencer
            release = seq.store.release_replaced(
                {obj for cid, _t in groups for obj, _attr in self._owners.get(cid, ())}
            )
            n = sum(
                self.host.delete_keys_at([live[cid][0]], times, release)
                for cid, times in groups
                if cid in live
            )
            seq.reconcile_system_edits()
            return f"Deleted {self._count(n)}"

        # A curve cut to no keys is gone: the outline too.
        self._commit("Graph Delete Keys", dict(groups), edit, outline=True)

    def on_keys_inserted(self, items) -> None:
        """Key ``[(id, time), ...]`` without changing the curves' shape."""

        def edit(live) -> str:
            keyed = [(live[cid][0], t) for cid, t in items if cid in live]
            for curve, t in keyed:
                self.host.insert_key(curve, t)
            self.controller.sequencer.reconcile_system_edits()
            return f"Inserted {self._count(len(keyed))}"

        self._commit("Graph Insert Keys", dict(items), edit)

    def on_tangents_edited(self, rows) -> None:
        """Commit dragged handles: ``[(id, [(t, side, dt, dv, broken), ...])]``."""

        def edit(live) -> str:
            n = sum(
                self.host.set_dragged_handles(live[cid][0], items)
                for cid, items in rows
                if cid in live
            )
            return f"Tangents set on {self._count(n)}"

        self._commit("Graph Tangents", dict(rows), edit, of_shots=False)

    def on_tangent_type(self, type_id: str, groups) -> None:
        """Set tangent type (or interpolation) *type_id* on ``[(id, [times])]``."""
        host = self.host
        modes = [mode for _label, mode in host.INTERPOLATIONS]
        flags = host.interpolation_edit if type_id in modes else host.tangent_type_edit
        self._edit_tangents(groups, flags(type_id), type_id.lower())

    def on_tangents_broken(self, broken: bool, groups) -> None:
        """Break (or unify) the tangents of ``[(id, [times])]`` *groups*."""
        flags = self.host.tangent_lock_edit(not broken)
        self._edit_tangents(groups, flags, "broken" if broken else "unified")

    def _edit_tangents(self, groups, flags, what: str) -> None:
        def edit(live) -> str:
            targets = self.key_targets([g for g in groups if g[0] in live])
            n = self.host.edit_key_tangents(targets, flags)
            return f"Tangents {what} on {self._count(n)}"

        self._commit("Graph Tangents", dict(groups), edit, of_shots=False)

    def on_weighted(self, weighted: bool, ids) -> None:
        """Make *ids*' curves weighted-tangent curves, or not."""
        said = "Weighted" if weighted else "Non-weighted"
        self._set_curves("Graph Weighting", ids, said, weighted=weighted)

    def on_infinity(self, side: str, mode: str, ids) -> None:
        """Set the *side* (``pre`` / ``post``) infinity of *ids*' curves to
        *mode*, a :data:`pythontk.KeyCurve` infinity name."""
        said = f"{side.title()} infinity {mode.replace('_', ' ')}"
        self._set_curves("Graph Infinity", ids, said, **{side: mode})

    def _set_curves(self, label: str, ids, said: str, **settings) -> None:
        def edit(live) -> str:
            refused = [
                why
                for curve, _key in live.values()
                if (why := self.host.set_curve_settings(curve, **settings))
            ]
            n = len(live) - len(refused)
            notes = [f"{said}: {n} curve{'s' if n != 1 else ''}", *sorted(set(refused))]
            return " · ".join(notes)

        self._commit(label, ids, edit, of_shots=False)

    # -- the key selection ----------------------------------------------------------

    def key_targets(self, groups=None) -> list:
        """``[(obj, attr, [times], shot_id), ...]`` for the graph's key
        selection (or *groups*, ``[(id, [times])]``): the shape the key
        menu and the key shortcuts act on (the panel's ``_key_targets``).  A
        curve several objects share is the one's on display: the outline
        follows the scene's selection."""
        seq = self.controller.sequencer
        if groups is None:
            groups = self.editor.selected_keys()
        shown = set(self.editor.displayed_rows())
        targets = []
        for cid, times in groups:
            rows = self._owners.get(cid) if times else None
            if rows:
                row = next((r for r in rows if (r[0], cid) in shown), rows[0])
                targets.append((*row, sorted(times), seq._shot_at(min(times))))
        return targets

    def on_key_menu(self, menu, groups) -> None:
        """The track view's key edits and Move / Copy to Shot, on the graph's
        selection -- one key menu, whichever view shows it."""
        targets = self.key_targets(groups)
        if not targets:
            return
        n = sum(len(times) for _o, _a, times, _s in targets)
        self.controller._add_selection_key_actions(
            menu, targets, f" ({n})" if n > 1 else ""
        )

    def on_key_selection(self, groups) -> None:
        """Mirror the graph's key selection into the host's (not an undo step)."""
        self.host.select_keys([row[:3] for row in self.key_targets(groups)])

    # -- Live Update ------------------------------------------------------------------

    def _on_preview(self, rows) -> None:
        """Live Update: each curve's value at the current frame, as the drag
        shapes it, on what it drives -- what the viewport shows.  No key
        changes until the release commits."""
        now = self.host.current_time()
        shapes = dict(rows)
        self._previewed.update(shapes)
        self.host.preview_values(
            [
                (obj, source, shapes[cid].evaluate(now))
                for cid, (source, _key) in self.host.curves_by_id(shapes).items()
                for obj, _attr in self._owners.get(cid, ())
            ]
        )

    def _end_preview(self) -> None:
        """What a live drag showed plays its curves again: that alone, or a pose
        set by hand and not keyed yet went back to its keys."""
        ids, self._previewed = self._previewed, set()
        if ids:
            self.host.end_preview(
                [
                    (obj, source)
                    for cid, (source, _key) in self.host.curves_by_id(ids).items()
                    for obj, _attr in self._owners.get(cid, ())
                ]
            )

    # -- plumbing -----------------------------------------------------------------

    def _commit(
        self, label: str, ids, edit, of_shots: bool = True, outline: bool = False
    ) -> None:
        """Run *edit* over the curves of *ids* it can take (:meth:`_editable`)
        -- it answers what the footer then says -- and bring the panel in line
        with the scene (:meth:`_after`).

        It runs guarded against the controller's own key-edit callbacks, and as
        ONE undo step -- a shot-aware ``store.scene_edit`` (a restore point for
        the bounds) for an edit *of shots*' key times, a plain undo chunk
        otherwise.  An edit that raises can have written: what the scene then
        holds is drawn, and the footer says why.  A refusal
        (``ShotBoundaryConflict``) is an answer; any other error still raises.
        """
        ctl = self.controller
        if ctl.sequencer is None:
            return
        begin = ctl.sequencer.store.scene_edit if of_shots else self.host.undo_chunk
        bounds = self._bounds() if of_shots else None
        failed = None
        was, ctl._syncing = ctl._syncing, True
        try:
            with begin(label):
                live, note = self._editable(ids)
                said = edit(live) + note
        except Exception as exc:
            failed, said = exc, str(exc)
            ctl.logger.warning(said)
        finally:
            ctl._syncing = was
            self._dirty = True
        self._after(said, ids, bounds, outline)
        if failed is not None and not isinstance(failed, ptk.ShotBoundaryConflict):
            raise failed

    def _bounds(self) -> list:
        shots = self.controller.sequencer.sorted_shots()
        return [(s.shot_id, s.start, s.end) for s in shots]

    def _after(self, footer: str, ids, bounds=None, outline: bool = False) -> None:
        """Bring the panel and the graph back in line with the scene, and report.

        An edit that moved a shot bound (*bounds*: what they were) rebuilds the
        panel (the shot lane, overlays and combobox follow; the graph re-syncs
        on the rebuild).  One that did not re-reads only the curves that
        changed -- *ids*' among them -- the track rows hidden and marked stale
        until they show again; *outline* re-derives the outline too.
        """
        ctl = self.controller
        # Every shot's: the graph edits any shot's keys (Adjacent / All), and
        # a cached shot's segments are not collected again.
        ctl._segment_cache.clear()
        ctl._sub_row_cache.clear()
        self._end_preview()
        self._edited.update(ids)
        if bounds is not None and self._bounds() != bounds:
            ctl._sync_to_widget()
            ctl._sync_combobox()
        else:
            ctl._content_stale = True
            if outline:
                self.sync()
            else:
                self._flush()
            self._dirty = False
        # A rebuild that returned early raised no ``content_rebuilt``.
        if self._dirty and self.widget.active_editor is self.editor:
            self.sync()
        ctl._set_footer(footer)
