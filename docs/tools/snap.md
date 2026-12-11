# Snap

![The Snap panel: snap to a surface, to the closest vertex, or to the grid](images/snap.png)

<!-- help:snap -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Snap vertices to other vertices, surfaces, or the world grid. Each button has an option box (▸) for its per-tool parameters.

**Snap to Surface**

- Select the source mesh(es), then the target mesh last (in Blender: the active object).
- Source verts are projected onto the target surface.
- Option box: **Offset**, **Threshold**, **Invert**.

**Snap to Closest Vertex**

- Select exactly two meshes: source first, target last.
- Source verts within **Tolerance** snap to the closest target vert.

**Snap to Grid**

- Select objects or vertices.
- Option box: **Grid Size** + per-axis filter (X/Y/Z).
- Vertices snap their positions; objects snap their pivots.
<!-- /help:snap -->

Opened from the Transform menu (an option box's **Snap**), in Maya and Blender.

## How it behaves

- **Snap to Surface** presses a mesh onto another: each vertex lands on the nearest point of the target, held off by
  **Offset**. **Threshold** leaves every vertex farther away than that where it is; **Invert** is for a target whose
  normals point inward.
- **Closest Vertex** closes the seam between two meshes: each vertex within **Tolerance** jumps to the nearest vertex
  of the target.
- **Grid** snaps vertices by their own positions and objects by their pivots, on the axes you leave on.

## Scripting

```python
import mayatk as mtk

mtk.Snap.snap_to_surface(["label"], "housing", offset=0.02)
mtk.Snap.snap_to_grid(["crate"], grid_size=0.5, axes="xz")
```
