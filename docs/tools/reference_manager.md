# Reference Manager

![The Reference Manager: the workspace's scene files in a list, with their reference and open icons](images/reference_manager.png)

<!-- help:reference_manager -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

A workspace scene-file manager: browse a project's scene files, open / save / rename / delete them, and reference them into the current scene (Blender: linked libraries).

1. Set a **Root Directory** (▸: browse, recent, new workspace) and pick a **Workspace**.
2. In a row, the **reference** icon references or un-references it (selecting rows does too), **open** opens it, **display** cycles Normal → Reference → Template.
3. Double-click a name or note to edit; right-click rows for actions, the header for columns.

> The footer's icons convert, unlink or remove every reference, and **Save To Workspace** by the header's **Naming**. Its text warns in color when another workspace is listed.

> **Include Types** (header) lists ma, mb, fbx, usd and blend: another host's file references through a cached conversion, or right-click **Unlink and Import** for a local copy.

> A workspace is a workspace.mel project that Maya and Blender both read.
<!-- /help:reference_manager -->

Opened from the Scene menu (**Reference Manager**), in Maya and Blender.

## What sets it apart

- **Reference across apps.** A .blend shows up in Maya's list, and a .ma in Blender's, beside .fbx and .usd: the file
  is converted once, kept in the project, and followed when its source changes.

## How it behaves

- **The filter** takes wildcards, and can read the name, the suffix or the folder structure.
- **The Naming fields filter the list** (header menu): the buttons in the suffix field list only the files that end
  with it and hide it in their names; the folder structure's lists only the files whose folder matches. They hold for
  every row, another app's file too, so one Naming setup lists the same files in Maya and Blender. Maya's autosaves and numbered saves and the conversions a project keeps are never listed.
- **Right-click the table's header** to show, hide or reorder its columns; the layout is remembered. Notes starts
  hidden, and the filter still reads it unless its option box is set to *Filter: Files*.
- **A `.blend` can be converted on another computer**: pick it as **Run on** in the
  [DCC Bridge](dcc_bridge.md#use-another-computer)'s header menu, in Maya.
- **The footer names the session's workspace**, in the warning color while the files listed are another's. Hover it
  for both folders; the home button beside Workspaces sets the session's to the one listed.
- **The header menu's presets** keep all of it: the Naming fields, their buttons, Hide Extension and Include Types.

## Scripting

```python
import mayatk as mtk

manager = mtk.ReferenceManager()
manager.add_reference("props", "D:/project/scenes/props.ma")
```

## Links

- [Workspaces](workspaces.md), to browse and set the project itself.
