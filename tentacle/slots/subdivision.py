# !/usr/bin/python
# coding=utf-8
"""Subdivision: one Slots class for both hosts.

Every operation is the host toolkit's ``EditUtils`` / ``DisplayUtils``
(``self.tk``), given ``None`` for the selection; each is one undo step in its
host, and with no mesh to act on returns ``[]`` without running. Maya runs its
own menu commands (Quadrangulate, Add Divisions, Convert Smooth Preview, with
the settings their option boxes last applied) and its smooth mesh preview;
Blender edits the mesh with bmesh and drives a Subdivision Surface modifier.

Decimate's two algorithms honor different options in each host -- Maya's
quadric-error reduce holds borders, hard edges and UV borders, Blender's
planar dissolve does -- so the option box grays out what the host's
``EditUtils.DECIMATE_OPTIONS`` says the chosen algorithm ignores.

Reduce is stated as LOD Groups states a level (``ptk.MeshReduction``): a
Target (``50%`` of the triangles kept, ``5000`` triangles, blank for the
lightest mesh) and the Mesh Deviation it is held to. The Reduce button runs
the same settings in one click.
"""

import html
from typing import Any, Dict

import pythontk as ptk

from tentacle import Slots


class SubdivisionSlots(Slots):
    #: The Decimate option box: widget -> (the ``DECIMATE_OPTIONS`` keyword it
    #: sets, the reader of its value). The two typed fields are read by
    #: :meth:`reduce_options`.
    _DECIMATE_WIDGETS = {
        "txt010": ("target", "text"),
        "txt011": ("deviation", "text"),
        "chk010": ("preserve_borders", "isChecked"),
        "chk011": ("preserve_hard_edges", "isChecked"),
        "chk012": ("preserve_uv_borders", "isChecked"),
        "chk013": ("preserve_quads", "isChecked"),
        "chk014": ("symmetry", "isChecked"),
        "s011": ("angle_tolerance", "value"),
    }

    #: Reduce's typed fields: the keyword each states -> (its widget, the
    #: name a message calls it by).
    _REDUCE_FIELDS = {
        "target": ("txt010", "Target"),
        "deviation": ("txt011", "Mesh Deviation"),
    }

    NO_MESH = (
        "<strong>No mesh in the selection</strong>.<br>"
        "Select polygon meshes or their components."
    )

    def __init__(self, switchboard):
        super().__init__(switchboard)
        self.ui = self.sb.loaded_ui.subdivision
        self.submenu = self.sb.loaded_ui.subdivision_submenu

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

    def b005(self):
        """Reduce: the one-click form of Decimate's Reduce, run with its Target
        and Mesh Deviation whichever algorithm Decimate is set to (as
        installed, half the triangles; no Target and a Mesh Deviation, the
        lightest mesh within it). History is kept, so Maya's reduce stays
        tweakable. Whole meshes or, given a component selection (Blender: in
        Edit Mode), only that region."""
        if self.require_selection() is None:
            return
        self._reduce(self.ui.tb000.option_box.menu, delete_history=False)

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

    # ------------------------------------------------------------------ tb000  Decimate
    @staticmethod
    def _algorithm(menu):
        """The chosen Decimate algorithm: ``"reduce"`` or ``"planar"``."""
        return "planar" if menu.cmb000.currentData() == "planar" else "reduce"

    def tb000_init(self, widget):
        """Initialize Decimate."""
        menu = widget.option_box.menu
        menu.setTitle("Decimate")
        cmb = menu.add(
            "QComboBox",
            setObjectName="cmb000",
            setToolTip=self.sb.tooltip.fmt(
                title="Algorithm",
                rows=[
                    ("Reduce", "to a Target, held to a Mesh Deviation; changes the shape."),
                    ("Planar", "dissolves the edges between near-coplanar faces; keeps the shape."),
                ],
            ),
        )
        for text, data in (
            ("Reduce", "reduce"),
            ("Planar (Coplanar Dissolve)", "planar"),
        ):
            cmb.addItem(text, data)
        menu.add(
            self.sb.registered_widgets.LineEdit,
            setObjectName="txt010",
            setPrefix="Target:",
            setText="50%",
            setPlaceholderText="lightest within Mesh Deviation",
            setToolTip=self.sb.tooltip.fmt(
                title="Target",
                body="What Reduce keeps of each mesh.",
                rows=[
                    ("50%", "half its triangles"),
                    ("5000", "a triangle count"),
                    ("blank", "the lightest mesh within Mesh Deviation"),
                ],
                notes=["Selected faces take a percent, of themselves."],
            ),
        )
        menu.add(
            self.sb.registered_widgets.LineEdit,
            setObjectName="txt011",
            setPrefix="Mesh Deviation %:",
            setPlaceholderText="off",
            setToolTip=self.sb.tooltip.fmt(
                title="Mesh Deviation",
                body="How far the reduced surface may stray from the mesh, as a "
                "percent of the mesh's size. A Target that strays further is "
                "raised to the lightest count that holds.",
                rows=[
                    ("1", "close: for what is seen near"),
                    ("blank", "not held, not measured"),
                ],
                notes=["Whole meshes only."],
            ),
        )
        menu.add(
            "QCheckBox",
            setText="Preserve Borders",
            setObjectName="chk010",
            setChecked=True,
            setToolTip="Hold open mesh borders fixed.",
        )
        menu.add(
            "QCheckBox",
            setText="Preserve Hard/Crease Edges",
            setObjectName="chk011",
            setChecked=True,
            setToolTip="Hold hard and crease edges (Blender: sharp edges).",
        )
        menu.add(
            "QCheckBox",
            setText="Preserve UV Borders",
            setObjectName="chk012",
            setChecked=True,
            setToolTip="Hold UV borders.",
        )
        menu.add(
            "QCheckBox",
            setText="Preserve Quads",
            setObjectName="chk013",
            setChecked=True,
            setToolTip="Bias the reduction toward keeping quads.",
        )
        menu.add(
            "QCheckBox",
            setText="Symmetry (X)",
            setObjectName="chk014",
            setChecked=False,
            setToolTip="Reduce symmetrically about X.",
        )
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

        # Gray out what the host's chosen algorithm ignores.
        def _sync(*_):
            honored = self.tk.EditUtils.DECIMATE_OPTIONS[self._algorithm(menu)]
            for name, (option, _reader) in self._DECIMATE_WIDGETS.items():
                getattr(menu, name).setEnabled(option in honored)

        menu.cmb000.currentIndexChanged.connect(_sync)
        _sync()

    def reduce_options(self, menu) -> Dict[str, Any]:
        """Reduce's settings as ``EditUtils.decimate`` keywords: the Target
        as typed (a ``%`` in it: a percent of the triangles kept; a bare
        number: a triangle count; blank: ``None``, the lightest mesh within
        the deviation), the Mesh Deviation (blank: ``None``, not held) and
        the switches the host's reduce honors.

        Raises:
            ValueError: Saying which field holds something other than one
                number.
        """
        options: Dict[str, Any] = {}
        for option, (name, label) in self._REDUCE_FIELDS.items():
            typed, unit = ptk.MeshReduction.typed_targets(getattr(menu, name).text())
            if len(typed) > 1:
                raise ValueError(f"{label} takes one number, not {len(typed)}.")
            options[option] = typed[0] if typed else None
            if option == "target" and typed:
                options["unit"] = unit
        honored = self.tk.EditUtils.DECIMATE_OPTIONS["reduce"]
        for name, (option, reader) in self._DECIMATE_WIDGETS.items():
            if option in honored and option not in self._REDUCE_FIELDS:
                options[option] = getattr(getattr(menu, name), reader)()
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
            self.sb.message_box(f"<strong>Not reduced</strong>.<br>Decimate, Reduce: {html.escape(str(error))}")
            return
        if not processed:
            self.sb.message_box(self.NO_MESH)
        elif said:
            self.sb.message_box(self.noted_lines(said, lead=False))

    def tb000(self, widget):
        """Decimate: reduce to a Target held to a Mesh Deviation, or dissolve
        coplanar faces.

        Acts on the selection as-is: whole meshes, or a component selection
        (Blender: in Edit Mode) to decimate only that region.
        """
        if (
            self.require_selection(
                "<strong>Nothing selected</strong>.<br>Select one or more meshes, "
                "or mesh components (Blender: in Edit Mode), to decimate."
            )
            is None
        ):
            return
        menu = widget.option_box.menu
        if self._algorithm(menu) != "planar":
            self._reduce(menu)
            return
        honored = self.tk.EditUtils.DECIMATE_OPTIONS["planar"]
        options = {
            option: getattr(getattr(menu, name), reader)()
            for name, (option, reader) in self._DECIMATE_WIDGETS.items()
            if option in honored
        }
        if not self.tk.EditUtils.dissolve_coplanar(None, **options):
            self.sb.message_box(self.NO_MESH)

    # ------------------------------------------------------------------ tb001  Create LODs
    def tb001_init(self, widget):
        """Create LODs keeps no settings of its own: they are the LOD Groups
        panel's Create page, which its option box opens."""
        widget.option_box.set_action(
            callback=self._open_lod_groups,
            icon="option_box",
            tooltip=self.sb.tooltip.fmt(
                title="LOD Groups",
                body="Open the panel: the settings Create LODs runs with, and "
                "the LOD groups the scene holds.",
            ),
        )

    def _open_lod_groups(self):
        """Open the LOD Groups panel on its Create page."""
        self.sb.handlers.marking_menu.show("lod_groups")
        slots = self.sb.get_slots_instance("lod_groups")
        if slots is not None:
            slots.show_page("create")

    def tb001(self, widget):
        """Create LODs: make a LOD group of each selected mesh -- the mesh as
        ``<name>_LOD0`` and reduced copies beside it as ``_LOD1``, ``_LOD2`` ...
        (the names Unity reads), under a group ``<name>`` (Maya: a LOD Group
        node) -- with the LOD Groups panel's settings
        (``LodGroupsSlots.create_lods``, which says what was made). One undo
        step."""
        slots = self.sb.get_slots_instance("lod_groups")
        if slots is not None:
            slots.create_lods()

# --------------------------------------------------------------------------------------------
# Notes
# --------------------------------------------------------------------------------------------
