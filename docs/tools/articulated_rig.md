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

## Reference

```python
import mayatk as mtk

plan = mtk.ArticulatedRig.analyze("LAMP")                       # the proposal the table shows
rig = mtk.ArticulatedRig.create(plan["links"], plan["joints"])  # with its end control
rig.set_limits("UPPER_ARM", "rz", -60, 95)                      # joints are named by their parts
rig.set_weight("LOWER_ARM", 0.3)                                # a lower give: a stiffer base
rig.pose_to("LAMP_HEAD", target=(20, 40, 10))                   # land a part on a point
rig.teardown()
```

- The engine: `mtk.ArticulatedRig` and `btk.ArticulatedRig` (`api.describe`, or `help()`); the model, the
  analysis and the plan they share: pythontk's `ArticulationModel`, `ArticulationAnalysis`, `ArticulationPlan`.
- The rig's structure, the `articulation` record the runtimes read, and how a grab is solved:
  [mayatk's Articulated Rig reference](https://github.com/m3trik/mayatk/blob/main/docs/articulated_rig.md).
- The runtimes: unitytk's `ArticulatedRig` component, and the
  [WebXR preview](https://github.com/m3trik/pythontk/blob/main/docs/webxr_preview.md)'s `articulated_rig` script.
