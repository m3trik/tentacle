#!/usr/bin/python
# coding=utf-8
"""Regression tests for tentacle.slots.subdivision, the one Subdivision Slots class.

It reaches its host only through ``self.tk``: a fake toolkit stands in for it
here and records the calls (plain pytest), and in Maya the same class drives
the real ``mtk``. What's worth pinning at this layer:

- Each one-click button is one library operation on the selection, and an
  empty answer (no mesh) is said.
- s000 (Division Level) / s001 (Tessellation Level): write the preview levels
  to the mesh SHAPES under the selection. These used to guard with
  ``attributeQuery(node=<transform>)``, always False for a shape attribute, so
  both spinboxes were silently inert on every mesh. A locked plug is reported,
  and the init mirrors the live level without persisting it.
- tb000 (Reduce): one click reduces the selection AS-IS (a component
  selection scopes it to that region) in the mode its option box's combobox
  holds, each mode showing only its own fields and the switches its host
  algorithm honors (``EditUtils.DECIMATE_OPTIONS``): Deviation (the lightest
  mesh within a Mesh Deviation, 1 percent as installed), Target (``50%`` kept
  or ``5000`` triangles, held to a Mesh Deviation where one is typed) and
  Planar (a coplanar dissolve). A blank field runs what its placeholder shows,
  and what a mesh came out as, other than as asked, is said.
"""
import types
import unittest
import xml.etree.ElementTree as ElementTree
from pathlib import Path
from unittest import mock

from _host import MAYA_AVAILABLE, maya_module
from tentacle.slots._slots import Slots
from tentacle.slots.subdivision import SubdivisionSlots


class _FakeSpinBox:
    """Minimal QSpinBox stand-in: records whether the seed ran signal-blocked."""

    def __init__(self):
        self._value = None
        self._blocked = False
        self.blocked_during_seed = False
        self.restore_state = True

    def blockSignals(self, block):
        was, self._blocked = self._blocked, block
        return was

    def setValue(self, value):
        self._value = value
        self.blocked_during_seed = self._blocked

    def value(self):
        return self._value


class _FakeOption:
    """One option-box control: answers value()/isChecked()/currentData() alike."""

    def __init__(self, value):
        self._value = value
        self.enabled = None

    def value(self):
        return self._value

    def isChecked(self):
        return self._value

    def text(self):
        return self._value

    def currentData(self):
        return self._value

    def setEnabled(self, state):
        self.enabled = state


def _reduce_widget(mode="deviation", deviation="1", target="50%", held="", angle=1.0, symmetry=None):
    """A stand-in for tb000's option-box widget with the menu controls it reads:
    the mode, Deviation's Mesh Deviation, Target's Target and the Mesh
    Deviation it is held to, Planar's angle, the switches and the symmetry
    axis."""
    menu = types.SimpleNamespace(
        cmb000=_FakeOption(mode),
        txt010=_FakeOption(target),
        txt011=_FakeOption(deviation),
        txt012=_FakeOption(held),
        s011=_FakeOption(angle),
        chk010=_FakeOption(True),
        chk011=_FakeOption(True),
        chk012=_FakeOption(True),
        chk013=_FakeOption(True),
        cmb001=_FakeOption(symmetry),
    )
    return types.SimpleNamespace(option_box=types.SimpleNamespace(menu=menu))


#: A host whose reduce honors everything and whose planar honors the angle only
#: (mayatk's table), and one the other way round (blendertk's).
MAYA_OPTIONS = {
    "reduce": (
        "target",
        "deviation",
        "preserve_borders",
        "preserve_hard_edges",
        "preserve_uv_borders",
        "preserve_quads",
        "symmetry",
    ),
    "planar": ("angle_tolerance",),
}
BLENDER_OPTIONS = {
    "reduce": ("target", "deviation", "preserve_hard_edges", "preserve_quads", "symmetry"),
    "planar": (
        "angle_tolerance",
        "preserve_borders",
        "preserve_hard_edges",
        "preserve_uv_borders",
    ),
}


class _SlotsCase(unittest.TestCase):
    def setUp(self):
        migrated = Slots._legacy_repeat_last_migrated
        Slots._legacy_repeat_last_migrated = True  # no migration under test
        self.addCleanup(setattr, Slots, "_legacy_repeat_last_migrated", migrated)
        self.sb = mock.MagicMock()
        self.slots = SubdivisionSlots(self.sb)
        self.edit = self.sb.tk.EditUtils
        self.display = self.sb.tk.DisplayUtils
        self.edit.DECIMATE_OPTIONS = MAYA_OPTIONS


class TestButtons(_SlotsCase):
    def test_each_button_is_one_operation_on_the_selection(self):
        for slot_name, op in (
            ("b000", "quadrangulate"),
            ("b001", "triangulate"),
            ("b008", "subdivide_mesh"),
        ):
            with self.subTest(slot=slot_name):
                getattr(self.slots, slot_name)()
                getattr(self.edit, op).assert_called_once_with(None)
        self.sb.message_box.assert_not_called()

    def test_no_mesh_is_said(self):
        self.edit.quadrangulate.return_value = []
        self.slots.b000()
        self.sb.message_box.assert_called_once_with(SubdivisionSlots.NO_MESH)

    def test_convert_preview_reports_both_ways(self):
        self.edit.apply_subdivision.return_value = ["a", "b"]
        self.slots.b011()
        self.assertIn("<hl>2</hl>", self.sb.message_box.call_args.args[0])
        self.edit.apply_subdivision.return_value = []
        self.slots.b011()
        self.assertIn("No smooth preview", self.sb.message_box.call_args.args[0])

    def test_quad_draw_is_the_shared_tool(self):
        self.slots.b028()
        self.sb.tk.UiUtils.set_tool.assert_called_once_with("Quad Draw")

    def test_there_is_one_reduce_button(self):
        self.assertFalse(hasattr(SubdivisionSlots, "b005"))


class TestSmoothLevel(_SlotsCase):
    def test_each_spinbox_sets_its_level(self):
        self.display.set_smooth_level.return_value = ["shape"]
        self.slots.s000(3, None)
        self.display.set_smooth_level.assert_called_with(None, level=3)
        self.slots.s001(4, None)
        self.display.set_smooth_level.assert_called_with(None, adaptive_level=4)
        self.assertIn("Tessellation Level", self.sb.message_box.call_args.args[0])

    def test_no_mesh_is_silent_and_a_locked_plug_is_said(self):
        self.display.set_smooth_level.return_value = []
        self.slots.s000(2, None)
        self.sb.message_box.assert_not_called()
        self.display.set_smooth_level.side_effect = ValueError("locked")
        self.slots.s000(2, None)
        self.assertIn("locked", self.sb.message_box.call_args.args[0])

    def test_init_mirrors_the_live_level(self):
        self.display.get_smooth_level.return_value = {"level": 4, "adaptive_level": 6}
        for name, expect in (("s000", 4), ("s001", 6)):
            widget = _FakeSpinBox()
            getattr(self.slots, f"{name}_init")(widget)
            self.assertEqual(widget.value(), expect)
            self.assertTrue(widget.blocked_during_seed)
            self.assertFalse(widget.restore_state)

    def test_init_without_a_mesh_leaves_the_ui_default(self):
        self.display.get_smooth_level.return_value = None
        widget = _FakeSpinBox()
        self.slots.s000_init(widget)
        self.assertIsNone(widget.value())
        self.assertFalse(widget.restore_state)


class TestReduce(_SlotsCase):
    def setUp(self):
        super().setUp()
        self.sb.tk.CoreUtils.selected_objects.return_value = ["pSphere1"]

    def asked(self):
        return self.edit.decimate.call_args.kwargs

    def test_one_click_is_the_lightest_mesh_within_the_deviation_history_kept(self):
        self.slots.tb000(_reduce_widget())
        self.edit.decimate.assert_called_once_with(
            None,
            target=None,
            deviation=1.0,
            preserve_borders=True,
            preserve_hard_edges=True,
            preserve_uv_borders=True,
            preserve_quads=True,
            symmetry=None,
            delete_history=False,
            note=mock.ANY,
        )
        self.edit.dissolve_coplanar.assert_not_called()

    def test_a_blank_field_runs_what_its_placeholder_shows(self):
        for widget, target, deviation in (
            (_reduce_widget(deviation=""), None, 1.0),
            (_reduce_widget("target", target="", held=""), 50.0, None),
        ):
            with self.subTest(mode=widget.option_box.menu.cmb000.currentData()):
                self.edit.decimate.reset_mock()
                self.slots.tb000(widget)
                self.assertEqual((self.asked()["target"], self.asked()["deviation"]), (target, deviation))

    def test_deviation_ignores_the_target_and_target_its_own_deviation(self):
        """Each mode reads its own fields only: a Target left typed does not
        cap the Deviation mode, nor its Mesh Deviation the Target mode."""
        self.slots.tb000(_reduce_widget("deviation", deviation="2", target="10%", held="0.5"))
        self.assertEqual((self.asked()["target"], self.asked()["deviation"]), (None, 2.0))
        self.assertNotIn("unit", self.asked())
        self.edit.decimate.reset_mock()
        self.slots.tb000(_reduce_widget("target", deviation="2", target="40%", held=""))
        self.assertEqual(
            (self.asked()["target"], self.asked()["unit"], self.asked()["deviation"]), (40.0, "percent", None)
        )

    def test_a_target_is_a_percent_kept_or_a_triangle_count_held_where_typed(self):
        for typed, held, target, unit, deviation in (
            ("50%", "", 50.0, "percent", None),
            ("50 %", "2", 50.0, "percent", 2.0),
            ("5000", "1.5", 5000.0, "triangles", 1.5),
        ):
            with self.subTest(typed=typed):
                self.edit.decimate.reset_mock()
                self.slots.tb000(_reduce_widget("target", target=typed, held=held))
                asked = self.asked()
                self.assertEqual((asked["target"], asked["unit"], asked["deviation"]), (target, unit, deviation))

    def test_reduce_passes_what_the_host_honors(self):
        self.edit.DECIMATE_OPTIONS = BLENDER_OPTIONS
        self.slots.tb000(_reduce_widget("target", target="40%"))
        self.edit.decimate.assert_called_once_with(
            None,
            target=40.0,
            unit="percent",
            deviation=None,
            preserve_hard_edges=True,
            preserve_quads=True,
            symmetry=None,
            delete_history=False,
            note=mock.ANY,
        )

    def test_the_symmetry_is_the_object_axis_the_combobox_holds(self):
        for held in ("x", "y", "z", None):
            for host in (MAYA_OPTIONS, BLENDER_OPTIONS):
                with self.subTest(symmetry=held, host="maya" if host is MAYA_OPTIONS else "blender"):
                    self.edit.DECIMATE_OPTIONS = host
                    self.edit.decimate.reset_mock()
                    self.slots.tb000(_reduce_widget("target", target="40%", symmetry=held))
                    self.assertEqual(self.asked()["symmetry"], held)

    def test_a_field_that_holds_no_one_number_is_said_and_nothing_runs(self):
        for widget, said in (
            (_reduce_widget("target", target="50%, 25%"), "Target takes one number, not 2."),
            (_reduce_widget("target", target="half"), "&#x27;half&#x27; is not a number."),
            (_reduce_widget("target", held="1 2"), "Mesh Deviation takes one number, not 2."),
            (_reduce_widget("deviation", deviation="1 2"), "Mesh Deviation takes one number, not 2."),
        ):
            with self.subTest(said=said):
                self.sb.message_box.reset_mock()
                self.slots.tb000(widget)
                self.edit.decimate.assert_not_called()
                message = self.sb.message_box.call_args.args[0]
                self.assertIn("Not reduced", message)
                self.assertIn(said, message)

    def test_what_the_host_refuses_is_said_in_its_words(self):
        self.edit.decimate.side_effect = ValueError("Selected faces are reduced by a percent of themselves.")
        self.slots.tb000(_reduce_widget())
        message = self.sb.message_box.call_args.args[0]
        self.assertIn("Not reduced", message)
        self.assertIn("Selected faces are reduced by a percent of themselves.", message)

    def test_a_mesh_that_came_out_other_than_as_asked_is_said(self):
        sentences = [f"mesh{n}: 900 triangles, not the 500 asked: fewer strays past 1% of its size." for n in range(5)]

        def decimate(_objects, note, **_options):
            for sentence in sentences:
                note(sentence)
            return ["mesh0"]

        self.edit.decimate.side_effect = decimate
        self.slots.tb000(_reduce_widget("target", target="500", held="1"))
        message = self.sb.message_box.call_args.args[0]
        self.assertIn(sentences[0], message)
        self.assertIn(sentences[2], message)
        self.assertNotIn(sentences[3], message)
        self.assertIn("And 2 more: see the log.", message)
        self.assertEqual(self.sb.logger.warning.call_count, 5)

    def test_a_reduce_as_asked_says_nothing(self):
        self.edit.decimate.return_value = ["pSphere1"]
        self.slots.tb000(_reduce_widget())
        self.sb.message_box.assert_not_called()

    def test_planar_passes_what_the_host_honors(self):
        self.slots.tb000(_reduce_widget("planar", angle=2.0))
        self.edit.dissolve_coplanar.assert_called_once_with(None, angle_tolerance=2.0)
        self.edit.DECIMATE_OPTIONS = BLENDER_OPTIONS
        self.slots.tb000(_reduce_widget("planar", angle=2.0))
        self.edit.dissolve_coplanar.assert_called_with(
            None,
            angle_tolerance=2.0,
            preserve_borders=True,
            preserve_hard_edges=True,
            preserve_uv_borders=True,
        )
        self.edit.decimate.assert_not_called()

    def test_nothing_selected_and_no_mesh_are_said(self):
        self.sb.tk.CoreUtils.selected_objects.return_value = []
        self.slots.tb000(_reduce_widget())
        self.assertIn("Nothing selected", self.sb.message_box.call_args.args[0])
        self.edit.decimate.assert_not_called()
        self.sb.tk.CoreUtils.selected_objects.return_value = ["curve1"]
        self.edit.decimate.return_value = []
        self.slots.tb000(_reduce_widget())
        self.assertIn("No mesh in the selection", self.sb.message_box.call_args.args[0])


class TestReduceOptionBox(_SlotsCase):
    def _init(self, options=MAYA_OPTIONS):
        """Build the option box; each add made (``self.made``, by its name)
        is a widget of its own."""
        self.edit.DECIMATE_OPTIONS = options
        widget = mock.MagicMock()
        menu = widget.option_box.menu
        self.made = {}
        menu.add.side_effect = lambda *args, **kwargs: self.made.setdefault(
            kwargs.get("setObjectName"), mock.MagicMock()
        )
        self.slots.tb000_init(widget)
        added = {call.kwargs.get("setObjectName"): call for call in menu.add.call_args_list}
        return menu, added

    def test_a_mode_combobox_leads_it(self):
        menu, added = self._init()
        menu.setTitle.assert_called_once_with("Reduce")
        self.assertEqual(next(iter(added)), "cmb000")
        self.assertEqual(added["cmb000"].kwargs.get("setCurrentTextPrefix"), "Mode:  ")
        self.assertEqual(
            [call.args for call in self.made["cmb000"].addItem.call_args_list],
            [("Deviation", "deviation"), ("Target", "target"), ("Planar", "planar")],
        )

    def test_the_symmetry_is_one_combobox_off_or_an_object_axis(self):
        _menu, added = self._init()
        self.assertNotIn("chk014", added)  # the Symmetry (X) checkbox: gone
        self.assertEqual(added["cmb001"].kwargs.get("setCurrentTextPrefix"), "Symmetry:  ")
        self.assertEqual(
            [call.args for call in self.made["cmb001"].addItem.call_args_list],
            [("Off", None), ("Object X", "x"), ("Object Y", "y"), ("Object Z", "z")],
        )

    def test_each_mode_shows_its_fields_and_the_switches_its_algorithm_honors(self):
        for options, switches in (
            (MAYA_OPTIONS, {"reduce": {"chk010", "chk011", "chk012", "chk013", "cmb001"}, "planar": set()}),
            (BLENDER_OPTIONS, {"reduce": {"chk011", "chk013", "cmb001"}, "planar": {"chk010", "chk011", "chk012"}}),
        ):
            with self.subTest(host="maya" if options is MAYA_OPTIONS else "blender"):
                self.sb.FieldVisibility.reset_mock()
                menu, _added = self._init(options)
                fields = self.sb.FieldVisibility.return_value
                names = {id(getattr(menu, name)): name for name in (
                    "txt010", "txt011", "txt012", "s011", "chk010", "chk011", "chk012", "chk013", "cmb001")}
                shown = {
                    call.args[0]: {names[id(widget)] for widget in call.args[1]}
                    for call in fields.define.call_args_list
                }
                self.assertEqual(shown, {
                    "deviation": {"txt011"} | switches["reduce"],
                    "target": {"txt010", "txt012"} | switches["reduce"],
                    "planar": {"s011"} | switches["planar"],
                })
                fields.bind.assert_called_once_with(menu.cmb000)

    def test_each_typed_field_is_self_labeled_its_blank_in_its_placeholder(self):
        _menu, added = self._init()
        self.assertNotIn("s010", added)  # the Reduce % spinner: gone
        for name, prefix, text, placeholder in (
            ("txt011", "Mesh Deviation %:", "1", "1"),
            ("txt010", "Target:", "50%", "50%"),
            ("txt012", "Mesh Deviation %:", None, "off"),
        ):
            with self.subTest(field=name):
                field = added[name]
                self.assertIs(field.args[0], self.sb.registered_widgets.LineEdit)
                self.assertEqual(field.kwargs["setPrefix"], prefix)
                self.assertEqual(field.kwargs.get("setText"), text)
                self.assertEqual(field.kwargs["setPlaceholderText"], placeholder)


class TestLodGroupsLauncher(_SlotsCase):
    """b029 LOD Groups opens the LOD Groups panel and does nothing else: the
    panel holds the settings and both ways to make a group (generate from LOD0,
    or group the selected levels), so the menu carries its launcher alone."""

    UI = Path(__file__).resolve().parents[1] / "tentacle" / "ui" / "subdivision.ui"

    def test_the_launcher_opens_the_panel_and_makes_nothing(self):
        self.slots.b029()
        self.sb.handlers.marking_menu.show.assert_called_once_with("lod_groups")
        self.sb.get_slots_instance.assert_not_called()

    def test_the_menu_carries_the_launcher_and_no_create_button(self):
        names = {
            w.get("name"): w for w in ElementTree.parse(self.UI).iter("widget")
        }
        self.assertNotIn("tb001", names)
        texts = [p.findtext("string") for p in names["b029"].iter("property") if p.get("name") == "text"]
        self.assertEqual(texts, ["LOD Groups"])
        self.assertFalse(hasattr(self.slots, "tb001"))


@unittest.skipUnless(MAYA_AVAILABLE, "drives the real mtk; runs in a fresh Maya")
class _MayaCase(_SlotsCase):
    """The same class over the real ``mtk``."""

    def setUp(self):
        super().setUp()
        self.cmds = maya_module("maya.cmds")
        self.cmds.file(new=True, force=True)
        self.sb.tk = maya_module("mayatk")
        self.addCleanup(self.cmds.file, new=True, force=True)

    def messages(self):
        return [c.args[0] for c in self.sb.message_box.call_args_list]


class TestSmoothPreviewInMaya(_MayaCase):
    """s000/s001 drive the smooth-preview attrs on the selection's mesh shapes."""

    def _shape(self, transform):
        return self.cmds.listRelatives(transform, shapes=True, fullPath=True)[0]

    def test_plain_cube_gets_the_division_level(self):
        cube = self.cmds.polyCube(name="sub_plain")[0]
        self.cmds.select(cube)
        self.slots.s000(5, None)
        shape = self._shape(cube)
        self.assertEqual(self.cmds.getAttr(f"{shape}.smoothLevel"), 5)
        # The level is unobservable unless the preview itself is on.
        self.assertEqual(self.cmds.getAttr(f"{shape}.displaySmoothMesh"), 2)
        self.assertEqual(len(self.messages()), 1)
        self.assertIn("Division Level", self.messages()[0])

    def test_division_level_reaches_meshes_under_a_group(self):
        cube = self.cmds.polyCube(name="sub_grp_cube")[0]
        grp = self.cmds.group(cube, name="sub_grp")
        self.cmds.select(grp)
        self.slots.s000(4, None)
        self.assertEqual(
            self.cmds.getAttr(f"{self._shape(grp + '|sub_grp_cube')}.smoothLevel"), 4
        )

    def test_adaptive_level_switches_to_the_adaptive_draw_type(self):
        cube = self.cmds.polyCube(name="sub_adaptive")[0]
        self.cmds.select(cube)
        self.slots.s001(4, None)
        shape = self._shape(cube)
        self.assertEqual(self.cmds.getAttr(f"{shape}.smoothTessLevel"), 4)
        self.assertEqual(self.cmds.getAttr(f"{shape}.smoothDrawType"), 3)
        self.assertFalse(self.cmds.getAttr(f"{shape}.useGlobalSmoothDrawType"))
        self.assertIn("Tessellation Level", self.messages()[0])

    def test_non_mesh_selection_is_a_silent_no_op(self):
        curve = self.cmds.curve(name="sub_curve", degree=1, point=[(0, 0, 0), (1, 0, 0)])
        self.cmds.select(curve)
        self.slots.s000(3, None)
        self.slots.s001(3, None)
        self.assertEqual(self.messages(), [])

    def test_init_seeds_from_the_selection_and_opts_out_of_persistence(self):
        cube = self.cmds.polyCube(name="sub_init_cube")[0]
        self.cmds.setAttr(f"{self._shape(cube)}.smoothLevel", 4)
        self.cmds.select(cube)
        widget = _FakeSpinBox()
        self.slots.s000_init(widget)
        self.assertEqual(widget.value(), 4)
        self.assertFalse(widget.restore_state)
        self.assertTrue(widget.blocked_during_seed)


class TestReduceInMaya(_MayaCase):
    """tb000 acts on the selection as-is: whole meshes, or a component
    selection to reduce / dissolve only that region."""

    def _faces_where(self, obj, predicate):
        out = []
        for i in range(self.cmds.polyEvaluate(obj, face=True)):
            xyz = self.cmds.xform(f"{obj}.f[{i}]", q=True, ws=True, t=True)
            n = len(xyz) // 3
            if predicate(tuple(sum(xyz[k::3]) / n for k in range(3))):
                out.append(f"{obj}.f[{i}]")
        return out

    def _positions(self, obj, predicate):
        out = set()
        for i in range(self.cmds.polyEvaluate(obj, vertex=True)):
            pos = tuple(
                round(c, 5)
                for c in self.cmds.xform(f"{obj}.vtx[{i}]", q=True, ws=True, t=True)
            )
            if predicate(pos):
                out.add(pos)
        return out

    def test_face_selection_reduces_only_those_faces(self):
        sphere = self.cmds.polySphere(name="sub_dec_sphere", sx=40, sy=40, ch=False)[0]
        before = self.cmds.polyEvaluate(sphere, face=True)
        upper = self._faces_where(sphere, lambda c: c[1] > 0.0)
        lower_before = self._positions(sphere, lambda p: p[1] < -0.05)
        self.cmds.select(upper)
        self.slots.tb000(_reduce_widget("target", target="50%"))
        self.assertEqual(self.messages(), [])
        after = self.cmds.polyEvaluate(sphere, face=True)
        self.assertLess(after, before)
        self.assertGreater(after, before - len(upper))  # the other half survives
        self.assertTrue(lower_before <= self._positions(sphere, lambda p: p[1] < -0.05))

    def test_planar_face_selection_dissolves_within_the_region(self):
        cube = self.cmds.polyCube(name="sub_dec_cube", sx=5, sy=5, sz=5, ch=False)[0]
        self.cmds.select(self._faces_where(cube, lambda c: c[1] > 0.49))
        self.slots.tb000(_reduce_widget("planar", angle=1.0))
        self.assertEqual(self.messages(), [])
        self.assertEqual(self.cmds.polyEvaluate(cube, face=True), 126)

    def test_a_reduce_to_a_target_keeps_history(self):
        sphere = self.cmds.polySphere(name="sub_reduce", sx=40, sy=40, ch=False)[0]
        before = self.cmds.polyEvaluate(sphere, face=True)
        self.cmds.select(sphere)
        self.slots.tb000(_reduce_widget("target", target="50%"))
        self.assertLess(self.cmds.polyEvaluate(sphere, face=True), before)
        self.assertIn("polyReduce", str(self.cmds.listHistory(sphere) or []))
        self.assertEqual(self.messages(), [])

    def test_one_click_reduces_to_the_lightest_mesh_within_the_deviation(self):
        """As installed: Deviation, a Mesh Deviation of 1 percent."""
        sphere = self.cmds.polySphere(name="sub_held", sx=40, sy=40, ch=False)[0]
        reference = self.cmds.duplicate(sphere, name="sub_held_reference")[0]
        before = self.cmds.polyEvaluate(sphere, triangle=True)
        self.cmds.select(sphere)
        self.slots.tb000(_reduce_widget())
        after = self.cmds.polyEvaluate(sphere, triangle=True)
        self.assertLess(after, before / 2)  # a sphere this dense gives up most of itself within 1%
        strays = self.sb.tk.Components.get_surface_deviation(sphere, reference)
        self.assertLessEqual(strays, 1.0)
        self.assertEqual(self.messages(), [])

    def test_a_deviation_asked_of_selected_faces_is_refused_in_words(self):
        sphere = self.cmds.polySphere(name="sub_faces", sx=20, sy=20, ch=False)[0]
        before = self.cmds.polyEvaluate(sphere, face=True)
        self.cmds.select(self._faces_where(sphere, lambda c: c[1] > 0.0))
        self.slots.tb000(_reduce_widget("target", target="50%", held="1"))
        self.assertEqual(self.cmds.polyEvaluate(sphere, face=True), before)
        self.assertEqual(len(self.messages()), 1)
        self.assertIn("Selected faces are reduced by a percent of themselves", self.messages()[0])

    def test_non_mesh_selection_reports(self):
        curve = self.cmds.curve(name="sub_dec_curve", degree=1, point=[(0, 0, 0), (1, 0, 0)])
        self.cmds.select(curve)
        self.slots.tb000(_reduce_widget())
        self.assertEqual(len(self.messages()), 1)
        self.assertIn("No mesh in the selection", self.messages()[0])

    def test_empty_selection_reports_nothing_selected(self):
        self.cmds.select(clear=True)
        self.slots.tb000(_reduce_widget())
        self.assertEqual(len(self.messages()), 1)
        self.assertIn("Nothing selected", self.messages()[0])


class TestButtonsInMaya(_MayaCase):
    def test_triangulate_and_quadrangulate_the_selection(self):
        cube = self.cmds.polyCube(name="sub_btn_cube", ch=False)[0]
        self.cmds.select(cube)
        self.slots.b001()
        self.assertEqual(self.cmds.polyEvaluate(cube, face=True), 12)
        self.cmds.select(cube)
        self.slots.b000()
        self.assertEqual(self.cmds.polyEvaluate(cube, face=True), 6)
        self.assertEqual(self.messages(), [])

    def test_buttons_with_nothing_selected_say_so(self):
        self.cmds.select(clear=True)
        for name in ("b000", "b001", "b008"):
            getattr(self.slots, name)()
        self.assertEqual(self.messages(), [SubdivisionSlots.NO_MESH] * 3)


if __name__ == "__main__":
    unittest.main()
