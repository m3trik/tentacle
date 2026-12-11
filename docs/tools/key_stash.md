# Key Stash

![The Key Stash panel: which keys to store, the list of stored clips, and how a clip is previewed and retrieved](images/key_stash.png)

<!-- help:key_stash -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Park keys out of the working animation and bring them back later. A stored clip is inert: it does not evaluate, export or bake, and it survives save and reopen.

1. Pick a **Source**: the selected keys, the **Timeline Selection** (Blender: the preview range) or the **Playback Range**; the last two act on the selected objects.
2. Click **Store Keys**. The keys leave a plain gap; the neighbors interpolate across it.
3. Select a clip. **Preview** plays it on its objects without retrieving it; **In Context** keeps the scene's animation outside its range.
4. **Retrieve** puts the keys back (on their frames, or from the current time) and forgets the clip. **Drop** deletes them for good.

> Double-click a clip to select its objects. **Refresh** (header) prunes clips whose keys were deleted.
<!-- /help:key_stash -->

Opened from the Animation menu (**Key Stash**), in Maya and Blender.

## What sets it apart

- **Out of the animation, still in the scene.** A stored clip's curves connect to nothing, so it never evaluates,
  exports or bakes, and it survives saving and Maya's Optimize Scene Size. No animation layer is left behind per
  take.
- **Look before you retrieve.** **Preview** plays a clip on its objects through a temporary override. With **In
  Context**, the scene's animation plays up to the clip, the clip takes over for its range, then the scene resumes.

## How it behaves

- **Storing, retrieving and dropping** are one undo step each, and an undo moves the list with the keys.
- **Retrieve** lands a clip on its original frames, or with its first key on the current frame; keys already there
  are replaced.
- **The Shot Sequencer stores here too**: a clip parked from its timeline shows up in this list.

## Scripting

```python
import mayatk as mtk

stash = mtk.KeyStash.active()
clip = stash.stash(objects=["DOOR"], time_range=(100, 140), label="Door, first pass")
stash.preview(clip.clip_id)
stash.end_preview()
stash.retrieve(clip.clip_id)
```

## Links

- [Shot Sequencer](shot_sequencer.md), whose clips can be parked here.
