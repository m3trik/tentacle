# Wheel Rig

![The Wheel Rig panel: the rig's name, the wheel height, the axis pairing, and the Rig Rotation button](images/wheel_rig.png)

<!-- help:wheel_rig -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Drive wheel rotation from a control's linear movement. Wheel diameter (Wheel Height) and travel axis determine the rotation speed.

1. Select one or more **wheel** objects, then <kbd>Shift</kbd>-select the **driver** last (in Blender, the active object).
2. Pick the **Axis** (*Move Z → Rotate X*: forward Z travel pitches on X) and the **Wheel Height** (its option box measures the selected wheel).
3. Click **Rig Rotation**.

> **Local** reads the driver's own translate; **World Space** (header menu) its world position, so a parent's movement counts.

> The driver gets *wheelHeight*, *enableRotation* and *spinDirection* to animate.

> Re-running on a driver updates its rig in place; each run is one undo step.
<!-- /help:wheel_rig -->

Opened from the Rigging menu (**Quick Rig ▸ Wheel Rig**), in Maya and Blender.

## What sets it apart

- **Run it again to change it.** The driver remembers its rig, so a second run updates the rig in place instead of
  stacking another on top.
- **Animatable on the driver.** Rotation can be switched off, reversed or resized by a key on the driver itself.

## How it behaves

- **Get Wheel Size** (the Wheel Height option box) measures the selected wheel across the axes it turns in.
- **World Space** reads the driver's world position, for a vehicle moved by a parent; **Local** reads its own
  translate.

## Scripting

```python
import mayatk as mtk

rig = mtk.WheelRig("CAR_CTRL", ["wheel_FL", "wheel_FR", "wheel_BL", "wheel_BR"])
rig.rig_rotation(movement_axis="translateZ", wheel_height=64.0)
```
