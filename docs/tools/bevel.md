# Bevel

![The Bevel panel: preview, width, segments and Create](images/bevel.png)

<!-- help:bevel -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Add chamfer bevels to the selected polygon edges.

1. Select one or more polygon edges.
2. Set **Width** and **Segments** (1+).
3. Toggle **Preview** to iterate non-destructively, or press **Create** to commit.

> The other bevel options use the *Bevel.bevel* defaults.
<!-- /help:bevel -->

Opened from the Polygons menu (**Bevel**), in Maya and Blender.

## How it behaves

- **Preview** bevels the mesh as you turn the dials and takes it back when you turn it off; **Create** leaves one
  undo step.
- **Width is a fraction** of the room the edge has, 0 to 1, so one setting suits parts of any size.
- **A bevel that cannot fit says so.** Maya's own gives up without a word where the width or the segments do not fit
  the faces around the edge; here the objects it failed on are named, and the rest keep their bevel.

## Scripting

```python
import maya.cmds as cmds
import mayatk as mtk

mtk.Bevel.bevel(cmds.ls(selection=True, flatten=True), width=0.2, segments=2)
```

Maya's remaining bevel options (mitering, chamfer, smoothing angle) are arguments of the same call.
