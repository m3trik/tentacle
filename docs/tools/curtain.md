# Curtain

![The Curtain panel: the rail, the hanging points, the drape, the folds and the presets](images/curtain.png)

<!-- help:curtain -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Drape a pleated cloth curtain from a **rail**: a selected curve, a mesh edge loop (in Blender: edges selected in Edit Mode) or two or more objects in a row, or a generated straight rail when nothing usable is selected.

1. Toggle **Preview**; with no rail selected, one is made from **Width** and **Curvature**.
2. Set **Hanging Points** (each a pleat pinned to the rail, about one fold apiece) and **Fullness**; **Gravity** sets how far the fabric sags between them, down a real catenary.
3. Press **Create** to commit.

> **Mid Folds**, **Creases** and **Sway** break up the plain belly, each with its own seed.

> The **preset** combo loads built-in looks (Stage Swag, Shower Curtain) and saves your own.

> Maya and Blender share the drape engine: identical settings drape identically.
<!-- /help:curtain -->

Opened from the Deformation menu (**Curtain Generator**), in Maya and Blender.

## What sets it apart

- **The cloth hangs as cloth does.** Between two pins the fabric follows a real catenary, the curve a hanging chain
  takes, with no simulation to run and no cache to keep.

## How it behaves

- **A rail the panel draws** is taken away once the curtain is made.
- **Preview** hangs the curtain again with each change, its triangle count in the footer; **Create** leaves one undo
  step.

## Scripting

```python
import mayatk as mtk

points, closed = mtk.Curtain.rail_from_selection(["rail_crv"])
mtk.Curtain.create(points, closed=closed, height=4.0, hanging_points=7, fullness=2.0)
```
