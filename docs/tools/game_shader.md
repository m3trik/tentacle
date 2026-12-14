# Game Shader

![The Game Shader panel: the material's name, the output template, the normal convention, and the log](images/game_shader.png)

<!-- help:game_shader -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Build a complete PBR material from a set of texture maps. Each map's type (Base Color, Normal, Roughness, Metallic, AO, Emissive, Opacity, ORM, MSAO ...) is detected from its file name and wired into the right input, with the conversion nodes it needs.

1. Name the material (an optional **Prefix / Suffix** too) and pick an **Output Template**: the workflow and the platforms it ships to.
2. Pick the **Normal Map** convention, the output **Ext** and, in Maya, the **Shader Type** (Blender builds a Principled BSDF).
3. Press **Create Network** and select the texture files.

> Several texture sets build one material each; a **Material Name** merges them into one.

> A template that writes new maps (packing, conversion) needs Pillow in Blender, installed on first use.

> The header menu graphs the material (**Open in Editor**) or assigns it (**Assign to Selection**).
<!-- /help:game_shader -->

Opened from the Materials menu (**Game Shader**), in Maya and Blender.

## What sets it apart

- **Pick the files, get the material.** Every map's role is read from its file name, so a whole folder of textures
  becomes one finished material per set, with nothing wired by hand.
- **Built for where it ships.** The output template (Unity URP or HDRP, Unreal, glTF, Godot) decides which packed
  maps are made and how they are wired, and the same templates drive the Material Converter and the Map Converter.

## How it behaves

- **A normal map is converted** when it is not in the convention you pick, OpenGL or DirectX.
- **Opacity: Auto** builds a transparent material when the set has a usable opacity source; it can also be cut out or
  ruled out.
- **Shader Type** is Maya's: Stingray PBS, Standard Surface or OpenPBR Surface. Blender builds a Principled BSDF.
- **The log** names each map, what it was read as and where it went.

## Scripting

```python
import mayatk as mtk

mtk.GameShader().create_network(
    ["D:/tex/crate_BaseColor.png", "D:/tex/crate_Normal.png", "D:/tex/crate_ORM.png"], name="crate_MAT"
)
```

## Links

- [Material Converter](mat_converter.md), which moves materials you already have to another template.
- [Map Converter](https://github.com/m3trik/extapps/blob/main/docs/tools/map_converter.md), for the texture files alone.
