# Shader Templates

![The Shader Templates panel: the template to rebuild, and the Load Texture Maps, Save Template and Create Network buttons](images/shader_templates.png)

<!-- help:shader_templates -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Save and restore shader networks as reusable templates. Your templates live in your user settings folder (Maya also ships a few, read-only).

1. Select a material (Blender: an object carrying one) to capture its network.
2. Press **Save Template** and name it.
3. To restore, pick a template from the combo, optionally **Load Texture Maps** to rebind by map type, and press **Create Network** (Blender assigns the new material to the selected meshes).

**Combo menu**

- **Rename** / **Delete** a template of yours; a shipped one is read-only.
- **Open Template File** in the default editor.

**Header menu**

- **Open Templates Directory**: reveal your templates folder in the file manager.
- **Graph Material**: open the most recently restored material in the shader editor (Maya: the Hypershade; Blender: the Shader Editor).
<!-- /help:shader_templates -->

Opened from the Materials menu (**Shader Templates**), in Maya and Blender.

## What sets it apart

- **A template is a network, not a file copy.** Load a new set of texture maps and the rebuilt network takes them by
  map type, so one saved material serves every asset.
- **Yours survive an update.** Templates you save live in your user settings, apart from the installed package.

## How it behaves

- **Maya ships six**: PBR Metallic Roughness, Unity URP Lit, Unity HDRP Lit, Unreal Engine ORM, Godot and glTF 2.0.
  They are read-only.
- **Save Template** captures the selected material with everything feeding it.
- **A shader's plug-in is loaded** when the template needs one Maya has not loaded.

## Scripting

```python
import mayatk as mtk

mtk.ShaderTemplates.save_template(["crate_MAT"], "D:/templates/crate.yaml")
mtk.ShaderTemplates.restore_template("D:/templates/crate.yaml", texture_paths=["D:/tex/box_BaseColor.png"])
```

## Links

- [Game Shader](game_shader.md), which builds a material from texture files with no template.
