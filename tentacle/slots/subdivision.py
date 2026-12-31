# !/usr/bin/python
# coding=utf-8
"""Subdivision: one Slots class for both hosts.

Every operation is the host toolkit's ``EditUtils`` / ``DisplayUtils``
(``self.tk``), given ``None`` for the selection; each is one undo step in its
host, and with no mesh to act on returns ``[]`` without running. Maya runs its
own menu commands (Quadrangulate, Add Divisions, Convert Smooth Preview, with
the settings their option boxes last applied) and its smooth mesh preview;
Blender edits the mesh with bmesh and drives a Subdivision Surface modifier.

Reduce is one button: a click reduces the selection in the mode its option
box's combobox holds, and each mode shows only its own fields (uitk
``FieldVisibility``). Deviation, as installed, is the lightest mesh within a
Mesh Deviation; Target reduces to a Target held to a Mesh Deviation where one
is typed, stated as LOD Groups states a level (``ptk.MeshReduction``); Planar
dissolves the edges between near-coplanar faces. The two algorithms honor
different switches in each host -- Maya's quadric-error reduce holds borders,
hard edges and UV borders, Blender's keeps hard edges alone and its planar
dissolve holds all three -- so a mode shows
only the switches the host's ``EditUtils.DECIMATE_OPTIONS`` says its
algorithm honors. Symmetry is one combobox: off, or the object axis a reduce
is held symmetric about (``ptk.MeshReduction.SYMMETRY_AXES``).
"""

import html
from typing import Any, Dict

import pythontk as ptk

from tentacle import Slots


class SubdivisionSlots(Slots):
    #: Reduce's modes, in its combobox's order: ``(mode, label, the host
    #: algorithm it runs (a ``DECIMATE_OPTIONS`` key), the fields it reads,
    #: what it does)``. The first is the one a click runs as installed.
    REDUCE_MODES = (
        ("deviation", "Deviation", "reduce", ("txt011",), "the lightest mesh within Mesh Deviation."),
        ("target", "Target", "reduce", ("txt010", "txt012"), "to a Target, held to a Mesh Deviation where one is typed."),
        ("planar", "Planar", "planar", ("s011",), "dissolves the edges between near-coplanar faces; keeps the shape."),
    )

    #: Reduce's typed fields: widget -> (the ``EditUtils.decimate`` keyword it
    #: states, the name a message calls it by, what a blank runs with: its
    #: placeholder; ``None``: not held).
    _REDUCE_FIELDS = {
        "txt011": ("deviation", "Mesh Deviation", "1"),
        "txt010": ("target", "Target", "50%"),
        "txt012": ("deviation", "Mesh Deviation", None),
    }

    #: Reduce's switches: widget -> (the ``DECIMATE_OPTIONS`` keyword it
    #: sets, the widget method that reads it: a checkbox's state, a
    #: combobox's entry). Planar's angle is ``s011`` (``angle_tolerance``).
    _REDUCE_SWITCHES = {
        "chk010": ("preserve_borders", "isChecked"),
        "chk011": ("preserve_hard_edges", "isChecked"),
        "chk012": ("preserve_uv_borders", "isChecked"),
        "chk013": ("preserve_quads", "isChecked"),
        "cmb001": ("symmetry", "currentData"),
    }

    NO_MESH = (
        "<strong>No mesh in the selection</strong>.<br>"
        "Select polygon meshes or their components."
    )

    def __init__(self, switchboard):
        super().__init__(switchboard)
        self.ui = self.sb.loaded_ui.subdivision
        self.submenu = self.sb.loaded_ui.subdivision_submenu
        #: Which of Reduce's fields show (uitk ``FieldVisibility``, bound to
        #: its mode combobox by :meth:`tb000_init`).
        self._reduce_fields = None

    def _report(self, result):
        """Say so when an operation found no mesh to act on (it returned ``[]``)."""
        if result == []:
            self.sb.message_box(self.NO_MESH)

    # --------------------------------------------------- s000/s001  smooth preview
    # The mesh owns these levels (Maya: its smooth preview; Blender: its Subdivision
    # Surface modifier), so the spinboxes mirror the selection rather than persisting
    # their own copy: a restored value re-fires the slot on panel open, which would
    # smooth (and re-tessellate) whatever happened to be selected.
    def _init_smooth_level(self, widget, key):
        levels = self.tk.DisplayUtils.get_smooth_level()
        self.mirror_app_state(
            widget, (lambda: widget.setValue(levels[key])) if levels else None
        )

    def s000_init(self, widget):
        """Division Level: reflect the selection's live preview division level."""
        self._init_smooth_level(widget, "level")

    def s001_init(self, widget):
        """Tessellation Level: reflect the selection's live tessellation level."""
        self._init_smooth_level(widget, "adaptive_level")

    def _set_smooth_level(self, label, value, **level):
        """Set a smooth-preview level on the selection and say how many meshes
        took it (a locked or connected one keeps its own)."""
        try:
            meshes = self.tk.DisplayUtils.set_smooth_level(None, **level)
        except ValueError as error:
            self.sb.message_box(f"{label} <hl>{value}</hl>: {error}")
            return
        if meshes:
            self.sb.message_box(
                f"{label}: <hl>{value}</hl> on <hl>{len(meshes)}</hl> mesh(es)."
            )

    def s000(self, value: int, widget: object) -> None:
        """Division Level (Maya: the smooth preview's divisions; Blender: the
        Subdivision Surface viewport level)."""
        self._set_smooth_level("Division Level", value, level=value)

    def s001(self, value: int, widget: object) -> None:
        """Tessellation Level (Maya: OpenSubdiv adaptive tessellation; Blender: the
        Subdivision Surface render level)."""
        self._set_smooth_level("Tessellation Level", value, adaptive_level=value)

    # ------------------------------------------------------------------ buttons
    def b000(self):
        """Quadrangulate: merge triangles into quads."""
        self._report(self.tk.EditUtils.quadrangulate(None))

    def b001(self):
        """Triangulate: split the selected faces into triangles."""
        self._report(self.tk.EditUtils.triangulate(None))

    def b008(self):
        """Add Divisions: subdivide the selected mesh."""
        self._report(self.tk.EditUtils.subdivide_mesh(None))

    def b011(self):
        """Convert Preview: bake the smooth preview into polygons."""
        applied = self.tk.EditUtils.apply_subdivision(None)
        if not applied:
            self.sb.message_box("No smooth preview to convert on the selection.")
            return
        self.sb.message_box(
            f"Converted the smooth preview on <hl>{len(applied)}</hl> object(s)."
        )

    def b028(self):
        """Quad Draw: Maya's retopology tool (Blender: Poly Build)."""
        self.activate_tool("Quad Draw")

    # ------------------------------------------------------------------ tb000  Reduce
    def _mode(self, menu) -> tuple:
        """The Reduce mode the combobox holds: its :attr:`REDUCE_MODES` row
        (the first for an entry it does not know)."""
        held = menu.cmb000.currentData()
        return next((row for row in self.REDUCE_MODES if row[0] == held), self.REDUCE_MODES[0])

    def tb000_init(self, widget):
        """Reduce's option box: a mode combobox, and below it only that
        mode's fields and the switches its host algorithm honors."""
        menu = widget.option_box.menu
        menu.setTitle("Reduce")
        LineEdit = self.sb.registered_widgets.LineEdit
        combo = menu.add(
            "QComboBox",
            setObjectName="cmb000",
            setCurrentTextPrefix="Mode:  ",
            setToolTip=self.sb.tooltip.fmt(
                title="Mode",
                body="What a click on Reduce does; its settings show below.",
                rows=[(label, does) for _mode, label, _algorithm, _fields, does in self.REDUCE_MODES],
            ),
        )
        for mode, label, *_rest in self.REDUCE_MODES:
            combo.addItem(label, mode)
        menu.add(
            LineEdit,
            setObjectName="txt011",
            setPrefix="Mesh Deviation %:",
            setText="1",
            setPlaceholderText="1",
            setToolTip=self.sb.tooltip.fmt(
                title="Mesh Deviation",
                body="Reduce each mesh to the fewest triangles whose surface "
                "strays no further than this from the mesh's, as a percent of "
                "the mesh's size.",
                rows=[("1", "close: for what is seen near"), ("blank", "1")],
                notes=["Whole meshes only: selected faces take a Target."],
            ),
        )
        menu.add(
            LineEdit,
            setObjectName="txt010",
            setPrefix="Target:",
            setText="50%",
            setPlaceholderText="50%",
            setToolTip=self.sb.tooltip.fmt(
                title="Target",
                body="What Reduce keeps of each mesh.",
                rows=[("50%", "half its triangles"), ("5000", "a triangle count"), ("blank", "50%")],
                notes=["Selected faces take a percent, of themselves."],
            ),
        )
        menu.add(
            LineEdit,
            setObjectName="txt012",
            setPrefix="Mesh Deviation %:",
            setPlaceholderText="off",
            setToolTip=self.sb.tooltip.fmt(
                title="Mesh Deviation",
                body="How far the reduced surface may stray from the mesh, as a "
                "percent of the mesh's size. A Target that strays further is "
                "raised to the lightest count that holds.",
                rows=[("1", "close: for what is seen near"), ("blank", "not held, not measured")],
                notes=["Whole meshes only."],
            ),
        )
        for name, text, checked, tip in (
            ("chk010", "Preserve Borders", True, "Hold open mesh borders fixed."),
            ("chk011", "Preserve Hard/Crease Edges", True, "Keep hard and crease edges (Blender: sharp edges, which a reduce can move)."),
            ("chk012", "Preserve UV Borders", True, "Hold UV borders."),
            ("chk013", "Preserve Quads", True, "Bias the reduction toward keeping quads."),
        ):
            menu.add("QCheckBox", setText=text, setObjectName=name, setChecked=checked, setToolTip=tip)
        symmetry = menu.add(
            "QComboBox",
            setObjectName="cmb001",
            setCurrentTextPrefix="Symmetry:  ",
            setToolTip=self.sb.tooltip.fmt(
                title="Symmetry",
                body="Keep the reduced mesh mirrored across a plane through the object's origin.",
                rows=[
                    ("Off", "not held"),
                    ("Object X", "across its YZ plane"),
                    ("Object Y", "across its XZ plane"),
                    ("Object Z", "across its XY plane"),
                ],
                notes=["Maya keeps fewer quads with it: its strict quad mode ignores symmetry."],
            ),
        )
        symmetry.addItem("Off", None)
        for axis in ptk.MeshReduction.SYMMETRY_AXES:
            symmetry.addItem(f"Object {axis.upper()}", axis)
        menu.add(
            "QDoubleSpinBox",
            setPrefix="Angle Tolerance: ",
            setObjectName="s011",
            set_limits=[0, 180, 0.5, 1],
            setValue=1.0,
            set_fixed_height=20,
            setToolTip="Max dihedral angle (degrees) treated as coplanar; "
            "near 0 is lossless on hard-surface meshes.",
        )
        honored = self.tk.EditUtils.DECIMATE_OPTIONS
        fields = self.sb.FieldVisibility()
        for mode, _label, algorithm, typed, _does in self.REDUCE_MODES:
            switches = [name for name, (option, _read) in self._REDUCE_SWITCHES.items() if option in honored[algorithm]]
            fields.define(mode, [getattr(menu, name) for name in (*typed, *switches)])
        fields.bind(menu.cmb000)
        self._reduce_fields = fields

    def _switches(self, menu, honored) -> Dict[str, Any]:
        """The switches the host algorithm honors (*honored*, its
        ``DECIMATE_OPTIONS`` row), as ``EditUtils`` keywords: what each
        widget holds."""
        return {
            option: getattr(getattr(menu, name), read)()
            for name, (option, read) in self._REDUCE_SWITCHES.items()
            if option in honored
        }

    def reduce_options(self, menu) -> Dict[str, Any]:
        """The option box's settings, in the mode it holds, as
        ``EditUtils.decimate`` keywords: Deviation's Mesh Deviation with no
        Target (the lightest mesh within it), or Target's Target (a ``%`` in
        it: a percent of the triangles kept; a bare number: a triangle
        count) and the Mesh Deviation it is held to; a blank field runs what
        its placeholder shows. Then the switches the host's reduce honors.

        Raises:
            ValueError: Saying which field holds something other than one
                number.
        """
        _mode, _label, _algorithm, typed_fields, _does = self._mode(menu)
        options: Dict[str, Any] = {"target": None, "deviation": None}
        for name in typed_fields:
            option, label, blank = self._REDUCE_FIELDS[name]
            typed_text = (getattr(menu, name).text() or "").strip() or blank or ""
            typed, unit = ptk.MeshReduction.typed_targets(typed_text)
            if len(typed) > 1:
                raise ValueError(f"{label} takes one number, not {len(typed)}.")
            options[option] = typed[0] if typed else None
            if option == "target" and typed:
                options["unit"] = unit
        options.update(self._switches(menu, self.tk.EditUtils.DECIMATE_OPTIONS["reduce"]))
        return options

    def _reduce(self, menu, **keywords) -> None:
        """Run Reduce with the option box's settings and say what is not as
        asked: a field that holds no one number, what the host refuses (a
        deviation asked of selected faces), no mesh in the selection, and
        each mesh that came out other than as asked."""
        said = []
        try:
            options = self.reduce_options(menu)
            processed = self.tk.EditUtils.decimate(None, **options, **keywords, note=said.append)
        except ValueError as error:
            self.sb.message_box(f"<strong>Not reduced</strong>.<br>Reduce: {html.escape(str(error))}")
            return
        if not processed:
            self.sb.message_box(self.NO_MESH)
        elif said:
            self.sb.message_box(self.noted_lines(said, lead=False))

    def tb000(self, widget):
        """Reduce: the selection, in the mode the option box holds (as
        installed, the lightest mesh within a Mesh Deviation of 1 percent).
        History is kept, so Maya's reduce stays tweakable.

        Acts on the selection as-is: whole meshes, or a component selection
        (Blender: in Edit Mode) to reduce only that region.
        """
        if (
            self.require_selection(
                "<strong>Nothing selected</strong>.<br>Select one or more meshes, "
                "or mesh components (Blender: in Edit Mode), to reduce."
            )
            is None
        ):
            return
        menu = widget.option_box.menu
        _mode, _label, algorithm, _fields, _does = self._mode(menu)
        if algorithm != "planar":
            self._reduce(menu, delete_history=False)
            return
        honored = self.tk.EditUtils.DECIMATE_OPTIONS["planar"]
        options = {"angle_tolerance": menu.s011.value()} if "angle_tolerance" in honored else {}
        options.update(self._switches(menu, honored))
        if not self.tk.EditUtils.dissolve_coplanar(None, **options):
            self.sb.message_box(self.NO_MESH)

    # ------------------------------------------------------------------ b029  LOD Groups
    def b029(self):
        """LOD Groups: open the LOD Groups panel, which makes LOD groups (from
        each selected mesh, or of selected meshes as its levels) and manages
        the scene's."""
        self.sb.handlers.marking_menu.show("lod_groups")

# --------------------------------------------------------------------------------------------
# Notes
# --------------------------------------------------------------------------------------------
