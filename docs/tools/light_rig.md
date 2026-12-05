# Light Rigs

![A rig applied over the room, its lamp turned up and flagged as edited, saved as a rig of its own with ＋, then swapped back](images/light_rig.gif)

<!-- help:light_rig -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Save the scene's lights as named rigs, swap between them, and restore any one exactly.

1. **＋** on the dropdown saves the lights under the rig group, with the plugs the rig overrides.
2. Pick a rig and press **Apply**: its lights replace the group's, in one undo.
3. **Swap Back** returns to the rig Apply replaced; press it again to toggle.

> A light outside the group is never deleted. An override takes over a driven plug (Swap Back reconnects it) and leaves a locked one alone; both are reported.
<!-- /help:light_rig -->

Opened from the Lighting menu (**Light Rigs**), in Maya and Blender.

## What sets it apart

- **A rig lands where it was, in any scene.** It keeps each light in UsdLux's terms, in meters and +Y up whatever
  the scene works in, its intensity through each host's measured factors, so a rig saved in a meter scene, or in
  the other host, lights a centimeter one exactly as it did.
- **It reaches what it does not own.** Office lights switched off, a material's emission dimmed: a rig's overrides
  win wherever it is applied, and Swap Back and undo put back what they took over.
- **The scene knows which rig it holds.** A private scene record, never a node attribute that would ride every FBX,
  names each group's rig and its fingerprint: the footer flags a rig edited since it went in, and Swap Back never
  rebuilds another scene's rig.
- **One library for every scene, host and tool.** The Look Match writes its rigs in the same payload, so a look
  matched by eye is a rig the scene can apply.

## Reference

```python
import mayatk as mtk

rig = mtk.LightRig(group="MOODY_LIGHTS")
rig.save("moody_v1", description="first pass")  # the scene's rig into the library
rig.apply("moody_v2")                            # its report says what was left alone
rig.swap_back()
```

- The engine: `mtk.LightRig` and `btk.LightRig`, each a binding of pythontk's `ptk.LightRig` (`api.describe`, or
  `help()`, for every call).
- The payload a rig is saved as: `ptk.LightRigPayload` (version 2), its fields declared in code and checked by
  `LightRigPayload.validate`; a version 1 rig upgrades as it is read.
- [Look Match](https://github.com/m3trik/pythontk/blob/main/docs/look_match.md), which writes rigs.
