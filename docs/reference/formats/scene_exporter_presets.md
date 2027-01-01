# Scene Exporter presets

A preset is the Scene Exporter panel's settings under a name, as JSON: **Save** in the panel writes one, the
**Preset** combo reads it, and you or an agent can write one by hand.

## The rule

- **Start from a saved preset.** Set the panel up as you want it and Save: the file then lists every key your build
  takes, each with a valid value. To write or edit one, or to have an agent write one, change only the values you
  care about in a saved file.
- **The file is a JSON object**: `_meta` is the panel's own, left as it is; every other entry is a setting's key and
  its value.
- **A key it leaves out keeps its current value; a key the panel lacks is ignored.** Loading a preset that leaves
  rows out logs one warning; the debug log names the keys. A minimal preset is fine; a full one that warns predates
  newer rows, and a re-save captures them.
- **Never saved**: the Output Directory, the Output Filename and the log. They are set for each export.
- **Where they are kept**: per user and per application; the Preset menu's **Open Folder** shows the folder.

## Keys

A key is the row's name, as Save writes it. Its value depends on the row's kind:

| Row | Value | Example |
|---|---|---|
| A checkbox (most tasks and checks) | `true` or `false` | `"check_hidden_geometry": true` |
| FBX Preset (`cmb000`) | the FBX preset's name, without its extension; a saved `None` loads as `game_asset`, the default | `"cmb000": "unity_animation"` |
| Exclude ▸ Groups (`ignore_groups`) | comma-separated name patterns | `"ignore_groups": "temp, proxy"` |
| A number (`check_texture_file_size` in MB, `floor_depth` in scene units) | a number; `0` turns the check off | `"floor_depth": 0.5` |
| A list built from a registry: Texture File Type, Optimize Textures, Secondary Map Size, KTX2 RDO, GLB Key Tolerance | the option's label, as the panel shows it | `"texture_optimize": "Optimize + Max 2048"` |
| Every other list (Format `cmb004`, Texture Template, Texture and Animation Output `texture_write_back` and `animation_write_back`, Optimize Keys `optimize_level`, Bake Range `bake_range`, Hierarchy vs Previous `check_hierarchy_vs_existing_fbx`) | the option's position, from `0` | `"texture_write_back": 0` (Export Copies; `1` is In Place) |

A list saved by position reads its options in the panel's order, so setting it in the panel and saving is the
reliable way. The rows' tooltips say what each option does.

## Example

```json
{
  "_meta": { "version": 1 },
  "cmb000": "unity_animation",
  "cmb004": 0,
  "smart_bake": true,
  "optimize_level": 2,
  "bake_range": 1,
  "check_hidden_geometry": true,
  "texture_file_type": "Original",
  "ignore_groups": "temp"
}
```

Format is FBX, Optimize Keys is Static + Flat Keys and Bake Range is Auto.

## Versions

Every preset so far is version 1; rows have been renamed or retired within it. Loading an older preset ignores a
retired key and the log says what replaced it. A row that changed kind took a new key, so an old preset leaves it
uncovered (the warning above) rather than restoring a value it never chose; re-save to migrate it.

| Old key | Now |
|---|---|
| `optimize_keys`, `set_bake_animation_range` (checkboxes) | `optimize_level`, `bake_range` |
| `optimize_textures` with `texture_max_size` | `texture_optimize` |
| `cmb006` (the GLB's texture container) | `texture_file_type` |
| `check_objects_below_floor` (a checkbox) | `floor_depth` |
| `version`, `chk004`, `txt002` (version, timestamp, regex) | spelled in the Output Filename, which is never saved |
| A check that now runs after its fix row | the fix row; the log names it |

## Links

- [Scene Exporter](../../tools/scene_exporter.md), the panel that writes and reads presets.
- [The panel's rows](https://github.com/m3trik/pythontk/blob/main/pythontk/core_utils/engines/scene_export/export_rows.py):
  each row's key, options and default. The rows only one app has:
  [Maya](https://github.com/m3trik/mayatk/blob/main/mayatk/env_utils/scene_exporter/task_definitions.py),
  [Blender](https://github.com/m3trik/blendertk/blob/main/blendertk/env_utils/scene_exporter/task_definitions.py).
