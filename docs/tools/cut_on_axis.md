# Cut on Axis

![The Cut on Axis panel: the axis, the pivot, the number of cuts and how they spread](images/cut_on_axis.png)

<!-- help:cut_on_axis -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Slice selected meshes along an axis, then optionally delete or mirror the cut half.

1. Select one or more mesh objects.
2. Check an **Axis** and pick a **Pivot**: Manip, Object, World or Center.
3. Set **Amount** and **Offset**; **Spacing** and **Interpolation** shape how the cuts spread.
4. Toggle **Preview**, then press **Create**. **Delete** and **Mirror** rebuild a symmetric half.

> **Manip** is Maya's manipulator pivot; in Blender, the Transform Pivot Point setting.
<!-- /help:cut_on_axis -->

Opened from the Edit menu (**Cut On Axis**), in Maya and Blender.

## How it behaves

- **One cut or a whole run.** **Amount** sets how many; **Spacing** puts them a fixed distance apart, and at 0 they
  share the axis out between them. **Interpolation** bunches them toward one end.
- **Delete and Mirror make it symmetrical.** Delete removes the faces on the axis's side of the cut (the **-** toggle
  picks the other), and Mirror rebuilds them from the side that stays.
- **Preview** shows the cuts and takes them back when you turn it off; **Create** leaves one undo step.

## Scripting

```python
import mayatk as mtk

mtk.CutOnAxis.perform_cut_on_axis(["floor"], axis="x", cuts=4, pivot="center")
```
