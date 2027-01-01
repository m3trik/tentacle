# Blendshape Animator

![The Blendshape Animator panel: the morph's setup, the list of its tweens, and the diagnostics and export groups](images/blendshape_animator.png)

<!-- help:blendshape_animator -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Build a morph between two meshes, add in-between (tween) shapes for custom curve control, edit them, and apply the edits back to the morph (Maya: a blendShape node; Blender: a shape key).

**Setup**

- Select two meshes. Maya: the **source** first, the **target** second; Blender: the contributing shape, then the receiving mesh last (active).
- Click **Create Setup**. The option box (▸) offers *Load From Existing* for resuming an in-progress setup.

**Edit**

- Add tweens by **weight** (count or comma-separated values) or by **frame**.
- Click rows in the tween list to select; right-click for per-tween actions (re-apply, delete, etc.): supports multi-select.

**Apply & export**

- **Apply All Edits**: bulk-apply every queued edit back to the morph.
- **Diagnostics**: flag topology mismatches and recover lost keys.
- **Export**: finalize the scene for baking / FBX.
<!-- /help:blendshape_animator -->

Opened from the Animation menu (**Blendshape Animator**), in Maya and Blender.

## What sets it apart

- **Shape the middle, not just the ends.** A tween is an ordinary mesh, added at a weight or at a frame; sculpt it,
  and **Apply All Edits** writes it back as the morph's in-between.
- **In-betweens in Blender.** Shape keys have none of their own, so the tool rebuilds Maya's interpolation there with
  driven corrective keys.

## How it behaves

- **The panel follows the selection**: select a mesh that carries a setup and it loads.
- **The list shows each tween's topology** against the base mesh. **Diagnose Topology** reports the mismatches, and
  **Cleanup** applies the good tweens and names the rest. It deletes those only with **Delete mismatched** on.
- **Finalize for Export** applies the edits, removes the tween meshes whose shape is in the morph and the history, and
  hides the target.
- **A sculpt the morph does not have stays in the scene, in view, and the panel names it.** That is a tween or a target
  with vertices added or cut, as a morph only moves the vertices the base has. In Blender it is also a target sculpted
  since **Create Setup**, one whose shape key you muted or cut the range of, and every tween while the base is in Edit
  Mode or its mesh is a library's. (Maya reads a tween as you sculpt it, so there the moves of its first vertices show;
  what was added is on that mesh alone.) The log says which morph has the shape of such a target, or that the mesh is
  the only copy.
- **A tween whose morph is a guess is applied, and its mesh kept.** Blender files of an older version say less about
  which morph a tween is of. Where the base has several, the key was renamed or cannot have made it, or you sculpted
  nearly every vertex the key moves, it goes by its name or to the one key it can be. In any file, so does a tween
  whose key's name is on another key by now, and one whose key and mesh you both sculpted nearly all over since.
  **Finalize** hides the mesh and does not delete it. Where that morph has another shape at the weight, the tween is
  not applied. The log names each on load, and how to settle it. Morphs of one shape are told apart by name.
- **A target stays with its key in Blender, whatever the key is called.** Where you gave a key's name to another key and
  sculpted since, nothing may say which key a target is of: **Finalize** names that mesh and leaves it in view. One you
  delete is still in the file till the base is loaded again.
- **A copy of a shape key is yours.** One that Blender's **Duplicate Shape Key** made of an in-between is neither
  played nor deleted, and a driver of your own on it stays. With the in-between's own driver pasted on, it would play
  twice: **Apply** takes the key out and keeps its shape as a mesh, as below, unless one of the two is muted or has a
  vertex group. A key that has an in-between's name and no driver, beside others that have one, is left as it is too:
  the log says how to have the morph play it.
- **Apply gives the in-betweens their drivers back**, with a tween there or none, and so does **Finalize**. A Blender file
  that came through FBX, glTF or USD has lost them, which the panel says as it loads. A driver of your own on the only
  key at a weight, or a muted one, stays till you apply a tween to that morph, which puts the tool's there. The log
  names each. From a `.glb` with its animation the in-betweens come back with keys of their own: the log names them, and
  once you clear those keys **Apply** drives them too.
- **No finished sculpt is written over unsaid.** Where a Blender file of an older version does not say that the shape a
  tween replaces was its own, that shape is kept as a mesh named `<key>_before`, on no object. The panel says how many,
  the log which. No export has them but one to `.blend`, which holds the whole file. To see one, choose it as the mesh
  of a copy of the base; delete it in the Outliner's **Blender File** view.
- **Delete Tween Mesh**, on a row's right-click menu, asks first where the morph does not have the tween's shape, or is
  a guess.
- **Two tweens at one weight**: the one made last counts. **Finalize** leaves both, for you to choose.
- **A new tween has this morph's shape alone**: another morph of the base that is on is left out of it.
- **Recover Animation** keys the range that the tweens made at frames remember, and says when it can only estimate it.
- **What moves the morph is never keyed over.** Where a driver, a driven key, animation layers or an NLA strip does, or
  the weight is locked or muted in Maya, **Create Setup** and **Recover Animation** name it and change nothing.

## Scripting

```python
import mayatk as mtk

animator = mtk.BlendshapeAnimator()
animator.create("door_closed", "door_open", start_frame=1, end_frame=60, name="swing")
animator.edit_weight_based(count=3)   # three tweens, to sculpt
animator.edit_apply_tweens()
animator.finalize_for_export()
```
