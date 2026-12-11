# Render Effects

![The Render Effects panel: the effect, its Create or Revise mode and settings, and the Key, WebXR and Remove buttons](images/render_effects.png)

<!-- help:render_effects -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Key per-object render effects for engine-ready control: an **Opacity Fade** (alpha in the GLB, a Unity controller via FBX) or a **Highlight Pulse** (an additive emissive glow). A missing channel is created: keying is the only step.

1. Pick the effect, then its mode: **Create** sets it up on the selection, **Revise** changes one already there.
2. Select objects and press **Key** to key it at the playhead. **WebXR** pushes the selection with the page's settings; **Remove** strips the effect's channel.

> The fade's frames and the pulse's timing and colors are the scene's **effect recipe**, saved with it and keyed by the Shot Manifest's Build: editing it changes no key, and Build re-keys what an older recipe made.

> Opened from a Shot Manifest row, the panel focuses that object, and **Key** re-keys its behaviors where the manifest places them.

> A fade also keys the visibility.
<!-- /help:render_effects -->

Opened from the Rigging menu (**Render Effects**), in Maya and Blender.

## What sets it apart

- **The effect ships as data.** It is a channel on the object that the engine plays: your material is never copied,
  swapped or edited to make it glow or fade.
- **See it before you key it.** **WebXR** sends the selection to a live preview with the page's settings and writes
  nothing to the scene.
- **One look per scene.** The fade's length and the pulse's timing and colors are the scene's, shared with the Shot
  Manifest, so an effect keyed by hand matches one the sheet built.

## How it behaves

- **A fade also keys visibility**, so an object at zero is truly hidden in the engine.
- **Create** sets an effect up on the selection; **Revise** changes one that is there, its colors included.
- **Remove** takes the effect's channel off the selection.

## Scripting

```python
import mayatk as mtk

mtk.RenderEffects.key_fade(["FILTER"], start=100, direction="out")
mtk.RenderEffects.key_pulse(["LATCH"], start=100, end=160)
```

## Links

- [Shot Manifest](shot_manifest.md), which keys the same effects from a build sheet.
