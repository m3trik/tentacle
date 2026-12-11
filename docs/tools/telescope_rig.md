# Telescope Rig

![The Telescope Rig panel: the aim axis, the collapsed distance, and the build and remove buttons](images/telescope_rig.png)

<!-- help:telescope_rig -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Build a telescoping segment rig: nested segments extend and retract between a base and an end handle, driven by the distance between them.

1. Select the segments (at least 2) and, if you want to place them, your own base and end handles.
2. Set **Aim Axis** to the segments' long axis; leave **Collapsed Dist** on *Auto*, or enter the base-to-end distance at which they are fully retracted.
3. Press **Build Telescope Rig** (its tooltip gives each host's selection order).

> Two segments build a sliding strut: the halves ride their handles and never stretch.

> **Remove Telescope Rig** tears down the selection's rig (or the last one built), with any handles it created. A build and a removal are one undo step each.
<!-- /help:telescope_rig -->

Opened from the Rigging menu (**Quick Rig ▸ Telescope Rig**), in Maya and Blender.

## What sets it apart

- **Any number of segments, no dependency cycle.** Each segment is placed between the two handles directly, never off
  its neighbor, so the stack spreads evenly at any length.
- **It checks before it builds.** A locked or already driven channel is reported first, so a build never stops
  half-made.

## How it behaves

- **The inner segments stretch to bridge the gaps** as the rig extends; the two ends ride their handles.
- **A handle you leave out is made for you**, at the outer end of the chain, and removed with the rig.
- **The rig is recorded in the scene**, so it can be removed in a later session.

## Scripting

```python
import mayatk as mtk

rig = mtk.TelescopeRig()
rig.setup_telescope_rig("base_loc", "end_loc", ["seg_1", "seg_2", "seg_3"], aim_axis="y")
```
