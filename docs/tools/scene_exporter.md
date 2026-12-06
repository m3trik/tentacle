# Scene Exporter

![An export stopped by a check: the dialog and the log name the shape; fixed, every check passes and the FBX and GLB are written](https://raw.githubusercontent.com/m3trik/mayatk/main/docs/images/scene_exporter_checks.gif)

<!-- help:scene_exporter -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Batch-export scene objects to FBX, GLB or USD through configurable task pipelines and saved presets.

1. Pick an export **Preset** — the whole panel's configuration under a name (Save / Rename / Delete from its toolbar).
2. Adjust **Settings** (FBX preset, format, units, scope, texture template), **Tasks** (scene prep) and **Checks** (validation gates), and set the output path.
3. Press **Export** to run.

**Log**

- The panel shows each run's progress; every export also appends its full detail to the scene's own log file (in your user cache, never beside the FBX), linked at the run's end -- and a run that ships a GLB ends with a link that opens it in the WebXR preview.
<!-- /help:scene_exporter -->

Opened from the Scene menu (**Export ▸ Scene Exporter**), in Maya and Blender, over one engine: pythontk's
`SceneExporterBase`. [Watch the whole demo](https://github.com/m3trik/mayatk/blob/main/docs/images/scene_exporter.mp4):
a five-step filter service, from the shots the Shot Manifest built to the FBX a Unity task is built from.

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

## Reference

- Every task, check and option: mayatk's [Scene Exporter reference](https://github.com/m3trik/mayatk/blob/main/docs/scene_exporter.md)
  ([tasks](https://github.com/m3trik/mayatk/blob/main/docs/scene_exporter.md#tasks),
  [checks](https://github.com/m3trik/mayatk/blob/main/docs/scene_exporter.md#checks),
  [what the file carries](https://github.com/m3trik/mayatk/blob/main/docs/scene_exporter.md#what-the-file-carries),
  [presets](https://github.com/m3trik/mayatk/blob/main/docs/scene_exporter.md#presets),
  [calling it from code](https://github.com/m3trik/mayatk/blob/main/docs/scene_exporter.md#calling-it-from-code)).
- The records' format: pythontk's [The data a deliverable carries](https://github.com/m3trik/pythontk/blob/main/pythontk/core_utils/engines/scene_export/DELIVERABLE_FORMAT.md);
  in Unity: [shot data in the FBX](https://github.com/m3trik/mayatk/blob/main/docs/shot_export_unity.md).
- Before it: [Shot Manifest](shot_manifest.md) builds the shots, [Shot Sequencer](shot_sequencer.md) edits them.
