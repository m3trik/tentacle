# Shot Sequencer

![Five shots on one timeline, the ruler scrubbed, the scope cycled](https://raw.githubusercontent.com/m3trik/mayatk/main/docs/images/shot_sequencer_overview.gif)

<!-- help:shot_sequencer -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Shots on the ruler, objects as tracks, keys as clips, rows or curves.

**Shots**

- **+** adds a shot; the dropdown and **◄ / ►** change shots.
- **Scope** shows the current, adjacent or all shots; **View** switches Standard, Compact and Graph.

**Editing**

- Drag a clip to move its keys; drag its edge to scale them.
- Drag a shot's edge to resize it as its neighbors ripple; Ctrl moves the bound only, Shift retimes its keys, Alt resizes about the center.
- Right-click anything for its menu; Ctrl+Z undoes every edit.

**Keys**

- <kbd>←</kbd> / <kbd>→</kbd> prev / next key  ·  <kbd>F</kbd> frame  ·  <kbd>M</kbd> marker  ·  <kbd>Del</kbd> delete
- <kbd>Ctrl</kbd> + <kbd>C</kbd> / <kbd>Ctrl</kbd> + <kbd>V</kbd> copy / paste keys
<!-- /help:shot_sequencer -->

Opened from the Animation menu (**Shot Sequencer**), in Maya and Blender.
[Watch the whole demo](https://github.com/m3trik/mayatk/blob/main/docs/images/shot_sequencer.mp4): the overview,
shot edges and gaps, clips, tracks, the Graph view and the shot lane, recorded from the real panel.

## What sets it apart

- **The scene stays the source of truth.** The sequencer reads the shots and their keys from the scene and writes
  every edit back to it as one undo step, so the timeline, the Graph Editor and an export never disagree. The same
  panel edits Maya's keys and Blender's.
- **A shot's edge never moves its keys by accident.** A plain drag moves the bound and ripples the later shots with
  their keys, keeping the gaps; Ctrl moves the bound alone; only Shift retimes the shot's keys into its new span.
  A modifier pressed or let go mid-drag switches what the drag does, up to its release.
- **One object, three views of its keys.** Each animated object is a track: its keys as clips to drag and scale
  (alone or as a group), as rows of keys, or as curves in the Graph view, normalized per shot, with Live Update
  showing a drag in the scene as it happens.
- **Shots are edited as shots.** Split Here, Merge and Move To on the shot lane; a clip moved to another shot changes
  shots with its keys; a gap slides, and a locked one keeps its size when Apply Gap re-spaces the rest.

## Reference

- Every gesture, view and menu: mayatk's [Shot Sequencer reference](https://github.com/m3trik/mayatk/blob/main/docs/shot_sequencer.md)
  ([shot edges and gaps](https://github.com/m3trik/mayatk/blob/main/docs/shot_sequencer.md#shot-edges-and-gaps),
  [Graph view](https://github.com/m3trik/mayatk/blob/main/docs/shot_sequencer.md#graph-view),
  [keyboard](https://github.com/m3trik/mayatk/blob/main/docs/shot_sequencer.md#keyboard),
  [Maya and Blender](https://github.com/m3trik/mayatk/blob/main/docs/shot_sequencer.md#maya-and-blender)).
- The shots it edits: pythontk's `ShotStore`, reached through the host's `SequencerHost` (`api.describe`).
- Before and after it: [Shot Manifest](shot_manifest.md) builds the shots from a sheet;
  [Scene Exporter](scene_exporter.md) carries each one to the engine as a named clip.
