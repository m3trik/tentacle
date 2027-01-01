# Color ID

![The Color ID panel: the swatch palette, the channels to color, and the Set, Get, Select By and Reset buttons](images/color_id.png)

<!-- help:color_id -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Color-code objects through any combination of four channels: the outliner text color, a wireframe tint, vertex colors and an ID material.

1. Click a swatch to pick the active color (double-click it to change the color).
2. Check the channels to act on: **Outliner**, **Wireframe**, **Vertex**, **Material**. They scope *every* action; **Set Per Color** also groups each color's objects.
3. Select objects and press **Set Color**. **Select By Color** finds them again, **Get Color** reads one back, **Reset** clears the checked channels.

> In Blender, **Wireframe** is the object's viewport color, and Set Color points the viewport shading at the channels it wrote.

> The header menu's presets save and restore swatch palettes.
<!-- /help:color_id -->

Opened from the Display menu (**Color ID**), in Maya and Blender.

## What sets it apart

- **One color, four places.** The outliner's text, the wireframe, vertex colors and an ID material are set together,
  or any mix of them, and the same boxes decide what Select, Get and Reset read.
- **Find them again by color.** **Select By Color** picks every object carrying the swatch on the checked channels.

## How it behaves

- **An unchecked channel is never touched**, by Reset either. <kbd>Ctrl</kbd>+click **Reset** to clear the whole scene.
- **Set Per Color** also groups each color's objects into a set (Maya) or a collection (Blender) named for it.
- **Set Color and Reset** are one undo step each.

## Scripting

```python
import mayatk as mtk

mtk.ColorId.apply_color(["pipe_A", "pipe_B"], color=(0.9, 0.3, 0.2), apply_to_outliner=True, apply_to_material=True)
```
