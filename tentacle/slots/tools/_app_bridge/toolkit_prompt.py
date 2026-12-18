# !/usr/bin/python
# coding=utf-8
"""The one question a scene's first trip to the other app raises where something it
needs is not on this computer: the other app's half of the toolkit, or the app's own
Python module, which opens its scenes where the app is not installed.

Asked by every panel that opens, sends or saves the other app's scene. A yes holds
for good (the next release's copy is fetched without asking). A no is offered only
where the scene crosses without the toolkit, less what it brings, and holds for the
session.
"""

import html

#: The apps this session has its answer for: refused, or a download that failed.
_settled = set()


def _failed(error) -> str:
    """What a download that failed says: its last line, as a panel shows it."""
    reason = str(error).strip().splitlines()[-1:] or [type(error).__name__]
    return f"The download failed: <hl>{html.escape(reason[0], quote=False)}</hl>"


def _offer_module(sb, module, toolkit, app: str) -> bool:
    """:func:`offer_toolkit` where *app* is not installed: its module, with the half of
    the toolkit that is missing too."""
    half = toolkit is not None and toolkit.fetchable
    answer = sb.message_box(
        f"{app} is not on this computer. Its own Python module opens its scenes without "
        "it.<br><br>"
        f"<b>Yes</b> = Download it, {module.SIZE}, once"
        + (f", with the part of this toolkit that runs in {app}" if half else "")
        + ". Nothing is installed here. This window waits until it is done.",
        "Yes",
        "Cancel",
    )
    if answer != "Yes":
        return False
    try:
        with sb.busy_cursor():
            module.fetch()
            if half:
                toolkit.fetch()
        return True
    except (RuntimeError, OSError) as error:
        sb.logger.warning(f"What opens a {app} scene was not downloaded: {error}")
        sb.message_box(_failed(error))
        return False


def offer_for(sb, engine, path: str) -> bool:
    """:func:`offer_toolkit` for a file *engine* (a ``ptk.ForeignSceneImport``) is about
    to bring in: one this app reads itself asks nothing."""
    converts = path.lower().endswith(tuple(engine.SCENE_EXTENSIONS))
    if not converts or engine.is_direct(path):
        return True
    toolkit, module = engine.lacks
    return offer_toolkit(sb, toolkit, engine.APP, module)


def offer_toolkit(sb, toolkit, app: str, module=None) -> bool:
    """Bring *app*'s half of the toolkit where it is missing, asking first.

    Parameters:
        sb: The panel's switchboard: its message box, wait cursor and log.
        toolkit: The engine's ``toolkit`` (``ptk.ChildPackages``), or ``None``. Its
            ``without`` says what still crosses where it is absent, "" for nothing.
        app: The other app's name, as the user knows it.
        module: What an import engine lacks of *app* itself (``ptk.ChildModule``), or
            ``None`` where nothing needs one.

    Returns:
        bool: Whether to go on, with it or without; False when the user canceled, or
            nothing crosses without what was not downloaded.
    """
    if module is not None and module.fetchable:
        return _offer_module(sb, module, toolkit, app)
    if toolkit is None or app in _settled or not toolkit.fetchable:
        return True
    agreed, without = toolkit.agreed, toolkit.without
    go_on = f"Go on without it: {without}."
    if not agreed:
        answer = sb.message_box(
            f"The part of this toolkit that runs in {app} is not on this computer"
            + ("" if without else ", and no scene crosses without it")
            + ".<br><br>"
            f"<b>Yes</b> = Download it, {toolkit.SIZE}, once. Nothing is installed in "
            f"{app} or here." + (f"<br><b>No</b> = {go_on}" if without else ""),
            *(("Yes", "No", "Cancel") if without else ("Yes", "Cancel")),
        )
        if answer == "No":
            _settled.add(app)
        if answer != "Yes":
            return answer == "No"
    try:
        with sb.busy_cursor():
            toolkit.fetch()
        return True
    except (RuntimeError, OSError) as error:
        sb.logger.warning(f"The {app} half of the toolkit was not downloaded: {error}")
        if agreed:  # the copy of an earlier release serves, and no other try is made
            _settled.add(app)
            return True
        if not without:
            sb.message_box(_failed(error))
            return False
        _settled.add(app)
        answer = sb.message_box(f"{_failed(error)}<br><br><b>Yes</b> = {go_on}", "Yes", "Cancel")
        return answer == "Yes"
