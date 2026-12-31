# Shots

![The Shots panel: how shots are found and built, the selected shot's fields, and the edits every shot takes](images/shots.png)

<!-- help:shots -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Generation settings, shot properties, and gap control shared by the Shot Manifest and Shot Sequencer.

1. Choose a generation mode and set **Min Gap**, then open the Shot Manifest or Shot Sequencer to generate shots.
2. Edit one shot in **Selected Shot**; act on the whole timeline in **All Shots**.
3. The shot dropdown's arrows step through the shots; **+** appends one (Initial Length long, a gap after the last).

> A button's option box (▸) holds its choices, and the button names the pick: **Swap With**'s shot, **Shift To**'s frame, **Delete Stale Shots**' scope.

> **Swap With** trades two shots' places, keys and all, or copies one's animation over the other; **Delete** cuts the shot's keys and closes the gap unless its options say otherwise; the scoped **Delete Stale Shots** removes records only, never a key.
<!-- /help:shots -->

Opened from the Shot Manifest and the Shot Sequencer, in Maya and Blender.

## How it behaves

- **One set of shots, read everywhere.** The Shot Manifest, the Shot Sequencer and the Scene Exporter read the same
  shots, kept in the scene, so a change made here shows in the others at once.
- **An edit carries the keys.** Moving, trimming, spacing or swapping a shot takes its animation with it.
- **Auto-Detect** finds the shots in animation you already have: a new one starts wherever the keys rest longer than
  **Min Gap**.
- **Fit** decides what a build does to a shot's length: **Extend Only** grows it to hold its content and never shrinks
  it below its initial length; **Shrink & Extend** sizes it to the content.
- **Delete Stale Shots** can instead leave them in the scene and out of the export (its option box).

## Scripting

```python
import mayatk as mtk

store = mtk.ShotStore.active()
store.define_shot("Open_Door", 101, 160, objects=["DOOR"])
for shot in store.sorted_shots():
    print(shot.name, shot.start, shot.end)
```

## Links

- [Shot Manifest](shot_manifest.md), which builds the shots from a sheet.
- [Shot Sequencer](shot_sequencer.md), which edits them on a timeline.
