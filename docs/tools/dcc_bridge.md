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
- **Hand the waiting to another computer.** A bake, a save or the opening of a `.blend` in Maya can run on a second
  machine on your network: the scene and its textures go there, and the result comes back to where it would have been
  written here.

## How it behaves

1. Select the objects.
2. Pick a template and set its options: **Clear Scene First** starts the other app from an empty scene, **Frame in
   View** frames what arrived.
3. Click **Send**.

- **A rig is asked about**: when a constraint, IK, a driver or a set-driven key moves what you send, a card asks how
  it travels: **Transfer the rig** (rebuilt there, keys as set), **Bake to keys**, **Bake to keys + optimize**, or
  **Send raw** (its objects kept, their logic lost). **Cancel** sends nothing. A send with no rig asks nothing, and a
  script that names no mode transfers the rig.
- **The other app's half is offered once**: a `.blend` opens whole in Maya (rigs, materials, shots, lights), and a
  `.mb` in Blender, with the part of this toolkit that runs in the other app. The first time it is missing you are
  asked: **Yes** downloads it, about 6 MB, into a folder of your own, and installs nothing in either app.
- **Opening the other app's scene does not need that app**: Blender reads a `.ma` by itself, with no Maya on the
  computer and nothing to download (a `.mb` needs Maya; save it as `.ma`). Maya uses Blender for a `.blend` where it is installed, and
  otherwise offers Blender's own Python module, about 350 MB, downloaded once into the same folder.
- **Check a trip before you rely on it**: **Check the Trip** in the header menu sends the objects to the other app and
  back with no window, and lists in the log what returns otherwise than it left, or says the scene is intact. Your
  scene is not changed.
- **A running app is never touched**: each send opens a new one.
- **Your own templates** go in the templates folder; **Refresh Templates** lists them.
- **Run on** in the header menu picks the computer that bakes, saves and converts, and is remembered. It shows once you
  have named another computer (below). **Export Scene** to the other app's format goes by it too, and so does a `.blend`
  brought into Maya, by **Import BLEND** or the Reference Manager. A `.mb` opened in Blender is read by the Maya on this
  computer, and **Send** always opens the other app on this one.

### Use another computer

It needs the other app, a folder to work in, and an SSH server (Windows and Linux both ship one). Name it in
`remote_hosts.json`, in `%LOCALAPPDATA%\uitk\pythontk` on Windows and `~/.config/uitk/pythontk` on Linux:

```json
{
  "desktop": {
    "host": "my-desktop",
    "root": "D:/remote_jobs",
    "programs": {
      "blender": "C:/Program Files/Blender Foundation/Blender 5.1/blender.exe",
      "maya": "C:/Program Files/Autodesk/Maya2025/bin/mayapy.exe"
    }
  }
}
```

- `maya` is Maya's `mayapy`, which runs with no window.
- Your SSH key signs you in. Without one, the password is read from the system's credential store, under the host's name.
- The first time you pick a computer, the panel offers to install the Python package that connects to it.
- A texture is sent once, and again only when it changes. This computer's copy of the toolkit goes with the work, so
  nothing else is installed there.
- A `.blend` saved with **Compress** needs one more Python package on this computer (`zstandard`), offered with the first.
- A `.blend` whose simulations play from files on disk (**Disk Cache**, a fluid's cache folder) opens on this computer
  only: the panel says so.

## Scripting

```python
import mayatk as mtk

bridge = mtk.BlenderBridge()
bridge.save_as("D:/out/asset.blend")   # a .blend of the whole scene, with no Blender window
bridge.send(params={"RIG_MODE": "rig"})   # the selection, its rig rebuilt in Blender
mtk.BlenderSceneImport().import_scene("D:/in/asset.blend")   # a Blender scene, into this one

bridge.run_on = "desktop"   # its saves and bakes, on another computer (bridge.machines() lists them)
bridge.save_as("D:/out/asset.blend")
scene = mtk.BlenderSceneImport()
scene.run_on = "desktop"   # so does the conversion of a .blend
scene.import_scene("D:/in/asset.blend")
```

## Links

- [Lightmap Baker](lightmap_baker.md), which bakes in the app you are in.
- [The Maya bridge](https://github.com/m3trik/blendertk/blob/main/docs/USER_GUIDE.md#the-maya-bridge): what crosses from
  Blender to Maya, and scripting it.
