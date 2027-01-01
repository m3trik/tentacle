# !/usr/bin/python
# coding=utf-8
"""The presets the LOD Groups panel ships: one JSON file each, every setting of the panel stated.

Their values are measured, never fixed: when the way levels are made changes (``ptk.PartReduction``,
``ptk.LodChain``, a host's reducer), measure them again and improve them. Make each preset's levels of
real combined meshes (thin pipes, a casting, a wheeled frame, a cabinet of small parts), draw each level
at the height it is shown at beside LOD0 drawn the same, and keep the lightest values whose outline and
shading differ by no more than the preset's description promises. A preset saved in the panel is the
person's own and is never touched.

A package, not a bare folder, so that the JSON ships in the wheel.
"""
