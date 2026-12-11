# Reference Manager

![The Reference Manager: the workspace's scene files in a list, with their reference and open icons](images/reference_manager.png)

<!-- help:reference_manager -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

A workspace scene-file manager: browse a project's scene files, open / save / rename / delete them, and reference them into the current scene (Blender: linked libraries).

1. Set a **Root Directory** (▸: browse, recent, new workspace) and pick a **Workspace**.
2. In a row, the **reference** icon references or un-references it (selecting rows does too), **open** opens it, **display** cycles Normal → Reference → Template.
3. Double-click a name to rename it, a **Notes** cell to annotate; right-click for every action.

> **Save To Workspace** saves the scene there by the header's **Naming** (hover it for the path); **Un-Reference All** clears every reference.

> **Include Types** (header) lists ma, mb, fbx, usd and blend: another host's file references through a cached conversion, or right-click **Unlink and Import** for a local copy.

> A workspace is a workspace.mel project that Maya and Blender both read.
<!-- /help:reference_manager -->

Opened from the Scene menu (**Reference Manager**), in Maya and Blender.

## What sets it apart

- **Reference across apps.** A .blend shows up in Maya's list, and a .ma in Blender's, beside .fbx and .usd: the file
  is converted once, kept in the project, and followed when its source changes.
- **The whole project in one list.** Open, save, rename, annotate, reference and delete scene files from the panel,
  with no file dialogs.

## How it behaves

- **A workspace** is a folder with a `workspace.mel`, the project format Maya uses and Blender reads here too.
- **The filter** takes wildcards, and can read the name, the suffix or the folder structure.
- **Save To Workspace** names the file by the header's **Naming** rule.
- **Unlink and Import** makes a reference local; **Convert to Assembly** is Maya's alone.

## Scripting

```python
import mayatk as mtk

manager = mtk.ReferenceManager()
manager.add_reference("props", "D:/project/scenes/props.ma")
```

## Links

- [Workspaces](workspaces.md), to browse and set the project itself.
