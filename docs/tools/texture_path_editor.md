# Texture Path Editor

![The Texture Path Editor: every texture in the scene with its material and path, one per row](images/texture_path_editor.png)

<!-- help:texture_path_editor -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Inspect and fix texture paths: every texture in the scene in one table, its path editable in place. Path commands act on the selected rows, else on every texture.

1. Pick out the problem rows: **Select Broken Paths** and **Select Absolute Paths** (header menu).
2. Fix them from the header menu: **Resolve Missing Textures**, **Set Directory…** and **Normalize Paths** (choices in each one's option box ▸); **Collect Textures…** opens its own panel.
3. Or right-click a row: browse for its file, rename the file on disk, Select File Node, Show in Hypershade.

> Editing only a path's file name renames the file too, inside the project.

> A copy or move never overwrites a different file of the same name; Move removes an original only once its copy matches byte for byte.

> Right-click a column header for more columns.

> Blender: Normalize Paths and copying into the project need the .blend saved.
<!-- /help:texture_path_editor -->

Opened from the Materials menu (**Texture Path Editor**), in Maya and Blender.

## What sets it apart

- **It finds what moved.** **Resolve Missing Textures** looks for each lost file by its exact name, then by another
  extension, then by its map type and base name, safest first; you choose how far it may go.
- **Files and names change together.** Renaming a path's file name renames the file on disk, and **Keep Names In
  Sync** takes the node and the material with it.
- **It knows the lightmaps.** A baked lightmap the scene depends on is listed beside the textures.

## How it behaves

- **A missing file's path is red**; a path too long for the system is amber.
- **Nothing is lost in a move**: an original is removed only once its copy matches byte for byte, and a different
  file of the same name is never overwritten.
- **Collect Textures…** gathers every texture into one folder and repoints the scene, after a **Dry Run** if you like.

## Scripting

```python
import mayatk as mtk

editor = mtk.TexturePathEditor()
nodes = editor.file_nodes()
editor.normalize_paths(nodes)        # relative to the project
print(editor.unresolved_file_nodes(nodes))
```
