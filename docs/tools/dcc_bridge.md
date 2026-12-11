# DCC Bridge

![The DCC Bridge in Maya, where it is the Blender Bridge: the import template, its options and the log](images/dcc_bridge.png)

Send the selected objects to a fresh copy of the other app, which runs the import template you pick.

Opened from the Scene menu, as **Blender Bridge** in Maya and **Maya Bridge** in Blender.

## What sets it apart

- **More than the meshes cross.** Materials, lights and cameras arrive as the other app builds its own, not as the
  FBX leaves them.
- **Bake in Blender without leaving Maya.** **bake_lightmaps** bakes the scene in a hidden Blender and brings the
  maps and their UVs back onto your meshes, your materials untouched.

## How it behaves

1. Select the objects.
2. Pick a template and set its options: **Clear Scene First** starts the other app from an empty scene, **Frame in
   View** frames what arrived.
3. Click **Send**.

- **A running app is never touched**: each send opens a new one.
- **Your own templates** go in the templates folder; **Refresh Templates** lists them.

## Scripting

```python
import mayatk as mtk

bridge = mtk.BlenderBridge()
bridge.save_as("D:/out/asset.blend")   # a .blend of the whole scene, with no Blender window
```

## Links

- [Lightmap Baker](lightmap_baker.md), which bakes in the app you are in.
- [The Maya bridge](https://github.com/m3trik/blendertk/blob/main/docs/USER_GUIDE.md#the-maya-bridge): what crosses from
  Blender to Maya, and scripting it.
