"""Manual harness for tentacle.slots.duplicate (the composed Duplicate page) in
Blender -- the linked-duplicate ("instance") tools over the real ``btk``.

Requires a real Blender binary, so it is **not** a CI/unittest target -- the
``blender/`` subdir + non-``test_`` name keep it out of auto-discovery (same
convention as ``panel_slots_check.py``). Run against a *fresh* Blender (never
an existing session)::

    blender --background --factory-startup --python tentacle/tests/blender/duplicate_check.py

Mirrors ``tests/test_duplicate.py`` (whose Maya class drives the real ``mtk``)
with real ``bpy.data`` objects and fake option-box widgets
(``DuplicateSlots.__new__`` bypasses ``__init__`` and ``sb.tk`` is ``btk``); Auto
Instance's option menu is the real one.

The tb001 cases prove, against real ``bpy``, the bug class once fixed on the
Maya side: "Select Instanced Objects" must keep the originally selected
object(s) in the final selection alongside their instances.
"""
import sys
import os
import contextlib
import logging
import traceback
from pathlib import Path
from types import SimpleNamespace as NS

MONO = Path(__file__).resolve().parents[3]
for pkg in ("pythontk", "uitk", "tentacle", "blendertk"):
    p = str(MONO / pkg)
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)

# A throwaway Blender: keep its settings off the developer's live uitk stores.
from uitk.testing import TestSandbox  # noqa: E402

try:
    TestSandbox.activate()
except ImportError:  # a first launch: tentacle provisions Qt as it imports
    from tentacle import tcl_blender  # noqa: E402, F401

    TestSandbox.activate()

lines = []


def check(name, cond, detail=""):
    lines.append(f"{'OK  ' if cond else 'FAIL'} {name}{(' | ' + detail) if detail else ''}")


def fake_menu(**widgets):
    """chk* -> isChecked() stand-in, s* -> value() stand-in."""
    ns = NS()
    for name, value in widgets.items():
        attr = "value" if name.startswith("s") else "isChecked"
        setattr(ns, name, NS(**{attr: (lambda v: lambda: v)(value)}))
    return ns


def fake_widget(**widgets):
    return NS(option_box=NS(menu=fake_menu(**widgets)))


try:
    import bmesh
    import bpy
    import blendertk as btk
    import pythontk as ptk
    from tentacle import tcl_blender  # noqa: F401 — provisions Qt (qtpy/PySide6) for slot imports
    from tentacle.slots.duplicate import DuplicateSlots

    def make_slot():
        slot = DuplicateSlots.__new__(DuplicateSlots)
        captured = []
        slot.sb = NS(
            message_box=lambda *a, **k: captured.append((a, k)),
            messages=captured,
            tk=btk,
            # Auto Instance reports through the switchboard's logger.
            logger=logging.getLogger("duplicate_check"),
            progress=lambda **_: contextlib.nullcontext(lambda *a, **k: True),
            progress_adapter=lambda update: update,
        )
        return slot

    def reset():
        bpy.ops.object.select_all(action="DESELECT")
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o, do_unlink=True)

    def cube(name, loc):
        bpy.ops.mesh.primitive_cube_add(location=loc)
        o = bpy.context.active_object
        o.name = name
        return o

    def select_only(*objs):
        btk.CoreUtils.select(list(objs))

    TB000 = dict(chk000=False, chk001=True, chk002=True, chk012=False, chk013=False)

    # ---- tb000: Convert to Instances — gating + real linked-duplicate result ----
    reset()
    slot = make_slot()
    slot.tb000(fake_widget(**TB000))
    check("tb000: nothing selected warns", bool(slot.sb.messages))

    slot = make_slot()
    a = cube("tb000_a", (0, 0, 0))
    select_only(a)
    slot.tb000(fake_widget(**TB000))
    check("tb000: single selection warns", bool(slot.sb.messages), str(slot.sb.messages))
    check("tb000: single selection creates no instance", a.data.users == 1)

    slot = make_slot()  # fresh sb.messages: the prior warning must not leak in
    b = cube("tb000_b", (3, 0, 0))
    select_only(b, a)
    bpy.context.view_layer.objects.active = a  # a = source (the active object)
    slot.tb000(fake_widget(**TB000))
    check("tb000: 2 objects, no warning", not slot.sb.messages, str(slot.sb.messages))
    check("tb000: target now shares the active object's data", b.data == a.data)

    # chk012 (Retain Relative Scale) / chk013 (Non-Uniform) reach the engine.
    reset()
    slot = make_slot()
    src = cube("tb000_scale_src", (0, 0, 0))          # 2 x 2 x 2
    tgt = cube("tb000_scale_tgt", (5, 0, 0))
    for v in tgt.data.vertices:                       # 2 x 4 x 4, baked into the mesh
        v.co.y *= 2.0
        v.co.z *= 2.0
    bpy.context.view_layer.update()
    select_only(src, tgt)
    bpy.context.view_layer.objects.active = src
    slot.tb000(fake_widget(**dict(TB000, chk002=False, chk012=True, chk013=True)))
    check("tb000: chk012+chk013 -> non-uniform retained scale",
          abs(tgt.scale.y / tgt.scale.x - 2.0) < 1e-3
          and abs(tgt.scale.z / tgt.scale.x - 2.0) < 1e-3,
          f"scale={tuple(round(v, 4) for v in tgt.scale)}")

    # ---- tb001: Select Instanced Objects — the bug class fixed on the Maya side ----
    reset()
    slot = make_slot()
    src = cube("tb001_src", (0, 0, 0))
    other = cube("tb001_other", (3, 0, 0))
    other.data = src.data  # linked duplicate == Maya-style "instance"
    select_only(src)

    slot.tb001(fake_widget(chk003=False))
    selected = set(bpy.context.view_layer.objects.selected)
    check(
        "tb001: original selection kept alongside its instance",
        {src, other} <= selected,
        f"selected={sorted(o.name for o in selected)}",
    )

    # Non-instanced selection -> warn, not a silent no-op re-select of itself.
    reset()
    slot = make_slot()
    lonely = cube("tb001_lonely", (0, 0, 0))
    select_only(lonely)
    slot.tb001(fake_widget(chk003=False))
    check("tb001: non-instanced selection warns", bool(slot.sb.messages))

    # All Instanced Objects -> scene-wide, ignores the current selection.
    reset()
    slot = make_slot()
    x = cube("tb001_scene_x", (0, 0, 0))
    y = cube("tb001_scene_y", (3, 0, 0))
    y.data = x.data
    other_lonely = cube("tb001_scene_lonely", (6, 0, 0))
    select_only(other_lonely)
    slot.tb001(fake_widget(chk003=True))
    selected = set(bpy.context.view_layer.objects.selected)
    check(
        "tb001: All Instanced selects the scene-wide instanced pair",
        {x, y} <= selected and other_lonely not in selected,
        f"selected={sorted(o.name for o in selected)}",
    )

    # ---- tb002: Auto Instance — forwards the option box; the engine selects ----
    # AutoInstancer's matching (and run_once's select=True) is covered by
    # blendertk's test_auto_instancer.py; this pins the slot-layer forwarding
    # and messages, so btk.AutoInstancer.run_once is monkeypatched.
    reset()
    slot = make_slot()
    captured = []

    def fake_run_once(nodes, **kwargs):
        captured.append((nodes, kwargs))
        return [], btk.AutoInstancer.default_summary()

    original_run_once = btk.AutoInstancer.run_once
    btk.AutoInstancer.run_once = fake_run_once
    try:
        slot.tb002(fake_widget(
            s000=0.001, chk004=True, chk014=True, chk006=False, chk007=False,
            chk008=False, chk009=True, chk010=True, chk011=True, s001=10000.0,
        ))
        check(
            "tb002: forwards nodes=None + the option box + select=True",
            len(captured) == 1 and captured[0][0] is None
            and captured[0][1]["tolerance"] == 0.001
            and captured[0][1]["check_uvs"] is True
            and captured[0][1]["select"] is True
            and captured[0][1]["return_summary"] is True,
            str(captured),
        )
        check(
            "tb002: no matches warns instead of a silent no-op",
            bool(slot.sb.messages) and "No matching geometry found" in str(slot.sb.messages[-1]),
            str(slot.sb.messages),
        )
    finally:
        btk.AutoInstancer.run_once = original_run_once

    # ---- tb002: its option menu on the real page, opened unseen ----
    from tentacle.testing import PanelStage

    with PanelStage.open_tool("duplicate") as stage:  # an "off" of the box's old name
        stage.panel.settings.setValue("chk005/toggled", False)
        stage.panel.settings.sync()
    with PanelStage.open_tool("duplicate") as stage:
        menu = stage.find("tb002").option_box.menu
        menu.show_as_popup()
        box = menu.chk014
        check(
            "tb002: Check UVs shows in the option menu, and is on",
            box.isVisible() and box.isEnabled() and box.isChecked()
            and box.text() == "Check UVs",
            f"visible={box.isVisible()} on={box.isChecked()} {box.text()!r}",
        )
        stage.panel.settings.remove("chk005/toggled")

    # ---- tb002: a real run stopped in its midst, and before it changed anything ----
    reset()
    for i in range(6):
        ball = cube(f"ball{i}", (9 * i, 0, 0))
        mesh, size = bpy.data.meshes.new(f"ball{i}"), 1 + i // 3
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=size)
        bm.to_mesh(mesh)
        bm.free()
        ball.data = mesh
    balls = [bpy.data.objects[f"ball{i}"] for i in range(6)]
    select_only(*balls)
    bpy.ops.ed.undo_push(message="before")
    for stage, words, left in (
        ("Comparing meshes", "before it changed anything", 6),
        ("Making instances", "one Undo takes it back", 4),
    ):
        slot = make_slot()
        slot.sb.progress_adapter = lambda update: lambda done, _, at: at != stage or not done
        try:
            slot.tb002(fake_widget(
                s000=0.001, chk004=True, chk014=True, chk006=False, chk007=False,
                chk008=False, chk009=True, chk010=True, chk011=True, s001=10000.0,
            ))
            ended = "finished"
        except ptk.OperationCancelled:
            ended = "stopped"
        made = len({bpy.data.objects[f"ball{i}"].data for i in range(6)})
        check(f"tb002: stopped at {stage}, it says what that left",
              ended == "stopped" and made == left and words in str(slot.sb.messages),
              f"{ended} {made} {slot.sb.messages}")
    bpy.ops.ed.undo()
    made = len({bpy.data.objects[f"ball{i}"].data for i in range(6)})
    check("tb002: one undo takes a stopped run back", made == 6, str(made))

    # ---- b005: Uninstance ----
    reset()
    slot = make_slot()
    src2 = cube("b005_src", (0, 0, 0))
    other2 = cube("b005_other", (3, 0, 0))
    other2.data = src2.data
    select_only(other2)
    slot.b005()
    check("b005: uninstance makes data single-user", other2.data != src2.data)

    print("\n".join(lines))
    ok = sum(1 for line in lines if line.startswith("OK"))
    print(f"===RESULT: {'PASS' if ok == len(lines) else 'FAIL'}=== ({ok}/{len(lines)})")

except Exception:
    print("HARNESS ERROR:\n" + traceback.format_exc())
    print("===RESULT: FAIL===")
