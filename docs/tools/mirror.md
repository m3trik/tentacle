# Mirror

![The Mirror panel: the axis, the pivot, how the seam merges, whether the copy is an instance, and whether what is under the selection comes along](images/mirror.png)

<!-- help:mirror -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Mirror the selected objects across an axis: meshes, curves, and the locators, groups, joints or empties of a rig.

1. Select what to mirror and check an **Axis**. Only the selection is mirrored: **Mirror Children** takes what is under it too.
2. Pick a **Pivot**: **Manip** and **Object** use the object's own axes, **World** and the **Bounding Box** pivots the world's. **Center** symmetrizes one half, **Border** mirrors across the max face; **—** flips either.
3. Pick a **Merge** mode, then toggle **Preview** or press **Create**.

> With Merge **OFF** the pivot and axes are mirrored too, so a mirrored rig works. **Mirror Keys**, in the header menu, adds its animation. Constraints, IK and skins are left out, and the log names them.

> **Instance** has a negative scale: Un-Instance, then freeze scale, before export.

> **Manip** is Maya's manipulator pivot; in Blender, the Transform Pivot Point setting.
<!-- /help:mirror -->

Opened from the Duplicate menu (**Mirror**), in Maya and Blender.

## What sets it apart

- **A mirrored rig works.** With **Merge: OFF** a copy gets the mirror image of its source's pivot, axes and channels,
  not of its shape alone: a door mirrored with its hinge opens the other way, by the same amount.
- **It mirrors a rotated object about its own axes.** With the Manip or Object pivot, X is the object's X however
  it stands in the scene, so a part placed at an angle mirrors true with nothing frozen first.

## How it behaves

- **Only what is selected is mirrored**, a locator, a curve, a joint, a group or an Empty as well as a mesh, and any of
  them alone. Objects selected with their parent are mirrored across one plane, the parent's, and their copies are
  parented the same way. A group selected alone gives an empty group.
- **Mirror Children** takes everything under the selection along.
- **Mirror Keys**, in the header menu, gives each copy its source's animation, mirrored, on keys of its own. The copy
  matches at every frame, except across a plane at an angle to the axes its channels run along (a rotated object about
  its own axes, or in Maya one selected without its rotated parent): there it matches at each key and is eased between
  them. Without it the copy stands still.
- **What cannot be mirrored is left out and named** in the log: constraints, IK, skins, cameras and lights. The copy of
  a skinned mesh keeps the pose its source stands in; an instance does so in Maya, and in Blender has the mesh at rest.
- **In Blender a copy keeps its modifiers.** One that works by another object, such as a Boolean by its cutter, works by
  the copy of that object where both are selected.
- **Delete Original** gives the copy its source's name and place. What was under the source and not mirrored stays
  where it stands, under the copy.
- **A shared mesh is made its own first.** Mirroring an instance's geometry breaks its link, so its copies are not
  changed with it.
- **Instance** is the reverse: the mirrored half shares the mesh.
- **Preview** shows the result and takes it back when you turn it off; **Create** leaves one undo step.

## Scripting

```python
import mayatk as mtk

mtk.EditUtils.mirror("wing_L", axis="x", pivot="world")
mtk.EditUtils.mirror("door_GRP", axis="x", pivot="world", children=True, keys=True)  # a rig and its animation
```
