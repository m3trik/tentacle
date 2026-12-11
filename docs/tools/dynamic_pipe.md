# Dynamic Pipe

![The Dynamic Pipe panel: its one button, Initialize Pipe](images/dynamic_pipe.png)

<!-- help:dynamic_pipe -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Build a pipe-style mesh through a chain of handles: each handle drives one cross-section, and moving a handle in the viewport reshapes the pipe live.

1. Place handles along the desired path: locators in Maya, Empties in Blender.
2. Select them in path order (Maya follows the selection order; Blender, which keeps none, follows their **names**: handle\_01, handle\_02, ...).
3. Press **Initialize Pipe**.

> Requires at least two handles.
<!-- /help:dynamic_pipe -->

Opened from the UI Browser (**Settings**, then **UI Browser**), in Maya and Blender.

## How it behaves

- **Each handle is one cross-section.** Move a handle and the pipe bends there. In Maya, turning or scaling one turns
  or scales its section too.
- **The order decides the path.** Maya follows the order you select the locators in. Blender keeps no such order and
  follows the Empties' names (`handle_01`, `handle_02`).

## Scripting

```python
import mayatk as mtk

mtk.DynamicPipe(["loc1", "loc2", "loc3"], radius=4.0)
```

## Links

- [Curve to Tube](curve_to_tube.md), for a tube along a curve you have drawn.
