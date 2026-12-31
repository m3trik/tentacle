# Shadow Rig

![The cart given a live shadow, its source moved so the shadow stretches, then committed](images/shadow_rig.gif)

<!-- help:shadow_rig -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Give a mesh a projected shadow that plays in a game engine: a plane carrying its silhouette, following the light and fading as it stretches.

1. Select the target meshes and enable **Preview**: the rig builds live, with a source (a locator) to move.
2. Move the source, or pick a light with **Source From Selection**: **Follow Source** redraws the silhouette as it moves.
3. Pick the **Rig**: **Projected**, or **Horizon**, whose outline follows a light that moves at runtime.
4. Press **Create Shadow**, then export through the **Scene Exporter**: the engine sets the plane up from the file.

> The Utility buttons act on the rigs the selection touches, from any session.
<!-- /help:shadow_rig -->

Opened from the Rigging menu (**Quick Rig ▸ Shadow Rig**), in Maya and Blender.

## What sets it apart

- **The shadow is the object's own, projected.** Its geometry is projected onto the ground through the source, as
  a real shadow forms: an overhead light draws the footprint, a low one the long stretched shape, and an area
  light a penumbra that softens away from the contact.
- **It plays where no shadow map can.** It is a textured plane whose direction, reach and fade follow the source
  and the target (an expression in Maya, drivers in Blender), and the engine evaluates the fade from the file's
  terms each frame: a contact shadow a mobile headset can afford.
- **A Horizon rig follows a light that moves at runtime.** Beside the silhouette it bakes a horizon map the engine
  samples each frame, so the outline morphs as the light swings, with no re-render.
- **It arrives set up.** The rig's record rides the Scene Exporter's file, and an engine that reads it (Unity, the
  WebXR viewer) builds the plane on import; **Atlas** packs the planes' tiles into one texture so they batch.

## How it behaves

- **The shadow is drawn from one source position.** With **Follow Source** on (the default), a plane whose source or
  target moved past 2°, or 10% nearer or farther, is redrawn as the move settles. **Reproject** (the refresh icon on
  Source Name) redraws every plane the named sources light, a geometry edit included.
- **Softness** is the penumbra the source casts: its diameter in scene units, degrees for a directional light,
  overriding its physical size (an area light's plate, a sun's angle). Every rig the source lights, and every
  engine, shares it.
- **Intensity** is the shadow's overall darkness; **Ground Y** lays the plane on a floor that is not at 0.
- **Planes**: **Combined** casts the selection as one rigid shape, whose contact rides what moves every target (a
  member keyed to move on its own wants **Per object**). Per object, overlapping shadows of one source darken twice.
- **Atlas: Auto** packs each rig type's tiles into one texture once two rigs of that type exist; a redraw rewrites
  its tile in place.
- **A scene writes and deletes only the images it wrote.** A referenced or linked rig, a saved copy of a scene and an
  imported rig read another scene's: the first redraw or pack writes new files here and leaves those. A scene from
  before this rule starts the same way. A linked rig without a library override is redrawn in its own file. A
  scene closed without a save leaves the images it drew in the texture folder.
- **A Horizon rig shows its runtime look** in the viewport as soon as it is committed: Maya on DirectX 11 or OpenGL
  Core Profile, Blender as a viewport overlay. Legacy OpenGL, and a headless Blender, show the silhouette instead.
- **WebXR draws the same opacity about twice as dark** as Maya's viewport: three.js blends in display space, Maya in
  linear. Judge a shadow's darkness in the preview it ships to.
- **In Maya, a Z-up scene is refused** at the build: the rig reads height along Y. Blender's builds in Z-up.
- **What ships** is the plane and the `shadows` record; the preview stands down for the export. Unity and the WebXR
  preview build each plane from the record and evaluate its placement and fade every frame. A Horizon plane costs
  them about what a projected one does while its light stands still, and re-marches when the light moves.

## Scripting

```python
import mayatk as mtk

rig = mtk.ShadowRig.create(["crate"], light_pos=(3, 8, 2), rig_type="horizon")
mtk.ShadowRig.set_source_softness("shadow_source", 0.5)  # the planes it lights
mtk.ShadowRig.set_intensity([rig.shadow_plane], 0.6)
mtk.ShadowRig.pack_atlas()                                # one texture per rig type
```

`create_for_sources` builds one plane per light. The engine is `mtk.ShadowRig` and `btk.ShadowRig`; `api.describe`
gives every call and the plane's attributes.

## Links

- [Shadow planes](https://github.com/m3trik/pythontk/blob/main/docs/reference/formats/shadow_planes.md): the record and its
  maps, as the engines read them.
- [Scene Exporter](scene_exporter.md), whose file carries the rig.
