# LOD Groups

![The LOD Groups panel on its Create page, generating from LOD0: each level's target, the mesh deviation they are held to, the part thinning and part deviation, what to hold, then the preset row over Generate LODs](images/lod_groups.png)

<!-- help:lod_groups -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Makes and manages LOD groups, in the names (*name\_LOD0*, *\_LOD1* ...) and switch heights game engines read.

**Create**

- **Generate from LOD0**: each selected mesh becomes LOD0 over reduced copies.
- **Targets**: per level, a percent of LOD0 (*50%, 25%*) or a count (*5000*). Blank: the lightest Mesh Deviation allows.
- **Mesh Deviation**: how far a level may stray. Targets past it are raised.
- **Part Thinning**: how much of its outline a part (a rod) may lose.
- **Part Deviation**: how far a small part may stray.
- A red field: hover for why.
- **Group Selected as Levels**: modeled meshes become one group, detailed first.

**Manage**

- The scene's groups; hover for triangles.
- Double-click: **LODs** adds or removes levels, **Switch %** edits; a deleted value removes its level.
- Right-click: **Rebuild Levels**, **Conform**, **Reset Heights**.

> The **Scene Exporter** ships these; its LODs row picks levels.

> Skinned, animated or instanced meshes need modeled levels.
<!-- /help:lod_groups -->

Opened from **LOD Groups** on the Subdivision menu, in Maya and Blender.

## What sets it apart

- **One convention, read everywhere.** A group is a node `<name>` over `<name>_LOD0`, `_LOD1` ..., its switch heights
  stored on it: Maya's LOD Group node, an Empty in Blender.
- **The whole scene in one list.** Every group, with what keeps it from shipping: a missing level, one no lighter
  than the one above, levels with no node of their own.
- **No level breaks the mesh.** Neither it nor any part of it strays past the Mesh Deviation you set, and
  in a combined mesh no part's texture slips further, unless Part Thinning is 100.
- **A combined mesh is reduced part by part.** Each rod, bolt and duct goes to the lightest form that still looks
  like it, and what a level has left goes to the parts that show it most. A straight pipe loses whole rings and
  sides, and stays round and straight.
- **Presets for common cases**, their values measured on real meshes.
- **It adopts other tools' groups.** **Conform** turns the `LOD_0`, `LOD_1` containers of Maya's Generate LOD Meshes
  and Houdini into named levels.

## How it behaves

### Create

- **Targets**: one falling number per level under LOD0 (7 at most). `50%, 25%` keeps half of LOD0's triangles, then a
  quarter; `5000, 1000` are triangle counts, skipped for a mesh already lighter.
- **Mesh Deviation**: how far a level may stray from LOD0's surface at its farthest point, in percent of the mesh's
  size. One number holds every level; a list (`0.5, 1, 2`), one per level, never falls. Blank: not measured.
- **Blank Targets** make one level for each Mesh Deviation value: the fewest triangles within it.
- **A level past its Mesh Deviation is raised** to the lightest count that holds, and said. It is the last unless a
  lower level has a looser limit.
- **Part Thinning**: how much of its outline, seen from all around, a part may lose, in percent. Blank: 25 at LOD1,
  50 at LOD2, 75 from LOD3 on. Lower it for a mesh seen close; 100 turns it off, and thin parts may collapse.
- **Part Deviation**: how far a small part may stray from its own shape, in percent of its size. Blank: about a third of
  Part Thinning (8, 16, 24 with that blank too). A part over a tenth of the mesh's size is held to Mesh Deviation,
  read of the part's own size.
- **Both take one number, or one per level** (`10, 25, 50`).
- **A part that would sink into what it stands on** is kept rounder, or what it stands on is, unless that costs
  more triangles than the part, or as large a surface of that mesh, has (a thin stamp on a curved casting): it may
  then be hidden.
- **A mesh has a floor**: once each part is at its lightest, a lower target changes nothing, and the level says so.
  Looser Part Thinning and Part Deviation go lower.
- **Preserve** (Maya only): **Borders** on, though a pipe's open end still loses sides with its pipe; **Hard Edges**
  and **UV Borders** off, as holding either makes a level stray further. A level's edges are hard where LOD0's are,
  held or not. A pipe keeps every ring its UVs or colors turn at.
- **The shipped presets** are a starting point: change a field and save it under your own name. Their values change
  with the tool; yours stay.
- **Imported normals are rebuilt on each level**, soft under 30 degrees; LOD0 keeps its own.
- **A level is a static copy**: a skinned, animated, instanced, referenced or linked mesh is left alone and named in
  the log.
- **Percent levels stop** at 64 triangles; a count is taken as typed, down to 4.
- **Group Selected as Levels** in Blender, where a selection has no order, takes the heaviest first.

### Manage

- **LODs**: a lower count removes the lowest levels; a higher one adds levels below, each half the triangles of the
  one above, by Create's settings. The levels that stay are never remade.
- **Switch %**: the screen height below which a level hands over to the next. At `50, 25` LOD0 draws down to half the
  screen's height. Deleting a value removes the level that came in at it.
- **Rebuild Levels** remakes the highlighted groups' levels from LOD0 by Create's settings, hand-modeled ones too.
  Each level left switches where it did. **Conform** a container group first.
- **A Maya LOD Group switching by distance** is noted; setting heights switches it by screen height.
- **Nothing moves**, and each change is one undo step.

## Scripting

```python
import mayatk as mtk
import pythontk as ptk

(group,) = mtk.LodUtils.generate(["crate"], targets=[5000, 1000], unit="triangles", deviation=[1, 2])
mtk.LodUtils.set_heights(group, [0.6, 0.3, 0.0])  # of the screen's height, the cull last
mtk.LodUtils.rebuild([group], targets=[50, 20, 5])  # percent of LOD0: three levels under it, each within 2%
mtk.LodUtils.rebuild([group], targets=ptk.LodChain.LIGHTEST, deviation=[0.5, 1, 2])  # the lightest within each
mtk.LodUtils.remove_levels(group, [2])  # LOD2 goes; LOD3 takes its number
mtk.LodUtils.add_levels(group, 2)  # two more below
mtk.LodUtils.rebuild([group], targets=[50, 20], part_thinning=[6, 12])  # parts keep nearly all of their outline
for row in mtk.LodUtils.groups():
    print(row["base"], row["triangles"], row["heights"], row["issues"])
```

## Links

- [Scene Exporter](scene_exporter.md): ships the groups listed here; its LODs row picks the levels.
