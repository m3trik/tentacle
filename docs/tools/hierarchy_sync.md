# Hierarchy Sync

![The Hierarchy Sync panel: the reference's tree beside the scene's, and the Diff, Pull and Fix buttons](images/hierarchy_sync.png)

<!-- help:hierarchy_sync -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Compare the scene's hierarchy against a reference file, then bring in what is missing or repair what drifted.

1. Click the **folder icon** in the source tree header to browse for a reference scene (.ma / .mb / .fbx / .blend).
2. Press **Diff** to compare the current scene against the reference, which stays out of it. Differences are highlighted in both trees and logged below.
3. Select objects in the reference tree and press **Pull** to bring them in at their reference hierarchy position, with the materials and animation they use.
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

- **The reference stays out of your scene.** In Maya a **Diff** only reads the file, whatever its format: the scene and
  its undo history stay as they are. Blender links the file until you release it. No save and no export has any of it.
- **A `.ma` or a `.blend` is read directly in Maya.** A `.mb`, an `.fbx` or a `.ma` that references other files is read
  by a second Maya with no window. That takes about a minute, once for each saved version of the file; hold **Esc** to
  cancel. References are read as they were last saved. What needs a plug-in that is not loaded is left out, and the log
  names it. That Maya needs a license as yours does; if it cannot start, the log says so: save the reference as a
  `.ma`, its references imported, and choose that.
- **Merge Hierarchies replaces an object, not your work on it**: what you have under it that the reference does not
  stays, in its place, and the new object takes on the sets, layers and custom attributes of the old one. An object
  is left alone when replacing it would lose animation, or break what uses it, such as a skin on its joint. The log
  names the reason, and **Dry Run** says so beforehand.
- **Animated objects can be left alone** by a repair (**Skip Animated**).
- **Dry Run** (header) lists what a pull or a fix would do and changes nothing.
- **A fix or a pull is one undo step.** In Maya a pull imports only what you asked for, with the materials, textures,
  keys and animation layers it uses. The sets, display layers and assets it was in stay behind. A pull clears the undo
  history before it, as any import does, and so does a dry run of **Merge Hierarchies**.
- **Either tree's items can be ignored**, and the difference count leaves them out.

## Scripting

```python
import mayatk as mtk

session = mtk.HierarchySyncSession()
session.analyze("D:/project/scenes/master.ma")
print(session.diff_result)
session.clear_analysis()  # lets go of the reference
```
