# Naming

![The Naming panel: find and rename fields, the case, suffix and strip tools, and the log of every change](images/naming.png)

<!-- help:naming -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Batch find, rename, and suffix scene objects or files. Each operation button has an option box (▸) for its parameters; the output panel at the bottom lists every change.

**Operations**

- **Find** selects by name pattern (wildcards or regex); **Rename** replaces the matched names.
- **Convert Case** and **Strip Chars** edit the names in place.
- **Suffix By Location** numbers objects along an axis or by distance; **Suffix By Type** appends `_GEO`, `_GRP`, … Scene only.

**Header menu**

- **Scope**: *Selection*, *Selection + Children*, *Scene*, *Directory* or *Files*, for every operation. **Base Names** holds back a file's map suffix and UDIM tile.
- **Dry Run** previews any operation in the output panel; **Apply** in the footer commits it.

> A scene operation is one undo step; a file rename is not undoable. In Blender a locator is an Empty.
<!-- /help:naming -->

Opened from the Scene menu (**Naming**), in Maya and Blender.

## What sets it apart

- **One naming convention.** **Suffix By Type** reads the same suffixes the other tools do, and its option box edits
  them.

## Scripting

```python
import mayatk as mtk

mtk.Naming.rename(["door_geo", "lid_geo"], to="*_MESH*", fltr="*_geo", dry_run=True)
mtk.Naming.suffix_by_type(["crate_01"])
```
