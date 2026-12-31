# Image to Plane

![The Image to Plane panel: the images queued, the material made for each, and the planes' height](images/image_to_plane.png)

<!-- help:image_to_plane -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Creates textured planes from image files: one plane per image, sized to its aspect ratio, with the image as a new material's Base Color (and opacity when the image has alpha).

1. Press **Browse…** to queue one or more image files.
2. Pick a **Material Type** (Maya: Stingray PBS / Standard Surface; Blender builds a Principled BSDF, so the choice is disabled there).
3. Set the **Material Affix** (default `_MAT`). The affix option box selects Suffix / Prefix / Auto, or the shared naming convention.
4. Set the **Plane Height** in scene units (width is derived from each image's aspect ratio).
5. Press **Create Planes**.

**Menu options**

- **Group Result**: parent all created planes under a single group (an Empty in Blender).

> Use **Remove Selected** to delete planes and their auto-created materials together.
<!-- /help:image_to_plane -->

Opened from the Materials menu (**Image to Plane**), in Maya and Blender.

## How it behaves

- **Remove Selected** also deletes the textures made for the planes, and keeps any material or texture something else
  uses.

## Scripting

```python
import mayatk as mtk

planes = mtk.ImageToPlane.create(["D:/ref/front.png", "D:/ref/side.png"], plane_height=180.0)
mtk.ImageToPlane.remove(planes.values())
```
