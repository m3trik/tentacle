# HDR Manager

![The HDR Manager panel: the environment map, its rotation, and its intensity, exposure and resolution](images/hdr_manager.png)

<!-- help:hdr_manager -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Light the scene with an HDR environment map (Maya: an Arnold aiSkyDomeLight + file texture network; Blender: the world shader's Environment Texture).

1. Pick an HDR or EXR from the dropdown (the environment maps in the project's *sourceimages*), or **None** to remove it.
2. Set **Intensity**, **Exposure** and **Resolution**, and drag the rotation slider to spin it (its ▸: the exact angle and the HDR's viewport and render visibility).

> **Add HDR(s)…** (the dropdown's ▸) takes files or a folder, each copied in (the default), moved in or linked; a file already in sourceimages is used in place. **List** there hides square textures and lightmaps.

> Maya: an HDR makes **Arnold** the renderer (an aiSkyDomeLight renders in no other). Blender: the world renders in EEVEE and Cycles alike.
<!-- /help:hdr_manager -->

Opened from the Lighting menu (**HDR Manager**), in Maya and Blender.

## What sets it apart

- **The panel is the scene's state.** The dropdown names the map that lights the scene now, whoever set it, and an
  environment built by hand is adopted rather than doubled.
- **Only environment maps are listed.** Lightmaps and square textures beside them in the folder are left out.

## How it behaves

- **Every control is live**: rotation, intensity, exposure and resolution change the scene as they move.
- **The backdrop is separate from the light.** The rotation slider's buttons show or hide the HDR in the render and,
  in Maya, the viewport; the lighting stays.
- **Add HDR(s)…** copies, moves or links the files, and uses one already in the project where it is.

## Scripting

```python
import mayatk as mtk

hdr = mtk.HdrManager()
hdr.hdr_env = "D:/project/sourceimages/studio.exr"
hdr.rotation = 120
```

## Links

- [Lightmap Baker](lightmap_baker.md), which bakes the HDR's light into the scene's maps.
