# !/usr/bin/python
# coding=utf-8
"""Each shared tool's one Slots class, paired by name with its ``ui/tools/<tool>.ui``
(``Tcl.register_shared``); a bridge's brings its window (uitk's ``ParamPanelSlots``).
A package, so a class imports by its module path.

:data:`CATEGORIES` declares each tool's category, the order the tool list reads in.
:data:`HOSTS` declares the tools one host serves; every other tool serves both.
:data:`RENAMED_FROM` declares the panel names a tool took over, and
:data:`RENAMED_HOSTS` the host each served. The host-free standalone apps
(Map Converter, the photogrammetry workflows, WebXR Preview, ...) are extapps':
a category's slots open one BY NAME through the host's external-app handler
(``self.sb.handlers.external_app.launch("converter")``), never from here.
"""

#: ``{category: its tools}``, every tool once, in the order the tool list shows
#: them (``docs/tools/README.md``, the one tool list: no README keeps another):
#: the categories as a reader looks for them, and in each the tools with the
#: most to show first. ``m3trik/scripts/sync_tool_help.py`` writes that list from
#: this table and each panel's own help card, and its ``--check`` fails for a
#: tool named in no category, so a new panel takes one to pass. A row is a
#: tool's name; a tool whose card is computed for its host (so no literal says
#: what it is) gives ``(tool, title, sentence)`` instead.
CATEGORIES = {
    "Shots": ("shot_manifest", "shot_sequencer", "shots"),
    "Animation": ("smart_bake", "key_stash", "blendshape_animator", "audio_clips"),
    "Rigging": ("articulated_rig", "tube_rig", "wheel_rig", "telescope_rig"),
    "Lighting and rendering": (
        "lightmap_baker",
        "light_rig",
        "shadow_rig",
        "hdr_manager",
        "render_effects",
    ),
    "Materials": (
        "emissive_groups",
        "game_shader",
        "shader_templates",
        "mat_converter",
        "color_id",
        "substance_bridge",
        "marmoset_bridge",
    ),
    "UVs and textures": (
        "texture_combine",
        "shell_xform",
        "rizom_bridge",
        "texture_path_editor",
    ),
    "Scene and export": (
        "scene_exporter",
        "lod_groups",
        "hierarchy_sync",
        "reference_manager",
        (
            "workspaces",
            "Workspaces",
            "Browse a directory tree of workspaces and switch between them, or define a project's file rules, "
            "in the <i>workspace.mel</i> format Maya and Blender share.",
        ),
        "channels",
        "naming",
        (
            "dcc_bridge",
            "DCC Bridge",
            "Send the selected objects to a fresh copy of the other DCC (Blender from Maya, Maya from Blender), "
            "which runs the chosen import template.",
        ),
        "calculator",
    ),
    "Modeling": (
        "bevel",
        "bridge",
        "mirror",
        "cut_on_axis",
        "snap",
        "duplicate_linear",
        "duplicate_radial",
        "duplicate_grid",
        "curve_to_tube",
        "dynamic_pipe",
        "curtain",
        "image_tracer",
        "image_to_plane",
        "exploded_view",
    ),
}

#: ``{tool: hosts it serves}`` (``Tcl.HOSTS`` keys) for the tools that serve one
#: host, each with the reason. A tool not named here serves every host. The
#: launcher registers a tool only in a host it serves (``Tcl.register_shared``),
#: so the other host never offers it: no menu row, no UI Browser entry, nothing
#: for ``marking_menu.show`` to open (CODE_STANDARD section 15: a tool with no
#: equivalent in a host is hidden there, never a stub). A host that gains the
#: tool's API adds itself here; the panel already calls only ``self.tk``.
HOSTS: dict = {}

#: ``{tool: {former panel: {former widget name: its name now}}}`` for the tools
#: that took over other panels' names (a merge or a rename), each with the
#: reason. A user's saved values live under the panel's name (its settings
#: branch: widget states, settings keys, shortcut overrides), so
#: ``Tcl.register_shared`` has uitk's ``PanelRenames.carry`` copy each former
#: panel's into the tool's store, once per host, before any panel loads
#: (CODE_STANDARD section 5: saved names keep their spelling, so a merge carries
#: them); ``check_saved_names.py`` reads this table to judge a former panel's
#: names in its tool's ``.ui``. A widget whose name the merge gave to another
#: keeps its values under its new name. A panel folded into an extapps app is
#: not a row: the app keeps one store, unsuffixed, on its own switchboard, so
#: the slot that launches it carries the values (``SceneSlots.b016``: the Unity
#: Bridge into Unity Scripts).
RENAMED_FROM = {
    # The cross-DCC bridges, one panel over the host's bridge to the other DCC:
    # the Blender Bridge in Maya, the Maya Bridge in Blender.
    "dcc_bridge": {"blender_bridge": {}, "maya_bridge": {}},
    # The Workspace Map (Maya) and the Workspace Editor (Blender), one panel. The
    # map keeps its Root Directory field's name, so the editor's Project Root
    # field moved.
    "workspaces": {"workspace_map": {}, "workspace_editor": {"txt000": "txt002"}},
    # The Material Updater, renamed for what it does: it converts the scene's
    # materials to a target workflow. Every widget keeps its name.
    "mat_converter": {"mat_updater": {}},
}

#: ``{former panel: hosts it served}`` (:data:`HOSTS`' shape) for the panels in
#: :data:`RENAMED_FROM`. Two former panels of one tool that served separate
#: hosts stored their values in separate hosts' stores, so a widget name both
#: keep never merges two users' values; ``check_saved_names.py`` requires it of
#: every name two formers keep (else the table renames one).
RENAMED_HOSTS = {
    "blender_bridge": ("maya",),
    "maya_bridge": ("blender",),
    "workspace_map": ("maya",),
    "workspace_editor": ("blender",),
    "mat_updater": ("maya", "blender"),
}
