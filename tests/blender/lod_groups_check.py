"""LOD Groups panel checks in a real Blender: the shared panel (``tentacle/slots/tools/lod_groups.py``)
over blendertk's ``LodUtils``.

Requires a real Blender binary (it ``import bpy``), so it is **not** a CI/unittest target -- the
``blender/`` subdir and the non-``test_`` name keep it out of auto-discovery. Run it against a
*fresh* Blender (never an existing session)::

    blender --background --factory-startup --python tentacle/tests/blender/lod_groups_check.py

or ``python tentacle/tests/run_tests.py lod_groups --in-blender``.

The panel is the real one (its ``.ui`` through a Switchboard, offscreen Qt) with ``tk = blendertk``:
what its buttons, its table and its menu do to the scene is read back from ``bpy``. The engine's own
cases are ``blendertk/tests/test_lods.py``; the panel's, over a fake toolkit, ``test_lod_groups_panel.py``.
"""

import os
import sys
import traceback
from pathlib import Path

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


def _run_panel_checks():
    lines = []

    def check(label, cond, detail=""):
        ok = bool(cond)
        lines.append(f"{'OK' if ok else 'FAIL'}: {label}" + (f" | {detail}" if detail and not ok else ""))
        return ok

    import bpy
    from qtpy import QtWidgets

    import blendertk as btk
    import pythontk as ptk
    from uitk import Switchboard

    from tentacle.slots._slots import Slots
    from tentacle.tcl import Tcl

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def settle():
        for _ in range(8):
            app.processEvents()

    def reset():
        bpy.ops.object.select_all(action="DESELECT")
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj, do_unlink=True)

    def sphere(name, subdivisions, x=0.0):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdivisions, location=(x, 0.0, 0.0))
        obj = bpy.context.active_object
        obj.name = name
        return obj

    def tris(obj):
        return sum(len(polygon.vertices) - 2 for polygon in obj.data.polygons)

    def levels(group):
        return sorted(group.children, key=lambda obj: obj.name)

    Slots._legacy_repeat_last_migrated = True  # no shortcut store to migrate in a throwaway run
    sb = Switchboard()
    Tcl.register_shared(sb)
    sb.tk = btk
    said = []
    sb.message_box = lambda text, *args, **kwargs: said.append(text)
    ui = sb.get_ui("lod_groups")
    slots = sb.get_slots_instance(ui)
    table = ui.tbl_groups

    def cells():
        return [[table.item(r, c).text() for c in range(table.columnCount())] for r in range(table.rowCount())]

    def row_of(base):
        return next(r for r in range(table.rowCount()) if table.item(r, 0).text() == base)

    # ---- Create
    reset()
    ui.show()
    settle()
    hidden = [name for name in ("chk000", "chk001", "chk002") if getattr(ui, name).isHidden()]
    check("the three Preserve switches are hidden: Blender's reduction takes none", len(hidden) == 3, hidden)
    check("Create reads each level's target and its unit, and no switch Blender does not honor", slots.options() == {"targets": [50.0, 25.0], "unit": "percent", "deviation": [2.0], "part_deviation": None, "part_thinning": ptk.LodChain.BY_SIGHT}, slots.options())
    check("Part Thinning and Part Deviation show, blank: each level's own", all(not field.isHidden() and field.text() == "" for field in (ui.txt004, ui.txt005)), (ui.txt004.text(), ui.txt005.text()))
    check("Targets is one field that says its unit", ui.txt000.prefix == "Targets:" and ui.txt000.text() == "50%, 25%", (ui.txt000.prefix, ui.txt000.text()))
    check("Mesh Deviation shows under the targets, with its own value", not ui.txt003.isHidden() and ui.txt003.text() == "2", ui.txt003.text())
    create_height = ui.height()
    check("the Create page stands at its rows' height", create_height == ui.sizeHint().height(), (create_height, ui.sizeHint().height()))

    slots.b000()
    check("Generate LODs with nothing selected makes nothing", not bpy.data.objects and not any("Created" in text for text in said), said)

    ball = sphere("ball", 4)
    btk.CoreUtils.select([ball])
    ui.txt000.setText("50%, 25%")
    said.clear()
    slots.b000()
    group = bpy.data.objects.get("ball")
    made = levels(group) if group is not None else []
    counts = [tris(obj) for obj in made]
    check(
        "Generate LODs makes ball over ball_LOD0..2, each level lighter",
        group is not None and group.type == "EMPTY" and [obj.name for obj in made] == ["ball_LOD0", "ball_LOD1", "ball_LOD2"]
        and counts == sorted(counts, reverse=True) and len(set(counts)) == 3,
        ([obj.name for obj in made], counts),
    )
    check("and says how many groups it made", any("Created" in text and "1" in text for text in said), said)

    # ---- Create, each level to a triangle count
    drum = sphere("drum", 4, x=-4.0)
    btk.CoreUtils.select([drum])
    settle()
    ui.txt000.setText("200, 1000")
    said.clear()
    slots.b000()
    check("counts that do not fall are said and nothing is made", bpy.data.objects.get("drum") is drum and any("lower than the last" in text for text in said), said)
    ui.txt000.setText("1000, 200")
    said.clear()
    slots.b000()
    drums = levels(bpy.data.objects["drum"])
    counts = [tris(obj) for obj in drums]
    check(
        "Generate LODs makes each level to the triangle count typed for it",
        [obj.name for obj in drums] == ["drum_LOD0", "drum_LOD1", "drum_LOD2"] and abs(counts[1] - 1000) <= 100 and abs(counts[2] - 200) <= 20,
        ([obj.name for obj in drums], counts),
    )
    for obj in drums + [bpy.data.objects["drum"]]:
        bpy.data.objects.remove(obj, do_unlink=True)
    ui.txt000.setText("50%, 25%")
    settle()
    check("a % in the field makes its list percents again", slots.options() == {"targets": [50.0, 25.0], "unit": "percent", "deviation": [2.0], "part_deviation": None, "part_thinning": ptk.LodChain.BY_SIGHT}, slots.options())

    hand = [sphere(name, subdivisions, x=4.0) for name, subdivisions in (("crate_low", 2), ("crate_high", 4), ("crate_mid", 3))]
    btk.CoreUtils.select(hand)
    said.clear()
    slots.b001()
    grouped = [row for row in btk.LodUtils.groups() if row["base"] != "ball"]
    order = [tris(obj) for obj in grouped[0]["nodes"]] if grouped else []
    check(
        "Group Selected as Levels groups hand-made meshes, most triangles first, reducing nothing",
        len(grouped) == 1 and order == [1280, 320, 80] and not grouped[0]["issues"],
        (order, grouped[0]["issues"] if grouped else None),
    )
    check("and names the group it made", any("Grouped" in text and "3" in text for text in said), said)

    # ---- Manage
    ui.tabs.set_current_key("manage")
    settle()
    listed = cells()
    check("Manage lists both groups, three levels each, valid", len(listed) == 2 and all(row[1] == "3" and row[3] == "ok" for row in listed), listed)
    check("a switch column reads the default ladder, in percent", listed[row_of("ball")][2].replace(" ", "") == "50,25", listed)
    check("a first visit gives Manage the height its table asks for", ui.height() == ui.sizeHint().height() > create_height, (ui.height(), ui.sizeHint().height(), create_height))

    table.item(row_of("ball"), slots.SWITCH_COLUMN).setText("40, 10")
    settle()
    stored = [round(height, 6) for height in btk.LodUtils.heights(group, 3)]
    check("an edited Switch % cell sets the group's heights", stored == [0.4, 0.1, 0.0], stored)
    check("and the cell shows what was stored", cells()[row_of("ball")][2].replace(" ", "") == "40,10", cells())

    table.item(row_of("ball"), slots.SWITCH_COLUMN).setText("10, 40")
    settle()
    check(
        "numbers that do not fall are refused and the heights kept",
        [round(height, 6) for height in btk.LodUtils.heights(group, 3)] == [0.4, 0.1, 0.0]
        and cells()[row_of("ball")][2].replace(" ", "") == "40,10",
        (btk.LodUtils.heights(group, 3), cells()),
    )

    bpy.ops.object.select_all(action="DESELECT")
    table.selectRow(row_of("ball"))
    settle()
    picked = [obj.name for obj in bpy.context.selected_objects]
    check("highlighting a row selects its group in the scene", picked == ["ball"], picked)

    slots.reset_heights()
    settle()
    check("Reset Heights returns the highlighted group to the default ladder", [round(h, 6) for h in btk.LodUtils.heights(group, 3)] == [0.5, 0.25, 0.0], btk.LodUtils.heights(group, 3))

    # ---- Rebuild Levels: the highlighted group's lower levels, remade to Create's targets
    button = lambda name: table.menu.findChild(QtWidgets.QPushButton, name)  # noqa: E731
    btk.LodUtils.set_heights(group, [0.4, 0.1, 0.0])
    slots._fit_menu()
    check("the menu offers Rebuild Levels on a group of named levels", button("rebuild_levels") is not None and button("rebuild_levels").isEnabled())
    ui.txt000.setText("30%, 10%")
    slots.rebuild_levels()
    settle()
    total, counts = tris(levels(group)[0]), [tris(obj) for obj in levels(group)]
    check(
        "Rebuild Levels remakes the levels under LOD0 to Create's targets",
        len(counts) == 3 and abs(counts[1] - total * 0.3) <= total * 0.03 and abs(counts[2] - total * 0.1) <= total * 0.01,
        (total, counts),
    )
    check("a rebuild to as many levels keeps the switch heights", [round(h, 6) for h in btk.LodUtils.heights(group, 3)] == [0.4, 0.1, 0.0], btk.LodUtils.heights(group, 3))
    check("and the footer says what was rebuilt", ui.footer.statusText() == "Rebuilt 1 group.", ui.footer.statusText())
    ui.txt000.setText("40%, 10%, 5%")
    slots.rebuild_levels()
    settle()
    check("a longer list adds a level, and the table reads it", [obj.name for obj in levels(group)] == ["ball_LOD0", "ball_LOD1", "ball_LOD2", "ball_LOD3"] and cells()[row_of("ball")][1] == "4", ([obj.name for obj in levels(group)], cells()))
    check("the rebuilt group reads ok", cells()[row_of("ball")][3] == "ok", cells())
    ui.txt000.setText("10%, 40%")
    said.clear()
    slots.rebuild_levels()
    settle()
    check("targets that do not fall are said and the levels kept", len(levels(group)) == 4 and any("No level rebuilt" in text for text in said), said)
    ui.txt000.setText("50%, 25%")

    # ---- A group's levels, removed and added in its row
    kept = levels(group)
    table.item(row_of("ball"), slots.LEVELS_COLUMN).setText("3")
    settle()
    check(
        "a lower LODs count removes the lowest level and says so",
        [obj.name for obj in levels(group)] == ["ball_LOD0", "ball_LOD1", "ball_LOD2"] and ui.footer.statusText() == "ball: LOD3 removed."
        and cells()[row_of("ball")][1] == "3",
        ([obj.name for obj in levels(group)], ui.footer.statusText(), cells()),
    )
    switches = cells()[row_of("ball")][2].replace(" ", "").split(",")
    table.item(row_of("ball"), slots.SWITCH_COLUMN).setText(switches[1])
    settle()
    left = levels(group)
    check(
        "a value deleted from Switch % removes its level, and the one below moves up",
        [obj.name for obj in left] == ["ball_LOD0", "ball_LOD1"] and left[1] is kept[2] and ui.footer.statusText() == "ball: LOD1 removed."
        and cells()[row_of("ball")][2].replace(" ", "") == switches[1],
        ([obj.name for obj in left], ui.footer.statusText(), cells()),
    )
    table.item(row_of("ball"), slots.SWITCH_COLUMN).setText("")
    settle()
    check("the last level under LOD0 stays", len(levels(group)) == 2 and "keeps a level under LOD0" in ui.footer.statusText(), ui.footer.statusText())
    before = [tris(obj) for obj in levels(group)]
    ui.txt003.setText("")  # no check: the level stands at the count asked
    table.item(row_of("ball"), slots.LEVELS_COLUMN).setText("3")
    settle()
    ui.txt003.setText("2")
    grown = levels(group)
    counts = [tris(obj) for obj in grown]
    check(
        "a higher LODs count adds a level below, at half the last, and keeps the ones there",
        len(grown) == 3 and grown[1] is left[1] and counts[:2] == before and abs(counts[2] - before[1] / 2) <= before[1] * 0.06
        and ui.footer.statusText() == "ball: 1 level added." and cells()[row_of("ball")][3] == "ok",
        (counts, before, ui.footer.statusText(), cells()),
    )
    table.item(row_of("ball"), slots.LEVELS_COLUMN).setText("many")
    settle()
    check("a LODs cell that is no count is refused and restored", cells()[row_of("ball")][1] == "3" and "2 to 8 levels" in ui.footer.statusText(), (cells(), ui.footer.statusText()))

    # ---- Mesh Deviation: its own limit, and the target where none is typed
    ui.tabs.set_current_key("create")
    settle()
    drum = sphere("drum", 4, x=-4.0)
    btk.CoreUtils.select([drum])
    ui.txt000.setText("")
    ui.txt003.setText("1, 4")
    said.clear()
    slots.b000()
    drums = levels(bpy.data.objects["drum"]) if bpy.data.objects["drum"].type == "EMPTY" else []
    strays = [btk.Components.get_surface_deviation(obj, drums[0]) for obj in drums[1:]]
    counts = [tris(obj) for obj in drums]
    check(
        "with no target, each max deviation makes the lightest level within it",
        len(drums) == 3 and strays[0] <= 1.01 and strays[1] <= 4.01 and counts == sorted(set(counts), reverse=True),
        (counts, strays, said),
    )
    for obj in drums + [bpy.data.objects["drum"]]:
        bpy.data.objects.remove(obj, do_unlink=True)
    ui.txt000.setText("50%, 6%")
    ui.txt003.setText("")
    check("a blank Mesh Deviation asks for no check", slots.options()["deviation"] is None, slots.options())
    bare = sphere("bare", 4, x=-8.0)
    btk.CoreUtils.select([bare])
    said.clear()
    slots.b000()
    bares = levels(bpy.data.objects["bare"])
    check(
        "and each level is then made as typed, whatever its shape",
        len(bares) == 3 and tris(bares[2]) <= tris(bares[0]) * 0.061 and not any("not the" in text for text in said),
        ([tris(obj) for obj in bares], said),
    )
    for obj in bares + [bpy.data.objects["bare"]]:
        bpy.data.objects.remove(obj, do_unlink=True)
    spare = sphere("spare", 4, x=-8.0)
    btk.CoreUtils.select([spare])
    ui.txt003.setText("0.5, 1, 2")
    said.clear()
    slots.b000()
    check(
        "more max deviations than targets are said and nothing is made",
        any("3 max deviations for 2 levels" in text for text in said) and spare.parent is None and spare.name == "spare",
        said,
    )
    bpy.data.objects.remove(spare, do_unlink=True)
    ui.txt000.setText("50%, 25%")
    ui.txt003.setText("2")
    ui.tabs.set_current_key("manage")
    settle()

    # ---- Conform: LOD_<n> containers, as another tool's generator writes them
    holder = bpy.data.objects.new("LOD_Group_1", None)
    bpy.context.scene.collection.objects.link(holder)
    for index, subdivisions in enumerate((3, 2)):
        container = bpy.data.objects.new(f"LOD_{index}", None)
        bpy.context.scene.collection.objects.link(container)
        container.parent = holder
        sphere("wheel", subdivisions, x=8.0).parent = container
    slots.refresh()
    settle()
    container_row = next((r for r in range(table.rowCount()) if slots._row_at(r)["node"] == holder), None)
    check("a container group is listed with a note", container_row is not None and cells()[container_row][3] == "note", cells())
    if container_row is not None:
        table.clearSelection()
        table.selectRow(container_row)
        settle()
        slots._fit_menu()
        check("Rebuild Levels is not offered on containers: Conform comes first", not button("rebuild_levels").isEnabled() and button("conform_selected").isEnabled())
        slots.conform_selected()
        settle()
        names = sorted(obj.name for obj in holder.children)
        check("Conform turns its containers into named levels", names == ["wheel_LOD0", "wheel_LOD1"], names)
        check("and the row then reads ok", cells()[row_of("wheel")][3] == "ok", cells())

    # ---- Each page keeps a height of its own
    ui.resize(ui.width(), 640)
    settle()
    ui.tabs.set_current_key("create")
    settle()
    check("Create returns to its own height after a tall Manage page", ui.height() == create_height, (ui.height(), create_height))
    ui.tabs.set_current_key("manage")
    settle()
    check("and Manage to the height it was left at", ui.height() == 640, ui.height())

    ui.close()
    return lines


if __name__ == "__main__":
    try:
        result_lines = _run_panel_checks()
    except Exception as e:  # pragma: no cover
        traceback.print_exc()
        result_lines = [f"FAIL: harness raised | {e!r}"]

    print("\n".join(result_lines))
    passed = sum(1 for ln in result_lines if ln.startswith("OK"))
    ok = bool(result_lines) and all(ln.startswith("OK") for ln in result_lines)
    print(f"===RESULT: {'PASS' if ok else 'FAIL'}=== ({passed}/{len(result_lines)})")
