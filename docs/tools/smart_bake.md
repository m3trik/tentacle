# Smart Bake

![The Smart Bake panel: what to scan, the bake's options, and the safety settings that keep it reversible](images/smart_bake.png)

<!-- help:smart_bake -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Finds what drives the scene's animation (constraints, IK, driven keys, expressions, motion paths, driven blend shapes; in Blender, constraints, IK, drivers and driven shape keys) and bakes only that; keyed channels are untouched.

1. Pick a **Scope**: **Auto** scans the whole scene, **Selected** your selection.
2. Set the options and click **Bake**.
3. **Unbake** reverses the most recent bake, even after the scene is saved and reopened.

> **Override Layer** (default) keeps the original animation underneath. **Delete Inputs** is the one bake Unbake cannot reverse: a scene backup is saved first unless Backup is Never.
<!-- /help:smart_bake -->

Opened from the Animation menu (**Smart Bake**), in Maya and Blender.

## What sets it apart

- **It bakes only what is driven.** Each channel is traced to what moves it, and one that is already keyed is left
  alone, so a curve you cleaned up is never replaced by a key on every frame.
- **Reversible tomorrow, too.** What the bake changed is recorded in the scene itself, so **Unbake** works after the
  scene is saved, closed and reopened. A bake that fails part-way reverses itself.
- **It samples only the frames that matter.** Each object is baked over its own drivers' range, not the whole
  timeline, and a bake's time is its frames.

## How it behaves

- **Override Layer** (the default) keeps the original and its drivers connected underneath: Maya bakes onto an
  override animation layer, Blender into a fresh action over the muted rig.
- **Mute Drivers** switches the drivers off instead of deleting them, and wins over **Delete Inputs**.
- **Delete Inputs** is the one bake Unbake cannot reverse; the scene is backed up first unless **Backup** is Never.
- **Preserve Outside Keys** keeps the keys outside the baked range.

## Scripting

```python
import mayatk as mtk

result = mtk.SmartBake().execute()     # the whole scene; pass objects to narrow it
print(result.baked, result.time_range)
mtk.SmartBake.restore()                # what Unbake does
```

## Links

- [Scene Exporter](scene_exporter.md), which can run it as one of an export's tasks.
