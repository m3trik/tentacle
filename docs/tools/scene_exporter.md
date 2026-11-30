# Scene Exporter

![The export that ships: progress, the log, the success banner](https://raw.githubusercontent.com/m3trik/mayatk/main/docs/images/scene_exporter_export.gif)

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

- **One press, and the scene comes back as it was.** Export runs an ordered list of fixes (**Tasks**) and gates
  (**Checks**), writes FBX, GLB, both or USD, then puts back every edit it staged for the write, last first, however
  the run ends: written, cancelled, stopped by a check or failed. Undo is off for the run, so your next Ctrl+Z is
  still your own.
- **A failed check stops the run and asks.** Nothing is written until you answer, and the log names what failed
  (the shape, the material), so the fix is one step away.
- **Each shot ships as a named take.** A shot is a take named after it, and a shot a sheet splits ships each part
  under its own name (the example's FBX, read back: `A01_1`, `A01_2`, `B01`, `B02`); Unity imports each as a named
  animation clip.
- **The scene's records ride along.** Its shots, audio cues, materials and render effects (and lightmaps, shadow
  planes, LOD groups or an articulated rig where it has them) travel as JSON records, in the FBX's user properties
  and a GLB's root `extras`, with the sounds and maps they name embedded under the names the records give them.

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
