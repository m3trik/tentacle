# Slot tests (Maya required)

Check that every module of the slots layer (`tentacle/slots/**/*.py`) imports in Maya and that every Maya, MEL and
library name it calls resolves.

## Before you start

- **A Maya install.** The tests import `maya.cmds` and `maya.mel`, and skip without them, so a plain
  `python run_tests.py` on a machine without Maya stays green.
- **Never a Maya a person opened**: `--in-maya` launches a fresh one, and
  `--include-slots` runs `maya.standalone` in process ([mayatk/AGENTS.md](https://github.com/m3trik/mayatk/blob/main/AGENTS.md)).

| File | Checks |
|:---|:---|
| `test_slot_modules_import.py` | each `tentacle.slots.*` module imports cleanly in Maya |
| `test_cmds_references.py` | every `cmds.X(...)` call resolves (`hasattr(maya.cmds, "X")`) |
| `test_mel_references.py` | the first token of every literal `mel.eval("Y ...")` resolves through `whatIs` |
| `test_fstring_mel_references.py` | the same for the static prefix of every `mel.eval(f"Y ...")` |
| `test_dynamic_mel_commands.py` | MEL strings in module and class constant tables (a dispatch table), which the call-site scan cannot follow |
| `test_namespace_references.py` | every `mtk.X(.Y)` and `ptk.X(.Y)` chain resolves; both packages resolve names lazily, so a missing one fails only at click time |
| `test_widget_state_persistence.py` | a real slot panel's option-box widgets save and load through uitk's `StateManager` |

The tests never run a slot's button handlers: those need the full UI, which is integration-test ground.

## Steps

From the workspace root, through tentacle's main runner:

| Mode | Command | Use when |
|:---|:---|:---|
| Plain Python | `python tentacle\tests\run_tests.py` | no Maya; the slot tests skip |
| `maya.standalone` | `mayapy.exe tentacle\tests\run_tests.py --include-slots` | fast Maya iteration; `test_overlay_safety` skips, since batch Maya's Qt cannot make a widget |
| **Maya GUI** | **`python tentacle\tests\run_tests.py --in-maya`** | **before sign-off: the only mode that runs every test** |

`--in-maya` starts a fresh, hidden Maya through mayatk's runner (`MayaWindowSceneFiles`), runs the main suite and the
slot tests inside it, printed as they come, then ends it. `--keep-maya` leaves it open, shown, until you close it;
`--show` puts it on your desktop; `--timeout` bounds the run (2400 s by default).

This folder alone: `mayapy.exe tentacle\tests\slots\run_in_maya.py` runs every `test_*.py` here in `maya.standalone`,
in a throwaway Maya project inside the test sandbox.

## Check it worked

- **The exit code** is 0 when every test passed.
- **Under `--include-slots`, one skip is expected** (`test_overlay_safety`); under `--in-maya`, none.

## Links

- [tentacle's test runner](../run_tests.py) (`--help` lists every flag).
