# Duplicate Radial

![The Duplicate Radial panel: the copies, the axis and the angles, and what each copy adds to the last](images/duplicate_radial.png)

<!-- help:duplicate_radial -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Duplicate selected objects in a radial / circular pattern around a chosen pivot.

1. Select one or more objects.
2. Set **Copies** (the positions, the source's own included), **Start Angle**, **End Angle**, and the **Rotate Axis** (X / Y / Z).
3. Pick the **Pivot**: Object or World.
4. Optionally set per-copy **Translate** / **Rotate** / **Scale** offsets and a **Pivot Offset**.
5. Toggle **Preview**, then **Duplicate** to commit.

**Options**

- **Instance**: copies share one mesh; cheaper, and edits propagate.
- **Combine**: merge the copies into a single mesh.
- **Suffix**: append a location-based alphabetical suffix to the copy names.

> **Weight Bias** and **Weight Curve** control non-uniform angular spacing between start and end angle.
<!-- /help:duplicate_radial -->

Opened from the Duplicate menu (**Duplicate Radial**), in Maya and Blender.

## How it behaves

- **The gaps need not be equal.** **Weight Bias** and **Weight Curve** crowd the copies toward one end of the arc.
- **A copy can climb as it turns.** Translate, Rotate and Scale add up from one copy to the next, so a ring becomes a
  spiral stair.
- **The source is the first position.** Copies fill the others, so none stands on it; a start angle or a per-copy
  offset moves the source to its place in the pattern. If a lock, keys, a driver or a constraint hold the source, it
  stays where it is and a copy fills the first position too.
- **The result is a group** named for its source (`bolt_array`), or one mesh with **Combine**; the source stays
  apart.
- **Preview** shows the pattern and takes it back when you turn it off; **Create** leaves one undo step.

## Scripting

```python
import mayatk as mtk

mtk.DuplicateRadial.duplicate_radial(["bolt"], 6, rotate_axis="y", pivot="world")
```
