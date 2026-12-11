# Blendshape Animator

![The Blendshape Animator panel: the morph's setup, the list of its tweens, and the diagnostics and export groups](images/blendshape_animator.png)

<!-- help:blendshape_animator -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Build a morph between two meshes, add in-between (tween) shapes for custom curve control, edit them, and apply the edits back to the morph (Maya: a blendShape node; Blender: a shape key).

**Setup**

- Select two meshes — Maya: the **source** first, the **target** second; Blender: the contributing shape, then the receiving mesh last (active).
- Click **Create Setup**. The option box (▸) offers *Load From Existing* for resuming an in-progress setup.

**Edit**

- Add tweens by **weight** (count or comma-separated values) or by **frame**.
- Click rows in the tween list to select; right-click for per-tween actions (re-apply, delete, etc.) — supports multi-select.

**Apply & export**

- **Apply All Edits** — bulk-apply every queued edit back to the morph.
- **Diagnostics** — flag topology mismatches and recover lost keys.
- **Export** — finalize the scene for baking / FBX.
<!-- /help:blendshape_animator -->

Opened from the Scene menu (**Blendshape Animator**), in Maya and Blender.

## What sets it apart

- **Shape the middle, not just the ends.** A tween is an ordinary mesh, added at a weight or at a frame; sculpt it,
  and **Apply All Edits** writes it back as the morph's in-between.
- **In-betweens in Blender.** Shape keys have none of their own, so the tool rebuilds Maya's interpolation there with
  driven corrective keys.

## How it behaves

- **The panel follows the selection**: select a mesh that carries a setup and it loads.
- **The list shows each tween's topology** against the base mesh. **Diagnose Topology** reports the mismatches, and
  **Cleanup** applies the good tweens and deletes the rest.
- **Finalize for Export** applies the edits, removes the tween meshes and history, and hides the target.

## Scripting

```python
import mayatk as mtk

animator = mtk.BlendshapeAnimator()
animator.create("door_closed", "door_open", start_frame=1, end_frame=60, name="swing")
animator.edit_weight_based(count=3)   # three tweens, to sculpt
animator.edit_apply_tweens()
animator.finalize_for_export()
```
