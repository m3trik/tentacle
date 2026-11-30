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

## Reference

```python
import mayatk as mtk

mtk.EmissiveGroups.add_group("STATUS", ["OK_LED"])  # faces or meshes; the selection when none
mtk.EmissiveGroups.set_state("STATUS", "green")
mtk.EmissiveGroups.key_weight("STATUS", 0.5)         # every copy, at the current frame
```

- The engine: `mtk.EmissiveGroups` and `btk.EmissiveGroups`, over pythontk's host-free `ptk.EmissiveGroupsModel`
  (`api.describe`, or `help()`, for every call).
- The model, the scene data and the delivery a group rides in:
  [the emissive groups reference](https://github.com/m3trik/mayatk/blob/main/docs/emissive_groups.md).
