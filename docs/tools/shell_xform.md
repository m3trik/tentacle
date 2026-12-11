# Shell Xform

![The Shell Xform panel: the move pad, and the straighten, mirror, flip, align and orient tools for UV shells](images/shell_xform.png)

<!-- help:shell_xform -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Move, flip, rotate, align, orient, and distribute the selected UV shells.

1. Select mesh(es), faces, or UVs (in Blender: mesh objects; Move and Rotate shift each one's whole UV map, the other tools act on the shells its Edit Mode selection touches).
2. **Move** nudges the selection by one *scope*. The snap button beside it cycles: **gray ▦** off, **blue ▦** the scope's grid, **amber ⌖** the next shell that way (against the nearest neighbor, the grid when none lies ahead).
3. **Flip**, **Rotate**, **Align**, **Orient** and **Gather to Tile** act at once; **Straighten**, **Mirror** and **Distribute** keep their options in the option box (▸).
<!-- /help:shell_xform -->

Opened from the UV menu (**More..** in its Transform group), in Maya and Blender.

## What sets it apart

- **Nudge and it lands.** The move pad's snap puts a shell on the grid, or against the next shell that way with the
  right padding between them.
- **Mirror without moving.** **Mirror** keeps the shell's footprint by default, so a flipped shell stays where it was
  packed.
- **One spacing everywhere.** Snapping, gathering and distributing keep the same clear border, so a layout made by
  hand still bakes cleanly.

## How it behaves

- **The move pad** steps by a tile, a half, a quarter or the selection's own size.
- **Gather to Tile** brings stray shells back into the selection's UDIM tile, each keeping its place within a tile.
- **Orient Shells** turns each to its nearest axis; **To Edges** turns it to the edges you select.

## Scripting

```python
import mayatk as mtk

mtk.UvUtils.gather_to_udim(["crate"])
mtk.UvUtils.orient_shells(["crate"])
```

## Links

- [RizomUV Bridge](rizom_bridge.md), to unwrap or pack in RizomUV.
