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

## How it behaves

- **A rig is the lights under one group**, plus the plugs it overrides on nodes it does not own. Apply replaces the
  group's lights and sets the overrides in one undo; the group keeps its parent, so a rig under a group the exporter
  skips stays skipped.
- **Nothing outside the group is deleted.** An override on a driven plug breaks the connection and says so, and Swap
  Back and undo reconnect it; a locked plug is left alone and reported.
- **A fixture lights the room one way**: its emission only seen (glow), its emission lighting the room (emissive) or
  its lamps (lamp), never two at once, which would light the room twice.
- **What a rig cannot carry is named.** A light it cannot state is not saved, a light's filters (an `aiGobo`) are not
  carried, and a light only the other host builds is named in Apply's report and left out.
- **One library**, in the user's config folder under `light_rigs`, which every scene, both hosts and the Look Match
  share. A locked rig cannot be saved over, renamed or deleted.
- **An older rig is upgraded as it is read**: the upgrade's notice leads Apply's report, and the file is rewritten when
  the rig is saved. A rig from a newer version is refused.

## Scripting

```python
import mayatk as mtk

rig = mtk.LightRig(group="MOODY_LIGHTS")
rig.save("moody_v1", description="first pass")  # the group's lights into the library
report = rig.apply("moody_v2")                   # report["skipped"]: what it left alone
rig.compare("moody_v1")                          # what applying it would change, a line each
rig.swap_back()
```

The engine is pythontk's `ptk.LightRig`, bound as `mtk.LightRig` and `btk.LightRig`: `api.describe` gives every call.
A saved rig's keys: `ptk.LightRigPayload.to_markdown()`.

## Links

- [Look Match](https://github.com/m3trik/extapps/blob/main/docs/tools/look_match.md), which saves a look matched by
  eye as a rig.
