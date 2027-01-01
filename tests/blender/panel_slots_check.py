"""Manual harness for the shared tool panels in a real Blender (mirror / duplicate_linear /
duplicate_radial / duplicate_grid / cut_on_axis / hdr_manager / curtain). Reference Manager's
library round trip is ``blendertk/tests/test_reference_manager.py``.

Requires a real Blender binary (it ``import bpy``), so it is **not** a CI/unittest target — the
``blender/`` subdir and the non-``test_`` name keep it out of auto-discovery. Run it against a
*fresh* Blender (never an existing session)::

    blender --background --factory-startup --python tentacle/tests/blender/panel_slots_check.py

Drives each slot's real ``perform_operation`` with stubbed sb/ui widgets (the Qt/UI layer can't
load headless) — catching widget-name drift between the slot readers and the ``.ui`` surface,
and verifying the slot -> blendertk round trip produces the expected geometry. The .ui side is
covered separately by ``menus_load_check.py`` (live GUI).
"""
import sys
import os
import traceback
from pathlib import Path
from types import SimpleNamespace as NS

MONO = Path(__file__).resolve().parents[3]
for pkg in ("pythontk", "uitk", "tentacle", "blendertk"):
    p = str(MONO / pkg)
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault("QT_API", "pyside6")
# A throwaway Blender: keep its settings off the developer's live uitk stores.
from uitk.testing import TestSandbox  # noqa: E402

try:
    TestSandbox.activate()
except ImportError:  # a first launch: tentacle provisions Qt as it imports
    from tentacle import tcl_blender  # noqa: E402, F401

    TestSandbox.activate()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

lines = []


def check(name, cond, detail=""):
    lines.append(f"{'OK  ' if cond else 'FAIL'} {name}{(' | ' + detail) if detail else ''}")


# ---- stub widgets (only the reader surface perform_operation touches)
def combo(index=0, data=None):
    return NS(currentIndex=lambda: index, currentData=lambda: data)


def chk(v=False):
    return NS(isChecked=lambda: v)


def spin(v=0):
    return NS(value=lambda: v)


def panel_ui(cls, **overrides):
    """A fake ``ui`` for a co-located panel's Slots, built from the panel's OWN ``.ui``.

    Every checkbox / radio button / combo / spinbox the ``.ui`` declares is present at its
    ``.ui`` default; *overrides* set the ones a case cares about. The hand-listed fakes this
    replaces went stale each time a panel gained a widget (mirror's Instance ``chk007``,
    cut_on_axis's ``s002``-``s004``) and every case died on the missing attribute before
    asserting anything. An override naming a widget the ``.ui`` lacks fails loudly instead:
    that is the widget-name drift this harness exists to catch.
    """
    import xml.etree.ElementTree as ET

    path = Path(sys.modules[cls.__module__].__file__).with_suffix(".ui")
    if not path.exists():  # a tool subpackage pairs <tool>_slots.py with <tool>.ui
        path = path.with_name(path.name.replace("_slots.ui", ".ui"))
    if not path.exists():  # tentacle's shared tools: slots/tools/<t>.py pairs ui/tools/<t>.ui
        path = path.parents[2] / "ui" / "tools" / path.name
    fake = {}
    for w in ET.parse(path).iter("widget"):
        kind, name = w.get("class", ""), w.get("name", "")
        props = {q.get("name"): q[0].text for q in w.findall("property") if len(q)}
        if "CheckBox" in kind or "RadioButton" in kind:
            fake[name] = chk(props.get("checked") == "true")
        elif "ComboBox" in kind:
            fake[name] = combo(int(props.get("currentIndex") or 0))
        elif "SpinBox" in kind:
            # One the .ui does not state is Qt's: 0, or the least it allows; a transform
            # field's is its channel's.
            unstated = max(0.0, float(props.get("minimum") or 0))
            if (props.get("channel") or "").startswith("Scale"):
                unstated = 1.0
            value = float(props.get("value") or unstated)
            real = "Double" in kind or "Transform" in kind
            fake[name] = spin(value if real else int(value))
    unknown = sorted(set(overrides) - set(fake))
    if unknown:
        raise KeyError(f"{path.name} has no {unknown} (renamed or removed?)")
    fake.update(overrides)
    return NS(**fake)


messages = []  # sb.message_box capture (asserted by the manager-panel checks)


def make_slot(cls, ui, axis=""):
    """Instance without the UI-loading __init__; sb stubs message_box + the axis helper."""
    slot = cls.__new__(cls)
    slot.sb = NS(
        message_box=lambda *a, **k: messages.append(" ".join(map(str, a))),
        get_axis_from_checkboxes=lambda *a, **k: axis,
        tk=btk,  # a shared Slots class's host (Slots.tk)
    )
    slot.ui = ui
    return slot


try:
    import bpy

    import blendertk as btk

    # Most tool-panel Slots still live co-located in blendertk (next to their engine + .ui),
    # discovered by BlenderUiHandler; a moved tool's one Slots class is tentacle's
    # (slots/tools/), shared with Maya, and reaches Blender through sb.tk (make_slot sets it).
    from tentacle.slots.tools.mirror import MirrorSlots
    from tentacle.slots.tools.cut_on_axis import CutOnAxisSlots
    from tentacle.slots.tools.duplicate_linear import DuplicateLinearSlots
    from tentacle.slots.tools.duplicate_radial import DuplicateRadialSlots
    from tentacle.slots.tools.duplicate_grid import DuplicateGridSlots

    def reset():
        if (
            bpy.context.view_layer.objects.active
            and bpy.context.view_layer.objects.active.mode != "OBJECT"
        ):
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.select_all(action="DESELECT")
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o, do_unlink=True)

    def cube(x=0.0, size=2.0):
        bpy.ops.mesh.primitive_cube_add(size=size, location=(x, 0, 0))
        return bpy.context.active_object

    # The mirror panel's combos are cmb000 (Pivot) / cmb001 (Merge Mode), matching its .ui —
    # itself a verbatim copy of mayatk's. This harness read cmb002/cmb003 against an older
    # surface, so every mirror case died on `NS has no attribute 'cmb000'` before asserting
    # anything; the pivot indices had drifted too, because the current list inserts "World"
    # at 2 and pushed Bounding Box (center) 2 -> 3 and (border) 3 -> 4. Exactly the
    # widget-name drift this file exists to catch, so the names are spelled out per case:
    #   cmb000 Pivot: 0 Manip | 1 Object | 2 World | 3 BBox (center) | 4 BBox (border)
    #   cmb001 Merge: 0 OFF   | 1 Combine | 2 Border Edges | 3 Extrude   (engine: index - 1)
    # chk007 is Instance output: off (its .ui default) in the geometry cases, which the
    # panel_ui fakes supply; its own path has cases of its own below.

    # ---- mirror: world pivot, merge OFF -> separate _mirror object
    reset()
    o = cube(x=2.0)
    ui = panel_ui(MirrorSlots, cmb000=combo(2), cmb001=combo(0), chk006=chk(False))
    slot = make_slot(MirrorSlots, ui, axis="x")
    slot.perform_operation([o])
    check("mirror slot OFF makes a _mirror object",
          any(x.name.endswith("_mirror") for x in bpy.data.objects),
          f"{[x.name for x in bpy.data.objects]}")

    # ---- mirror: border merge welds in-mesh
    reset()
    o = cube(x=2.0)
    ui = panel_ui(MirrorSlots, cmb000=combo(4), cmb001=combo(2), chk006=chk(False))
    slot = make_slot(MirrorSlots, ui, axis="-x")  # BBox (border) + '-' -> min face
    slot.perform_operation([o])
    xs = [(o.matrix_world @ v.co).x for v in o.data.vertices]
    check("mirror slot border(-x) spans -1..3 welded",
          abs(min(xs) + 1.0) < 1e-4 and abs(max(xs) - 3.0) < 1e-4 and len(o.data.vertices) == 12,
          f"x {min(xs):.2f}..{max(xs):.2f} v={len(o.data.vertices)}")

    # ---- mirror: bbox-center pivot symmetrizes (keeps the +x half by UI convention)
    reset()
    o = cube()
    ui = panel_ui(MirrorSlots, cmb000=combo(3), cmb001=combo(0), chk006=chk(False))
    slot = make_slot(MirrorSlots, ui, axis="x")
    slot.perform_operation([o])
    xs = [(o.matrix_world @ v.co).x for v in o.data.vertices]
    check("mirror slot center symmetrizes full span",
          abs(min(xs) + 1.0) < 1e-4 and abs(max(xs) - 1.0) < 1e-4,
          f"x {min(xs):.2f}..{max(xs):.2f}")

    # ---- mirror: Instance output (chk007) adds a linked duplicate, reflected in its matrix
    reset()
    o = cube(x=2.0)
    inst_ui = panel_ui(MirrorSlots, cmb000=combo(2), cmb001=combo(0), chk007=chk(True))
    make_slot(MirrorSlots, inst_ui, axis="x").perform_operation([o])
    twin = next((x for x in bpy.data.objects if x.name.endswith("_mirror")), None)
    check("mirror slot Instance output makes a linked duplicate across the world plane",
          twin is not None and twin.data is o.data
          and abs(twin.matrix_world.translation.x + 2.0) < 1e-4
          and twin.matrix_world.determinant() < 0,
          f"{[(x.name, x.data.name if x.data else None) for x in bpy.data.objects]}")

    # ---- mirror: an Empty alone, and with Mirror Children (chk008) all that hangs on it
    for children in (False, True):
        reset()
        bpy.ops.object.empty_add(location=(3, 0, 0))
        hinge = bpy.context.object
        bpy.ops.mesh.primitive_cube_add(location=(1, 0, 0))
        bpy.context.object.parent = hinge
        kids_ui = panel_ui(MirrorSlots, cmb000=combo(2), cmb001=combo(0), chk008=chk(children))
        make_slot(MirrorSlots, kids_ui, axis="x").perform_operation([hinge])
        made = sorted(x.type for x in bpy.data.objects if x.name.endswith("_mirror"))
        check(f"mirror slot takes what is under an Empty only when asked ({children})",
              made == (["EMPTY", "MESH"] if children else ["EMPTY"]), str(made))

    # ---- mirror: Instance output refuses the symmetrize pivot (it cuts geometry)
    inst_ui = panel_ui(MirrorSlots, cmb000=combo(3), cmb001=combo(0), chk007=chk(True))
    try:
        make_slot(MirrorSlots, inst_ui, axis="x").perform_operation([o])
        check("mirror slot Instance + BBox(center) raises", False)
    except ValueError:
        check("mirror slot Instance + BBox(center) raises", True)

    # ---- mirror: missing axis raises the user-facing error
    try:
        make_slot(MirrorSlots, ui, axis="").perform_operation([o])
        check("mirror slot empty axis raises", False)
    except ValueError:
        check("mirror slot empty axis raises", True)

    # ---- cut_on_axis: 2 cuts via stub spinners
    reset()
    o = cube()
    # cut_on_axis reads cmb000 (Pivot: 0 manip | 1 object | 2 world | 3 center) — index 2
    # cuts at the world origin, which is where these cubes sit.
    # cmb001 (Interpolation) is filled in code, not the .ui, so its data is the panel's own
    # init default ("linear"), given here.
    ui = panel_ui(
        CutOnAxisSlots, cmb000=combo(2), cmb001=combo(0, "linear"), s000=spin(2), s001=spin(0.0),
        chk005=chk(False), chk006=chk(False),
    )
    slot = make_slot(CutOnAxisSlots, ui, axis="x")
    slot.perform_operation([o])
    check("cut slot 2 cuts -> 14 faces", len(o.data.polygons) == 14, f"f={len(o.data.polygons)}")

    # ---- cut_on_axis: delete clears the +x half
    reset()
    o = cube()
    ui = panel_ui(
        CutOnAxisSlots, cmb000=combo(2), cmb001=combo(0, "linear"), s000=spin(1), s001=spin(0.0),
        chk005=chk(True), chk006=chk(False),
    )
    slot = make_slot(CutOnAxisSlots, ui, axis="x")
    slot.perform_operation([o])
    xs = [(o.matrix_world @ v.co).x for v in o.data.vertices]
    check("cut slot delete removes +X half", max(xs) < 1e-4, f"max x {max(xs):.2f}")

    # ---- duplicate_linear: s009 copies includes the original; linear ramp
    reset()
    o = cube()
    ui = panel_ui(
        DuplicateLinearSlots,
        s000=spin(6.0), s001=spin(0.0), s002=spin(0.0),  # translate
        s003=spin(0.0), s004=spin(0.0), s005=spin(0.0),  # rotate
        s006=spin(1.0), s007=spin(1.0), s008=spin(1.0),  # scale
        s009=spin(4),                                    # copies (incl. original) -> 3 dups
        s010=spin(0.5), s011=spin(4.0),
        # cmb001 Interpolation / cmb002 Pivot (the .ui's own names; cmb003 does not exist).
        # Copy-vs-Instance moved from a checkbox to the cmb_inst combo ("copy"/"instance"),
        # which is what the "instances share data" check below actually needs now.
        cmb001=combo(0, "linear"), cmb002=combo(0, "object"),
        cmb_inst=combo(1, "instance"),
    )
    slot = make_slot(DuplicateLinearSlots, ui)
    slot.perform_operation([o])
    copies = [x for x in bpy.data.objects if x is not o]
    xs = sorted(c.matrix_world.translation.x for c in copies)
    check("linear slot makes count-1 copies", len(copies) == 3, f"n={len(copies)}")
    check("linear slot ramps to the full offset",
          all(abs(a - b) < 1e-4 for a, b in zip(xs, [2.0, 4.0, 6.0])),
          f"{[round(x, 2) for x in xs]}")
    check("linear slot instances share data", all(c.data is o.data for c in copies))

    # ---- duplicate_radial: 4 copies full revolution about world Z
    reset()
    o = cube(x=3.0)
    name = o.name
    ui = panel_ui(
        DuplicateRadialSlots,
        s000=spin(0.0), s001=spin(0.0), s002=spin(0.0),
        s003=spin(0.0), s004=spin(0.0), s005=spin(0.0),
        s006=spin(1.0), s007=spin(1.0), s008=spin(1.0),
        s009=spin(4), s010=spin(0.0), s011=spin(0.0), s012=spin(0.0),
        s013=spin(0.0), s014=spin(360.0), s015=spin(0.5), s016=spin(0.5),
        cmb000=combo(1),                                  # world pivot
        chk002=chk(False), chk003=chk(False),             # rotate axis -> z (neither x nor y)
        chk007=chk(False),                                # combine
        chk008=chk(False),                                # suffix
        cmb_inst=combo(0, "copy"),                        # copy-vs-instance (was a checkbox)
    )
    slot = make_slot(DuplicateRadialSlots, ui)
    slot.perform_operation([o])
    meshes = [x for x in bpy.data.objects if x.type == "MESH"]
    radii = [m.matrix_world.translation.length for m in meshes]
    check("radial slot 4 positions: the source and 3 copies",
          len(meshes) == 4 and name in [m.name for m in meshes],
          f"n={len(meshes)}")
    check("radial slot orbit radius kept", all(abs(r - 3.0) < 1e-4 for r in radii))

    # ---- duplicate_grid: 2x2x1 instances under an Empty
    reset()
    o = cube(size=2.0)
    ui = panel_ui(
        DuplicateGridSlots,
        s000=spin(2), s001=spin(2), s002=spin(1), s003=spin(1.0),
        cmb000=combo(1, "instance"),
    )
    slot = make_slot(DuplicateGridSlots, ui)
    slot.perform_operation([o])
    copies = [x for x in bpy.data.objects if x.type == "MESH" and x is not o]
    check("grid slot 3 copies under an Empty",
          len(copies) == 3 and all(c.parent and c.parent.type == "EMPTY" for c in copies),
          f"n={len(copies)}")

    # ---- hdr_manager: folder scan + apply + live levels ------------------------------------
    # Through the primitives the dropdown composes (_folder_hdrs / _apply_path /
    # _apply_levels): cmb000's full path now re-syncs the whole panel from the scene
    # (_sync_ui_to_scene), which a stub ui cannot stand in for.
    import tempfile
    from tentacle.slots.tools.hdr_manager import HdrManagerSlots

    tmp_dir = tempfile.mkdtemp(prefix="tcl_hdr_")
    img = bpy.data.images.new("hdr_fixture", 8, 4, float_buffer=True)  # 2:1 lat-long
    img.file_format = "HDR"
    hdr_path = os.path.join(tmp_dir, "studio.hdr")
    img.filepath_raw = hdr_path
    img.save()
    open(os.path.join(tmp_dir, "notes.txt"), "w").close()  # must be filtered out

    # No option boxes are built here: the List filters fall back to on, and the render
    # toggle to visible -- the defaults the panel itself uses before they exist.
    ui = NS(
        cmb000=combo(data=None),
        spn_intensity=spin(2.0), spn_exposure=spin(1.0),
        slider000=NS(value=lambda: 90, sliderPosition=lambda: 90),
        spn_diffuse=spin(1.0), spn_specular=spin(1.0),
        spn_resolution=spin(1024), spn_samples=spin(1),
    )
    slot = make_slot(HdrManagerSlots, ui)
    slot.manager = btk.HdrManager()
    slot._render_toggle = slot._viewport_toggle = slot._rotation_value = None

    def _norm(path):
        return os.path.normcase(os.path.abspath(path))

    found = [_norm(p) for p in slot._folder_hdrs(tmp_dir)]
    check("hdr slot scans only environment maps", found == [_norm(hdr_path)],
          f"found={found}")

    messages.clear()
    slot.cmb000(0, combo(data=None))  # nothing picked yet -> silent no-op, world untouched
    check("hdr slot select with no map is a no-op", len(messages) == 0
          and btk.get_world_hdri() is None)

    slot._apply_path(hdr_path)  # the apply a dropdown pick runs
    state = btk.get_world_hdri()
    check("hdr slot applies intensity*2^exposure", state is not None
          and abs(state["strength"] - 4.0) < 1e-6 and abs(state["rotation"] - 90) < 1e-4,
          f"state={state}")

    ui.slider000 = NS(value=lambda: 180, sliderPosition=lambda: 180)  # live level update
    slot.slider000(180, None)
    check("hdr slot live rotation update",
          abs(btk.get_world_hdri()["rotation"] - 180) < 1e-4)

    os.remove(hdr_path)
    os.remove(os.path.join(tmp_dir, "notes.txt"))
    os.rmdir(tmp_dir)

    # ---- curtain: generated rail + rail-from-curve through the real slot reader ---------
    from tentacle.slots.tools.curtain import CurtainSlots

    def curtain_ui(**over):
        base = dict(
            s000=spin(2.0), s001=spin(6.0), s002=spin(0.0), s003=spin(5),
            s004=spin(0.4), s005=spin(1.5), s006=spin(2.5), s007=spin(0.5),
            s008=spin(0.0), s009=spin(8.0), s010=spin(0), s011=spin(0.0),
            s012=spin(0.0), s013=spin(0.0), s014=spin(0.0), s015=spin(0),
            s016=spin(0.0), s017=spin(0.0), s018=spin(0.25), s019=spin(0.0),
            s020=spin(0.0), s021=spin(0), s022=spin(0.0), s023=spin(0.0),
            s024=spin(0), s025=spin(0.0), s026=spin(0.0), s027=spin(0.0),
            chk001=chk(False), chk004=chk(False), chk005=chk(True),
        )
        base.update(over)
        return panel_ui(CurtainSlots, **base)  # a field the .ui lacks fails loudly

    def curtain_slot():
        slot = make_slot(CurtainSlots, curtain_ui())
        # The state __init__ owns (make_slot skips it): no curtain made yet, no
        # generated driver rail.
        slot.last_curtain, slot._driver, slot._generated = None, None, False
        return slot

    reset()
    slot = curtain_slot()
    slot.perform_operation([])  # nothing selected -> rail generated from the fields
    curtain = bpy.data.objects.get(slot.last_curtain or "")
    check("curtain slot builds from the generated rail",
          curtain is not None and len(curtain.data.vertices) > 100,
          f"created={slot.last_curtain}")
    xs = [v.co.x for v in curtain.data.vertices]
    check("curtain spans the dialed width",
          abs(min(xs) + 3.0) < 0.5 and abs(max(xs) - 3.0) < 0.5,
          f"x {min(xs):.2f}..{max(xs):.2f}")

    btk.CoreUtils.select([])
    btk.Preview.apply_result_selection(chk(True), slot.last_curtain)  # Select Result
    check("curtain Select Result selects the curtain",
          bpy.context.view_layer.objects.active == curtain
          and curtain.select_get())

    reset()
    bpy.ops.curve.primitive_bezier_curve_add()
    curve = bpy.context.active_object
    slot = curtain_slot()
    slot.perform_operation([curve])  # selected curve becomes the rail
    curtain = bpy.data.objects.get(slot.last_curtain or "")
    check("curtain slot drapes from a selected curve",
          curtain is not None and len(curtain.data.vertices) > 100)

except Exception:
    traceback.print_exc()
    lines.append("FAIL unhandled exception")

print("\n".join(lines))
ok = all(line.startswith("OK") for line in lines) and lines
print(f"===RESULT: {'PASS' if ok else 'FAIL'}=== ({sum(1 for line in lines if line.startswith('OK'))}/{len(lines)})")
