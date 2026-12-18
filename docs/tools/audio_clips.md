# Audio Clips

![The Audio Clips panel: the scene's audio tracks and the button that places one at the playhead](images/audio_clips.png)

<!-- help:audio_clips -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

The scene's audio files, placed on the timeline. Maya keys **tracks** on a carrier node and mixes them into one composite WAV for Time-Slider scrubbing; Blender's are **clips**, Sequencer sound strips that play as they are.

1. **Add…** in the list's option box (▸) browses for audio files (Maya: a file's stem names its track, and re-adding it swaps the file, keys kept).
2. Select one, move the playhead to where it should start, and press the button under the list: **Key Audio Event** (Maya: a track can play many times) or **Move To Current Frame** (Blender).

> The option box also shows where the audio lives and, in Maya, rebuilds the composite (**Sync Audio to Timeline**), keys the next track, or lays every track end to end.

> A control the host has no use for is hidden there: a Maya track has no trim.
<!-- /help:audio_clips -->

Opened from the Animation menu (**Audio Clips**), in Maya and Blender.

## What sets it apart

- **Every track audible while you scrub (Maya).** The Time Slider holds one sound, so the tool mixes every keyed track
  into a single WAV and keeps it there.
- **Sound that is keyed (Maya).** A track plays wherever it has a key, so one file can play many times and retimes
  like any other animation.

## How it behaves

- **Replace** swaps a track's file and keeps its keys; so does adding a file whose name is already a track.
- **Auto Convert** turns a format the host cannot play into WAV, through FFmpeg. With it off, such a file is named
  and skipped.
- **In Blender** a clip is a sound strip in the Sequencer: it is moved rather than keyed, its ends can be trimmed, and
  **Sync Scene Range** fits the frame range to the clips.

## Scripting

```python
import mayatk as mtk

mtk.AudioClips.add_tracks(["D:/audio/step_01.wav", "D:/audio/step_02.wav"])
mtk.AudioClips.sync()   # rebuild the Time Slider's mix from the keys
```
