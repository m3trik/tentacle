# Duplicate Linear

![The Duplicate Linear panel: how many copies, how they spread, and the last copy's move, rotation and scale](images/duplicate_linear.png)

<!-- help:duplicate_linear -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Duplicate selected objects along a linear path with per-copy translate, rotate, and scale offsets.

1. Select one or more objects.
2. Set **Copies** and the end-state **Translate** / **Rotate** / **Scale** offsets — each copy interpolates from source to that final offset.
3. Pick an interpolation **Mode** (linear, ease in/out, weighted, sine, bounce, elastic, …).
4. Pick a **Pivot**.
5. Toggle **Preview**, then **Create** to commit.

> **Weight Bias** only applies to the *weighted* mode; **Weight Curve** applies to non-linear modes. Disabled spinners are simply ignored by the current mode.

> **Instance** copies share one mesh, so an edit to one shows in all; **Copy** makes independent ones.
<!-- /help:duplicate_linear -->

Opened from the Duplicate menu (**Duplicate Linear**), in Maya and Blender.

## What sets it apart

- **You set where the last copy ends up.** The copies between are worked out from it, so moving, turning and scaling
  a whole run is one set of numbers. The host's own duplicate takes a step and repeats it.
- **The spread has a shape.** The copies run evenly, or ease in and out, bounce, spring or lean toward one end.

## How it behaves

- **Instances by default**, so an edit to one copy shows in all; **Copy** makes each its own.
- **Preview** shows the run and takes it back when you turn it off; **Create** leaves one undo step.

## Scripting

```python
import mayatk as mtk

mtk.DuplicateLinear.duplicate_linear(["post"], 8, translate=(400, 0, 0), calculation_mode="linear")
```
