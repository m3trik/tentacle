# Curve to Tube

![The Curve to Tube panel: a NURBS or polygon tube, its radius, sides and rings](images/curve_to_tube.png)

<!-- help:curve_to_tube -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Sweep a circular profile along the selected curves to build a tube: a smooth NURBS tube (in Blender, a beveled curve) or a polygon mesh.

1. Select one or more curves and pick an **Output**: NURBS or Polygon.
2. Set **Radius** and **Sections**; for a polygon tube, **Path Res**, **Caps** and **Quads**.
3. Toggle **Preview** to iterate, then **Create**.

> **Keep History** keeps the curve driving the tube: edit the curve and the tube follows.
<!-- /help:curve_to_tube -->

Opened from the Nurbs menu (**Curve to Tube**), in Maya and Blender.

## What sets it apart

- **The rings go where the curve bends.** A polygon tube in Maya is dense around a corner and sparse along a straight
  run, so a long cable costs few triangles and its bends stay round.
- **The same tube, live or not.** **Keep History** leaves the curve driving the tube, and switching it on or off never
  changes the topology.

## How it behaves

- **NURBS or polygon.** In Blender the NURBS tube is a beveled curve, and the polygon one is baked from it.
- **Select Result** selects the tube when it is done, so you see its wireframe.
- **Preview** shows the tube and takes it back when you turn it off; **Create** leaves one undo step.

## Scripting

```python
import mayatk as mtk

mtk.CurveToTube.create(["cable_crv"], output_type="polygon", radius=1.5, sections=12, caps=True)
```

## Links

- [Tube Rig](tube_rig.md), which makes the tube bend.
- [Dynamic Pipe](dynamic_pipe.md), for a pipe you shape with handles.
