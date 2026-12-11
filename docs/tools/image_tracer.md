# Image Tracer

![The Image Tracer panel: the image, the scale and simplify settings, and what to build from the trace](images/image_tracer.png)

<!-- help:image_tracer -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Trace the contours of a raster image into editable curves, then optionally fill them into a mesh.

1. Browse (▸) to an image file. In Maya you can instead check **Use Blue Pencil** in the header menu to trace Blue Pencil strokes (**Open Blue Pencil** opens the tool).
2. Set **Scale** (scene units per pixel) and **Simplify** (contour tolerance in pixels; 0 turns it off).
3. Press **Trace Curves** for curves, **Create Mesh** to fill the contours, **Create Negative Space** to fill around them, or **Project on Plane** to drop them onto a backing plane.

> Curves are laid flat on the ground plane from the world origin and can be extruded, lofted or beveled like any other curve.
<!-- /help:image_tracer -->

Opened from the Nurbs menu (**Image Tracer**), in Maya and Blender.

## How it behaves

- **It starts from a picture, not a vector file**: a scan, a logo, a floor plan, a stencil.
- **Simplify** is how far, in pixels, a curve may leave the outline to lose a point. Raise it for clean corners; 0
  keeps every step.

## Scripting

```python
import mayatk as mtk

tracer = mtk.ImageTracer("D:/art/logo.png", scale=0.1, simplify=2.0)
tracer.create_mesh()
```
