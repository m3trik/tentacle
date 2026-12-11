# !/usr/bin/python
# coding=utf-8
"""The marking menu's panels as Qt Designer files, each compiled beside it to ``<name>_ui.py``.

- Here: the panels both hosts share, ``<panel>.ui`` and its submenus (``<panel>#submenu.ui``).
- ``tools/``: each tool's panel.
- ``maya_menus/``, ``blender_menus/``: the files one host alone adds, which ``Tcl.build`` layers over the shared ones.
"""
