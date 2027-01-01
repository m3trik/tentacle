# !/usr/bin/python
# coding=utf-8
"""The Shot Sequencer panel's Qt half: its controller, one mixin per concept,
the shot layer it adds to uitk's timeline (``shot_layer``) and what its graph
view shows and edits (``graph_sync``).

Private to :mod:`tentacle.slots.tools.shot_sequencer`; the shot engine is
pythontk's, and each host's side -- its ``ShotSequencer``, ``SegmentCollector``
and ``SequencerHost`` -- is its library's, reached through ``Slots.tk``.
"""
