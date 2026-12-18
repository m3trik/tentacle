# !/usr/bin/python
# coding=utf-8
"""The one question rig logic raises when a scene crosses to another app: transfer
the rig, bake it to keys, or (where the engine offers it) send it raw.

Asked only when the caller's probe finds rig logic, by the Reference Manager's
conversion of a foreign scene and the DCC Bridge's send alike. There is no Rig
setting row anywhere: a scene with no rig is never asked.
"""

import html
from typing import Callable, Optional, Sequence

#: Each answer's ``rig_mode`` (``ptk.RIG_MODES``). ``message_box`` takes standard
#: Qt button names only, so the outcomes ride Yes / No / Ignore.
ANSWERS = {"Yes": "rig", "No": "bake", "Ignore": "raw"}


def ask_rig_mode(
    message: Callable[..., str],
    subject: str,
    modes: Sequence[str],
    verb: str = "Convert",
    where: str = "here",
) -> Optional[str]:
    """Ask how *subject*'s rig logic travels.

    Parameters:
        message: The panel's message box: ``message(text, *buttons)`` -> the
            button pressed.
        subject: What has the rig logic, as plain text (a file's name, a send).
        modes: The engine's ``RIG_MODES``; Ignore is offered only where it
            holds ``"raw"``.
        verb: What Ignore does with the scene: "Convert", "Send".
        where: Where the rig is rebuilt: "here", "in Blender".

    Returns:
        str: ``"rig"``, ``"bake"`` or ``"raw"``; None when the user canceled.
    """
    text = (
        f"<hl>{html.escape(subject, quote=False)}</hl> has rig logic (constraints, "
        "IK, drivers or set-driven keys).<br><br><b>Yes</b> = Transfer the rig as "
        f"editable relationships where they can be rebuilt {where}, baking the rest.<br>"
        "<b>No</b> = Bake everything to keyframes."
    )
    buttons = ["Yes", "No"]
    if "raw" in modes:
        text += f"<br><b>Ignore</b> = {verb} raw (the rig logic is lost)."
        buttons.append("Ignore")
    return ANSWERS.get(message(text, *buttons, "Cancel"))
