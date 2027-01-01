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
shot edges and gaps, clips, tracks, the Graph view and the shot lane.

## What sets it apart

- **The scene stays the source of truth.** The sequencer reads the shots and their keys from the scene and writes
  every edit back to it as one undo step, so the timeline, the Graph Editor and an export never disagree. The same
  panel edits Maya's keys and Blender's.
- **A shot's edge never moves its keys by accident.** Only Shift retimes a shot's keys into its new span, and a
  modifier pressed or let go mid-drag switches what the drag does, up to its release.
- **One object, three views of its keys.** Each animated object is a track: its keys as clips to drag and scale
  (alone or as a group), as rows of keys, or as curves in the Graph view, normalized per shot, with Live Update
  showing a drag in the scene as it happens.
- **Shots are edited as shots.** Split Here, Merge and Move To on the shot lane, and a gap slides.

## How it behaves

- **Every gesture is on screen.** The header menu's **Shortcut Overlay** keeps the mouse legend in the timeline's
  corner, the group under the pointer lit; **Shortcuts…** lists and rebinds the keys.
- **A shot's edge**: a plain drag keeps the gaps as the later shots ripple with their keys; **Ctrl** moves the bound
  alone, growing over the keys beyond it or leaving them. A plain grow never takes in the keys it passes over, and a
  plain shrink stops at the shot's keys, at a sound, or where any other object still moves. Shift wins over Ctrl.
- **An edit of one object's keys leaves the Shot Manifest's looks.** Scaling or moving a clip, an attribute's row or a
  key moves the animator's keys only: a look the Shot Manifest keyed (a fade, a highlight) stays over its take, where
  its build put it, and the footer names it. Moving or retiming the whole shot carries it.
- **Before the first shot and after the last there is no gap**: dragging there moves that shot's own bound.
- **A gap's edge belongs to the shot beyond it.** A plain drag slides that shot alone, as far as the next shot lets
  it; the footer names the shot that held it. A locked gap keeps its size when **Apply Gap** re-spaces the rest.
- **An object belongs to the shot its keys are in**: a clip moved to another shot, or Ctrl taking frames from a
  neighbor, moves the object with them. **Extend to Keys** grows the current shot over keys set past its bound, within
  its distance and never into a neighbor, as its own undo step.
- **Deleting a shot** deletes its keys and its frames.
- **An edit of one shot leaves what the others play.** Where a curve would bend toward a new neighbor, as after a
  reorder, it gets a key on the shot's bound that holds the pose. Keys in the way of a clip you drag, or before the
  first shot, are squeezed into the room that is left, and so are the keys and sounds of a gap that a slide, a new gap
  size or a delete makes narrower; none is pushed into another shot. After a reorder with less room, keys and sounds
  that stood past a shot's end can lie in the next one.
- **In Maya, a locked animation layer is never changed.** An edit of a whole shot that would leave the layer's keys
  behind is refused and says so; an edit of picked keys passes over them. The Graph view has a row for each layer.
- **Two limits in Maya.** A locked layer's key in the gap before a shot refuses some edits of that shot that would leave
  the key alone; one before the first shot, every edit that would lay the shot over it. Undoing the drag of a weighted key's handle, both its sides *Fixed*, can leave the curve slightly off.
- **In Blender**, audio tracks are the sequencer's sound strips, tangents are handle types and interpolation modes, and
  a handle is always weighted. Two limits: on a curve with linear extrapolation, a shot reordered to last runs on past
  its last key; and an eased curve (Bounce, Elastic) that runs across a shot's bound may bend a little when a shot
  beside it moves.

## Scripting

```python
import mayatk as mtk

store = mtk.ShotStore.active()  # the scene's shots: every edit is saved in the scene
store.append_shot("A01", duration=48, objects=["DOOR"])
store.append_shot("A02", duration=24, gap=4)
[(shot.name, shot.start, shot.end) for shot in store.sorted_shots()]
```

The store is `mtk.ShotStore` and `btk.ShotStore`: `api.describe` gives every call.

## Links

- [Shot Manifest](shot_manifest.md), which builds the shots from a sheet.
- [Scene Exporter](scene_exporter.md), which carries each shot to the engine as a named clip.
