# !/usr/bin/python
# coding=utf-8
"""DCC Bridge: send the selection to a fresh copy of the other DCC through an
import template, or run a template in a headless one and wait for its result.

One Slots class for both hosts. Each library ships the cross-DCC bridge named
after its TARGET app -- mayatk's ``BlenderBridge`` sends to Blender, blendertk's
``MayaBridge`` to Maya -- and the panel's engine is the host's
(``self.tk.ForeignSceneBridge``), so it is the Blender Bridge in
Maya and the Maya Bridge in Blender: its title, button and help name the target
app (the engine's ``spec.app.name``). On the bridge panels' shared base
(:class:`HostBridge`: parameter rows, presets, log pane, Scope); the parameter
registry, template folder and ``(template, mode)`` list are the engine's.

Two routes off one export, chosen by the template's mode:

* ``send_to`` launches an interactive target app on the rendered template.
* The engine's blocking modes (its ``run_spec``) run a headless target and wait:
  ``save_as`` writes a file the artist names (a ``.blend``), and ``round_trip``
  (Maya's lightmap bake in Blender) brings its result back into this scene
  through the engine's return leg.

``REQUIRE_OUTPUT_DIR = False``: a send goes through a temp file the engine
manages, so there is no artifact to point the panel at.
"""

import traceback
from pathlib import Path

from pythontk import REDUCE_KEYS_PARAM, RIG_MODE_PARAM, RIG_MODES, ROUND_TRIP, FileDependencies, SceneCensus

from tentacle import DOCS_BASE_URL

from ._app_bridge.host_bridge import HostBridge
from ._app_bridge.rig_prompt import ask_rig_mode
from ._app_bridge.toolkit_prompt import offer_toolkit


class DccBridgeSlots(HostBridge):
    UI_NAME = "dcc_bridge"
    UI_DESCRIPTION = (
        "Send the selection to a fresh session of the other DCC (Blender from Maya, Maya from Blender) "
        "through a chosen import template."
    )
    RUN_LABEL = "Send"
    RUN_TOOLTIP = (
        "Export the selected object(s) and open them in a fresh session of the other DCC using the chosen "
        "template."
    )
    TEMPLATE_TOOLTIP = "Select an import template bundled with the host library's bridge to the other DCC."
    LOG_TOOLTIP = "Bridge log."
    LOG_TAG = "dcc_bridge"
    REQUIRE_OUTPUT_DIR = False
    DOCS_URL = DOCS_BASE_URL + "docs/tools/dcc_bridge.md"
    #: How many of a trip's differences the log lists.
    TRIP_LINES = 40

    #: Help for a template only some engines ship, shown where the engine lists
    #: it: ``{template: (section title, [paragraph, ...])}``.
    TEMPLATE_HELP = {
        "bake_lightmaps": (
            "bake_lightmaps (round_trip): send to bake",
            [
                "Bakes Cycles lightmaps in a <b>headless</b> Blender and brings them "
                "<b>back into this scene</b>. One click, no save dialog; Maya blocks "
                "until it finishes (a real bake takes minutes).",
                "Blender does the whole lightmap job (UVs, bake, denoise, atlas), and "
                "on return the layout is written onto your meshes and the maps wired in "
                "<b>alongside your existing materials</b>: material and UV0 untouched, "
                "lightmap on UV1. Undo with <b>Revert Selected</b> on the Lightmap "
                "Baker's Manage page.",
                "<b>The bake targets no platform.</b> Once committed, every export "
                "ships it on its own: FBX → Unity (native lightmap binding) and "
                "GLB → web viewer. Neither needs to know the bake happened.",
                "<b>The Maya viewport will not show it</b>, by design: the commit is "
                "non-destructive and builds no file node, so your material is exactly "
                "as you left it. What lands in the scene is the lightmap UV set on "
                "channel 1 plus a marker on each transform. To see it lit, click "
                "<b>WebXR Preview</b> in the <b>Rendering</b> panel (it reads the "
                "committed bake on its own, no bake-time setting needed), or open "
                "the EXR in <b>Lightmap Folder</b>.",
                "<b>Instances are fully supported</b>: and preserved. Every copy is "
                "baked separately (each stands in different light) and gets its own "
                "patch of the atlas via a per-instance rect, exactly Unity's native "
                "<i>lightmapScaleOffset</i> model; the shared mesh and your scene's "
                "instancing are untouched.",
                "<b>Quality</b> is a preset tier (Preview / Mobile / Desktop / Hero); "
                "<b>Lightmap Folder</b> defaults to the project's sourceimages.",
                "<b>Your scene's lighting is what gets baked.</b> <b>Include Lights</b> "
                "(on) exports the Maya lights and bakes with them; <b>Scene Light "
                "Strength</b> rebalances their power, since Maya intensity and Cycles "
                "watts are different units: the bake log prints each light's final "
                "wattage, so tune from that rather than guessing.",
                "Arnold's lights (<i>aiAreaLight</i>) come across like Maya's own. "
                "Ambient and volume lights have no Cycles equivalent and are skipped.",
                "A <b>StingrayPBS IBL</b> is not a light object at all, so it can't come "
                "across: use <b>Environment HDRI</b> and/or real scene lights. The two "
                "sources compose. With neither the bake comes out black, and says so in "
                "the log rather than leaving you to wonder.",
                "Need lights for a scene that has none? <b>Lights From Geometry</b> in the "
                "<b>Lighting</b> panel builds real, artist-owned area lights from your "
                "light-fixture meshes (or their selected lens faces): they then bake here "
                "like any other light. An emissive <i>map</i> is only an appearance: it is "
                "not the room's light source.",
            ],
        ),
    }

    def __init__(self, switchboard):
        super().__init__(switchboard)
        self._name_the_target()

    # ------------------------------------------------------------------ engine
    @property
    def bridge_class(self):
        """The host's bridge to the other DCC (the toolkit's ``ForeignSceneBridge``):
        mayatk's ``BlenderBridge`` in Maya, blendertk's ``MayaBridge`` in Blender."""
        return self.tk.ForeignSceneBridge

    def set_run_on(self, machine: str) -> bool:
        """The shared choice, which this panel's holds for scenes brought in too: what reads
        a compressed one here, for the files it names, is offered with it."""
        chosen = super().set_run_on(machine)
        if chosen and machine and machine in self.tk.ForeignSceneBridge.importer().machines():
            self.ensure_optional_package(
                FileDependencies.ZSTD_PACKAGE, feature=f"Opening a compressed {self.target_app} scene on {machine}"
            )
        return chosen

    @property
    def target_app(self) -> str:
        """The other DCC's name, the engine's: "Blender" in Maya, "Maya" in Blender."""
        return self.bridge_class.spec.app.name

    @property
    def PRESETS_ROOT(self):  # noqa: N802 - the uitk hook's name
        """``<host library>/<target>_bridge``: each host's presets stay under the
        panel name it had before the bridges merged (``mayatk/blender_bridge``,
        ``blendertk/maya_bridge``; saved names keep their spelling)."""
        return (
            Path(self.tk.__name__.split(".")[0]) / f"{self.target_app.lower()}_bridge"
        )

    def _name_the_target(self):
        """Name the target app on the panel's chrome: the title, the template
        combo and the Send button (the ``.ui`` carries the neutral wording)."""
        app, library = self.target_app, self.tk.__name__.split(".")[0]
        self.ui.header.setText(f"{app.upper()} BRIDGE")
        self.ui.cmb000.setToolTip(
            f"Select a {app} import template bundled with {library}'s {app} bridge."
        )
        self.ui.b000.setText(f"Send to {app}")
        self.ui.b000.setToolTip(
            f"Export the selected object(s) and open them in a fresh {app} "
            "using the chosen template."
        )

    def header_menu_items(self) -> tuple:
        """The bridges' items, and the check of a trip (:meth:`check_trip`)."""
        app = self.target_app
        item = (
            "Check the Trip",
            "btn_check_trip",
            f"Send the scoped objects to {app} and back in the background, and list in the log "
            "what returns otherwise than it left. Your scene is not changed.",
            "check_trip",
        )
        return (item, *super().header_menu_items())

    def help_spec(self) -> dict:
        """The header help, naming the target app; a template only some engines
        ship (:attr:`TEMPLATE_HELP`) adds its section where the engine lists it."""
        app = self.target_app
        listed = {template for template, _mode in self.list_template_modes()}
        return {
            "title": f"{app} Bridge",
            "body": f"Send the selected objects to a fresh {app}, as a scene of its own: "
            f"{app} runs the chosen import template with your parameter values "
            "substituted in.",
            "steps": [
                "Select one or more objects.",
                "Toggle the import options (clear scene, frame in view, materials, …).",
                f"Click <b>Send to {app}</b>.",
            ],
            "sections": [
                (
                    "Check the Trip (header menu)",
                    [
                        f"Sends the scoped objects to {app} and back with no window, and "
                        "lists in the log each thing that returns otherwise than it left "
                        "(a lost node, a key, a changed value), or says the scene is "
                        "<b>intact</b>. Your scene is not changed.",
                    ],
                ),
                (
                    "import (send_to): options",
                    [
                        f"<b>Clear Scene First</b>: start {app} from an empty scene "
                        "before importing (clean slate). Off imports additively.",
                        "<b>Frame in View</b>: after import, select &amp; frame the "
                        "new objects.",
                        "A send whose objects are moved by rig logic (constraints, IK, "
                        "drivers, set-driven keys) asks how it travels: <b>Yes</b> "
                        f"rebuilds the rig in {app} where it can and checks it against "
                        "this scene, baking the rest; <b>No</b> bakes it to keys.",
                    ],
                ),
            ]
            + [
                section
                for name, section in self.TEMPLATE_HELP.items()
                if name in listed
            ]
            + ([self.RUN_ON_HELP] if self.machines() else []),
            "notes": [
                "Each template exposes only its own options, so the panel changes when "
                "you switch entries. The dropdown also picks up custom templates dropped "
                "into the templates folder (use <code>__KEY__</code> tokens from "
                "<i>parameters.py</i>), then click <b>Refresh Templates</b>.",
                f"A fresh {app} is launched every time; your running {app} is never "
                "touched.",
            ],
        }

    def _blocking_modes(self) -> tuple:
        """The modes that run a headless target and wait: the engine's run spec's.

        Read off the run spec rather than listed here: a mode added there but
        missed here would fall through to ``send()`` and launch a GUI target on
        a script with no ``__OUT_FILE__``.
        """
        return tuple(self.bridge_class.run_spec.modes)

    @property
    def _away(self) -> str:
        """The other computer the engine makes its blocking runs on, by name; empty where it is this one."""
        return getattr(self.bridge, "run_on", "")

    # ------------------------------------------------------------- b000: send
    def b000(self):
        """Send the selected objects to the other DCC with the chosen template."""
        # The base logs the scope-aware reason when the Scope is empty.
        params = self.collect_param_values()
        selection = self.scoped_objects(params)
        if not selection:
            return

        pair = self._selected_template_mode()
        if not pair:
            self.bridge.logger.warning(
                "No template chosen. Pick one from the dropdown above."
            )
            return
        template, mode = pair
        engine = self.bridge_class
        blocking = mode in self._blocking_modes()

        # Another computer has the app, and is sent this one's copy of the toolkit.
        if not (blocking and self._away) and not self.bridge.app_path:
            self.bridge.logger.error(self.bridge.app_spec.not_found_message)
            return

        if not offer_toolkit(self.sb, self.bridge.toolkit, self.target_app):
            self.bridge.logger.info("Canceled.")
            return

        # A blocking template writes a FILE, so it needs a destination send() has
        # no way to supply. ``auto`` templates derive it (their artifact is
        # pipeline plumbing, like the bake's return manifest); only artist-named
        # artifacts get the save dialog.
        auto_output = False
        if blocking:
            template_file = engine.template_path(template)
            auto_output = engine.template_output_mode(template_file) == "auto"
            out_path = (
                self.bridge.default_output_path(template)
                if auto_output
                else self._prompt_save_path(template)
            )
            if not out_path:
                self.bridge.logger.info("Canceled.")
                return

        if not blocking:
            params = self._with_rig_mode(selection, params)
            if params is None:
                self.bridge.logger.info("Canceled.")
                return

        self.bridge.logger.info(
            f"--- {template} ({mode}) on {len(selection)} object(s) ---"
        )
        try:
            if blocking:
                self._run_blocking(
                    template, mode, selection, params, out_path, auto_output
                )
                return
            with self.sb.progress(
                text=f"Working: Send to {self.target_app} ({template})"
            ):
                self.bridge.send(
                    objects=selection,
                    template=template,
                    mode=mode,
                    params=params,
                )
        except Exception:
            self.bridge.logger.error("Bridge raised:\n" + traceback.format_exc())

    # ------------------------------------------------------- the trip's check
    def check_trip(self):
        """Send the scoped objects to the other DCC and back, and log how what returns
        differs from what left (the engine's ``check_trip``)."""
        selection = self.scoped_objects(self.collect_param_values())
        if not selection:
            return
        logger = self.bridge.logger
        if not (self._away or self.bridge.app_path):
            logger.error(self.bridge.app_spec.not_found_message)
            return
        logger.info(f"--- Checking the trip of {len(selection)} object(s) ---")
        try:
            with self.sb.progress(text=f"Working: to {self.target_app} and back"):
                found = self.bridge.check_trip(selection)
        except Exception:
            logger.error("The check could not run:\n" + traceback.format_exc())
            return
        if not found:
            logger.success(f"The scene returns from {self.target_app} intact.")
            return
        noun = "difference" if len(found) == 1 else "differences"
        kinds = ", ".join(f"{count} {kind}" for kind, count in SceneCensus.tally(found).items())
        logger.warning(f"{len(found)} {noun} after a trip to {self.target_app} and back: {kinds}.")
        for line in SceneCensus.report(found[: self.TRIP_LINES]).splitlines():
            logger.info(line)
        if len(found) > self.TRIP_LINES:
            logger.info(f"... and {len(found) - self.TRIP_LINES} more.")

    def _with_rig_mode(self, selection, params):
        """*params* with how the rig logic travels (``RIG_MODE``) and whether the
        keys it bakes are thinned (``REDUCE_KEYS``), asked only where some moves
        what is sent; None when the user canceled."""
        if not self.bridge.has_rig_logic(selection):
            return params
        answer = ask_rig_mode(
            self.sb,
            f"The send of {len(selection)} object(s)",  # singular: "... has rig logic"
            RIG_MODES,
            verb="Send",
            where=f"in {self.target_app}",
            title=f"Send to {self.target_app}",
            note="With Include Animation off, a bake or a raw send carries the pose alone.",
        )
        if answer is None:
            return None
        rig_mode, reduce_keys = answer
        return {**params, RIG_MODE_PARAM: rig_mode, REDUCE_KEYS_PARAM: reduce_keys}

    def _run_blocking(self, template, mode, selection, params, out_path, auto_output):
        """Run a blocking template headlessly and report its artifact.

        The artist waits on a bake, so the progress says so, and the result is
        reported rather than left to guess. The timeout is the template's: the
        shared 600 s default is shorter than a real bake, and a timeout kill
        leaves no artifact, so it would read as a silent bake failure. The two
        modes differ only in what becomes of the artifact: ``round_trip`` hands
        it to the tool the script names (its ``land``), ``save_as`` stops at the
        written file; dispatching on the mode keeps that the template's call.
        """
        engine = self.bridge_class
        common = dict(
            objects=selection,
            template=template,
            params=params,
            timeout=engine.template_timeout(engine.template_path(template)),
        )
        where = f" on {self._away}" if self._away else ""
        with self.sb.progress(text=f"Working: {template}{where} (this can take minutes)"):
            result = (
                self.bridge.round_trip(out=out_path, **common)
                if mode == ROUND_TRIP
                else self.bridge.save_as(out_path, **common)
            )
        if not (result and result.get("output")):
            self.bridge.logger.error(
                f"{template} produced no file: see the log above."
            )
            return
        if auto_output:
            # A derived artifact is plumbing in tracked temp storage; announcing
            # it as written invites the artist to go looking for a deliverable
            # that is not one. What the run produced is reported below.
            self.bridge.logger.info(f"Artifact: {result['output']}")
        elif result.get("lost_records"):
            self.bridge.logger.warning(
                f"Wrote {result['output']} without {', '.join(result['lost_records'])}"
            )
        else:
            self.bridge.logger.success(f"Wrote {result['output']}")
        # The return leg (reassembly onto the scene) already ran in the engine, by
        # the tool the script names; the panel only reports it.
        wired = result.get("reassembled")
        if wired:
            self.bridge.logger.success(
                f"{len(wired)} lightmap binding(s) wired into the scene."
            )

    def _prompt_save_path(self, template: str) -> str:
        """Ask where a ``save_as`` template should write, seeded from the scene name.

        The script declares what it writes (its header's ``Extension``), and the
        engine accepts that ending because the script declares it
        (``resolve_save_path``): it is offered first, the engine's own after it.
        """
        engine = self.bridge_class
        preferred = engine.template_output_ext(engine.template_path(template))
        extensions = [ext for ext in dict.fromkeys((preferred, *engine.save_extensions)) if ext]

        scene = self.tk.EnvUtils.saved_scene_path() or ""  # both hosts answer it
        stem = Path(scene).stem or "untitled"
        start_dir = self.resolved_output_dir() or (
            str(Path(scene).parent) if scene else str(Path.home())
        )
        return (
            self.sb.save_file_dialog(
                title=f"Save {template} output",
                start_dir=str(Path(start_dir) / f"{stem}{preferred}"),
                file_types=[f"*{ext}" for ext in extensions],
                filter_description=f"{self.target_app} bridge output",
            )
            or ""
        )
