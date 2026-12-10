# !/usr/bin/python
# coding=utf-8
"""The marking menu's panels in code: one Slots class per panel, the same class in both hosts.

- ``AnimationSlots`` to ``UvSlots``, one module each, on the shared base ``Slots`` (``_slots``, on the root);
  ``MainSlots`` is the start menu's hub. The Switchboard finds each by its panel's name.
- :mod:`.tools`: each tool's panel, one Slots class per tool.
"""

# Lazy-loaded via parent package - no explicit imports needed

# --------------------------------------------------------------------------------------------
# Notes
# --------------------------------------------------------------------------------------------
