# Tools

Every tool, by category, each in the words of its own panel's help card. A linked name opens the tool's guide: the
tool at work, how it runs, and what sets it apart. The logic behind each is a library API a script can call:
[mayatk](https://github.com/m3trik/mayatk) in Maya, [blendertk](https://github.com/m3trik/blendertk) in Blender.

<!-- help:index -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

## Shots

- [Shot Manifest](shot_manifest.md): Check the scene's shots against a build sheet, or review the shots the scene already has: a row per step, its behaviors as chips.
- [Shot Sequencer](shot_sequencer.md): Shots on the ruler, objects as tracks, keys as clips, rows or curves.
- [Shots](shots.md): Generation settings, shot properties, and gap control shared by the Shot Manifest and Shot Sequencer.

## Animation

- [Smart Bake](smart_bake.md): Finds what drives the scene's animation (constraints, IK, driven keys, expressions, motion paths, driven blend shapes; in Blender, constraints, IK, drivers and driven shape keys) and bakes only that; keyed channels are untouched.
- [Key Stash](key_stash.md): Park keys out of the working animation and bring them back later.
- [Blendshape Animator](blendshape_animator.md): Build a morph between two meshes, add in-between (tween) shapes for custom curve control, edit them, and apply the edits back to the morph (Maya: a blendShape node; Blender: a shape key).
- [Audio Clips](audio_clips.md): The scene's audio files, placed on the timeline.

## Rigging

- [Articulated Rig](articulated_rig.md): Rig a prop of rigid parts on hinges, swivels, balls and slides (a desk lamp, a magnifier arm, a boom) as a skeleton that ships: Unity and the WebXR preview pose it, and a hand can grab it there.
- [Tube Rig](tube_rig.md): Generate joint rigs along tube-shaped meshes (Blender: an armature's bones).
- [Wheel Rig](wheel_rig.md): Drive wheel rotation from a control's linear movement.
- [Telescope Rig](telescope_rig.md): Build a telescoping segment rig: nested segments extend and retract between a base and an end handle, driven by the distance between them.

## Lighting and rendering

- [Lightmap Baker](lightmap_baker.md): Bakes the scene's lighting into lightmaps the engine multiplies with the albedo, read on a second UV set (Maya: Arnold; Blender: Cycles).
- [Light Rigs](light_rig.md): Save the scene's lights as named rigs, swap between them, and restore any one exactly.
- [Shadow Rig](shadow_rig.md): Give a mesh a projected shadow that plays in a game engine: a plane carrying its silhouette, following the light and fading as it stretches.
- [HDR Manager](hdr_manager.md): Light the scene with an HDR environment map (Maya: an Arnold aiSkyDomeLight + file texture network; Blender: the world shader's Environment Texture).
- [Render Effects](render_effects.md): Key per-object render effects for engine-ready control: an **Opacity Fade** (alpha in the GLB, a Unity controller via FBX) or a **Highlight Pulse** (an additive emissive glow).

## Materials

- [Emissive Groups](emissive_groups.md): Group faces into regions whose glow plays on its own, keyed like any channel and carried into the engine.
- [Game Shader](game_shader.md): Build a complete PBR material from a set of texture maps.
- [Shader Templates](shader_templates.md): Save and restore shader networks as reusable templates.
- [Material Converter](mat_converter.md): Convert scene materials to a target workflow: resolve each material's texture set, generate the packed maps the preset calls for (ORM / MSAO), and rewire the shading network to the result.
- [Color ID](color_id.md): Color-code objects through any combination of four channels: the outliner text color, a wireframe tint, vertex colors and an ID material.
- [Substance Bridge](substance_bridge.md): Run a Substance Painter script, built-in or your own, on the selection (exported first: FBX, or USD per **Format**) or on a project: the one in **Project**, else the one open in Painter.
- [Marmoset Bridge](marmoset_bridge.md): Send the selected objects to Marmoset Toolbag.

## UVs and textures

- [Texture Combine](texture_combine.md): Merge several materials into one atlas and one material, in place, or move UVs or textures between meshes.
- [Shell Xform](shell_xform.md): Move, flip, rotate, align, orient, and distribute the selected UV shells.
- [RizomUV Bridge](rizom_bridge.md): Round-trip the selected meshes through RizomUV with a Lua preset, or send them one way to keep working there.
- [Texture Path Editor](texture_path_editor.md): Inspect and fix texture paths: every texture in the scene in one table, its path editable in place.

## Scene and export

- [Scene Exporter](scene_exporter.md): Batch-export scene objects to FBX, GLB or USD through configurable task pipelines and saved presets.
- [LOD Groups](lod_groups.md): Makes and manages LOD groups, in the names (*name\_LOD0*, *\_LOD1* ...) and switch heights game engines read.
- [Hierarchy Sync](hierarchy_sync.md): Compare the scene's hierarchy against a reference file, then bring in what is missing or repair what drifted.
- [Reference Manager](reference_manager.md): A workspace scene-file manager: browse a project's scene files, open / save / rename / delete them, and reference them into the current scene (Blender: linked libraries).
- [Workspaces](workspaces.md): Browse a directory tree of workspaces and switch between them, or define a project's file rules, in the *workspace.mel* format Maya and Blender share.
- [Channels](channels.md): Inspect, edit, lock and key the selected objects' attributes in a spreadsheet-style table, with bulk operations and wheel-scrub editing (Blender: transform channels and custom properties).
- [Naming](naming.md): Batch find, rename, and suffix scene objects or files.
- [DCC Bridge](dcc_bridge.md): Send the selected objects to a fresh copy of the other DCC (Blender from Maya, Maya from Blender), which runs the chosen import template.
- [Calculator](calculator.md): Expression-based calculator with unit conversion and scene time helpers.

## Modeling

- [Bevel](bevel.md): Add chamfer bevels to the selected polygon edges.
- [Bridge](bridge.md): Connect two open edge loops with new polygon faces.
- [Mirror](mirror.md): Mirror selected meshes across an axis, optionally merging seam vertices and discarding the original half.
- [Cut on Axis](cut_on_axis.md): Slice selected meshes along an axis, then optionally delete or mirror the cut half.
- [Snap](snap.md): Snap vertices to other vertices, surfaces, or the world grid.
- [Duplicate Linear](duplicate_linear.md): Duplicate selected objects along a linear path with per-copy translate, rotate, and scale offsets.
- [Duplicate Radial](duplicate_radial.md): Duplicate selected objects in a radial / circular pattern around a chosen pivot.
- [Duplicate Grid](duplicate_grid.md): Duplicate selected objects into a 3D grid layout.
- [Curve to Tube](curve_to_tube.md): Sweep a circular profile along the selected curves to build a tube: a smooth NURBS tube (in Blender, a beveled curve) or a polygon mesh.
- [Dynamic Pipe](dynamic_pipe.md): Build a pipe-style mesh through a chain of handles: each handle drives one cross-section, and moving a handle in the viewport reshapes the pipe live.
- [Curtain](curtain.md): Drape a pleated cloth curtain from a **rail**: a selected curve, a mesh edge loop (in Blender: edges selected in Edit Mode) or two or more objects in a row, or a generated straight rail when nothing usable is selected.
- [Image Tracer](image_tracer.md): Trace the contours of a raster image into editable curves, then optionally fill them into a mesh.
- [Image to Plane](image_to_plane.md): Creates textured planes from image files: one plane per image, sized to its aspect ratio, with the image as a new material's Base Color (and opacity when the image has alpha).
- [Exploded View](exploded_view.md): Spread selected objects outward from their shared center to inspect interior parts.
<!-- /help:index -->
