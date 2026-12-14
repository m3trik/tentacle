# LOD Groups

![The LOD Groups panel on its Create page: each level's target, the mesh deviation they are held to, the part deviation, what to hold, over Create LODs and Group Selected as Levels](images/lod_groups.png)

<!-- help:lod_groups -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Makes and manages LOD groups, in the names (*name\_LOD0*, *\_LOD1* ...) and switch heights game engines read.

**Create**

- **Targets**: per level, a percent of LOD0 (*50%, 25%*) or a count (*5000*). Blank: the lightest Mesh Deviation allows.
- **Mesh Deviation**: how far a level may stray: one value, one per level, or blank. Targets past it are raised.
- **Part Deviation**: how far a combined mesh's small part may stray before a level drops it.
- **Create LODs**: each selected mesh becomes LOD0 over reduced copies.
- **Presets** (header menu) keep these settings.
- **Group Selected as Levels**: modeled meshes become one group, detailed first.

**Manage**

- The scene's groups; hover for triangles.
- Double-click: **LODs** adds or removes levels, **Switch %** edits; a deleted value removes its level.
- Right-click: **Rebuild Levels**, **Conform**, **Reset Heights**.

> The **Scene Exporter** ships these; its LODs row picks levels.

> Skinned, animated or instanced meshes need modeled levels.
<!-- /help:lod_groups -->

Opened from the option box of **Create LODs** on the Subdivision menu, in Maya and Blender. The button itself makes the
groups in one click, with the settings last left here.

## What sets it apart

- **One convention, read everywhere.** A group is a node `<name>` over `<name>_LOD0`, `_LOD1` ..., with its switch
  heights stored on it: Maya's LOD Group node, an Empty in Blender.
- **The whole scene in one list.** Every group, with what keeps it from shipping: a missing level, a level no
  lighter than the one above, levels with no node of their own.
- **No level breaks the mesh.** Each level is held to a Mesh Deviation from LOD0 that you set, and one that strays
  past it is made again at the lightest count that holds.
- **A combined mesh is judged part by part.** A wiper a level crumpled is left out; a large part that strayed is
  made again on its own.
- **A group is edited in its row.** A new level count, or a deleted switch value, adds or removes levels; the
  levels that stay are never remade.
- **It adopts other tools' groups.** **Conform** turns the `LOD_0`, `LOD_1` containers of Maya's Generate LOD Meshes
  and Houdini into named levels.

## How it behaves

- **Targets** is one field: one falling number per level under LOD0 (7 at most). `50%, 25%`
  keeps half of LOD0's triangles, then a quarter (a `%` anywhere: percents);
  `5000, 1000` are triangle counts.
- **Mesh Deviation** is how far a level may stray from LOD0's surface, in percent of the mesh's size, read at the
  farthest point. 2 by default. One number holds every level; several
  (`0.5, 1, 2`) hold a level each, the last standing for the levels after it, and never fall. Blank: nothing is
  measured.
- **Blank Targets ask for the lightest levels**: each Mesh Deviation value makes a level, the fewest triangles
  within it. A value no lighter level meets is passed over.
- **A list you use again is pinned** on its field; the header menu's **Presets** keep Create's settings by name.
- **A level past its Mesh Deviation is raised** to the lightest count that holds, and said. It is the mesh's last
  unless a lower level has a looser limit.
- **A large part of a combined mesh** (over a tenth of its size) that strays past the level's Mesh Deviation,
  read of the part's own size, is made again on its own from LOD0 with the fewest triangles that hold, so a
  level can end heavier than typed; one brought up to the weight of the level above is not kept.
- **Part Deviation** (8) is how far a small part (a wiper, a bolt) may stray from its own shape, in percent of
  its size, before a level is left without it, unless its absence would show more or it still closes another
  part's opening (a lamp in its socket). Blank: every part stays.
- **One list serves a mixed selection.** A percent is of each mesh's own LOD0; a count a mesh does not exceed is
  skipped for it.
- **LODs and Switch % are edited in the row** (Manage, double-click). A lower **LODs** count removes the lowest
  levels; a higher one adds levels below, each half the triangles of the one above, reduced from LOD0 with
  Create's settings. Deleting a **Switch %** value removes the level that came in at it.
- **Rebuild Levels** (Manage, right-click) remakes the highlighted groups' levels from LOD0 with Create's
  settings, hand-modeled ones too. Each level left switches where it did. **Conform** a container group first.
- **Switch %** is the screen height below which a level hands over to the next: at `50, 25` LOD0 draws down to
  half the screen's height.
- **Preserve** (Maya only). **Borders** is on; **Hard Edges** and **UV Borders** are off: either makes a level
  stray further at the same count.
- **A mesh reduces no further than its pieces allow**: the first level over its target is its last.
- **Imported normals are rebuilt on each level**, soft under 30 degrees; LOD0 keeps its own.
- **A level is a static copy**: a skinned, animated, instanced, referenced or linked mesh is left alone and
  named in the log.
- **Nothing moves**: the group sits where the mesh's parent space was. Each change is one undo step.
- **Percent levels stop at a floor** of 64 triangles; a triangle count is taken as typed, down to 4.
- **A Maya LOD Group switching by distance** is noted; setting heights switches it by screen height.
- **Group Selected as Levels** in Blender, where a selection has no order, takes the heaviest first.

## Scripting

```python
import mayatk as mtk
import pythontk as ptk

(group,) = mtk.LodUtils.generate(["crate"], targets=[5000, 1000], unit="triangles", deviation=[1, 2])
mtk.LodUtils.set_heights(group, [0.6, 0.3, 0.0])  # fractions of the screen height, the cull last
mtk.LodUtils.rebuild([group], targets=[50, 20, 5])  # percent of LOD0: three levels under it, each within 2%
mtk.LodUtils.rebuild([group], targets=ptk.LodChain.LIGHTEST, deviation=[0.5, 1, 2])  # the lightest within each
mtk.LodUtils.remove_levels(group, [2])  # LOD2 goes; LOD3 takes its number
mtk.LodUtils.add_levels(group, 2)  # two more below
print(mtk.Components.get_surface_deviation(f"{group}|crate_LOD1", f"{group}|crate_LOD0"))  # percent of the mesh's size
mtk.LodUtils.rebuild([group], targets=[50, 20], part_deviation=ptk.MeshReduction.PART_LIMIT)  # small parts past 8% left out
for row in mtk.LodUtils.groups():
    print(row["base"], row["triangles"], row["heights"], row["issues"])
```

## Links

- [Scene Exporter](scene_exporter.md): ships the groups listed here; its LODs row picks the levels.
