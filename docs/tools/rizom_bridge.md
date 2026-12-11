# RizomUV Bridge

![The RizomUV Bridge panel: the preset, its parameters, the Process Selected button and the log](images/rizom_bridge.png)

<!-- help:rizom_bridge -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Round-trip the selected meshes through RizomUV with a Lua preset, or send them one way to keep working there.

1. Select the meshes (for **pack** and **pack\_into\_existing**, faces or UVs in Maya, Edit Mode faces in Blender: only the shells they touch move).
2. Pick a **Lua preset**, set its rows, and click **Process Selected**.

**Presets**

- **pack**, **unwrap\_\***, **optimize**: a round trip. RizomUV runs hidden on copies and the UVs come back onto the originals (unwrap\_hybrid needs RizomUV 2022+).
- **send**: one way. RizomUV opens on the export; save there.
- **pack\_into\_existing**: packs the shells into the free space of the layout their material shares.

> **Hold Esc** cancels a round trip; **Show App Window** shows a dialog it stops on.

> Drop a `.lua` into the scripts folder (`__KEY__` tokens for its rows), then **Refresh Scripts** in the header menu. RizomUV is found on PATH or under `Program Files\Rizom Lab`.
<!-- /help:rizom_bridge -->

Opened from the UV menu (**RizomUV Bridge**), in Maya and Blender.

## What sets it apart

- **RizomUV without opening it.** A preset runs it hidden on copies of your meshes and brings only the UVs back, so
  the originals keep their names, materials and history.
- **Only what your version can do.** A preset or a setting the installed RizomUV lacks is not offered.

## How it behaves

| Preset | What it does |
| --- | --- |
| **pack** | packs the layout as it stands |
| **optimize** | relaxes the shells you have, then packs |
| **unwrap_hard**, **unwrap_organic**, **unwrap_hybrid** | cut new seams, for hard surfaces, organic shapes or both |
| **pack_into_existing** | fits the shells into the free space of their material's layout |
| **send** | opens the meshes in RizomUV to work there |

- **Select faces or UVs** for the two packs and only the shells they touch move.

## Scripting

```python
import mayatk as mtk

mtk.RizomUVBridge().run_preset(["crate"], "pack")
```

## Links

- [Shell Xform](shell_xform.md), for moving shells by hand.
