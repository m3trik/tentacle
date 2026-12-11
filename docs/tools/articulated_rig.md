# Articulated Rig

![A desk lamp analyzed into its joints, rigged, posed by its end control, then put back at rest](images/articulated_rig.gif)

<!-- help:articulated_rig -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Rig a prop of rigid parts on hinges, swivels, balls and slides (a desk lamp, a magnifier arm, a boom) as a skeleton that ships: Unity and the WebXR preview pose it, and a hand can grab it there.

**Build**

- Select the prop's group (or its parts, root first, with **Selection Order**).
- **Analyze Selection**: one joint per moving part, and why.
- Correct a row's **Type**, **Limits** or **Give**, then **Build Rig**.

**Pose**

- Move the red **end control**: the stand follows. Rotate it to turn a ball-mounted head.
- **Switch IK / FK** hands the pose to the FK controls, or back, without a jump.
- **Grab Tool**: drag any part in the viewport.

> **Give** is how readily a joint moves when the arm is pulled; Unity and the WebXR grab read the same numbers.

> Every build and edit is one undo step; an edit carries the animation across.
<!-- /help:articulated_rig -->

Opened from the Rigging menu's **Quick Rig** list (**Articulated Rig**), in Maya and Blender.

## What sets it apart

- **The joints come from the geometry.** The analysis reads where the parts touch and how: a tube running inside
  another is a slide (its travel is their overlap), a stub turning in a housing a swivel, a knob standing off the
  arm's plane a hinge, a small sphere where two parts meet a ball. The **Why** column says which it found.
  Authored pivots are not read: on real props they are often left at a bounding box's middle.
- **One set of numbers everywhere.** Each control sits in its joint's rest frame, so its value is the joint's
  angle (or a slide's offset) with no conversion. What an animator keys is what Unity and the WebXR preview
  play, and what a hand that grabs the prop there writes, solved by one model that every port is tested
  against the same cases.
- **The end control needs nothing installed.** In Maya its solve is an expression written for the rig, so a
  scene plays and moves on its end control in any Maya, with no plug-in to load. In Blender, blendertk solves it
  and bakes it into the file at every save: a file opened without blendertk plays its IK, but moving the end
  control there moves nothing.
- **Edits keep the animation.** Retyping a joint, **Split Off Selected**, **Fold Into Parent** and **Adjust
  Pivots** each rebuild the rig in one undo step with its keys carried across; **Remove Rig** hands every part
  back exactly as it was.

## How it behaves

- **The end control sits on the end part** (the end of the longest chain), one per rig. Translate it and the chain
  follows; rotate it to turn a ball-mounted end (a hinged end has no turn of its own). **IK Blend** sets how much
  the solve adds over FK; with **Follow Rotation** off, a ball-mounted end keeps its own FK turn.
- **FK is the base layer.** With IK on, the FK controls seed the solve, so turning one reshapes the arm under the
  pinned end (the elbow up or down); with IK off they pose the joints directly.
- **Limits are never left.** A target out of reach leaves the end part as near as the limits allow. Rotations start
  unbounded (geometry cannot say how far a knob lets an arm fold): pose a joint where it stops and press
  **Set Limits From Pose**.
- **A part something already drives** (keys, a constraint) is refused at the build.
- **Edits**: a joint from **Split Off Selected** starts at 0, so every key holds, and joins the end control's solve
  at give 0. **Fold Into Parent** drops that joint's own curves, with a warning. A retyped joint keeps the curves
  on the channels both types share. Limits and give change in place, with no rebuild.
- **What ships**: the skeleton and its parts, as node animation any engine plays. The Scene Exporter's
  **Exclude ▸ Rig Helpers** drops the controls, and every FBX export carries the `articulation` record; a GLB
  converted from it carries the record too.
- **The runtimes read the record.** The WebXR preview turns its grab on by itself for a GLB that carries it (the
  mouse, a controller's grip, a hand's pinch). In Unity, the import adds unitytk's `ArticulatedRig` and
  `ArticulatedJoint`, with a grab API, a mouse grab and an XR Interaction Toolkit adapter when that package is
  installed.

## Scripting

```python
import mayatk as mtk

plan = mtk.ArticulatedRig.analyze("LAMP")                       # the proposal the table shows
rig = mtk.ArticulatedRig.create(plan["links"], plan["joints"])  # with its end control
rig.set_limits("UPPER_ARM", "rz", -60, 95)                      # joints are named by their parts
rig.set_weight("LOWER_ARM", 0.3)                                # a lower give: a stiffer base
rig.pose_to("LAMP_HEAD", target=(20, 40, 10))                   # land a part on a point
rig.teardown()
```

The engine is `mtk.ArticulatedRig` and `btk.ArticulatedRig`; the model, the analysis and the plan they share are
pythontk's `ArticulationModel`, `ArticulationAnalysis` and `ArticulationPlan`. `api.describe` gives every call.

## Links

- [The `articulation` record](https://github.com/m3trik/pythontk/blob/main/docs/reference/formats/deliverable_format.md#articulation),
  key by key, as the runtimes read it.
- [Scene Exporter](scene_exporter.md), which ships the rig.
- [WebXR Preview](https://github.com/m3trik/extapps/blob/main/docs/tools/webxr_preview.md), which poses it and lets a
  hand grab it.
