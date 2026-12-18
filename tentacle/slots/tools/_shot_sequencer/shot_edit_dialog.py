# !/usr/bin/python
# coding=utf-8
"""The Shot Sequencer's small shot dialog: :class:`ShotEditDialog`.

No host: a name / start / end / description form (the switchboard's
``form_dialog``) that refuses a name the target store would refuse.
"""

from typing import Callable, Optional, Tuple

import pythontk as ptk


class ShotEditDialog:
    """Lightweight dialog for creating or editing a shot.

    Returns ``(name, start, end, description)`` on accept, ``None`` on cancel.
    """

    @staticmethod
    def show(
        sb,
        parent=None,
        name: str = "",
        start: float = 1.0,
        end: float = 100.0,
        description: str = "",
        title: str = "Shot",
        validate: Optional[Callable[[str], Optional[str]]] = None,
    ) -> Optional[Tuple[str, float, float, str]]:
        """Show a modal dialog and return the result tuple or ``None``.

        Parameters:
            sb: The panel's ``Switchboard``, whose form this is.
            parent: The dialog's parent widget.
            name: The name field's initial text.
            start: The start field's initial frame.
            end: The end field's initial frame.
            description: The description field's initial text.
            title: The window title.
            validate: ``(name) -> reason or None`` -- the target store's
                :meth:`~pythontk.ShotStore.name_error`: while it has a reason
                the dialog shows it and will not accept, so a name the export
                would respell or a taken one never reaches the store.  Without
                it the dialog still enforces the clip-name rule (an empty
                store's ``name_error``); only a store can refuse a taken name.
                A shot that does not end after it starts is refused either way.

        Returns:
            ``(name, start, end, description)`` -- the name as typed, the
            description stripped -- or ``None`` when canceled.
        """
        if validate is None:
            validate = ptk.ShotStore().name_error

        def problem(values: dict) -> str:
            reason = validate(values["name"])
            if not reason and values["end"] <= values["start"]:
                reason = "The shot has to end after it starts."
            return reason or ""

        values = sb.form_dialog(
            [
                {
                    "name": "name",
                    "label": "Name",
                    "value": name,
                    "placeholder": "Shot name",
                    "hint": "Exported as the clip name: "
                    f"{ptk.ShotStore.NAME_RULE}, unique ignoring case.",
                },
                {
                    "name": "start",
                    "label": "Start",
                    "kind": "number",
                    "value": start,
                    "decimals": 1,
                    "hint": "The shot's first frame.",
                },
                {
                    "name": "end",
                    "label": "End",
                    "kind": "number",
                    "value": end,
                    "decimals": 1,
                    "hint": "The shot's last frame.",
                },
                {
                    "name": "description",
                    "label": "Description",
                    "value": description,
                    "placeholder": "Optional",
                    "hint": "What happens in the shot.",
                },
            ],
            title=title,
            parent=parent,
            validate=problem,
            min_width=340,
        )
        if values is None:
            return None
        return (
            values["name"],
            values["start"],
            values["end"],
            values["description"].strip(),
        )
