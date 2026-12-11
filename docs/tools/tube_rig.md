# Tube Rig

![The Tube Rig panel: the rig's mode and name, its three steps, and the one-click rig](images/tube_rig.png)

<!-- help:tube_rig -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Generate joint rigs along tube-shaped meshes (Blender: an armature's bones). The tool finds the tube's centerline and sizes the controls to the measured tube radius.

1. Select a tube mesh, or several: a typed name is suffixed **\_01**, **\_02**, …
2. Pick a **Mode** preset (options it ignores disable).
3. Press **Full Rig**: joints, controls and skin in one go.

> **Step 1** to **Step 3** run the same operations one at a time; each one's tooltip says what to select.

> **Add End Constraints** pins the ends to anchor objects. **Remove Rig**, **Rename Rig** and **Rebind Skin** act on the rig the selection touches, from any session (Maya only for now).

> Every button is one undo step; hold <kbd>Esc</kbd> to cancel a batch.
<!-- /help:tube_rig -->

Opened from the Rigging menu (**Quick Rig ▸ Tube Rig**), in Maya and Blender.

## What sets it apart

- **It measures the tube.** The centerline is read from the mesh, or along the edges you select; a joint is laid per
  edge loop, and the controls are sized to the tube's own radius.
- **The rig knows itself.** What a build made is recorded on its group, so removing, renaming or re-skinning works on
  a rig built in any session, and a rebuild replaces the old one.

## How it behaves

| Mode | For |
| --- | --- |
| **Spline** | hoses and cables: spline IK with stretch, squash, twist, volume and auto-bend |
| **Anchor** | pistons and hydraulics: the tube spans two ends |
| **FK Chain** | tails and tentacles: one control parented to the next |

- **Full Rig and the three steps run the same code**, so stopping part-way to adjust costs nothing.
- **The rig rides what moves the mesh**: its group is made beside the mesh, under the same parent.

## Scripting

```python
import mayatk as mtk

rig = mtk.TubeRig("hose", rig_name="hose")
rig.build(strategy="spline", num_joints=-1)   # -1: a joint per edge loop
print(rig.bundle.controls)
```
