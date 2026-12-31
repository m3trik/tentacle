# !/usr/bin/python
# coding=utf-8
"""The one question rig logic raises when a scene crosses to another app: what
becomes of the rig. One card, the act (Send, Convert) or Cancel, the choice under it.

Asked only when the caller's probe finds rig logic, by the Reference Manager's
conversion of a foreign scene and the DCC Bridge's send alike. Neither has
a Rig setting row: a scene with no rig is never asked, and its keys land as set.
The card opens on the last choice.
"""

from typing import Any, Optional, Sequence, Tuple

import pythontk as ptk

#: Where the last choice is kept: ``(namespace, key)``.
REMEMBERED = ("rig_transfer", "choice")

#: The choices, in the order offered: pythontk's, which a file conversion offers too.
CHOICES = ptk.RIG_CHOICES


def ask_rig_mode(
    sb: Any,
    subject: str,
    modes: Sequence[str],
    verb: str = "Convert",
    where: str = "here",
    title: str = "",
    note: str = "",
) -> Optional[Tuple[str, Any]]:
    """Ask what becomes of *subject*'s rig logic.

    Parameters:
        sb: The panel's switchboard (its ``choice_dialog`` and ``SettingsManager``).
        subject: What has the rig logic, as plain text (a file's name, a send).
        modes: The engine's ``RIG_MODES``: a choice is offered only where they hold it.
        verb: The act, on the card's button: "Convert", "Send".
        where: Where the rig is rebuilt: "here", "in Blender".
        title: The card's heading (default: *verb*).
        note: A sentence of the caller's own, after what has the rig logic.

    Returns:
        ``(rig_mode, reduce_keys)``; None when the user canceled.
    """
    offered = [choice for choice in CHOICES if choice[1] in modes]
    kept = sb.SettingsManager(namespace=REMEMBERED[0])
    answer = sb.choice_dialog(
        [(name, text.format(verb=verb), note.format(where=where)) for name, _m, _r, text, note in offered],
        title=title or verb,
        label=" ".join(filter(None, (f"{subject} has rig logic (constraints, IK, drivers or set-driven keys).", note))),
        current=kept.value(REMEMBERED[1], offered[0][0]),
        ok_text=verb,
    )
    chosen = next((choice for choice in offered if choice[0] == answer), None)
    if chosen is None:
        return None
    kept.setValue(REMEMBERED[1], answer)
    return chosen[1], chosen[2]
