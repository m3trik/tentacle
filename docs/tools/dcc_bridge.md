# DCC Bridge

![The DCC Bridge in Maya, where it is the Blender Bridge: the import template, its options and the log](images/dcc_bridge.png)

Send the selected objects to a fresh copy of the other app, which runs the import template you pick.

Opened from the Scene menu, as **Blender Bridge** in Maya and **Maya Bridge** in Blender.

## What sets it apart

- **The scene file itself crosses.** Maya's `.ma` is read and written directly, with no FBX between, so materials,
  lights, cameras and rigs arrive as the other app builds its own.
- **A rig arrives working.** Send a rigged scene to Blender and answer **Yes**: Blender rebuilds the rig (constraints,
  IK, set-driven keys, math networks), checks it against Maya, and keys only what it cannot rebuild. Its controls
  move the mesh there as they do in Maya.
- **Your keys arrive as you set them, both ways.** Each animated channel lands on its own keys,
  tangents, weights, steps and cycles, in Blender and back in Maya; only what a bake keyed on every frame is thinned.
  A joint turns in Blender in its Maya rotate order, on its own keys; one Blender cannot turn on its axes
  (with a rotate axis) plays the same, with keys added where the turn needs them.
- **Each conversion stands alone.** Bring the `.blend` back into Maya and it arrives as the scene it is in Blender:
  your keys as keys, a rig rebuilt where the file can state it, the rest as keyed joints. Nothing is kept of the
  Maya scene it came from, so what only Maya holds (construction history, a deformer Blender has no like of) stays
  in your Maya file.
- **Hand anyone the scene file itself.** Give them the `.ma` or the `.blend` as you saved it: **Import ▸ Import
  MA/MB** opens a `.ma` in Blender with no Maya there, and **Import ▸ Import BLEND** a `.blend` in Maya with no
  Blender.
- **Bake in Blender without leaving Maya.** **bake_lightmaps** bakes the scene in a Blender with no window and brings the
  maps and their UVs back onto your meshes, your materials untouched.

## How it behaves

1. Select the objects.
2. Pick a template and set its options: **Clear Scene First** starts the other app from an empty scene, **Frame in
   View** frames what arrived.
3. Click **Send**.

- **A rig is asked about**: when a constraint, IK, a driver or a set-driven key moves what you send, it asks. **Yes**
  sends the rig, **No** bakes it to keys, **Ignore** sends it raw, and **Cancel** sends nothing. A send with no rig
  asks nothing.
- **The other app's half is offered once**: a `.blend` opens whole in Maya (rigs, materials, shots, lights), and a
  `.mb` in Blender, with the part of this toolkit that runs in the other app. The first time it is missing you are
  asked: **Yes** downloads it, about 6 MB, into a folder of your own, and installs nothing in either app.
- **Opening the other app's scene does not need that app**: Blender reads a `.ma` by itself, with no Maya on the
  computer and nothing to download (a `.mb` needs Maya; save it as `.ma`). Maya uses Blender for a `.blend` where it is installed, and
  otherwise offers Blender's own Python module, about 350 MB, downloaded once into the same folder.
- **A running app is never touched**: each send opens a new one.
- **Your own templates** go in the templates folder; **Refresh Templates** lists them.

## Scripting

```python
import mayatk as mtk

bridge = mtk.BlenderBridge()
bridge.save_as("D:/out/asset.blend")   # a .blend of the whole scene, with no Blender window
bridge.send(params={"RIG_MODE": "rig"})   # the selection, its rig rebuilt in Blender
mtk.BlenderSceneImport().import_scene("D:/in/asset.blend")   # a Blender scene, into this one
```

## Links

- [Lightmap Baker](lightmap_baker.md), which bakes in the app you are in.
- [The Maya bridge](https://github.com/m3trik/blendertk/blob/main/docs/USER_GUIDE.md#the-maya-bridge): what crosses from
  Blender to Maya, and scripting it.
