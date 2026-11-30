# Shot Manifest

![Assess, then Build: five shots on the timeline, one object missing](https://raw.githubusercontent.com/m3trik/mayatk/main/docs/images/shot_manifest_assess_build.gif)

<!-- help:shot_manifest -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Check the scene's shots against a build sheet, or review the shots the scene already has: a row per step, its behaviors as chips.

1. Browse to the sheet (a CSV, or a Google Sheets link and Enter), or leave the field empty to review the scene's own shots.
2. **Assess** compares the scene with it and stays current: a row's icon and Status say what is off.
3. **Build** creates or updates the shots and keys their behaviors; it counts what it changes, and keeps locked and hand-edited shots.

> Local Edits (double-click, right-click) revise the manifest, never the sheet: an edited cell is italic, its tooltip the sheet's value.

> A step row's right-click leads with its fix; **Lock** makes a step final.

> **Behaviors** (header menu): Key, Marker (◆ on the timeline) or Off, per type.

> **Export** previews the table as CSV, JSON or Markdown.
<!-- /help:shot_manifest -->

Opened from the Animation menu (**Shot Manifest**), in Maya and Blender, over one engine: pythontk's `ShotManifest`.
[Watch the whole demo](https://github.com/m3trik/mayatk/blob/main/docs/images/shot_manifest.mp4): a five-step sheet
loaded, assessed and built, its behaviors set, the scene and the sheet moving on, Local Edits and Export.

## What sets it apart

- **The procedure's own sheet is the plan.** Point it at the build sheet the steps are written in (a CSV, or a Google
  Sheets link) and it builds one shot per step: named for the step, holding its objects, the fades and highlights its
  words ask for already keyed. A sheet written in cells is checked as it loads, the cell and the fix shown on its step.
- **It keeps checking, and fixes without trampling.** Assess stays current by itself: an edit, a sheet read again or
  a shot moved in the Shot Sequencer runs it again. Build inserts a new step's shot in sheet order, the later shots
  moving with their keys once you confirm, and never changes a locked shot, one edited by hand, an animator's keys or
  an object the sheet names.
- **Edits never touch the sheet.** Renamed steps, new objects, behaviors turned off, hidden and added steps are an
  overlay saved with the scene (`ptk.ManifestEdits`), keyed by the sheet's own IDs and always applied; Compare to
  Original Sheet shows the sheet as delivered.
- **It reconciles both ways.** A shot split off in the Shot Sequencer shows as *not in doc*: **Add to the Manifest**
  or **Pair with Step** brings it in. **Export** hands the manifest back as CSV, JSON or Markdown for the sheet's
  owner, never into the loaded sheet.

## Reference

- The whole tool, section by section: [the sheet](https://github.com/m3trik/mayatk/blob/main/docs/shot_manifest.md#the-sheet),
  [behaviors](https://github.com/m3trik/mayatk/blob/main/docs/shot_manifest.md#behaviors),
  [Assess](https://github.com/m3trik/mayatk/blob/main/docs/shot_manifest.md#assess),
  [Build](https://github.com/m3trik/mayatk/blob/main/docs/shot_manifest.md#build),
  [when the scene moves on](https://github.com/m3trik/mayatk/blob/main/docs/shot_manifest.md#when-the-scene-moves-on),
  [Local Edits](https://github.com/m3trik/mayatk/blob/main/docs/shot_manifest.md#local-edits) and
  [what it owns](https://github.com/m3trik/mayatk/blob/main/docs/shot_manifest.md#what-it-owns), in mayatk's Shot
  Manifest reference.
- The build-sheet format and its words: [pythontk's build sheets](https://github.com/m3trik/pythontk/blob/main/docs/build_sheets.md).
  A new sheet to fill: `python -m pythontk ops apply sheet.new out=<file.csv>`.
- The engine: `ptk.ShotManifest` (`api.describe`, or `help()`).
- Next in the pipeline: [Shot Sequencer](shot_sequencer.md) edits the shots it builds;
  [Scene Exporter](scene_exporter.md) carries each one to the engine as a named clip.
