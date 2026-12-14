# Material Converter

![The Material Converter panel: the workflow preset, the Convert Materials button and the run's report](images/mat_converter.png)

<!-- help:mat_converter -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Convert scene materials to a target workflow: resolve each material's texture set, generate the packed maps the preset calls for (ORM / MSAO), and rewire the shading network to the result. A preset that wants loose maps unpacks a packed one it does not call for; a loose map on disk always wins.<br>Image optimization is the **Map Converter**'s **Optimize** tool.

1. Pick a **Selection Mode**: Selected Objects, All Scene Materials, or Browse... for texture files.
2. Set the options in the header menu (▸): missing maps, fallbacks, discovering maps in the texture folder, the shader type (Maya) and where the files go.
3. Press **Convert Materials**; with **Dry Run** on it previews, and **Apply** in the footer commits.

> In Blender, it needs Pillow, installed into Blender's Python on first run.
<!-- /help:mat_converter -->

Opened from the Materials menu (**Material Converter**), in Maya and Blender.

## What sets it apart

- **Retarget a whole scene at once.** Move finished materials to another engine's layout: the maps it wants are
  packed, the ones it does not are unpacked, and each material is rewired to the result.
- **Preview the run.** With **Dry Run** on, the report lists what would change; **Apply** in the footer then commits
  exactly that.

## How it behaves

- **The scope** is the selection's materials, every material in the scene, or those using texture files you pick.
- **A loose map on disk wins** over unpacking one from a packed map.
- **In Maya** it can retype the shader first, and copy or move the source maps to an output folder.

## Scripting

```python
import mayatk as mtk

mtk.MatConverter.convert_materials(["crate_MAT"], verbose=True)
```

## Links

- [Game Shader](game_shader.md), which builds a material from texture files.
- [Map Converter](https://github.com/m3trik/extapps/blob/main/docs/tools/map_converter.md), whose **Optimize** resizes and
  recompresses the images.
