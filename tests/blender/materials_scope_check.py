"""The Materials panel's scope button in a real Blender: the real ``.ui`` on a real
switchboard over ``blendertk``, drawn offscreen.

Twin of ``tests/test_materials.py`` ``TestTheScopeInMaya``. Run in a fresh Blender::

    blender --background --factory-startup --python tentacle/tests/blender/materials_scope_check.py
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
os.environ["QT_QPA_PLATFORM"] = "offscreen"
# A throwaway Blender: keep its settings off the developer's live uitk stores.
from uitk.testing import TestSandbox  # noqa: E402

try:
    TestSandbox.activate()
except ImportError:  # a first launch: tentacle provisions Qt as it imports
    from tentacle import tcl_blender  # noqa: E402, F401

    TestSandbox.activate()

lines = []


def check(name, cond, detail=""):
    lines.append(f"{'OK  ' if cond else 'FAIL'} {name}{(' | ' + str(detail)) if detail else ''}")


try:
    import bpy
    import blendertk as btk
    from qtpy import QtCore, QtTest, QtWidgets

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    from uitk import Switchboard

    import tentacle
    from tentacle.slots._slots import Slots
    from tentacle.tcl import Tcl

    Slots._legacy_repeat_last_migrated = True  # no migration under test

    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat)
    geos = {}
    for i, name in enumerate(("Crate", "Steel", "Wood")):
        bpy.ops.mesh.primitive_cube_add(location=(3 * i, 0, 0))
        geos[name] = bpy.context.active_object
        btk.MatUtils.assign_mat(geos[name], btk.MatUtils.create_mat("standard", name=name))
    btk.MatUtils.create_mat("standard", name="Old")

    sb = Switchboard(
        ui_source=os.path.join(os.path.dirname(tentacle.__file__), "ui"),
        context_tags={"blender"},  # as the launcher sets it
    )
    Tcl.register_shared(sb)
    sb.tk = btk
    told = []
    sb.message_box = lambda text, *a, **k: told.append(text)
    ui = sb.get_ui("materials")

    def settle():
        for _ in range(6):
            app.processEvents()

    def select(*names):
        """Select, and let Blender send its own update: the panel hears it."""
        btk.CoreUtils.select([geos[n] for n in names])
        bpy.context.view_layer.update()
        settle()

    def pick(scope):
        """Click the filter field's scope button round to *scope*."""
        for _ in ui.slots._SCOPES:
            if ui.slots._scope() == scope:
                return
            QtTest.QTest.mouseClick(ui.slots._scope_button.widget, QtCore.Qt.LeftButton)
            settle()
        raise AssertionError(f"no scope {scope!r}")

    def click(name, col):
        """Click a row's icon."""
        index = ui.tbl000.model().index(ui.slots._row_of(name), col)
        ui.tbl000.scrollTo(index)
        QtTest.QTest.mouseClick(
            ui.tbl000.viewport(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
            ui.tbl000.visualRect(index).center())
        settle()

    def picked():
        return sorted(o.name for o in btk.CoreUtils.selected_objects())

    def listed():
        table = ui.tbl000
        return [table.item(r, 0).text() for r in range(table.rowCount())]

    select()
    ui.show()
    settle()
    check("the panel opens on the scene's materials",
          ui.slots._scope() == "scene"
          and listed() == ["Crate", "Old", "Steel", "Wood"], listed())

    geos["Steel"].hide_set(True)
    pick("visible")
    check("Visible: those on objects that show", listed() == ["Crate", "Wood"], listed())

    # The reported fault (2026-12-22): Select, from a list held to what is visible, took the
    # hidden objects wearing the material too.
    btk.MatUtils.assign_mat(geos["Steel"], "Wood")
    wearers = sorted((geos["Steel"].name, geos["Wood"].name))
    click("Wood", ui.slots.COL_SELECT)
    check("Select under Visible leaves the hidden object", picked() == [geos["Wood"].name], picked())
    bpy.ops.object.mode_set(mode="OBJECT")
    ui.tbl000.selectRow(ui.slots._row_of("Wood"))
    ui.slots.b030()
    check("so does Select Whole Objects", picked() == [geos["Wood"].name], picked())
    geos["Steel"].hide_set(False)
    ui.slots.b030()
    check("and takes it once it shows", picked() == wearers, picked())
    view = btk.CoreUtils.get_view3d_context()
    view = {k: view[k] for k in ("window", "area", "region")}
    select("Wood")
    with bpy.context.temp_override(**view):
        bpy.ops.view3d.localview()
    click("Wood", ui.slots.COL_SELECT)
    check("Select under Visible leaves what Local View leaves out",
          picked() == [geos["Wood"].name], picked())
    bpy.ops.object.mode_set(mode="OBJECT")
    with bpy.context.temp_override(**view):
        bpy.ops.view3d.localview()

    # The reported fault (2026-12-22): the rows followed a change of what shows only once
    # the window was clicked. Nobody touches the panel here: Blender's update tells it.
    def follows():
        bpy.context.view_layer.update()  # the update Blender does once idle
        QtTest.QTest.qWait(ui.slots._VIEW_DELAY_MS * 2)
        settle()
        return listed()

    btk.MatUtils.assign_mat(geos["Steel"], "Steel")
    check("a material assigned elsewhere is listed", follows() == ["Crate", "Steel", "Wood"], listed())
    geos["Crate"].hide_set(True)
    check("the table follows a hide", follows() == ["Steel", "Wood"], listed())
    geos["Crate"].hide_set(False)
    select("Wood")
    with bpy.context.temp_override(**view):
        bpy.ops.view3d.localview()
    check("the table follows Local View", follows() == ["Wood"], listed())
    with bpy.context.temp_override(**view):
        bpy.ops.view3d.localview()
    check("and its end", follows() == ["Crate", "Steel", "Wood"], listed())
    btk.MatUtils.assign_mat(geos["Steel"], "Wood")
    follows()

    submenu = sb.get_ui("materials#submenu")
    geos["Steel"].hide_set(True)
    select("Wood")
    submenu.slots.b003()
    check("Get + Select keeps to the scope", picked() == [geos["Wood"].name], picked())
    geos["Steel"].hide_set(False)
    submenu.slots.b003()
    check("and takes every user that shows", picked() == wearers, picked())
    select("Steel", "Crate")
    pick("selected")
    click("Wood", ui.slots.COL_SELECT)
    check("Select under Selected stays within the selection",
          picked() == [geos["Steel"].name], picked())
    bpy.ops.object.mode_set(mode="OBJECT")
    btk.MatUtils.assign_mat(geos["Steel"], "Steel")
    names = {b.objectName() for b in ui.footer.findChildren(QtWidgets.QPushButton)}
    check("the footer holds the verbs that need no row",
          {"b033", "b014", "b015", "b006"} <= names, names)
    menu = [type(item).__name__ for item in ui.header.menu.get_items()]
    check("the header menu holds the Tools alone: both list filters are Maya's",
          menu == ["ExpandableList"], menu)
    check("the filter field holds the scope button and no menu",
          ui.txt000.option_box.get_menu(create=False) is None)
    select()
    check("Selected, with nothing selected: none, and the footer says so",
          listed() == [] and ui.footer.statusText() == "No materials (Scope: Selected)",
          ui.footer.statusText())
    select("Wood")
    check("Selected follows the scene's selection", listed() == ["Wood"], listed())
    select("Wood", "Crate")
    check("Selected follows a second change", listed() == ["Crate", "Wood"], listed())

    ui.slots._assign_named("Wood")
    settle()
    check("an assign re-reads the list", listed() == ["Wood"], listed())

    bpy.ops.mesh.primitive_cube_add(location=(12, 0, 0))
    geos["Bare"] = bpy.context.active_object
    select("Wood")
    ui.slots.b033()
    check("Objects Without Material stays within the selection",
          btk.CoreUtils.selected_objects() == [geos["Wood"]] and "No matches" in told[-1], told[-1:])
    pick("scene")
    ui.slots.b033()
    check("Objects Without Material over the scene finds the bare one",
          btk.CoreUtils.selected_objects() == [geos["Bare"]])
    ui.close()

except Exception as error:  # noqa: BLE001
    lines.append(f"FAIL setup: {error!r}")
    lines.append(traceback.format_exc())

ok = all(line.startswith("OK") for line in lines)
print("\n===MATERIALS-SCOPE-CHECK===")
print("\n".join(lines))
print(f"===RESULT: {'PASS' if ok else 'FAIL'}===")
