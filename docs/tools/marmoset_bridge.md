# Marmoset Bridge

![The Marmoset Bridge panel: the template, its bake settings, the Send to Marmoset button and the log](images/marmoset_bridge.png)

<!-- help:marmoset_bridge -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Send the selected objects to Marmoset Toolbag. The selection is exported (FBX, or USD per **Format**) with a *MatManifest* JSON sidecar; Toolbag runs the rendered template with your parameter values substituted in.

1. Select the mesh objects and pick a **Template + Mode**; set its rows (a blank **Output Dir** sends to a temp folder).
2. Click **Send to Marmoset**: **send\_to** opens Toolbag; **roundtrip** runs it hidden and links the maps it wrote in the log (**hold Esc** to cancel).

> **Bake**: set the source once with the **Bake Source** row's **Set From Selection** (saved in the scene), then select the targets and Send.

> A bake roundtrip with **Assign Material** on wires the maps into one material per texture set on the targets, replaced on a re-bake.

> Drop a template into the templates folder (`__KEY__` tokens for its rows), then **Refresh Templates** on the dropdown's menu.
<!-- /help:marmoset_bridge -->

Opened from the Materials menu (**Marmoset Bridge**), in Maya and Blender.

## What sets it apart

- **A bake that comes home.** In **round_trip**, Toolbag runs hidden, bakes the maps and closes, and **Assign
  Material** wires them onto your meshes, one material per texture set.
- **High and low poly by selection.** The bake source is a set saved in the scene, so no mesh has to be renamed to
  pair up.

## How it behaves

| Template | What it does |
| --- | --- |
| **bake** | geometry maps (normal, occlusion, curvature) and surface maps (albedo, roughness, metalness, emissive) |
| **lookdev** | opens the model in Toolbag under a chosen sky, framed |
| **import** | opens the model with its materials rebuilt |

- **Materials cross with the model**: the export carries a list of each material's textures, and Toolbag rebuilds
  them from it.
- **Hold <kbd>Esc</kbd>** to cancel a round trip.

## Scripting

```python
import mayatk as mtk

mtk.MarmosetBridge().send(template="bake", mode="round_trip")   # the selection
```

## Links

- [Marmoset Scripts](https://github.com/m3trik/extapps/blob/main/docs/tools/marmoset_scripts.md), the same templates on
  files, without Maya or Blender.
