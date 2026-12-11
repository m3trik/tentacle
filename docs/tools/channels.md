# Channels

![The Channels panel: the selected object's attributes in a table, each with its lock, key, value and type](images/channels.png)

<!-- help:channels -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Inspect, edit, lock and key the selected objects' attributes in a spreadsheet-style table, with bulk operations and wheel-scrub editing (Blender: transform channels and custom properties).

**Table**

- Each row is an attribute the selection shares; an edit applies to every selected object.
- Edit in place, or wheel-scrub a value (<kbd>Ctrl</kbd> ×10, <kbd>Ctrl</kbd> + <kbd>Shift</kbd> ×100, <kbd>Alt</kbd> ÷10) or middle-drag it (<kbd>Shift</kbd> ×10, <kbd>Ctrl</kbd> ×0.1).
- Click a lock or key icon, or drag down its column over many rows (<kbd>Alt</kbd>: clear); <kbd>Ctrl</kbd>+click the key column to break what drives the attribute.
- Double-click a custom attribute's name to rename it; right-click rows for reset, copy / paste, mute and freeze.

**Selection helpers (footer)**

- **Shape** and **History** select the selection's shape or construction-history nodes.

> The combo and the name field filter what shows; the header menu creates attributes and opens the host's own channel editors.
<!-- /help:channels -->

Opened from the Edit menu (**Channels**), in Maya and Blender.

## What sets it apart

- **Edit many objects as one.** Each row is an attribute the whole selection shares, and an edit reaches every
  object in it.
- **Drag down a column.** Lock, unlock or key a run of attributes in one stroke.
- **The scroll wheel is a dial.** Hover a value and scrub it, with modifier keys for coarse and fine steps.

## How it behaves

- **The key column is color-coded** by what drives the attribute, and says so on hover.
- **The filter combo and the name field** narrow the list. The field takes `*` and `?` wildcards.
- **Single-object mode** edits only the last selected; **Compact View** shrinks the rows and moves the name below.
- **Blender shows** the transform channels and the object's custom properties.
