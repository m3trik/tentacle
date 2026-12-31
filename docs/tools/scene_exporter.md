# Scene Exporter

![An export stopped by a check: the dialog and the log name the shape; fixed, every check passes and the FBX and GLB are written](https://raw.githubusercontent.com/m3trik/mayatk/main/docs/images/scene_exporter_checks.gif)

<!-- help:scene_exporter -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Batch-export scene objects to FBX, GLB or USD through configurable task pipelines and saved presets.

1. Pick an export **Preset**: the whole panel's configuration under a name (Save / Rename / Delete from its toolbar).
2. Adjust **Settings** (FBX preset, format, scope, texture template), **Tasks** (scene prep) and **Checks** (validation gates), and set the output path.
3. Press **Export** to run.

**Log**

- The panel shows each run's progress; every export also appends its full detail to the scene's own log file (in your user cache, never beside the FBX), linked at the run's end, and a run that ships a GLB ends with a link that opens it in the WebXR preview.
<!-- /help:scene_exporter -->

Opened from the Scene menu (**Export ▸ Scene Exporter**), in Maya and Blender.
[Watch the whole demo](https://github.com/m3trik/mayatk/blob/main/docs/images/scene_exporter.mp4): a five-step filter
service, from the shots the Shot Manifest built to the FBX a Unity task is built from.

## What sets it apart

- **Its checks catch what a delivery must not hold, before anything is written.** The **Checks** run with the
  tasks: a part on a default material, hidden or overlapping geometry, a texture that fails to resolve, a file
  reference left in. A failed one stops the run and asks, and its dialog and the log name what failed (the shape,
  the material), so the fix is one step away.
- **One scene, several targets.** What a target needs changed is changed for the file only: constraints, IK and
  driven keys are baked to keys on a layer of their own, and textures are packed into the layout the target reads
  (Unity, Unreal, glTF) in staged copies. Every staged edit is then put back, last first, however the run ends:
  written, canceled, stopped by a check or failed. Each target's setup is a saved **Preset**.
- **GLB, where the host has no exporter for it.** Format writes FBX, GLB, both or USD. Maya exports no GLB of its
  own: the run converts it from the FBX it has just checked, so it carries the same takes.
- **Each shot ships as a named take.** A shot is a take named after it, and a shot a sheet splits ships each part
  under its own name (the example's FBX, read back: `A01_1`, `A01_2`, `B01_1` to `B01_5`, `B02`); Unity imports each
  as a named animation clip.
- **The scene's records ride along.** Its shots, audio cues, materials and render effects (and lightmaps, shadow
  planes, LOD groups or an articulated rig where it has them) travel as JSON records, in the FBX's user properties
  and on a GLB's `data_export` node, with the sounds and maps they name embedded under the names the records give them.

## How it behaves

- **Checks run as soon as the tasks they read have run**, so a failure stops the run before later tasks touch the
  scene. Its dialog offers Override, Override All or Cancel; a run with nobody to ask, from a script, stops.
  **Override Checks** under Export drops every check but a writable output folder for the next export only. Esc held
  over the panel cancels a run that has written nothing yet.
- **What it repairs stays repaired**: identical materials merged, broken texture paths rebound to the one file of
  that name, mangled names cleaned, a deformer's orig shape put behind the real one. Everything else is put back: an
  Output row at Export Copies, the default, puts its edits back, and one set In Place keeps them in the scene. A
  stopped run names what it kept; revert to the saved file to undo it. Undo is off during the run, so your next Ctrl+Z is still yours.
- **The file name is a pattern**: `*` is the scene's name and `*_v{n:03d}` versions every export; the field's tooltip
  lists every token and the file the next export writes.
- **A half-written file never lands in the output folder.** The FBX is written to a local folder first and moved
  when finished; what shipped is recorded in your user settings, never beside the file. A run whose scene records
  cannot be published stops there: the log says why, and the last file stays as it was.
- **Two maps of one name from different folders** ship as two files, the second named after its folder; your files
  and paths stay as they are.
- **The FBX preset `game_asset` is the default**: the game-ready baseline, listed first and edited like any other.
- **USD** is Maya's own exporter: no FBX preset, no take split and no rig-helper pass, and the log says so.
- **A preset is the whole panel**, the FBX preset's own options included, never the output folder or file name.
  Presets are kept per user and per application; [the preset format](../reference/formats/scene_exporter_presets.md) is how
  to write one by hand.
- **In Blender**, the FBX presets are JSON option sets, the export runs in a unit you choose, and the rows for Maya's
  own problems (sheared chains, orig shapes, mangled names) are absent. Check For Default Materials and Hierarchy vs
  Previous do not run in Blender.

## Scripting

```python
import mayatk as mtk

exporter = mtk.SceneExporter(log_level="INFO")
config = exporter.run_config_from_values(exporter.panel_defaults())
config["tasks"]["output_format"] = "fbx"  # or "glb", "fbx_glb", "usd"
written = exporter.perform_export(
    export_dir="D:/deliveries",
    objects=lambda: mtk.SceneExporter.objects_to_export(config["export_mode"]),
    output_name="*_v{n:03d}",
    export_visible=config["export_visible"],
    tasks=config["tasks"],
)
```

`tasks` is exact: a row it leaves out is off. To answer a failed check instead of stopping, pass
`decide_check_failure=` to the constructor. The engine is `mtk.SceneExporter` and `btk.SceneExporter`: `api.describe` gives every call.

## Links

- [The data a deliverable carries](https://github.com/m3trik/pythontk/blob/main/docs/reference/formats/deliverable_format.md):
  the records the file carries.
- [Shot data in the FBX](https://github.com/m3trik/mayatk/blob/main/docs/reference/shot_export_unity.md), as Unity imports it.
- [Shot Manifest](shot_manifest.md), which builds the shots; [Shot Sequencer](shot_sequencer.md), which edits them.
