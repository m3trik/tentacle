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

Opened from the Rigging menu's **Quick Rig** list (**Shadow Rig**), in Maya and Blender.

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

## Reference

- The engine: `mtk.ShadowRig` and `btk.ShadowRig` (`api.describe`, or `help()`, for every call and the plane's
  attributes).
- How a Horizon rig follows a runtime light, weighed against the alternatives:
  [the Shadow Rig design review](https://github.com/m3trik/mayatk/blob/main/docs/shadow_rig_morphing.md).
- [Scene Exporter](https://github.com/m3trik/mayatk/blob/main/docs/scene_exporter.md), whose file carries the rig.
