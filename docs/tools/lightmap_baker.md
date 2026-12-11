# Lightmap Baker

![The room baked with Arnold, its maps listed; a part moved, Manage marking what the move reaches and Fix All re-baking only that; then the room lit by its maps in the WebXR preview](images/lightmap_baker.gif)

<!-- help:lightmap_baker -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Bakes the scene's lighting into lightmaps the engine multiplies with the albedo, read on a second UV set (Maya: Arnold; Blender: Cycles). Materials and texture UVs never change.

**Bake**

- **Scope**: Selected, Visible or Scene. Its icons pick the lights: scene lights, environment, hidden lights.
- **Exclude**: no map, still casts shadow and bounce. **Isolate**: moving parts, baked alone.
- Instances work: each copy (Blender: linked duplicate) gets its own lighting, the mesh still shared.
- Pick a **Preset**, then **Bake Lightmaps**.

**Manage**

- Every map the scene reads and its state; hover a row for what it means and how to fix it.
- Right-click to **Re-Bake**, **Combine** or **Revert**; **Fix All** fixes every map that needs it.

> Export with the **Scene Exporter** (Blender: the FBX with **Custom Properties** on): the wiring rides its hidden *data\_export* node.

> Maya needs Arnold (mtoa); Blender's Cycles ships with it.
<!-- /help:lightmap_baker -->

Opened from the Lighting menu (**Lightmap Baker**), in Maya and Blender.

## What sets it apart

- **Real lightmaps, the material untouched.** Each mesh keeps its full material and its texture UVs; the light
  lands in a half-float EXR on a second UV set, which the engine multiplies with the albedo. Swap a texture
  afterwards and the bake still holds.
- **Instances stay instances.** Each copy (a linked duplicate in Blender) is lit where it stands, in an atlas cell
  of its own, while all of them go on sharing one mesh and one UV layout.
- **Bounce from the real scene, one map for any albedo.** Each mesh renders under a true-white card while its
  neighbors keep their own materials, so color bleeds from what stands beside it, while the map does not change
  when its own albedo does. A test holds both: a dark and a bright plane bake to the same map, and a red wall
  tints the floor beside it.
- **It knows what moves.** A visible mesh that is neither baked now, baked before, nor excluded is taken to move
  and left out of the render, so an open door casts no shadow it won't cast in the engine.
- **Re-bakes only what changed.** The Manage page compares every map with the scene: an edit re-bakes its object
  and the neighbors whose light it changed, written back into their atlas cells where they fit; the header's
  **Bake Report** says why each one re-bakes.
- **It arrives wired.** The bake's record rides the Scene Exporter's file: Unity (with unitytk) and the WebXR
  preview bind each map to its object with no setup, and a reflection probe of the room, captured with the bake,
  rides along.

## How it behaves

- **What lights the bake** is the Scope's three switches: every scene light (off: only the Scope's own), the HDRI
  sky dome, and the hidden lights (off by default). A scene whose lights are all hidden or at 0 is refused; one with
  no lights bakes, lit by its emissive materials.
- **The render rests at the animation's first frame**, whatever frame the scene stands on: a door that opens later
  is baked shut.
- **Exclude and Isolate are sets saved in the scene.** An excluded object gets no map and keeps the one it has; an
  isolated part bakes in a pass of its own, and the rest render without it, so no door-shaped shadow stays behind.
- **An atlas is one per material group**: each object reads its own cell through its engine binding, and two materials
  with one set of textures are one group. A valid lightmap UV set is reused; only a layout the baker made may be
  re-laid to pack tighter.
- **Nothing is reverted first.** An object keeps its map until its new one is written, so a canceled bake leaves
  the rest as they were. An unlit or blown-out bake is still recorded, and the footer warns.
- **A re-bake redoes what changed**: an object moved, deformed, re-UVed, regrouped, shown or hidden; its neighbors
  within its own size; whatever a changed light lit. Each re-bakes as it was baked (packing, lights,
  folder). An albedo or emission change goes unseen: right-click **Re-Bake** for it.
- **Maps reach their folder when the scene is saved.** Until then they wait in a session folder that the panel, the
  Scene Exporter and the WebXR preview read; unsaved, the folder stays as it was.
- **Nothing is deleted or written over that another reads.** A map nothing reads any more is set aside at the save
  (the Recycle Bin, or a `_superseded` folder). One another scene file wrote or a referenced file
  reads is never overwritten: the new map takes the next free name.
- **A map is named after its material's texture set**, with the Name affix (`Crate_Wood_01_Lightmap.exr`).
- **A preset holds the quality dials and the switches**; a built-in (preview, mobile, desktop, hero) moves only the
  dials. Scope, Exclude, Processor, Output Directory and Name are never saved.
- **On Arnold's GPU**, which ignores GI Samples, their budget is spent as camera samples, so a preset gives the same
  quality on either processor.
- **The reflection probe** is the room as an HDR from one point in open air, at eye height over what moves: it
  lights metals and unbaked objects, in Unity (a box-projected Reflection Probe) and the WebXR preview. A Z-up Maya
  scene gets none (Blender always gets one).
- **Revert** removes the wiring only: the EXR files and the lightmap UV set stay, and one undo restores it.
- **In Blender**, Cycles has no GI Samples (one count covers every ray), its adaptive sampling works on either
  processor, and a hidden mesh bakes.

## Scripting

```python
import maya.cmds as cmds
import mayatk as mtk

baker = mtk.LightmapBaker.from_preset("mobile", device="AUTO")
result = baker.bake(cmds.ls(selection=True), output_dir="D:/bakes")
print(result.refused or result.files)                # why nothing baked, or the maps written
print(baker.stale_report().summary())                # what changed since; bakes nothing
baker.rebake_changed(output_dir="D:/bakes")          # re-bake it, in place where it fits
```

`packing="per_object"` gives each object a map of its own. The engine is `mtk.LightmapBaker` and
`btk.LightmapBaker`, both returning a `LightmapBakeResult`; `api.describe` gives every call and field.

## Links

- [The `lightmaps` record](https://github.com/m3trik/pythontk/blob/main/docs/reference/formats/deliverable_format.md#lightmaps),
  key by key, as Unity and the WebXR preview read it.
- [How the maps light the WebXR preview](https://github.com/m3trik/pythontk/blob/main/docs/reference/webxr_preview.md#what-the-glb-carries).
- [Texture Combine](texture_combine.md), which carries an atlas's maps across a combine.
