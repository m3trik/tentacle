# Substance Bridge

![The Substance Bridge panel: the script to run, its parameters, the Run in Painter button and the log](images/substance_bridge.png)

<!-- help:substance_bridge -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Run a Substance Painter script, built-in or your own, on the selection (exported first: FBX, or USD per **Format**) or on a project: the one in **Project**, else the one open in Painter.

1. Pick a script: **New Project**, **Update Mesh** (paint kept where UVs match), or a bake or export on a project.
2. Select the objects for a mesh script, set its rows (**Painter**: where it runs), and click **Run in Painter**.

> **Bake Source**: **Set From Selection** once; every New Project or Update Mesh then ships it as Painter's *Hipoly Mesh*.

> *Install in Painter* (Utilities) lets a Painter you open run a script when you click Run, each step an undo entry there.

> *Copy to My Scripts* (the dropdown's menu) copies a script to edit; its format is in the extapps repo's Substance Scripts guide (`docs/tools/substance_scripts.md`).
<!-- /help:substance_bridge -->

Opened from the Materials menu (**Substance Bridge**), in Maya and Blender.

## What sets it apart

- **Painter does the work while you watch from here.** A script runs inside Painter and its progress and result come
  back to this panel, so a bake or an export never needs a trip to its menus.
- **Send an update, keep the paint.** **Update Mesh** reloads the changed model into the project made from it, and
  the paint stays wherever the UVs still match.
- **Your own scripts run the same way.** **Copy to My Scripts** copies a built-in one to edit.

## How it behaves

| Script | What it does |
| --- | --- |
| **New Project** | makes a Painter project from the sent mesh, its mesh maps on its texture sets |
| **Update Mesh** | reloads the mesh into that project |
| **Bake Mesh Maps** | bakes each texture set's maps from the high poly |
| **Bake Lighting to Diffuse** | lays baked occlusion over Base Color as a Multiply layer |
| **Export Textures** | writes every texture set's maps through an export preset |

- **A Painter you opened is used only if you allow it**: **Install in Painter** puts the plugin there, and each step a
  script takes is an undo entry in Painter. Otherwise a Painter is launched.

## Scripting

```python
import mayatk as mtk

mtk.SubstanceBridge().send(template="new_project")   # the selection
```

## Links

- [Substance Scripts](https://github.com/m3trik/extapps/blob/main/docs/tools/substance_scripts.md), the same scripts
  without Maya or Blender, and the format of your own.
