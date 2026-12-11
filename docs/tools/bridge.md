# Bridge

![The Bridge panel: the bridge's type, divisions, smoothing angle, offset, taper and twist](images/bridge.png)

<!-- help:bridge -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Connect two open edge loops with new polygon faces.

1. Select the border edges of two open loops on the same mesh, with matching edge counts (in Blender: in Edit Mode).
2. Pick a **Type**: Linear / Blend / Curve. Curve builds a NURBS handle you can shape, and the bridge rebuilds on each preview or commit.
3. Adjust **Divisions**, **Smoothing Angle**, **Offset**, **Taper**, and **Twist**.
4. Toggle **Preview** to iterate, or press **Create** to commit.

> **Cleanup** deletes the control curve and construction history a Curve bridge leaves behind.

> A control the host cannot build is disabled, its tooltip says why (Blender bridges Linear only: no Blend, Curve, Taper, Twist or Cleanup).
<!-- /help:bridge -->

Opened from the Polygons menu (**Bridge Interactive**), in Maya and Blender.

## How it behaves

- **A Curve bridge is shaped by hand.** It draws a NURBS curve between the two openings; move its points and the
  bridge follows on the next preview or on **Create**. **Cleanup** then deletes the curve and the history it leaves.
- **Preview** builds the bridge as you adjust it and takes it back when you turn it off; **Create** leaves one undo
  step.
- **In Blender** the bridge is linear: what its mesh tools cannot build (Blend, Curve, Taper, Twist) is grayed out,
  and the tooltip says why.

## Scripting

```python
import maya.cmds as cmds
import mayatk as mtk

mtk.Bridge.bridge(cmds.ls(selection=True, flatten=True), divisions=4, twist=45)
```
