"""Texture Combine panel checks in a real Blender: the shared panel
(``tentacle/slots/tools/texture_combine.py``) over blendertk's ``TextureCombine``.

Requires a real Blender binary (it ``import bpy``), so it is **not** a CI/unittest target -- the
``blender/`` subdir and the non-``test_`` name keep it out of auto-discovery. Run it against a
*fresh* Blender (never an existing session)::

    blender --background --factory-startup --python tentacle/tests/blender/texture_combine_check.py

or ``python tentacle/tests/run_tests.py texture_combine --in-blender``.

The panel is the real one (its ``.ui`` through a Switchboard, offscreen Qt) with ``tk = blendertk``,
its own buttons pressed in Edit Mode, where a mesh gives no UV. The engine's cases are
``blendertk/tests/test_texture_combine.py``; the panel's, over a fake toolkit,
``test_texture_combine_panel.py``.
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

    def attempt(fn):
        """What *fn* raised, or ``None``."""
        try:
            fn()
        except Exception as error:  # noqa: BLE001 -- the check's detail
            return error

    import bpy
    from qtpy import QtWidgets

    import blendertk as btk
    import numpy as np
    import pythontk as ptk
    from uitk import Switchboard

    from tentacle.slots._slots import Slots
    from tentacle.tcl import Tcl

    btk.CoreUtils.ensure_image_deps()  # Blender ships no Pillow
    from PIL import Image

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    artifacts = ptk.TempArtifacts("texture_combine_panel_check", policy="scoped")
    folder = artifacts.dir_path().replace("\\", "/")

    def settle():
        for _ in range(8):
            app.processEvents()

    def plane(name, x, rgb):
        path = f"{folder}/{name}.png"
        Image.fromarray(np.full((32, 32, 3), rgb, np.uint8)).save(path)
        mat = bpy.data.materials.new(f"mat{name}")
        btk.MatUtils.get_node_tree(mat, create=True)
        bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(path)
        mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        bpy.ops.mesh.primitive_plane_add(size=1, location=(x, 0, 0))
        obj = bpy.context.active_object
        obj.name = obj.data.name = name
        obj.data.materials.append(mat)
        return obj

    def edit_mode(mode):
        with btk.CoreUtils.window_context_override():
            bpy.ops.object.mode_set(mode=mode)

    def worn(obj):
        return {obj.material_slots[p.material_index].material.name for p in obj.data.polygons}

    Slots._legacy_repeat_last_migrated = True  # no shortcut store to migrate in a throwaway run
    sb = Switchboard()
    Tcl.register_shared(sb)
    sb.tk = btk
    said = []
    sb.message_box = lambda text, *args, **kwargs: said.append(text)
    ui = sb.get_ui("texture_combine")
    slots = sb.get_slots_instance(ui)

    with btk.CoreUtils.window_context_override():
        bpy.ops.object.select_all(action="SELECT")
        bpy.ops.object.delete()
    a, b = plane("A", 0, (255, 0, 0)), plane("B", 2, (0, 0, 255))
    btk.CoreUtils.select([a, b])
    bpy.context.view_layer.objects.active = b
    ui.show()
    settle()
    ui.t_name.setText("kit")
    ui.t_output.setText(f"{folder}/out")
    ui.cmb_atlas.setCurrentIndex(0)
    ui.cmb_quality.setCurrentIndex(0)

    # ---- the whole panel, from Edit Mode
    edit_mode("EDIT")
    slots._follow_selection(force=True)
    table = ui.tbl_sources
    rows = [table.item(r, 0).text() for r in range(table.rowCount())]
    check("the table reads the selection in Edit Mode", rows == ["matA", "matB"], (rows, slots._error))
    error = attempt(slots.b000)
    check("Combine pressed in Edit Mode combines", error is None and worn(a) == worn(b) == {"kit"}, (error, said))
    check("and says so", any("Combined <b>2 meshes</b> into <b>kit</b>" in text for text in said), said)
    check("Edit Mode is the person's again", b.mode == "EDIT", b.mode)
    check("the set is picked, and its sources read", slots._current_set() == "kit" and slots._inputs is not None and sorted(slots._inputs.sources) == ["matA", "matB"], slots._error)
    said.clear()
    error = attempt(slots.b000)
    check("Update runs from there too", error is None and any("Combined <b>2 meshes</b>" in text for text in said), (error, said))
    said.clear()
    error = attempt(slots.recombine_set)
    check("and Re-combine", error is None and any("Re-combined <b>kit</b>: <b>1 map</b>" in text for text in said), (error, said))
    edit_mode("OBJECT")

    # ---- a restore that cannot give one of them back
    corner = b.data.uv_layers[0].uv[0].vector
    held = corner.copy()
    corner.x += 0.5  # a layout no combine gave it
    said.clear()
    error = attempt(slots.select_set)
    check("Select takes every mesh that shows the set", error is None and sorted(o.name for o in bpy.context.selected_objects) == ["A", "B"], (error, said))
    error = attempt(slots.restore_set)
    check("Restore says what it put back, what it left and why", error is None and len(said) == 1 and "Restored <b>1 mesh</b> of <b>kit</b>" in said[0] and f"Left as it is, and in the set for another Restore until you Forget it:<br>{b.name}: 1 of its faces lie on no one piece" in said[0], (error, said))
    check("and keeps the set picked", slots._current_set() == "kit", slots._current_set())
    b.data.uv_layers[0].uv[0].vector = held
    said.clear()
    error = attempt(slots.restore_set)
    check("until the mesh is back", error is None and worn(b) == {"matB"} and slots._current_set() == "" and "Left" not in "".join(said), (error, said, worn(b)))
    said.clear()
    ui.close()
    artifacts.cleanup()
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
