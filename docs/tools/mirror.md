# Mirror

![The Mirror panel: the axis, the pivot, how the seam merges, and whether the copy is an instance](images/mirror.png)

<!-- help:mirror -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Mirror selected meshes across an axis, optionally merging seam vertices and discarding the original half.

1. Select one or more mesh objects and check an **Axis** (X / Y / Z).
2. Pick a **Pivot**: **Manip** and **Object** mirror about the object's own axes; **World** and the **Bounding Box** pivots about the world's. **Center** symmetrizes one half, **Border** mirrors across the max face; the **—** toggle flips either.
3. Pick a **Merge Mode**, then toggle **Preview** to iterate or press **Create**.

> **Instance** makes a linked half with a negative scale, which engines handle unevenly: bake it (Un-Instance, then freeze scale) before export.

> **Manip** is Maya's manipulator pivot; in Blender, the Transform Pivot Point setting.
<!-- /help:mirror -->

Opened from the Duplicate menu (**Mirror**), in Maya and Blender.

## What sets it apart

- **It mirrors a rotated object about its own axes.** With the Manip or Object pivot, X is the object's X however
  it stands in the scene, so a part placed at an angle mirrors true with nothing frozen first.

## How it behaves

- **Center and Border need no measuring.** Center keeps one half of the mesh and rebuilds the other from it; Border
  mirrors across the mesh's outer face. The **-** toggle picks the other side.
- **A shared mesh is made its own first.** Mirroring an instance's geometry breaks its link, so its copies are not
  changed with it.
- **Instance** is the reverse: the mirrored half shares the mesh, held by a negative scale. Engines handle a negative
  scale unevenly: un-instance it and freeze the scale before exporting.
- **Preview** shows the result and takes it back when you turn it off; **Create** leaves one undo step.

## Scripting

```python
import mayatk as mtk

mtk.EditUtils.mirror("wing_L", axis="x", pivot="world")
```
