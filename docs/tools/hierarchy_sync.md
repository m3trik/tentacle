# Hierarchy Sync

![The Hierarchy Sync panel: the reference's tree beside the scene's, and the Diff, Pull and Fix buttons](images/hierarchy_sync.png)

<!-- help:hierarchy_sync -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Compare the scene's hierarchy against a reference file, then bring in what is missing or repair what drifted.

1. Click the **folder icon** in the source tree header to browse for a reference scene (.ma / .mb / .fbx / .blend).
2. Press **Diff** to compare the current scene against the reference. Differences are highlighted in both trees and logged below.
3. Select objects in the reference tree and press **Pull** to bring them in at their reference hierarchy position.
4. Press **Fix** to repair: stub missing objects, quarantine extras, fix reparented and renamed objects.

**Header menu**

- **Dry Run**: preview changes without modifying the scene.
- **Log Level**: control verbosity of the output panel.
- **Hide Ignored**: hide ignored items from the trees instead of dimming them.

> **Right-click** either tree for more: refresh, show differences, ignore items, select, rename or delete objects.
<!-- /help:hierarchy_sync -->

Opened from the Scene menu (**Hierarchy Sync**), in Maya and Blender.

## What sets it apart

- **A rename is not a loss.** Objects are matched by similar names as well as exact ones, so a renamed part is
  reported as renamed, and **Fix** renames it back, rather than one missing and one extra.
- **Repair without importing.** **Fix** rebuilds the reference's structure from empty groups, moves what drifted to
  its place, and sets extras aside in a group instead of deleting them.

## How it behaves

- **The reference is only visiting**: Maya imports it into a temporary namespace and Blender links it, until you
  release it.
- **Animated objects can be left alone** by a repair (**Skip Animated**).
- **Dry Run** (header) lists what a pull or a fix would do and changes nothing.
- **Either tree's items can be ignored**, and the difference count leaves them out.

## Scripting

```python
import mayatk as mtk

session = mtk.HierarchySyncSession()
session.analyze("D:/project/scenes/master.ma")
print(session.diff_result)
```
