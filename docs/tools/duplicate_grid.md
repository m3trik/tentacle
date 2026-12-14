# Duplicate Grid

![The Duplicate Grid panel: the copies along each axis and the gap between them](images/duplicate_grid.png)

<!-- help:duplicate_grid -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Duplicate selected objects into a 3D grid layout. The selection is the grid's first cell: copies fill the others.

1. Select one or more objects.
2. Set per-axis counts **Dimensions X/Y/Z** (minimum 1; the cells, the selection's own included) and the per-axis **Spacing X/Y/Z** gap added between copies.
3. Each field has a reset button; each spacing field also has a **lock**: lock two or more to move them together by the same amount. Resetting a field clears its lock.
4. Toggle **Preview** to iterate, or press **Create** to commit.

**Output**

- **Combine**: merge every copy into a single mesh.
- **Instance**: copies that share one mesh (cheaper; editing any copy updates the rest), grouped.
- **Unique**: independent copies, grouped.

> Spacing may be negative to overlap copies. Very large grids prompt for confirmation first.
<!-- /help:duplicate_grid -->

Opened from the Duplicate menu (**Duplicate Grid**), in Maya and Blender.

## How it behaves

- **The source is the first cell**: copies fill the others, so a 10 x 1 x 10 grid makes 99 copies and none stands
  on the source (an exporter's overlap check would stop on two in one place).
- **Spacing is the gap**, added to the object's own size, so 0 sets the copies side by side and a negative one
  overlaps them. Lock two or more spacings and they change together.
- **Instance**, **Unique** or **Combine**: copies that share one mesh, copies of their own, or one mesh of all of
  them. The source itself never changes.
- **A very large grid asks first**, and only once while you go on adjusting it.
- **Preview** shows the grid and takes it back when you turn it off; **Create** leaves one undo step.

## Scripting

```python
import mayatk as mtk

mtk.DuplicateGrid.duplicate_grid(["tile"], (10, 1, 10), spacing=0.5)
```
