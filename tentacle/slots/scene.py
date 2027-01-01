# !/usr/bin/python
# coding=utf-8
"""Scene: one Slots class for both hosts.

Every host call goes through the host toolkit (``self.tk``):

* **Recent files / autosaves** (``list000`` / ``cmb002``): ``EnvUtils.get_recent_files``
  / ``get_recent_autosave`` list them, ``EnvUtils.open_scene`` opens one.
* **Import / Export** (``list001`` / ``list002``): a row per format, the same names in
  either host -- a scene file (``Import BLEND``, ``Import MA/MB``) through the host's own
  reader (``EnvUtils.import_scene_file``) or the other DCC's through its engine
  (``ForeignSceneBridge.importer()``), a file the host reads itself through
  ``EnvUtils.scene_import``, a one-shot through Export Scene's writer -- and the host's
  own import / export commands (``EnvUtils.get_file_commands`` / ``run_file_command``:
  Maya's File-menu dialogs, Send To and preset editors; Blender's operators with their
  file browsers).
* **Export Scene** (``tb003``): the option box, the guards and the path, then one
  ``EnvUtils.export_scene`` write -- or the foreign bridge for the other DCC's scene.
* **Tools** (``list003``): bridges, managers, fixes and diagnostics, each a slot-wired
  leaf. A leaf only one host serves names that host (``requires``) and is hidden on
  the other; the tool panels it opens are tentacle's shared tools
  (``marking_menu.show``).
* **The workspace footer**: refreshed on the host's workspace events
  (``ScriptJobManager.WORKSPACE_EVENTS``).

Where the other DCC is named (the Maya Bridge, a scene file's tooltip) the name comes off
the foreign bridge (``spec.app.name``, ``save_extensions``), so one table serves both hosts.
"""

import contextlib
import functools
import html
import os

import pythontk as ptk

from tentacle import Slots
from .tools._app_bridge.host_bridge import HostBridge
from .tools._app_bridge.toolkit_prompt import offer_for, offer_toolkit


class SceneSlots(Slots):
    # ------------------------------------------------------------------ export tables
    #: What the panel reads and writes, in the order it lists them: a format's key (the
    #: format combo's data, ``EnvUtils.export_scene``'s ``file_format``) -> its label and
    #: the extensions its writer takes, the default first (a USD layer is text, crate or a
    #: package by its extension; a Maya scene ASCII or binary). One table in either host:
    #: :meth:`_is_foreign` says which scene file is the other DCC's.
    FORMATS = {
        "fbx": ("FBX", (".fbx",)),
        "obj": ("OBJ", (".obj",)),
        "glb": ("GLB", (".glb",)),
        "usd": ("USD", ptk.USD_EXTENSIONS),
        "blend": ("BLEND", (".blend",)),
        "ma": ("MA", (".ma", ".mb")),
    }
    #: The Export Scene format combo's objectName. It stores the format's key; the row
    #: numbers stored before that (:meth:`tb003_init`) had the other DCC's scene fifth.
    EXPORT_FORMAT_COMBO = "cmb_export_format"
    #: ``(label, data)`` for the Export Scene scope combo. Selected Only LEADS: the
    #: leading item is what an unconfigured option box shows.
    EXPORT_SCOPE_ITEMS = (
        ("Scope: Selected Only", "selected"),
        ("Scope: Entire Scene", "all"),
    )
    #: ``(label, data)`` for the save-location combo. Project Export Folder leads, so
    #: the default route is the no-prompt one the button labels "Quick".
    EXPORT_SAVE_ITEMS = (
        ("Save To: Project Export Folder", "export_dir"),
        ("Save To: Prompt for File", "prompt"),
    )
    #: The button label's scope word, per ``cmb_scope`` data value.
    EXPORT_SCOPE_LABELS = {"all": "Scene", "selected": "Selected"}
    #: The save mode that writes without asking -- the one the label marks "Quick".
    EXPORT_QUICK_SAVE_MODE = "export_dir"
    #: Export Scene's toggles: ``(objectName, label, on by default, the
    #: EnvUtils.export_scene option, the formats it applies to, its tooltip)``. A format
    #: shows the ones it has; a scene file has none, it holds everything.
    EXPORT_TOGGLES = (
        (
            "chk_cameras",
            "Include Cameras",
            False,
            "include_cameras",
            ("fbx", "glb", "usd"),
            "The scene's cameras. Under <b>Selected Only</b> a camera is exported when "
            "it is selected.",
        ),
        (
            "chk_lights",
            "Include Lights",
            False,
            "include_lights",
            ("fbx", "glb", "usd"),
            "The scene's lights. Under <b>Selected Only</b> a light is exported when it "
            "is selected.",
        ),
        (
            "chk_skins",
            "Include Skins",
            True,
            "include_skins",
            ("fbx", "glb", "usd"),
            "The skeleton and weights of each skinned mesh. Blend shapes are always "
            "exported.",
        ),
        (
            "chk_animation",
            "Include Animation",
            True,
            "include_animation",
            ("fbx", "glb", "usd"),
            "Whatever moves over the scene's frame range, constraints and drivers "
            "included.",
        ),
        (
            "chk_tangents",
            "Include Tangents/Binormals",
            True,
            "include_tangents",
            ("fbx", "glb"),
            "Per-vertex tangents, for normal maps to shade in a game engine as they were "
            "baked. A dense mesh exports in about half the time and size without them.",
        ),
        (
            "chk_embed",
            "Embed Textures",
            True,
            "embed_textures",
            ("fbx",),
            "Copy the texture files into the FBX. Off, it refers to them where they are, "
            "which is far smaller and faster with large maps.",
        ),
        (
            "chk_materials",
            "Include Materials (.mtl)",
            True,
            "include_materials",
            ("obj",),
            "Write the materials beside the OBJ, in a .mtl file that refers to their "
            "textures.",
        ),
    )
    #: The toggles of :attr:`EXPORT_TOGGLES` the scope decides under Selected Only.
    EXPORT_SCENE_TOGGLES = ("chk_cameras", "chk_lights")
    #: Triangle count at/above which an export with tangents on (a cost that scales
    #: with the mesh) earns a heads-up before the blocking write. Tunable.
    _DENSE_TRI_THRESHOLD = 5_000_000

    # ------------------------------------------------------------------ list tables
    #: The Import list, in order: ``(label, method)``. The host's own import command of
    #: that name runs where it has one (``EnvUtils.get_file_commands("import")``), else
    #: the method; a row with neither is not listed. A host command this table does not
    #: name follows the rows.
    _IMPORT_ROWS = (
        ("Import File", None),
        ("Import Options", None),
        ("Import FBX", "_import_fbx"),
        ("Import OBJ", None),
        ("Import glTF", "_import_gltf"),
        ("Import USD", "_import_usd"),
        ("Import CAD", "_import_cad"),
        ("Import BLEND", "_import_blend"),
        ("Import MA/MB", "_import_ma"),
        ("FBX Import Presets", None),
        ("OBJ Import Presets", None),
    )
    #: The Export list's one-shots, in order (see :attr:`_IMPORT_ROWS`).
    _EXPORT_ROWS = (
        ("Export Selection", None),
        ("Export FBX", None),
        ("Export OBJ", None),
        # Blender's own glTF exporter; Maya has none: Export Scene's GLB route.
        ("Export glTF", "_export_gltf"),
        ("Export USD", "_export_usd"),
        ("Export BLEND", "_export_blend"),
        ("Export MA", "_export_ma"),
        ("Export All", None),
        ("Send to Unreal", None),
        ("Send to Unity", None),
        ("GoZ", None),
        ("Send to 3dsMax: As New Scene", None),
        ("Send to 3dsMax: Update Current", None),
        ("Send to 3dsMax: Add to Current", None),
        ("Export to Offline File", None),
        ("Export Options", None),
        ("FBX Export Presets", None),
        ("OBJ Export Presets", None),
    )
    #: The Export list's tool-panel row: a launcher rather than a one-shot, added
    #: beside Export Scene (nearest the trigger row).
    _SCENE_EXPORTER = "Scene Exporter"
    #: The rows that open a panel or a settings window rather than import or export a
    #: file: tinted apart from the rest, in both lists.
    _TINTED_ROWS = frozenset(
        {
            _SCENE_EXPORTER,
            "Import Options",
            "FBX Import Presets",
            "OBJ Import Presets",
            "Export Options",
            "FBX Export Presets",
            "OBJ Export Presets",
        }
    )

    # ------------------------------------------------------------------ footer
    FOOTER_DEFAULT_TEXT = "No workspace set"
    FOOTER_TRUNCATE = {"length": 96, "mode": "middle"}
    #: Set in ``__init__`` from :meth:`_create_footer_controller`. Declared here
    #: because the handler reads it, and the subscription is live from inside that
    #: call -- before the assignment lands.
    _footer_controller = None

    def __init__(self, switchboard):
        super().__init__(switchboard)
        self.ui = self.sb.loaded_ui.scene
        self.submenu = self.sb.loaded_ui.scene_submenu
        self._footer_controller = self._create_footer_controller()

    # ------------------------------------------------------------------ host facts
    def _foreign_bridge(self):
        """The bridge class that writes the other DCC's native scene (mayatk's
        ``BlenderBridge``, blendertk's ``MayaBridge``): its ``spec.app.name`` names
        that app, its ``save_extensions`` the files it writes (the toolkit's
        ``ForeignSceneBridge``)."""
        return self.tk.ForeignSceneBridge

    def _foreign_app(self) -> str:
        """The other DCC's display name: "Blender" in Maya, "Maya" in Blender."""
        return self._foreign_bridge().spec.app.name

    def _is_foreign(self, key: str) -> bool:
        """Whether format *key* is the other DCC's scene file, which its bridge writes
        and its engine reads (a .blend in Maya, a .ma in Blender)."""
        return f".{key}" in self._foreign_bridge().save_extensions

    def _scene_path(self) -> str:
        """The open scene, or "" when it has never been saved."""
        return self.tk.EnvUtils.saved_scene_path() or ""

    def _browse_start(self) -> str:
        """Where a file browser opens: beside the open scene, else in the workspace."""
        return os.path.dirname(self._scene_path()) or (
            self.tk.EnvUtils.workspace_root() or ""
        )

    def _report_error(self, error):
        """Show a host refusal as text: errors quote paths like ``</>``."""
        self.sb.message_box(html.escape(str(error)))

    # ------------------------------------------------------------------ workspace footer
    def _create_footer_controller(self):
        """Bind the panel footer to the workspace resolver and return its controller.

        The footer refreshes on the host's workspace events
        (``ScriptJobManager.WORKSPACE_EVENTS``: Maya's ``workspaceChanged``; Blender
        has none, so its scene open / save). The footer is owned by the MainWindow,
        so it outlives every widget ``_init``; the controller comes off the footer
        widget itself (``footer.status_controller``), uitk reached through the
        switchboard's window only.
        """
        footer = getattr(self.ui, "footer", None)
        if not footer:
            return None
        jobs = self.tk.ScriptJobManager
        mgr = jobs.instance()
        for event in jobs.WORKSPACE_EVENTS:
            mgr.subscribe(event, self._on_workspace_changed, owner=footer)
        mgr.connect_cleanup(footer, owner=footer)
        return footer.status_controller(
            resolver=self._workspace_status,
            default_text=self.FOOTER_DEFAULT_TEXT,
            truncate_kwargs=self.FOOTER_TRUNCATE,
        )

    def _workspace_status(self) -> str:
        """The footer's text: the current workspace's folder name, or ""."""
        root = self.tk.EnvUtils.workspace_root()
        return os.path.basename(os.path.normpath(root)) if root else ""

    def _on_workspace_changed(self):
        """Workspace event handler: refresh the footer's workspace status."""
        if self._footer_controller:
            self._footer_controller.update()

    # ------------------------------------------------------------------ list000 Recent Files
    def list000_init(self, widget):
        """Initialize Recent Files."""
        widget.fixed_item_height = 18
        widget.apply_preset(
            "expand_up" if widget.ui.has_tags("submenu") else "hover_menu"
        )
        recent_files = self.tk.EnvUtils.get_recent_files(slice(0, 11))
        w1 = widget.add("Recent Files")
        truncated = ptk.truncate(recent_files, 65)
        w1.sublist.add(zip(truncated, recent_files))
        widget.setVisible(bool(recent_files))

    @Slots.Signals("on_item_interacted")
    def list000(self, item):
        """Recent Files: open the picked scene."""
        data = item.item_data()
        if data:  # the "Recent Files" category row carries no file
            self._open_scene(str(data))

    def _open_scene(self, path):
        """Open *path* in place of the current scene, offering to save its changes
        first (:meth:`confirm_discard_unsaved`); say so when it would not open."""
        if not self.confirm_discard_unsaved():
            return
        if not self.tk.EnvUtils.open_scene(path):
            self.sb.message_box(
                f"Could not open <hl>{ptk.format_path(path, 'file')}</hl>.<br>"
                "See the script output for the reason."
            )

    # ------------------------------------------------------------------ cmb002 Autosave
    def cmb002_init(self, widget):
        """Initialize Autosave: the last day's autosaves, newest first."""
        recent_autosaves = self.tk.EnvUtils.get_recent_autosave(
            filter_time=24, timestamp_format="%H:%M:%S"
        )
        widget.add(
            {
                f"{stamp}  {ptk.format_path(path, 'file')}": path
                for path, stamp in recent_autosaves
            },
            header="Autosave:",
            clear=True,
        )

    def cmb002(self, index, widget):
        """Autosave: reopen a recent autosaved scene."""
        self._open_scene(widget.items[index])

    # ------------------------------------------------------------------ list001/002 rows
    def _list_rows(self, rows, direction):
        """``[(label, action)]`` for the Import or Export list: *rows* in their order,
        each the host's own command of that name where it has one
        (``EnvUtils.get_file_commands(direction)``), else the method; then any host
        command *rows* does not name."""
        offered = list(self.tk.EnvUtils.get_file_commands(direction))
        resolved = []
        for label, method in rows:
            if label in offered:
                offered.remove(label)
                resolved.append((label, self._file_command(label)))
            elif method is not None:
                resolved.append((label, getattr(self, method)))
        return resolved + [(name, self._file_command(name)) for name in offered]

    def _file_command(self, name):
        """The action running the host's own import / export command *name*."""
        return functools.partial(self._run_file_command, name)

    def _run_file_command(self, name):
        """Run the host's own import / export command *name*; a refusal (nothing
        selected, a plug-in that will not load) reaches the user as the host words it."""
        try:
            self.tk.EnvUtils.run_file_command(name)
        except (RuntimeError, ValueError) as error:
            self._report_error(error)

    @classmethod
    def _add_rows(cls, sublist, rows, tooltips=None):
        """Add *rows* to *sublist*, each item's action as its data; *tooltips* maps a
        row's label to its tooltip."""
        tooltips = tooltips or {}
        for label, action in rows:
            options = {"setToolTip": tooltips[label]} if label in tooltips else {}
            if label in cls._TINTED_ROWS:
                options["set_tinted"] = True
            sublist.add(label, data=action, **options)

    @staticmethod
    def _run_item(item):
        """Run a list item's action; a category row carries none."""
        action = item.item_data()
        if callable(action):
            action()

    # ------------------------------------------------------------------ list001 Import
    def list001_init(self, widget):
        """Initialize Import."""
        widget.fixed_item_height = 18
        # Lowest list in the submenu: open downward, covering the root row. The
        # panel's header-menu row fans right on hover instead.
        widget.apply_preset(
            "expand_overlay" if widget.ui.has_tags("submenu") else "hover_menu"
        )
        root = widget.add(
            "Import",
            setToolTip="Import a file: FBX, OBJ, glTF, USD, CAD, or a Blender or Maya "
            "scene.",
        )
        self._add_rows(
            root.sublist,
            self._list_rows(self._IMPORT_ROWS, "import"),
            tooltips={
                "Import CAD": self._import_cad_tooltip(),
                "Import BLEND": self._scene_file_tooltip("blend", "Import"),
                "Import MA/MB": self._scene_file_tooltip("ma", "Import"),
            },
        )

    @Slots.Signals("on_item_interacted")
    def list001(self, item):
        """Import: run the picked row."""
        self._run_item(item)

    def _pull_scene(self, file_types, title, filter_description, kind, importer=None):
        """Browse for a file and pull it into the scene.

        Every Import row of this panel's shares this body -- only the browse filter and
        the wording differ -- so the wait cursor and the failure report cannot drift
        between them.

        Parameters:
            file_types: Browse filter globs, e.g. ``["*.blend"]``.
            title: File-dialog title.
            filter_description: File-dialog filter label.
            kind: What failed, for the error message ("MA/MB", "USD").
            importer: ``importer(path) -> imported objects``; by default the reader of
                that file (:meth:`_reader`).
        """
        src = self.sb.file_dialog(
            file_types=file_types,
            title=title,
            start_dir=self._browse_start(),
            filter_description=filter_description,
            allow_multiple=False,
        )
        if not src:
            return
        importer = importer or self._reader(src)
        if importer is None:
            return
        try:
            with self.sb.busy_cursor(), self._warned(importer) as notes:
                imported = importer(src)
        except Exception as error:  # noqa: BLE001 - every engine failure, one report
            self.sb.message_box(
                f"{kind} import failed: <hl>{html.escape(str(error))}</hl>"
            )
            return
        self._report(f"Imported <hl>{len(imported)}</hl> object(s) from <hl>{os.path.basename(src)}</hl>.", notes)

    #: How many of a crossing's notes its report names; the script output has them all.
    NOTES_SHOWN = 8

    @staticmethod
    def _warned(run):
        """What the engine *run* is a method of warns of meanwhile (``ptk.LoggingMixin.warned``)."""
        engine = getattr(run, "__self__", None)
        return engine.warned() if isinstance(engine, ptk.LoggingMixin) else contextlib.nullcontext(())

    def _report(self, text, notes):
        """Say *text*, and under it the *notes*: what did not cross whole. With any it stays
        up until it is dismissed."""
        if not notes:
            self.sb.message_box(text)
            return
        shown = [f"- {html.escape(note)}" for note in notes[: self.NOTES_SHOWN]]
        if len(notes) > len(shown):
            shown.append(f"and {len(notes) - len(shown)} more: see the script output")
        self.sb.message_box("<br>".join([text, "", *shown]), timeout=None)

    def _reader(self, src):
        """What imports the file at *src*, ``path -> imported objects``: the host itself
        where it reads the file (``EnvUtils.scene_import``: an FBX, a USD, Blender a
        glTF), else the other DCC's engine (``ForeignSceneBridge.importer()``: its scene;
        in Maya a glTF, read as a .ma), its toolkit offered first. ``None`` where that
        offer is refused."""
        own = self.tk.EnvUtils.scene_import()
        if own.reads(src):
            return own().import_scene
        engine = self.tk.ForeignSceneBridge.importer()()
        engine.run_on = HostBridge.machine_for(self.sb, engine)
        return engine.import_scene if offer_for(self.sb, engine, src) else None

    def _scene_file_label(self, key: str) -> str:
        """A scene file as its Import row names it, by every extension it has: ``MA/MB``."""
        return "/".join(ext.lstrip(".").upper() for ext in self.FORMATS[key][1])

    def _scene_file_tooltip(self, key: str, verb: str) -> str:
        """The tooltip of a scene file's Import or Export row (*verb*)."""
        foreign = self._is_foreign(key)
        app = self._foreign_app() if foreign else self.tk.EnvUtils.APP_NAME
        if verb == "Import":
            label = self._scene_file_label(key)
            body = f"Bring everything a {app} scene holds into this one."
            hint = "To keep it linked to its file: Tools > Manage > Reference Manager."
        else:
            label = self.FORMATS[key][0]
            body = f"Write the whole scene as a {app} scene."
            hint = "This scene stays the open one."
        return self.sb.tooltip.fmt(title=f"{verb} {label}", body=body, hint=hint)

    def _import_blend(self):
        """Import BLEND (Import list row): a Blender scene."""
        self._import_scene("blend")

    def _import_ma(self):
        """Import MA/MB (Import list row): a Maya scene."""
        self._import_scene("ma")

    def _import_scene(self, key: str):
        """Import a scene file: the host's own through its reader
        (``EnvUtils.import_scene_file``), the other DCC's through its engine."""
        label = self._scene_file_label(key)
        self._pull_scene(
            [f"*{ext}" for ext in self.FORMATS[key][1]],
            f"Import {label}",
            f"{label} Files",
            label,
            importer=None if self._is_foreign(key) else self.tk.EnvUtils.import_scene_file,
        )

    def _import_fbx(self):
        """Import an FBX with ALL its animation: the takes that agree play as one, the
        alternatives are parked in Key Stash."""
        self._pull_scene(["*.fbx"], "Import FBX", "FBX Files", "FBX")

    def _import_gltf(self):
        """Import a glTF container (.glb / .gltf)."""
        self._pull_scene(["*.glb", "*.gltf"], "Import glTF", "glTF Files", "glTF")

    def _import_usd(self):
        """Import a USD layer or package: every prim, its animation as keys."""
        self._pull_scene(
            [f"*{ext}" for ext in ptk.USD_EXTENSIONS], "Import USD", "USD Files", "USD"
        )

    def _import_cad_tooltip(self):
        """Import CAD's row: the formats the engine reads
        (``CadImport.formats_label``), and where its settings are. It keeps none
        of its own: they are the File Converter's, which the Tools list opens."""
        return self.sb.tooltip.fmt(
            title="Import CAD",
            body=f"Import a CAD file, {ptk.CadImport.formats_label()}: converted to "
            "GLB with the File Converter's CAD settings (deviation, angle, up axis), "
            "then imported.",
            hint="Those settings: Tools > Convert > File Converter.",
        )

    def _import_cad(self):
        """Import a CAD file (Import list row): the File Converter converts it to
        GLB, with that tool's CAD settings (deviation, angle, up axis), and
        the GLB it writes is imported as Import glTF imports one. OpenCascade, which
        reads the file, is offered for install on first use, before any file is asked
        for."""
        converter = self._file_converter()
        if converter is None or not converter.slots.ensure_opencascade():
            return

        def through_glb(src):
            glb = converter.slots.cad_to_glb(src)
            return self._reader(glb)(glb)

        self._pull_scene(
            [f"*{ext}" for ext in ptk.CadImport.EXTENSIONS],
            "Import CAD",
            "CAD Files",
            "CAD",
            importer=through_glb,
        )

    # ------------------------------------------------------------------ list002 Export
    def list002_init(self, widget):
        """Initialize Export.

        Population order keeps the two tools nearest the trigger row. The submenu
        expands upward, so it is populated in reverse: the LAST item added sits
        nearest the trigger -- Scene Exporter, then Export Scene (``tb003``, its
        option-box gear and all) closest to the cursor, the one-shots stacking above.
        The panel's hover_menu flyout fans right with its top row at the trigger, so
        the same rows go in the opposite order: tools first, one-shots below.
        """
        submenu = widget.ui.has_tags("submenu")
        widget.fixed_item_height = 18
        widget.apply_preset("expand_up" if submenu else "hover_menu")
        root = widget.add(
            "Export",
            setToolTip="Export the scene or the selection: FBX, OBJ, glTF, USD, or a "
            "Blender or Maya scene.",
        )
        one_shots = self._list_rows(self._EXPORT_ROWS, "export")
        tooltips = {
            "Export BLEND": self._scene_file_tooltip("blend", "Export"),
            "Export MA": self._scene_file_tooltip("ma", "Export"),
        }
        exporter = (self._SCENE_EXPORTER, self._open_scene_exporter)
        # Registering tb003 runs tb003_init (building the option-box menu), wires
        # clicked -> tb003, and binds ui.tb003 so the panel's entry reads the shared
        # options.
        tb003_kwargs = dict(
            setObjectName="tb003",
            # Placeholder only -- tb003_init's wiring relabels it from the options.
            setText=self._default_export_button_text(),
            setToolTip=self.sb.tooltip.fmt(
                title="Export Scene",
                body="Export as the button says: what, and in which format. "
                "<b>Quick</b> writes straight into the project's export folder.",
                hint="The gear sets the format, the scope, what is included and where "
                "it is saved.",
            ),
            set_tinted=True,
        )
        if submenu:
            self._add_rows(root.sublist, one_shots[::-1], tooltips)
            self._add_rows(root.sublist, [exporter])
            self.add_slot_widget(root.sublist, **tb003_kwargs)
        else:
            self.add_slot_widget(root.sublist, **tb003_kwargs)
            self._add_rows(root.sublist, [exporter])
            self._add_rows(root.sublist, one_shots, tooltips)

    @Slots.Signals("on_item_interacted")
    def list002(self, item):
        """Export: run the picked one-shot or open the Scene Exporter.

        tb003 never arrives here -- its option-box wrap swapped it out of the list's
        item set, so its own clicked signal drives the slot (``Slots.add_slot_widget``).
        """
        self._run_item(item)

    def _open_scene_exporter(self):
        """Scene Exporter: the shared task / check export panel."""
        self.sb.handlers.marking_menu.show("scene_exporter")

    def _export_usd(self):
        """Export USD (Export list row)."""
        self._export_one_shot("usd")

    def _export_gltf(self):
        """Export glTF (Export list row, where the host has no exporter of its own)."""
        self._export_one_shot("glb")

    def _export_blend(self):
        """Export BLEND (Export list row): a Blender scene."""
        self._export_one_shot("blend")

    def _export_ma(self):
        """Export MA (Export list row): a Maya scene, a .mb where the name says so."""
        self._export_one_shot("ma")

    # ------------------------------------------------------------------ tb003 Export Scene
    def _export_format_items(self):
        """``[(label, data), ...]`` for the format combo."""
        return [(f"Format: {label}", key) for key, (label, _) in self.FORMATS.items()]

    def _export_button_text(self, scope, save_mode, export_format) -> str:
        """The Export button's label, spelled out from the options it will run with:
        "Quick Export Selected GLB", "Export Scene FBX". *Quick* marks the no-prompt
        route."""
        prefix = "Quick " if save_mode == self.EXPORT_QUICK_SAVE_MODE else ""
        scope_label = self.EXPORT_SCOPE_LABELS.get(
            scope, self.EXPORT_SCOPE_LABELS["selected"]
        )
        label, _extensions = self.FORMATS.get(export_format, ("", ()))
        return " ".join(p for p in (f"{prefix}Export", scope_label, label) if p)

    def _default_export_button_text(self) -> str:
        """The label for the option defaults -- each combo's LEADING item, built off
        the same tables the combos are so it cannot drift from them."""
        return self._export_button_text(
            self.EXPORT_SCOPE_ITEMS[0][1],
            self.EXPORT_SAVE_ITEMS[0][1],
            next(iter(self.FORMATS)),
        )

    def tb003_init(self, widget):
        """Initialize Export Scene's option box."""
        if getattr(widget, "is_initialized", False):
            return
        app = self._foreign_app()
        foreign = next(key for key in self.FORMATS if self._is_foreign(key))
        menu = widget.option_box.menu
        menu.setTitle("Export Options")
        cmb_format = menu.add(
            "QComboBox",
            setObjectName=self.EXPORT_FORMAT_COMBO,
            setToolTip=self.sb.tooltip.fmt(
                title="Format",
                bullets=[
                    "<b>FBX</b>: the interchange default, for engines and other apps.",
                    "<b>OBJ</b>: geometry and materials. No hierarchy, skinning or "
                    "animation.",
                    "<b>GLB</b>: one glTF file with its textures, for the web and viewers.",
                    "<b>USD</b>: a .usd layer. Under <b>Prompt for File</b>, a name "
                    "ending in .usda, .usdc or .usdz writes that instead.",
                    "<b>BLEND</b>: a Blender scene, with everything it holds.",
                    "<b>MA</b>: a Maya scene, with everything it holds. Under <b>Prompt "
                    "for File</b>, a name ending in .mb writes that instead.",
                ],
                notes=[
                    f"<b>{self.FORMATS[foreign][0]}</b> takes a few seconds: {app} "
                    "writes it, in the background."
                ],
            ),
        )
        # The format's key is what is stored. A row number from before it was lists the
        # other DCC's scene fifth, in either host.
        cmb_format.restore_by = "data"
        cmb_format.renamed_items = {
            row: key for row, key in enumerate(("fbx", "obj", "glb", "usd", foreign))
        }
        for text, data in self._export_format_items():
            cmb_format.addItem(text, data)

        cmb_scope = menu.add(
            "QComboBox",
            setObjectName="cmb_scope",
            setToolTip=self.sb.tooltip.fmt(
                title="Scope",
                bullets=[
                    "<b>Selected Only</b>: what is selected.",
                    "<b>Entire Scene</b>: everything in the scene.",
                ],
            ),
        )
        # By DATA, not index: Selected Only leads now, so an index persisted against
        # the old order would silently select the other scope. A stale int no-ops on
        # restore (findData misses) and is overwritten on the next save.
        cmb_scope.restore_by = "data"
        for text, data in self.EXPORT_SCOPE_ITEMS:
            cmb_scope.addItem(text, data)

        cmb_save = menu.add(
            "QComboBox",
            setObjectName="cmb_save",
            setToolTip=self.sb.tooltip.fmt(
                title="Save To",
                bullets=[
                    "<b>Project Export Folder</b>: the export folder of the scene's "
                    "project, under the scene's name. An earlier export is replaced.",
                    "<b>Prompt for File</b>: choose the name and folder each time.",
                ],
            ),
        )
        for text, data in self.EXPORT_SAVE_ITEMS:
            cmb_save.addItem(text, data)

        for name, label, checked, _option, _formats, tip in self.EXPORT_TOGGLES:
            menu.add(
                "QCheckBox",
                setText=label,
                setObjectName=name,
                setChecked=checked,
                setToolTip=self.sb.tooltip.fmt(title=label, body=tip),
            )
        self._wire_export_options(widget)

    def _wire_export_options(self, widget):
        """Keep the Export button's label and the toggles in step with the combos.

        A format shows the toggles it has (``show_when``). Cameras and lights are the
        whole scene's to leave out: under Selected Only the selection says which, so
        both are disabled there (``enable_when``). The rules are uitk's declarative
        ones, which re-apply on late registration and on a preset load made with
        signals blocked; the label is their text sibling (``text_from``).
        """
        menu = widget.option_box.menu
        for name, _label, _checked, _option, formats, _tip in self.EXPORT_TOGGLES:
            self.sb.show_when(menu, name, self.EXPORT_FORMAT_COMBO, set(formats))
        self.sb.enable_when(menu, ",".join(self.EXPORT_SCENE_TOGGLES), "cmb_scope", "all")
        self.sb.text_from(
            menu,
            widget,
            ["cmb_scope", "cmb_save", self.EXPORT_FORMAT_COMBO],
            self._export_button_text,
        )

    def _export_options(self, menu, export_format, selection_only):
        """``EnvUtils.export_scene``'s options, off the option box's *menu*: the toggles
        *export_format* has. A selection exports the cameras and lights it holds."""
        options = {"selection_only": selection_only}
        for name, _label, _checked, option, formats, _tip in self.EXPORT_TOGGLES:
            if export_format in formats:
                options[option] = (
                    selection_only and name in self.EXPORT_SCENE_TOGGLES
                ) or getattr(menu, name).isChecked()
        return options

    def tb003(self, widget):
        """Export Scene in the chosen format, using the configured options.

        Every trigger is a tb003 PushButton carrying its own option-box gear, so the
        options come off the widget that was clicked; uitk mirrors a value into every
        related surface's store on change, so the panel and submenu agree.
        """
        menu = widget.option_box.menu
        export_format = getattr(menu, self.EXPORT_FORMAT_COMBO).currentData()
        selection_only = menu.cmb_scope.currentData() == "selected"
        if selection_only and not self.tk.CoreUtils.selected_objects():
            self.sb.message_box("No objects selected.")
            return
        self._export(
            export_format,
            menu.cmb_save.currentData(),
            self._export_options(menu, export_format, selection_only),
        )

    def _export_one_shot(self, export_format: str):
        """Write the WHOLE scene in *export_format* (an Export-list one-shot), every type
        the format states, behind its own prompt. The list's entries carry no options of
        their own: Export Scene is the configured route."""
        options = {
            option: True
            for _name, _label, _checked, option, formats, _tip in self.EXPORT_TOGGLES
            if export_format in formats
        }
        self._export(export_format, "prompt", {"selection_only": False, **options})

    def _export(self, export_format, save_mode, options):
        """Export to where *save_mode* says: the one route of the button and the list."""
        selection_only = options["selection_only"]
        if not self._confirm_dense_export(
            selection_only, options.get("include_tangents", False)
        ):
            return
        _label, extensions = self.FORMATS[export_format]
        out_path = self._resolve_export_path(save_mode, extensions[0], extensions)
        if not out_path:
            return
        if self._is_foreign(export_format):
            # A multi-second app launch with its own wait cursor and reporting, not a
            # host-side write -- so not under _write_native's progress context.
            self._write_foreign(
                out_path, self.tk.CoreUtils.selected_objects() if selection_only else None
            )
        else:
            self._write_native(export_format, out_path, options)

    def _resolve_export_path(self, save_mode: str, extension: str, accepted=None):
        """Output path for *save_mode*, or ``None`` to cancel (reported to the user).

        ``"export_dir"`` writes where the scene's workspace exports it
        (``ptk.Workspace.export_path``: the export folder -- the ``FBX export``
        rule, then ``FBX``, else ``data/``; made on write -- under the scene's own
        name). That workspace is the scene's project, else the scene's own folder
        (``DataNodes.scene_workspace``). ``"prompt"`` asks, pre-filled with exactly
        that path (the scene's folder while the export folder does not exist yet).
        An unsaved scene has no name to write under, so that combination is the one
        hard error. Either way a scene file never lands on the open scene
        (:meth:`_off_the_open_scene`).

        *accepted* are the extensions a picked name may carry as typed (default:
        *extension* alone); any other name gets *extension* appended.
        """
        scene_path = self._scene_path()
        label = extension.lstrip(".").upper()
        accepted = tuple(accepted or (extension,))
        ws = self.tk.DataNodes.scene_workspace()

        if save_mode == "prompt":
            start = ws.export_path(scene_path, extension) if ws is not None else ""
            if not os.path.isdir(os.path.dirname(start)):
                # Asking makes no folder: start where something exists.
                start = os.path.join(
                    self._browse_start(),
                    ptk.Workspace.export_name(scene_path, extension),
                )
            picked = self.sb.save_file_dialog(
                file_types=[f"*{ext}" for ext in accepted],
                title=f"Export {label} As",
                # A FILE path, not a directory: it pre-fills the name box.
                start_dir=self._off_the_open_scene(start),
                filter_description=f"{label} Files",
            )
            if not picked:
                return None
            # Qt does not reliably append the filter's suffix to a bare name, and the
            # writer picks its translator off the extension.
            return picked if picked.lower().endswith(accepted) else picked + extension

        if not scene_path:
            self.sb.message_box(
                "Scene has not been saved yet.<br>Save the scene first, or choose "
                "<hl>Prompt for File</hl> in the export options."
            )
            return None
        if ws is None:
            # A saved scene always has a workspace (its project, else its own folder);
            # None means that folder no longer exists.
            return self._off_the_open_scene(os.path.splitext(scene_path)[0] + extension)
        return self._off_the_open_scene(ws.export_path(scene_path, extension, create=True))

    def _off_the_open_scene(self, path: str) -> str:
        """*path*, or ``<scene>_export`` beside it where that is the open scene: the
        host's own scene file takes the scene's name, and a project may export into the
        folder the scene is in."""
        scene_path = self._scene_path()
        if not scene_path or not ptk.FileUtils.is_same_file(path, scene_path):
            return path
        stem, extension = os.path.splitext(path)
        return f"{stem}_export{extension}"

    def _confirm_dense_export(self, selection_only, include_tangents) -> bool:
        """Warn before a dense export with tangents on; False if canceled.

        True (proceed) for the common case: the dialog appears only when the export
        set is dense AND tangents are on, the combination that turns a quick export
        into a multi-minute one (``EnvUtils.scene_triangle_count``).
        """
        if not include_tangents:
            return True
        tris = self.tk.EnvUtils.scene_triangle_count(selection_only=selection_only)
        if tris < self._DENSE_TRI_THRESHOLD:
            return True
        choice = self.sb.message_box(
            f"This export covers <hl>{tris:,}</hl> triangles with "
            f"<hl>Include Tangents/Binormals</hl> enabled, which can be slow "
            f"on dense meshes.<br><br>Untick it in the export options for a "
            f"much faster export.<br><br>Proceed anyway?",
            "Yes",
            "No",
        )
        return choice == "Yes"

    def _write_native(self, export_format, out_path, options):
        """Write *out_path* through the host's writer (``EnvUtils.export_scene``),
        then report either outcome.

        A single blocking call that scales with poly count, so it runs inside the
        footer progress context with a status painted first (``tick()`` pumps the
        event loop) -- working, not hung. A failure propagates out of the context so
        it skips its "Complete" flash, then lands in one report.
        """
        label = os.path.splitext(out_path)[1].lstrip(".").upper()
        try:
            with self.sb.progress(
                text=f"Exporting {label}… dense scenes can take a while"
            ) as tick:
                tick()  # paint the status before the blocking export
                self.tk.EnvUtils.export_scene(
                    out_path, export_format, progress=tick, **options
                )
        except Exception as error:  # noqa: BLE001 - every writer, one report
            self.sb.message_box(f"Export failed:<br>{html.escape(str(error))}")
            return
        self.sb.message_box(f"Exported <hl>{ptk.format_path(out_path, 'file')}</hl>.")

    # ------------------------------------------------------------------ the other DCC's scene
    def _write_foreign(self, out_path, objects=None):
        """Write *out_path* through the other DCC's bridge and report it; return the
        bridge's result dict, or ``None``.

        A fresh headless target app starts, imports and saves, so a wait
        cursor covers the run and the destination is chosen BEFORE it starts. The
        bridge reports a handled failure by returning ``None`` (having logged the
        reason), so both that and a raised error reach the user. A selection is asked
        for with what the bridge gives a whole scene alone (``scene_params``: the
        motion): either way the file holds everything.
        """
        bridge = self._foreign_bridge()
        app = bridge.spec.app.name  # the TARGET app
        writer = bridge()
        # Where its panel says its background work is done.
        writer.run_on = HostBridge.machine_for(self.sb, writer)
        # Its toolkit is asked for only where the target app runs for this file.
        if writer.save_app(out_path) and not offer_toolkit(self.sb, writer.toolkit, app):
            return None
        try:
            with self.sb.busy_cursor(), self._warned(writer.save_as) as notes:
                result = writer.save_as(out_path, objects, params=dict(writer.scene_params))
        except Exception as error:  # noqa: BLE001 - every bridge failure, one report
            self.sb.message_box(
                f"Export to {app} failed: <hl>{html.escape(str(error))}</hl>"
            )
            return None

        if not result:  # handled failure -- the bridge already logged the reason
            reason = (
                "See the script output for the reason."
                if writer.headless_app_path or writer.run_on
                else f"It takes {app} to write this file, and {app} was not found on "
                "this computer."
            )
            self.sb.message_box(f"Export to {app} <hl>failed</hl>.<br>{reason}")
            return None
        # No duration where the host wrote the file itself (Blender, a .ma).
        took = f" ({result['duration']:.1f}s)" if "duration" in result else ""
        self._report(f"Exported <hl>{ptk.format_path(result['output'], 'file')}</hl>{took}.", notes)
        return result

    # ------------------------------------------------------------------ list003 Tools
    #: Tooltip for the Tools list's root row.
    TOOLS_ROOT_TOOLTIP = "Scene bridges, conversion, management, fixes and diagnostics."
    #: Shown before a non-orthogonal fix: what it does to the object, per host.
    NON_ORTHOGONAL_FIX_EFFECT = (
        "Fixing bakes the shear out: each object stays where it is and looks "
        "identical. Maya freezes its rotate/scale into the shape (translate channels "
        "and their connections are never touched); Blender clears its parent, keeping "
        "the transform, so the object is un-parented (a Blender object has no shear "
        "of its own to freeze)."
    )

    def _tools_items(self):
        """``{category: [(label, objectName, tooltip, requires), ...]}`` for the Tools
        list. *requires* names the one host that serves a leaf (None: both); a label or
        tooltip naming ``{app}`` names the other DCC. A method, not a class attribute:
        some tooltips are built with the switchboard's formatter."""
        return {
            "Bridges": [
                (
                    "{app} Bridge",
                    "b010",
                    "Send the selected objects to a fresh {app}, which runs the import "
                    "template you pick.",
                    None,
                ),
                (
                    "Unity Scripts",
                    "b016",
                    "Run built-in and your own scripts in a Unity project: Send to "
                    "Unity exports the Scope with the Scene Exporter and shows it in "
                    "the open scene.",
                    None,
                ),
            ],
            # Files on disk to another format: no app on the other end.
            "Convert": [
                (
                    "File Converter",
                    "b013",
                    self.sb.tooltip.fmt(
                        title="File Converter",
                        body="Convert FBX, CAD, USD and GLB files to GLB or FBX, and "
                        ".blend to .ma in Maya, .ma to .blend in Blender, one or "
                        "many at a time: FBX by FBX2glTF, downloaded on first "
                        f"use; CAD, {ptk.CadImport.formats_label()}, by OpenCascade, "
                        "offered for install on first use.",
                        hint="Import CAD converts with its CAD settings.",
                    ),
                    None,
                ),
            ],
            "Manage": [
                (
                    "Reference Manager",
                    "b001",
                    "Open the Reference Manager: the workspace's scenes and the "
                    "scene's references (Blender: linked libraries).",
                    None,
                ),
                (
                    "Hierarchy Sync",
                    "b004",
                    "Diff and repair the scene hierarchy against a reference scene.",
                    None,
                ),
                (
                    "Naming",
                    "b005",
                    "Find, rename and suffix objects (the Naming tool).",
                    None,
                ),
            ],
            "Recover": [
                (
                    "Save to Original Scene",
                    "b014",
                    "Save the currently open autosave back to the original scene "
                    "file.\nEnabled only when an autosave is open and the original "
                    "is locatable.",
                    # Maya's autosave names its scene; recovering a Blender
                    # autosave to its .blend is not built (BACKLOG).
                    "maya",
                ),
            ],
            "Fix": [
                (
                    "Cleanup Unknown",
                    "b006",
                    "Fix common scene issues:\n• Remove unknown/legacy "
                    "nodes/plugins/expressions",
                    "maya",
                ),
                (
                    "Scene Cleanup",
                    "b_cleanup",
                    "Purge the data-blocks nothing uses (meshes, materials, images …): "
                    "Blender's File > Clean Up > Purge Unused Data, chains of unused "
                    "data and linked data included.",
                    "blender",
                ),
                (
                    "Fix OCIO",
                    "b009",
                    "Fix Maya Color Management / OCIO config preferences.",
                    "maya",
                ),
                (
                    "Fix Color Spaces",
                    "b011",
                    "Give each texture its color space by map type: data maps "
                    "(normal, roughness, metallic, height …) raw, color maps sRGB "
                    "(Maya: also repairs file nodes whose color space is missing).",
                    None,
                ),
                (
                    "Fix Mangled Names",
                    "b018",
                    "Repair scratch/mangled node names (accumulated "
                    "'__uninst_tmp' tokens, '__RZTMP' Rizom suffixes, 'FBXASC###' "
                    "import escapes, underscore runs) on transforms AND shapes, "
                    "then conform shapes to '<transform>Shape'.\nScope: selection, "
                    "or the whole scene when nothing is selected.\nSame repair the "
                    "Scene Exporter's 'Fix Mangled Names' task runs.",
                    "maya",
                ),
                (
                    "Fix Non-Orthogonal Axes",
                    "tb002",
                    self.sb.tooltip.fmt(
                        title="Fix Non-Orthogonal Axes",
                        body="Fix the objects behind FBX's <i>Non-orthogonal matrix "
                        "support</i> warning: axes that aren't perpendicular don't "
                        "survive import / export.",
                        bullets=[
                            "Shear on the object itself (Maya; a Blender object "
                            "cannot carry its own).",
                            "Shear inherited from a non-uniformly scaled, rotated "
                            "parent, which reads as zero shear on the object.",
                        ],
                        notes=[
                            "Scope and a report-only dry run are set in the option box.",
                        ],
                    ),
                    None,
                ),
            ],
            "Diagnostics": [
                (
                    "Get Scene Info",
                    "tb001",
                    "Show a scene report in the viewer: file, units and a census; "
                    "rendered vs unique triangles, draw calls, materials and texture "
                    "memory; and a prioritized Fix First list. Object and material "
                    "names select what they name (Blender: a material opens in the "
                    "Shader Editor).\nScope, profile (Adaptive / Generic) and "
                    "sections are set via the option box.",
                    None,
                ),
                (
                    "Scene Metadata",
                    "b017",
                    "Show the tool-authored metadata stored on the scene's data nodes "
                    "(data_internal + data_export) as JSON: shot metadata, audio "
                    "manifests, bake sessions, etc.\nUse Save in the viewer to write "
                    "it to a .json file.",
                    None,
                ),
                (
                    "Check GLB / FBX",
                    "b019",
                    "Run the Scene Exporter's post-write gates (Verify The Written "
                    "File) over .glb / .fbx files already on disk: a truncated "
                    "container, a dropped take, a NaN in an accessor, a clip that "
                    "disagrees with its take.\nA .glb and .fbx sharing a name are "
                    "checked together. Report only.",
                    None,
                ),
                (
                    "Toggle Command Ports",
                    "b012",
                    "Toggle Maya command ports on/off (MEL :7001, Python :7002).\n"
                    "Used for external editor connections.",
                    "maya",
                ),
            ],
        }

    def _tools_leaf(self, requires):
        """The widget class ``add_slot_widget`` builds a Tools leaf from: uitk's
        PushButton, tagged *requires* BEFORE it registers, so the visibility policy
        hides it ahead of its ``*_init`` (which then never runs on the other host)."""

        def build():
            leaf = self.sb.registered_widgets.PushButton()
            self.requires(leaf, requires)
            return leaf

        return build

    def list003_init(self, widget):
        """Tools list: the scene actions grouped into one expandable row.

        Every leaf is a real slot-wired widget carrying its objectName, so its slot,
        tooltip, option box (``tb001`` / ``tb002``) and QSettings identity follow it.
        A category whose every leaf one host serves is hidden on the other too.

        The submenu's trigger row is a narrow strip near the right edge, so its
        flyout opens ON TOP of that row and the categories fan LEFT. The panel's row
        is a layout-managed header menu and fans right on hover.
        """
        submenu = widget.ui.has_tags("submenu")
        widget.fixed_item_height = 18
        widget.apply_preset("expand_overlay_left" if submenu else "hover_menu")
        app = self._foreign_app()
        root = widget.add("Tools", setToolTip=self.TOOLS_ROOT_TOOLTIP)
        for category, entries in self._tools_items().items():
            cat = root.sublist.add(category)
            hosts = {requires for *_, requires in entries}
            if len(hosts) == 1 and None not in hosts:
                self.requires(cat, hosts.pop())
            for label, name, tooltip, requires in entries:
                self.add_slot_widget(
                    cat.sublist,
                    widget_class=self._tools_leaf(requires),
                    setObjectName=name,
                    setText=label.format(app=app),
                    setToolTip=tooltip.replace("{app}", app),
                )

    @Slots.Signals("on_item_interacted")
    def list003(self, item):
        """Dispatch a Tools leaf to its own slot.

        Category rows are navigation only. Leaves are slot-wired widgets, so
        ``call_slot`` routes through the switchboard's wrapper, which injects the
        ``widget`` argument for the slots that declare it. An option-box-wrapped leaf
        never arrives: the wrap leaves it out of the list's item set.
        """
        if self._is_category(item):
            return
        call = getattr(item, "call_slot", None)
        if callable(call):
            call()

    # ------------------------------------------------------------------ Tools: bridges
    def _file_converter(self):
        """The File Converter (FBX, CAD, USD and GLB to GLB or FBX, and what the
        installed toolkits add: ``ptk.FileConversions``), the DCC-agnostic
        standalone panel, opened by name and not shown, holding this host's half:
        its file dialogs start beside the open scene, its "From FBX
        references" toggle reads the FBX files behind the selected references
        (``ReferenceManager.selected_reference_paths``), and a package it needs
        installs where this session imports from (``BridgeHost.install_package``).

        Returns:
            Its window, or None where it will not open (said).
        """
        ui = self.launch_app("mesh_convert", show=False)
        if ui is None:
            return None
        scene = self._scene_path()
        if scene:
            ui.slots.source_dir = os.path.dirname(scene)
        ui.slots.fbx_provider = functools.partial(
            self.tk.ReferenceManager.selected_reference_paths, (".fbx",)
        )
        ui.slots.install_package = self.tk.BridgeHost.install_package
        return ui

    def b013(self):
        """File Converter: show it (:meth:`_file_converter`)."""
        ui = self._file_converter()
        if ui is not None:
            self.sb.handlers.marking_menu.show(ui)

    def b010(self):
        """The other DCC's bridge: the shared DCC Bridge, over the host's bridge to
        the other app (the Blender Bridge in Maya, the Maya Bridge in Blender)."""
        self.sb.handlers.marking_menu.show("dcc_bridge")

    # ------------------------------------------------------------------ b016  Unity Scripts
    # A LAUNCH of the one Unity app (extapps' ``unity_scripts``), as the WebXR
    # Preview is: the app owns the scripts, the delivery and the connection to
    # Unity, and this supplies what is the host's, its engine class. The engine
    # exports the Scope (the Scene Exporter) and hands the FBX to the app's delivery.
    #: The Unity Bridge panel this entry opened before the app took its place,
    #: and the widget the app names differently. Its users' values carry into
    #: the app's store once per host (:meth:`_carry_unity_bridge_values`).
    UNITY_BRIDGE_PANEL = "unity_bridge"
    #: (``cmb000``, its template combo, is not carried: its saved row indexed
    #: copy_to_assets / manage_scripts, scripts the app no longer lists.)
    UNITY_BRIDGE_RENAMED = {
        "unity_bridge_output_dir": "unity_workflow_output_dir",
        "cmb000": None,
    }

    def b016(self):
        """Unity Scripts: the one Unity app, with this scene as its Current Scene
        source -- the host's ``UnityBridge`` exports the Scope, the app copies it
        into the Unity project and runs the chosen script on it."""
        ui = self.launch_app("unity_scripts", show=False)
        if ui is None:
            return
        self._carry_unity_bridge_values(ui)
        # The CLASS: the app builds it once, with its own delivery attached.
        ui.slots.engine = self.tk.UnityBridge
        self.sb.handlers.marking_menu.show(ui)

    def _carry_unity_bridge_values(self, ui):
        """Carry the retired Unity Bridge panel's saved values and presets into
        the app.

        uitk's ``PanelRenames``, run on the app's OWN switchboard, before its
        first show restores the widgets: the panel kept one store per host
        (``unity_bridge_maya``, ``_blender``) on this switchboard, while the app
        keeps one, unsuffixed, for every host and standalone -- so the former
        store is named here as the host stored it, and a value the app already
        holds (another host's, carried first) wins. The same once its presets
        (``<host library>/unity_bridge``, keyed by the widget names the app
        keeps) are copied beside the app's. Once per host, then a no-op.
        """
        former = self.host_key(self.UNITY_BRIDGE_PANEL)
        classes = {"unity_scripts": ["UnityScriptsSlots"], former: ["UnityBridgeSlots"]}
        carried = self.sb.PanelRenames.carry(
            ui.sb,
            {"unity_scripts": {former: self.UNITY_BRIDGE_RENAMED}},
            slot_class_names=lambda panel: classes.get(panel, [panel]),
        )
        if former in (carried or ()):
            library = self.tk.__name__.split(".")[0]
            self.sb.PresetManager.carry_presets(
                f"{library}/{self.UNITY_BRIDGE_PANEL}",
                ui.slots.PRESETS_ROOT,
                getattr(ui.slots, "FORMER_TEMPLATES", None),
            )

    # ------------------------------------------------------------------ Tools: manage
    def b001(self):
        """Reference Manager (Maya references, Blender linked libraries)."""
        self.sb.handlers.marking_menu.show("reference_manager")

    def b004(self):
        """Hierarchy Sync: diff / pull / fix the hierarchy against a reference scene."""
        self.sb.handlers.marking_menu.show("hierarchy_sync")

    def b005(self):
        """Naming: the shared Naming tool."""
        self.sb.handlers.marking_menu.show("naming")

    # ------------------------------------------------------------------ Tools: recover (Maya)
    def b014_init(self, widget):
        """Initialize Save to Original Scene: enabled, labeled and tooltipped from the
        original of the open autosave, re-read on every scene open."""
        if getattr(widget, "hidden_by_policy", None) == "requires":
            return  # not this host's (list003 tags it before it registers)
        if not widget.is_initialized:
            widget.refresh_on_show = True
            self._b014_widget = widget
            mgr = self.tk.ScriptJobManager.instance()
            mgr.subscribe("SceneOpened", self._on_scene_changed, owner=self)
            mgr.subscribe("NewSceneOpened", self._on_scene_changed, owner=self)
            mgr.connect_cleanup(widget, owner=self)

        current = self._scene_path()
        env = self.tk.EnvUtils
        is_autosave = bool(current) and env.matches_autosave_pattern(
            os.path.basename(current)
        )
        original = env.find_original_for_autosave(current) if is_autosave else None

        widget.setEnabled(bool(original))
        if original:
            widget.setToolTip(f"Save current autosave back to:\n{original}")
            short = ptk.truncate(os.path.basename(original), 10, mode="end")
            widget.setText(f"Save to: {short}")
        else:
            widget.setText("Save to Original Scene")
            widget.setToolTip(
                "Could not resolve the original scene for this autosave."
                if is_autosave
                else "Only available when an autosave file is open."
            )

    def _on_scene_changed(self):
        """Scene open handler: refresh b014."""
        button = getattr(self, "_b014_widget", None)
        if button is not None:
            self.b014_init(button)

    def b014(self):
        """Save to Original Scene: save the open autosave back to its original, the
        existing original backed up first (``EnvUtils.save_autosave_to_original``)."""
        original = self.tk.EnvUtils.find_original_for_autosave(self._scene_path())
        if not original:
            self.sb.message_box("Could not resolve the original scene.")
            return
        choice = self.sb.message_box(
            f"Save current autosave to:<br><hl>{original}</hl><br>"
            "(The existing file is backed up to its incrementalSave folder.)",
            "Save",
            "Cancel",
        )
        if choice != "Save":
            return
        saved = self.tk.EnvUtils.save_autosave_to_original(original)
        if saved:
            self.sb.message_box(f"Saved to <hl>{os.path.basename(saved)}</hl>.")
        else:
            self.sb.message_box("Save failed. See the script output for details.")

    # ------------------------------------------------------------------ Tools: fix
    def b006(self):
        """Cleanup Unknown (Maya): unknown nodes and plugins, legacy XGen expressions."""
        result = self.tk.Diagnostics.cleanup_scene() or {}
        unknown = result.get("unknown") or {}
        nodes = len(unknown.get("nodes") or ())
        plugins = len(unknown.get("plugins") or ())
        xgen = result.get("xgen_removed") or 0
        if not (nodes or plugins or xgen):
            self.sb.message_box("Cleanup Unknown: <hl>nothing to remove</hl>.")
            return
        self.sb.message_box(
            f"Cleanup Unknown: removed <hl>{nodes}</hl> unknown node(s), "
            f"<hl>{plugins}</hl> plugin(s), <hl>{xgen}</hl> XGen expression(s)."
        )

    def b_cleanup(self):
        """Scene Cleanup (Blender): purge the data-blocks nothing uses -- Blender's own
        purge (``CoreUtils.purge_unused_data``), the one Edit's Optimize runs."""
        removed = self.tk.CoreUtils.purge_unused_data()
        if not removed:
            self.sb.message_box("Scene Cleanup: <hl>nothing to purge</hl>.")
            return
        self.sb.message_box(
            f"Scene Cleanup: purged <hl>{removed}</hl> unused data-block(s)."
        )

    def b009(self):
        """Fix OCIO (Maya): repair the Color Management / OCIO config preferences."""
        self.tk.Diagnostics.fix_ocio()

    #: Changes Fix Color Spaces lists before it says how many more there were.
    _B011_REPORT_LIMIT = 20

    def b011(self):
        """Fix Color Spaces: each texture's color space by its map type
        (``Diagnostics.fix_missing_color_spaces``), the changes listed."""
        result = self.tk.Diagnostics.fix_missing_color_spaces(force_update=True)
        changes = result.get("changes") or []
        if not changes:
            self.sb.message_box("Fix Color Spaces: <hl>nothing to change</hl>.")
            return
        shown = changes[: self._B011_REPORT_LIMIT]
        detail = "".join(
            f"<br> • {html.escape(str(c.get('node')))}: "
            f"{html.escape(str(c.get('from') or '∅'))} → "
            f"{html.escape(str(c.get('to')))}"
            for c in shown
        )
        if len(changes) > len(shown):
            detail += f"<br> … and {len(changes) - len(shown)} more"
        self.sb.message_box(
            f"Fix Color Spaces: updated <hl>{len(changes)}</hl> texture(s).{detail}"
        )

    def b018(self):
        """Fix Mangled Names (Maya): the selection, or the whole scene when nothing is
        selected."""
        result = self.tk.Diagnostics.repair_mangled_names(
            objects=self.tk.CoreUtils.selected_objects() or None
        )
        renamed = len(result["renamed"])
        conformed = result["shapes_conformed"]
        if renamed or conformed:
            self.sb.message_box(
                f"Repaired <hl>{renamed}</hl> mangled name(s), "
                f"conformed <hl>{conformed}</hl> shape(s).",
                timeout=4,
            )
        else:
            self.sb.message_box("No mangled names found.", timeout=2)

    # ------------------------------------------------------------------ Tools: diagnostics
    def b012(self):
        """Toggle Command Ports (Maya): MEL :7001, Python :7002."""
        is_open, ports = self.tk.CommandPorts.toggle()
        port_lines = "".join(
            f"<br> • {port} ({src})" for port, src in ports.items()
        )
        state = "OPENED" if is_open else "CLOSED"
        self.sb.message_box(f"Command Ports <hl>{state}</hl>{port_lines}", timeout=4)
        # Mirror to the console: the ports are what an external editor dials.
        console_lines = ", ".join(f"{p} ({s})" for p, s in ports.items())
        self.sb.logger.log_raw(f"Command Ports {state}: {console_lines}")

    def b017(self):
        """Scene Metadata: the tool-authored data-node channels (``DataNodes.dump``)
        in the shared data viewer, whose Save writes a ``.json`` beside the scene."""
        self.sb.data_view_dialog(
            self.tk.DataNodes.dump(),
            title="Scene Metadata",
            save_path=self.tk.EnvUtils.scene_artifact_path("_scene_metadata.json"),
            empty_message="<hl>No scene metadata</hl> is stored: this scene has no "
            "<b>data_internal</b> / <b>data_export</b> channels yet.",
        )

    #: Extension -> ``ExportVerifier`` input for the files Check GLB / FBX reads.
    CHECK_DELIVERABLE_TYPES = {".glb": "glb", ".fbx": "fbx"}

    def b019(self):
        """Check GLB / FBX: the Scene Exporter's post-write gates over files on disk.

        The ``pythontk.ExportVerifier`` pass the exporter's *Verify The Written File*
        row runs, for a deliverable that already exists. Any number of files; a
        ``.glb`` and ``.fbx`` sharing a stem are checked as one deliverable, and the
        verifier finds each one's scene-data sidecar. Report only.
        """
        picked = self.sb.file_dialog(
            file_types=["*" + ext for ext in self.CHECK_DELIVERABLE_TYPES],
            title="Check GLB / FBX",
            start_dir=self._browse_start(),
            filter_description="Deliverables",
            allow_multiple=True,
        )
        if not picked:
            return
        groups = self._deliverable_groups(
            [picked] if isinstance(picked, str) else picked
        )
        if not groups:
            self.sb.message_box(
                "Pick a <hl>.glb</hl> or <hl>.fbx</hl> deliverable to check."
            )
            return

        results = []
        with self.sb.progress(text="Checking deliverables…") as tick:
            for inputs in groups:
                path = inputs["glb"] or inputs["fbx"]
                tick(text=f"Checking {os.path.basename(path)}…")
                try:
                    verifier = ptk.ExportVerifier(**inputs)
                    results.append((inputs, verifier.sidecar_path, verifier.run()))
                except Exception as error:  # noqa: BLE001 - one bad file never hides the rest
                    results.append((inputs, None, error))

        self.sb.text_view_dialog(
            self._format_deliverable_checks(results),
            "Ok",
            title="Check GLB / FBX",
            size=(820, 560),
            monospace=True,
            word_wrap=True,
        )

    @classmethod
    def _deliverable_groups(cls, paths):
        """``[{"glb": path | None, "fbx": path | None}, ...]`` in pick order: files
        pair by folder + stem; anything that is not a deliverable is dropped."""
        groups = {}
        for path in paths:
            stem, ext = os.path.splitext(path)
            kind = cls.CHECK_DELIVERABLE_TYPES.get(ext.lower())
            if kind:
                groups.setdefault(os.path.normcase(stem), {"glb": None, "fbx": None})[
                    kind
                ] = path
        return list(groups.values())

    @staticmethod
    def _format_deliverable_checks(results):
        """Render ``[(inputs, sidecar, report | exception), ...]`` as report HTML: a
        headline counting the verdicts, then each deliverable's files, the sidecar its
        gates read and the verifier's own summary. A WARN does not fail one."""
        unread = sum(isinstance(r, Exception) for _, _, r in results)
        failed = sum(not isinstance(r, Exception) and not r.ok for _, _, r in results)
        headline = (
            f"{len(results)} deliverable(s) checked: "
            f"{len(results) - failed - unread} passed, {failed} failed"
        )
        if unread:
            headline += f", {unread} could not be checked"

        lines = [headline]
        for inputs, sidecar, report in results:
            files = [p for p in (inputs["glb"], inputs["fbx"]) if p]
            stem = os.path.splitext(os.path.basename(files[0]))[0]
            kinds = " + ".join(os.path.splitext(p)[1].lower() for p in files)
            lines += [
                "",
                f"== {stem}  ({kinds}) ==",
                f"folder:  {os.path.dirname(files[0])}",
            ]
            if isinstance(report, Exception):
                lines.append(f"could not check: {report}")
                continue
            lines.append(
                "sidecar: "
                + (
                    os.path.basename(sidecar)
                    if sidecar
                    else "none found (its gates skip)"
                )
            )
            lines.append(report.summary())
        return "<pre>{}</pre>".format(html.escape("\n".join(lines)))

    # ------------------------------------------------------------------ tb001 Get Scene Info
    #: ``(label, data)`` for the Get Scene Info scope and profile combos.
    _TB001_SCOPES = (
        ("Selected Objects", "selection"),
        ("Entire Scene", "all"),
    )
    _TB001_PROFILES = (
        ("Adaptive (Game Ready)", True),
        ("Generic", False),
    )
    #: Tooltips for the section toggles, per section key. The sections themselves --
    #: keys, labels, render order -- are the host's ``SceneInfoSection``.
    _TB001_SECTION_TIPS = {
        "overview": "The file, units, frame range and a census: meshes and instances "
        "(Blender: linked duplicates), rig, animation, shading, lights, and Maya's "
        "namespaces and unknown nodes / Blender's libraries. Scene-wide, whatever "
        "the scope.",
        "summary": "Totals for the scope: rendered vs unique triangles and "
        "vertices, draw calls, materials, texture memory against its budget.",
        "fix_first": "The prioritized to-do list: missing textures, texture memory, "
        "broken geometry, budgets, meshes without a material, leftover UV snapshots "
        "(Maya), missing libraries (Blender), most severe first.",
        "pareto": "The meshes that carry the most rendered triangles (instances "
        "counted), and multi-material meshes by draw calls.",
        "offenders": "Meshes with their own issues (over-budget triangles, "
        "n-gons, UV sets, slots, oversized unique textures), worst first.",
        "materials": "Every material in scope: who wears it, its maps, max "
        "resolution and GPU memory, transparency and missing files.",
        "textures": "Texture memory (GPU estimate, uncompressed, on disk), the "
        "resolution histogram and the heaviest maps.",
        "pipeline": "Missing texture files and meshes without a material; Maya's "
        "leftover UV snapshots and unknown nodes and plugins, Blender's missing "
        "libraries.",
        "assumptions": "How the numbers are counted: instances, draw calls, "
        "budgets, texture compression.",
    }

    def tb001_init(self, widget):
        """Get Scene Info -- option box: scope, profile, and one toggle per section."""
        menu = widget.option_box.menu
        menu.setTitle("Get Scene Info")

        cmb_scope = menu.add(
            "QComboBox",
            setObjectName="cmb_scope1",  # NOT cmb_scope -- tb003's scope combo
            setToolTip=(
                "Selected Objects: audit only what is selected (fastest).\n"
                "Entire Scene: audit every mesh in the scene. Can take "
                "several seconds on heavy scenes."
            ),
        )
        for label, data in self._TB001_SCOPES:
            cmb_scope.addItem(label, data)

        cmb_profile = menu.add(
            "QComboBox",
            setObjectName="cmb_profile",
            setToolTip=(
                "Adaptive (Game Ready): adaptive triangle budgeting based on "
                "object size, the recommended profile for game-ready scenes.\n"
                "Generic: a flat triangle budget across all objects."
            ),
        )
        for label, data in self._TB001_PROFILES:
            cmb_profile.addItem(label, data)

        menu.add(
            self.sb.registered_widgets.Label,
            setText="Sections:",
            setObjectName="lbl_sections",
            setToolTip="Pick which report sections to query and render.",
        )
        sections = self.tk.SceneInfoSection
        for key in sections.ALL:
            menu.add(
                "QCheckBox",
                # A button's "&" marks its mnemonic: "Notes & Assumptions" would lose
                # the ampersand and bind Alt+Space. "&&" is a literal one.
                setText=sections.LABELS[key].replace("&", "&&"),
                setObjectName=f"chk_section_{key}",
                setChecked=True,
                setToolTip=self._TB001_SECTION_TIPS.get(key, ""),
            )

    def tb001(self, widget):
        """Get Scene Info -- render the sectioned audit report to the viewer dialog."""
        menu = widget.option_box.menu
        scope = menu.cmb_scope1.currentData() or "selection"
        adaptive = menu.cmb_profile.currentData()
        if adaptive is None:
            adaptive = True  # default to game-ready when nothing's picked

        sections = [
            key
            for key in self.tk.SceneInfoSection.ALL
            if getattr(menu, f"chk_section_{key}").isChecked()
        ]
        if not sections:
            self.sb.message_box(
                "<hl>No sections selected</hl>. Tick at least one section in "
                "the option menu."
            )
            return
        # Entire Scene is resolved by the analyzer itself (every mesh INSTANCE). The
        # selection is read whole: Maya's audit resolves a selected object set too.
        if scope != "all" and not self.tk.CoreUtils.selected_objects():
            self.sb.message_box(
                "<hl>Nothing selected</hl>. Select objects, or pick "
                "'Entire Scene' from the option menu."
            )
            return

        # progress_adapter auto-syncs the bar's max from the analyzer's
        # (current, 100, message) callbacks on the first tick.
        with self.sb.progress(text="Working: Get Scene Info") as update:
            html_dict = self.tk.SceneAnalyzer.format_audit_html(
                adaptive=bool(adaptive),
                scope=scope,
                progress_callback=self.sb.progress_adapter(update),
                sections=sections,
            )
        self.sb.text_view_dialog(
            "".join(html_dict.values()),  # always titled: "_header" leads
            "Ok",
            title="Get Scene Info",
            size=(960, 720),
            monospace=False,
            # Object and material names are action:// links; the logger names one
            # deleted or renamed since the report was run.
            link_handler=functools.partial(
                self.tk.UiUtils.dispatch_log_link, logger=self.sb.logger
            ),
        )

    # ------------------------------------------------------------------ tb002 non-orthogonal
    _TB002_SCOPES = (
        ("Selected Objects", "selection"),
        ("Entire Scene", "all"),
    )
    #: Rows rendered in the report before it is truncated -- the cut always stated.
    _TB002_REPORT_LIMIT = 200

    def tb002_init(self, widget):
        """Fix Non-Orthogonal Axes -- option box."""
        menu = widget.option_box.menu
        menu.setTitle("Fix Non-Orthogonal Axes")
        cmb_scope = menu.add(
            "QComboBox",
            # NOT cmb_scope / cmb_scope1 -- the Export (tb003) and Get Scene Info
            # (tb001) scope combos on this same panel.
            setObjectName="cmb_scope2",
            setToolTip=(
                "Selected Objects: check only what is selected.\n"
                "Entire Scene: check every object. This is what FBX export "
                "sees, so use it when chasing the export warning."
            ),
        )
        for label, data in self._TB002_SCOPES:
            cmb_scope.addItem(label, data)
        menu.add(
            "QCheckBox",
            setText="Break Driving Connections",
            setObjectName="chk_break_connections",
            setChecked=False,
            setToolTip=(
                "Objects whose transform is DRIVEN (constraints, animation, "
                "expressions) are skipped by default: the fix and the driver "
                "would fight over the same channels, so there is no accurate "
                "way to keep both.\n"
                "Tick to permanently remove those drivers and fix the objects "
                "anyway. Position-only drivers never block the fix and are "
                "always kept."
            ),
        )
        menu.add(
            "QCheckBox",
            setText="Report Only (Dry Run)",
            setObjectName="chk_dry_run",
            setChecked=False,
            setToolTip=(
                "List the offending objects without changing anything.\n"
                "Run this first to see what would be touched."
            ),
        )

    def tb002(self, widget):
        """Fix Non-Orthogonal Axes.

        The FBX plug-in's "Non-orthogonal matrix support" warning fires when an
        object's evaluated axes are not perpendicular -- it carries shear itself, or
        sits under a non-uniformly scaled, rotated ancestor. Both are detected; the
        fix bakes the transform so the object looks identical but exports correctly.
        """
        menu = widget.option_box.menu
        scope = menu.cmb_scope2.currentData() or "selection"
        dry_run = menu.chk_dry_run.isChecked()
        break_connections = menu.chk_break_connections.isChecked()
        diagnostics = self.tk.Diagnostics

        objects = diagnostics.transforms_in_scope(scope)
        if not objects:
            self.sb.message_box(
                "<hl>Empty scene</hl>: nothing to check."
                if scope == "all"
                else "<hl>Nothing selected</hl>. Select objects, or pick "
                "'Entire Scene' from the option menu."
            )
            return

        with self.sb.progress(text="Checking for non-orthogonal axes…") as tick:
            tick()
            found = diagnostics.get_non_orthogonal(objects, detailed=True)

        if not found:
            self.sb.message_box(
                "No <hl>non-orthogonal axes</hl> found: nothing to fix."
            )
            return

        if dry_run:
            self.sb.text_view_dialog(
                self._format_non_orthogonal(found),
                "Ok",
                title="Non-Orthogonal Axes (Report Only)",
                size=(620, 440),
                monospace=True,
                word_wrap=False,
            )
            return

        inherited = sum(1 for i in found.values() if i["cause"] == "inherited")
        driven = sum(1 for i in found.values() if i.get("driven"))
        text = f"<hl>{len(found)}</hl> object(s) have non-orthogonal axes"
        if inherited:
            text += f" ({inherited} inheriting it from a parent)"
        text += f".<br><br>{self.NON_ORTHOGONAL_FIX_EFFECT}"
        if driven:
            text += (
                f"<br><br><hl>{driven}</hl> of them are DRIVEN (constraints/"
                "animation) and will be "
                + (
                    "fixed by removing their drivers."
                    if break_connections
                    else "skipped: enable <hl>Break Driving Connections</hl> "
                    "to include them."
                )
            )
        # message_box buttons must be Qt standard-button names ("Yes", "Cancel" ...):
        # anything else is dropped, leaving a Cancel-only box.
        choice = self.sb.message_box(text + "<br><br>Fix them?", "Yes", "Cancel")
        if choice != "Yes":
            return

        with self.sb.progress(text="Fixing non-orthogonal axes…") as tick:
            tick()
            fixed = diagnostics.fix_non_orthogonal_axes(
                objects, quiet=True, break_connections=break_connections
            )
            tick(text="Verifying…")
            # Re-resolve for the verify: a fix can rename objects (Maya uninstances
            # before freezing), so the pre-fix list may be stale. Selection scope
            # keeps the original list -- the fix may have consumed the selection.
            remaining = diagnostics.get_non_orthogonal(
                diagnostics.transforms_in_scope("all") if scope == "all" else objects
            )

        message = f"Fixed <hl>{len(fixed)}</hl> of <hl>{len(found)}</hl> object(s)."
        if remaining:
            message += (
                f"<br><br><hl>{len(remaining)}</hl> could not be fixed: see "
                "the script output. Driven objects need <hl>Break Driving "
                "Connections</hl> (or bake the animation first); referenced "
                "objects must be fixed in their source file."
            )
        self.sb.message_box(message)

    def _format_non_orthogonal(self, found):
        """Render a ``get_non_orthogonal(detailed=True)`` diagnosis as report HTML.

        Skew is the worst axis-pair cosine: 0 is perpendicular, and the larger it
        gets the further the object is from something FBX can represent.
        """
        rows = sorted(found.items(), key=lambda kv: kv[1]["skew"], reverse=True)
        shown, dropped = (
            rows[: self._TB002_REPORT_LIMIT],
            rows[self._TB002_REPORT_LIMIT :],
        )

        lines = [
            f"{len(found)} object(s) with non-orthogonal axes",
            "",
            f"{'SKEW':<10}{'CAUSE':<12}{'OBJECT':<26}DRIVEN BY",
            f"{'-' * 10}{'-' * 12}{'-' * 26}{'-' * 20}",
        ]
        for obj, info in shown:
            name = getattr(obj, "name", None) or str(obj)
            driven = ", ".join(info.get("driven") or [])
            lines.append(
                f"{info['skew']:<10.5f}{info['cause']:<12}"
                f"{name.split('|')[-1]:<26}{driven}"
            )
        if dropped:
            lines.append(f"... and {len(dropped)} more (report truncated)")
        lines += [
            "",
            "cause 'shear'     - the object carries shear on its own transform",
            "cause 'inherited' - a non-uniformly scaled, rotated ancestor shears it",
            "DRIVEN BY         - the fix skips these unless Break Driving",
            "                    Connections is enabled (drivers and the fix",
            "                    fight over the same channels)",
        ]
        return "<pre>{}</pre>".format(html.escape("\n".join(lines)))


# --------------------------------------------------------------------------------------------
# Notes
# --------------------------------------------------------------------------------------------
