# Emissive Groups

![Two status lights' states keyed at frame 1 and frame 40, played through the switch, then a weight scrubbed](images/emissive_groups.gif)

<!-- help:emissive_groups -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Group faces into regions whose glow plays on its own, keyed like any channel and carried into the engine.

1. Select faces or meshes, name the group, press **Add**.
2. Set a group's **Weight** (0 off, 1 its material's own glow), or an indicator's **State** (off, green, blue, amber, red).
3. Key it from the table's menu (**Key Weights @ Current Frame** or **Key States @ Current Frame**); a keyed group's edits key themselves.

> Each group's faces wear a copy of their material, so the viewport shows what the engine plays; press **Sync** after changing a base material.
<!-- /help:emissive_groups -->

Opened from **Materials ▸ Tools ▸ Materials (scene) ▸ Emissive Groups**, in Maya and Blender.

## What sets it apart

- **The viewport shows what ships.** A group is materials, made at the source: its faces wear a copy of their
  material whose emission the group's weight keys, so the scene, the FBX and the GLB play one glow, with no
  viewport-only trick for an export to drop.
- **A state switches; it never fades.** An indicator's state (off, green, blue, amber, red) is a named tint and
  weight, keyed stepped, and a game engine switches it by name.
- **Every reader plays it.** In the GLB a keyed copy is its material's `emissiveFactor` animated
  (`KHR_animation_pointer`), so the WebXR viewer and any glTF reader play it as a plain material's emission.
- **Copies stay in step with their base.** A copy shares its base's maps; **Sync**, and every export, compares
  each copy with its base and says which have drifted.

## How it behaves

- **One copy per material and group**, named `<base>_<group>`. A face is in one group, since it wears one material:
  adding it to another moves it, and a copy no face wears any more is deleted. A region is whole faces; cut a face at
  the source to split it.
- **A copy's glow is its base's times the weight**: the emission of a Standard Surface, OpenPBR, StingrayPBS or
  Principled BSDF, or a Lambert's incandescence. A base that cannot glow is refused by name before anything changes: no
  emission at all, a mapped incandescence, a driven strength, an unlit shader.
- **A tint multiplies the emission color** (white: none), so the glow is color × tint × weight × strength. A mapped
  or partly black color cannot be tinted; such a group's states are only off and on.
- **A keyed group belongs to its keys**: a weight set by hand leaves a keyed copy alone, and a copy that joins a
  keyed group plays its curve.
- **A copy changes only when you Sync.** Every export checks the copies against their bases, names those out of step
  and ships them as they stand. A copy whose base is gone is reported and kept.
- **One undo per operation.** A scene made by the old mask-based tool converts in one action from the header menu
  (**Convert Old Groups**); a group that used a mask texture is named with its fix, never guessed.

## Scripting

```python
import mayatk as mtk

mtk.EmissiveGroups.add_group("STATUS", {"OK_LED": []})  # each mesh's faces, all when []; the selection when none
mtk.EmissiveGroups.set_state("STATUS", "green")
mtk.EmissiveGroups.key_weight("STATUS", 0.5)  # every copy, at the current frame
```

The engine is `mtk.EmissiveGroups` and `btk.EmissiveGroups`, over pythontk's host-free `ptk.EmissiveGroupsModel`,
whose docstring holds the scene data and the delivery a group rides in: `api.describe` gives every call.

## Links

- [Scene Exporter](scene_exporter.md), whose every export checks the copies.
