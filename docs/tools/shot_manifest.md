# Shot Manifest

![Assess, then Build: five shots on the timeline, one object missing](https://raw.githubusercontent.com/m3trik/mayatk/main/docs/images/shot_manifest_assess_build.gif)

<!-- help:shot_manifest -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Check the scene's shots against a build sheet, or review the shots the scene already has: a row per step, its behaviors as chips.

1. Browse to the sheet (a CSV, or a Google Sheets link and Enter), or leave the field empty to review the scene's own shots.
2. **Assess** compares the scene with it and stays current: a row's icon and Status say what is off.
3. **Build** creates or updates the shots and keys their behaviors; it counts what it changes, and keeps locked and hand-edited shots.

> Local Edits (double-click, right-click) revise the manifest, never the sheet: an edited cell is italic, its tooltip the sheet's value.

> A chip's click shows its component; its right-click, its menu.

> **Behaviors** (Settings): Key, Marker (◆ on the timeline) or Off, per type.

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

## How it behaves

- **It keys four words**: show, hide, highlight and ghost. Every other word (a button, a take played, a pause) is left
  to the tool that runs the steps and reads in its row as built elsewhere. A look that names its take is keyed into
  that take; on an Interactive sheet, whose steps wait on the user, a look with no take is left to that tool too.
- **Each behavior has a mode, kept with the scene**: Key, Marker (a ◆ on the timeline where the keys would go, for
  keying by hand, which Assess then checks) or Off. A word the sheet writes starts at Key; one a sentence only implies
  starts Off. Neither Marker nor Off removes keys already made.
- **A ghost never reaches zero**: it fades the object's opacity down to the effect recipe's level and back, so it
  exports wherever a fade does. The recipe (Render Effects) sets every fade's length and the highlight's pulse.
- **A row that places something** (travel, point, picture) gets the camera or locator it names, made where the scene
  has none, at a first pose found from the scene. Build never moves one that exists, so your framing stays; **Next to
  Check** walks the ones it placed.
- **A `set` row's state** is given to the indicator's emissive group; Build keys nothing for it.
- **Build also** removes the keys of behaviors the sheet dropped, re-keys those an older recipe made, and never
  removes a shot. A hand-edited shot is rebuilt only with **Edits ▸ Rebuild Hand-Edited Shots**.
- **Narration**: with the template's Audio option, a step that only speaks lasts as long as its line. An export
  leaves the narration out: it plays from the sheet's own files, so a reworded line needs no new export.
- **Without a sheet**, the table is the scene's own shots; a scene with none gets them detected from its animation.

## Scripting

```bash
python -m pythontk ops apply sheet.new out=service.csv   # a starter sheet to fill
python -m pythontk ops run sheet.check sheet=service.csv  # each problem's cell and its fix
python -m pythontk ops run sheet.check sheet=service.csv delivery=scene.fbx  # against the export
```

The engine is pythontk's `ShotManifest`, bound to the host as `mtk.ManifestHost.manifest_cls()`; its `sync` is
Build, and from code it removes a shot no step pairs with unless `remove_missing=False`. `sheet.check` is unitytk's
(`pip install unitytk`). `api.describe` gives every
call.

## Links

- [Build sheets](https://github.com/m3trik/pythontk/blob/main/docs/reference/formats/build_sheets.md): the format, its templates and
  their words.
- [Shot Sequencer](shot_sequencer.md), which edits the shots it builds.
- [Scene Exporter](scene_exporter.md), which carries each shot to the engine as a named clip.
