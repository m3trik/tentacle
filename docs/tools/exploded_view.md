# Exploded View

![The Exploded View panel: explode, un-explode, and un-explode everything](images/exploded_view.png)

<!-- help:exploded_view -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Spread selected objects outward from their shared center to inspect interior parts. Each object's original position is stored on it, so the explode is fully reversible.

**Actions**

- **Explode**: push the selected objects apart from the group's center (a selected group explodes its children).
- **Un-Explode**: return selected objects to their stored positions.
- **Un-Explode All**: reset every exploded object in the scene (regardless of selection).
- **Toggle Explode**: alternate between exploded and original views on the current selection.
<!-- /help:exploded_view -->

Opened from the Display menu (**Exploded View**), in Maya and Blender.

## What sets it apart

- **The parts push each other apart.** Each is pushed harder the larger its neighbors are and the closer they stand, so
  a crowded corner opens first. Spreading everything out from one center moves what had room already.

## How it behaves

- **Where each part came from is stored on it**, so it returns exactly, after a save and reopen too.

## Scripting

```python
import mayatk as mtk

view = mtk.ExplodedView(["gearbox"])
view.explode()
view.un_explode()
```
