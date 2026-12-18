# Tentacle user guide

Installing, updating and removing Tentacle, the settings a user changes, and starting it from your own script.

## Quick start

Download [`tentacle_installer.py`](https://github.com/m3trik/tentacle/releases/latest/download/tentacle_installer.py), one file for both DCCs, on Windows or Linux:

| DCC | Do this |
| --- | --- |
| Maya 2025+ | Drag the file into the viewport. |
| Blender 4.1+ | *Edit ▸ Preferences ▸ Add-ons ▸ Install from Disk…* (under the ⌄ menu; *Install…* on 4.1), pick the file, and tick **Tentacle Marking Menu** if it is not already on. |

The first start downloads Tentacle, the library for your DCC and, in Blender, PySide6 from PyPI: about a minute, into a per-user folder the DCC already reads, with no administrator rights and nothing written into the DCC's own install. Then hover the viewport and hold **Z**.

## Updating and removing

- **In the DCC:** drop the file in again (Maya) or open the add-on's preferences (Blender). While the menu is running, the change applies at the next start. In Blender, remove it with the add-on's own **Uninstall**.
- **For a team:** `"<mayapy>" tentacle_installer.py install|update|uninstall`, or `blender --background --python tentacle_installer.py -- install|update|uninstall`. Both exit with code 1 when the step fails. In Blender, `update` and `uninstall` are recorded and finish at the next start, so one more `blender --background` run completes them.
- **With pip:** `pip install "tentacletk[maya]"` or `"tentacletk[blender]"` into the DCC's own Python. The extra in brackets installs the library for that DCC. Add `apps` (`"tentacletk[maya,apps]"`) to install the [standalone apps](https://github.com/m3trik/extapps) as well.

Tentacle lives in `<Maya prefs>/<version>/tentacle/`, or in Blender's `scripts/addons/modules/`.

## Settings

- **The key and the chords:** *Settings ▸ Marking Menu Shortcuts*. The *Show Marking Menu* row sets the key (in Blender also *Preferences ▸ Keymap ▸ 3D View ▸ Tentacle Marking Menu*); every chord follows it, and the choice is remembered. A row per chord (the key alone, and with Left, Middle, Right or Left + Right) picks the menu it opens: double-click its menu. The editor also holds the keys that repeat the last command and reopen the last panel.
- **Back to the defaults:** the editor's header menu resets the rows shown, or the whole view; its icon switches between the two and the button names the one it resets. The toggle at the end of the view box at the top shows every shortcut instead.
- **Always a way back:** the editor refuses a change that would lock you out of Settings: clearing the key, giving it to another shortcut, or moving the Main menu's last chord (Settings opens from it). Put the Main menu on another chord first.
- **Preferences:** *Scene ▸ Preferences* holds the theme, working units, autosave and HUD warnings.

## Customizing

Start Tentacle from your own startup script with two lines; `Tcl.launch` detects the DCC and defers startup the way that DCC needs:

```python
from tentacle import Tcl
Tcl.launch(key_show="Z")   # bare ("Z", "Space") or Qt-named ("Key_F11")
```

Put it in Maya's `userSetup.py` (in the user `scripts` folder for your Maya version) or Blender's `startup.py` (in its user `scripts/startup` folder). `key_show` names the default key; without it, the `TENTACLE_KEY` environment variable does, else `Z`. A key the user picks in Settings outranks all of them.

Other options pass through to the menu. `slot_source` adds a slot library of your own (a relative path is read from the `tentacle` package folder), and `bindings` replaces the default chord table. A `bindings` table names the default activation key too. A key the user picks in Settings still outranks it, and the user's own chord-to-menu changes on that key still apply:

```python
Tcl.launch(
    slot_source="/studio/tentacle/slots",   # adds your own slot library
    log_level="DEBUG",
    bindings={                               # in place of the default chord table
        "Key_F11":             "main#startmenu",
        "Key_F11|RightButton": "cameras#startmenu",
    },
)
```

A slot library pairs each `.ui` file with the Python module of the same name, and each widget calls the method named after it: name the widget, write the method. Chord syntax, gesture mechanics, the naming convention and the rest of the menu's options: [uitk's marking-menu guide](https://github.com/m3trik/uitk/blob/main/docs/reference/marking_menu.md).

## When something goes wrong

- **The first start does nothing:** the DCC's Python needs to reach PyPI, so a proxy or firewall may need to allow it. Maya shows the download in a progress window; Blender shows pip's progress in its system console.
- **The menu does not start after a pip install:** plain `tentacletk` has no library for a DCC. Install it with the DCC's extra, `"tentacletk[maya]"` or `"tentacletk[blender]"`.
- **Blender left packages behind:** Blender's *Remove* button deletes only the add-on file and leaves the packages in `scripts/addons/modules/`; the add-on's own **Uninstall** removes both.

## Links

- **[Tentacle](https://github.com/m3trik/tentacle#readme)**: what you get, and the chords.
- **[The tool list](https://github.com/m3trik/tentacle/blob/main/docs/tools/README.md)**: every panel, by category, each with its help card.
- **[Contributing](https://github.com/m3trik/tentacle/blob/main/AGENTS.md)**: setup, tests and conventions.
