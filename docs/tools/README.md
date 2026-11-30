# Tools

Every tool, by category, each in the words of its own panel's help card. A linked name opens the tool's guide: the
tool at work, how it runs, and what sets it apart. The logic behind each is a library API a script can call:
[mayatk](https://github.com/m3trik/mayatk) in Maya, [blendertk](https://github.com/m3trik/blendertk) in Blender.

<!-- help:index -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

## Shots

- [Shot Manifest](shot_manifest.md): Check the scene's shots against a build sheet, or review the shots the scene already has: a row per step, its behaviors as chips.
- [Shot Sequencer](shot_sequencer.md): Shots on the ruler, objects as tracks, keys as clips, rows or curves.
- **Shots**: Generation settings, shot properties, and gap control shared by the Shot Manifest and Shot Sequencer.

## Animation

- **Smart Bake**: Finds what drives the scene's animation (constraints, IK, driven keys, expressions, motion paths, driven blend shapes; in Blender, constraints, IK, drivers and driven shape keys) and bakes only that; keyed channels are untouched.
- **Key Stash**: Park keys out of the working animation and bring them back later.
- **Blendshape Animator**: Build a morph between two meshes, add in-between (tween) shapes for custom curve control, edit them, and apply the edits back to the morph (Maya: a blendShape node; Blender: a shape key).
- **Audio Clips**: The scene's audio files, placed on the timeline.

## Rigging

- [Articulated Rig](articulated_rig.md): Rig a prop of rigid parts on hinges, swivels, balls and slides (a desk lamp, a magnifier arm, a boom) as a skeleton that ships: Unity and the WebXR preview pose it, and a hand can grab it there.
- **Tube Rig**: Generate joint rigs along tube-shaped meshes (Blender: an armature's bones).
- **Wheel Rig**: Drive wheel rotation from a control's linear movement.
- **Telescope Rig**: Build a telescoping segment rig: nested segments extend and retract between a base and an end handle, driven by the distance between them.

## Lighting and rendering

- [Lightmap Baker](lightmap_baker.md): Bakes the scene's lighting into lightmaps the engine multiplies with the albedo, read on a second UV set (Maya: Arnold; Blender: Cycles).
- [Light Rigs](light_rig.md): Save the scene's lights as named rigs, swap between them, and restore any one exactly.
- [Shadow Rig](shadow_rig.md): Give a mesh a projected shadow that plays in a game engine: a plane carrying its silhouette, following the light and fading as it stretches.
- **HDR Manager**: Light the scene with an HDR environment map (Maya: an Arnold aiSkyDomeLight + file texture network; Blender: the world shader's Environment Texture).
- **Render Effects**: Key per-object render effects for engine-ready control: an **Opacity Fade** (alpha in the GLB, a Unity controller via FBX) or a **Highlight Pulse** (an additive emissive glow).

## Materials

- [Emissive Groups](emissive_groups.md): Group faces into regions whose glow plays on its own, keyed like any channel and carried into the engine.
- **Game Shader**: Build a complete PBR material from a set of texture maps.
- **Shader Templates**: Save and restore shader networks as reusable templates.
- **Material Updater**: Reconfigure scene materials for a target workflow: resolve each material's texture set, generate the packed maps the preset calls for (ORM / MSAO), and rewire the shading network to the result.
- **Color ID**: Color-code objects through any combination of four channels: the outliner text color, a wireframe tint, vertex colors and an ID material.
- **Substance Bridge**: Run a Substance Painter script, built-in or your own, on the selection (exported first: FBX, or USD per **Format**) or on a project: the one in **Project**, else the one open in Painter.
- **Marmoset Bridge**: Send the selected objects to Marmoset Toolbag.

## UVs and textures

- [Texture Combine](texture_combine.md): Merge several materials into one atlas and one material, in place, or move UVs or textures between meshes.
- **Shell Xform**: Move, flip, rotate, align, orient, and distribute the selected UV shells.
- **RizomUV Bridge**: Round-trip the selected meshes through RizomUV with a Lua preset, or send them one way to keep working there.
- **Texture Path Editor**: Inspect and fix texture paths: every texture in the scene in one table, its path editable in place.

## Scene and export

- [Scene Exporter](scene_exporter.md): Batch-export scene objects to FBX, GLB or USD through configurable task pipelines and saved presets.
- **Hierarchy Sync**: Compare the scene's hierarchy against a reference file, then bring in what is missing or repair what drifted.
- **Reference Manager**: A workspace scene-file manager: browse a project's scene files, open / save / rename / delete them, and reference them into the current scene (Blender: linked libraries).
- **Workspaces**: Browse a directory tree of workspaces and switch between them, or define a project's file rules, in the *workspace.mel* format Maya and Blender share.
- **Channels**: Inspect, edit, lock and key the selected objects' attributes in a spreadsheet-style table, with bulk operations and wheel-scrub editing (Blender: transform channels and custom properties).
- **Naming**: Batch find, rename, and suffix scene objects or files.
- **DCC Bridge**: Send the selected objects to a fresh copy of the other DCC (Blender from Maya, Maya from Blender), which runs the chosen import template.
- **Calculator**: Expression-based calculator with unit conversion and scene time helpers.

## Modeling

- **Bevel**: Add chamfer bevels to the selected polygon edges.
- **Bridge**: Connect two open edge loops with new polygon faces.
- **Mirror**: Mirror selected meshes across an axis, optionally merging seam vertices and discarding the original half.
- **Cut on Axis**: Slice selected meshes along an axis, then optionally delete or mirror the cut half.
- **Snap**: Snap vertices to other vertices, surfaces, or the world grid.
- **Duplicate Linear**: Duplicate selected objects along a linear path with per-copy translate, rotate, and scale offsets.
- **Duplicate Radial**: Duplicate selected objects in a radial / circular pattern around a chosen pivot.
- **Duplicate Grid**: Duplicate selected objects into a 3D grid layout.
- **Curve to Tube**: Sweep a circular profile along the selected curves to build a tube: a smooth NURBS tube (in Blender, a beveled curve) or a polygon mesh.
- **Dynamic Pipe**: Build a pipe-style mesh through a chain of handles: each handle drives one cross-section, and moving a handle in the viewport reshapes the pipe live.
- **Curtain**: Drape a pleated cloth curtain from a **rail**: a selected curve, a mesh edge loop (in Blender: edges selected in Edit Mode) or two or more objects in a row, or a generated straight rail when nothing usable is selected.
- **Image Tracer**: Trace the contours of a raster image into editable curves, then optionally fill them into a mesh.
- **Image to Plane**: Creates textured planes from image files — one plane per image, sized to its aspect ratio, with the image as a new material's Base Color (and opacity when the image has alpha).
- **Exploded View**: Spread selected objects outward from their shared center to inspect interior parts.
<!-- /help:index -->
