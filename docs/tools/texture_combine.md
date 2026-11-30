# Texture Combine

![The tools and labels selected, combined in place into one material, the atlas it wrote, then restored](images/texture_combine.gif)

<!-- help:texture_combine -->
<!-- Generated from the panel's HELP_SPEC by m3trik/scripts/sync_tool_help.py: change the panel, never this block. -->

Merge several materials into one atlas and one material, in place, or move UVs or textures between meshes.

1. **Combine**: select the meshes. The table shows the share of the atlas each source material gets and the resolution it keeps; edit **Scale** to rebalance, then press **Combine**.
2. A combine is kept in the scene: pick it from **Combined Set** to **Update** it, re-combine revised maps into the same layout, or restore the originals.
3. **Transfer**: the source's UV Set onto the targets, or its textures into each target's own layout.

> Nothing is duplicated, and the originals are recorded in the scene.
<!-- /help:texture_combine -->

Opened from the UV panel (**Texture Combine...**), in Maya and Blender.

## What sets it apart

- **In place, and reversible.** The meshes keep their geometry and wear the one material; their originals (UVs,
  face materials, the source maps with their file stamps) are recorded in the scene, so a combine is restored
  exactly, or re-read into the same layout when a source map is revised.
- **The atlas goes into the texture UV set, not beside it.** A second set would ship as `TEXCOORD_1`, the
  lightmap channel, so the export stays plug-and-play; the original layout lives in the record instead.
- **What was shared stays shared.** Islands that overlap in their source (mirrored halves, a wheel used four
  times) move as one piece, and the atlas never pays twice for them; **Keep Map Proportions** keeps the texel
  density each source map was painted at.
- **Lightmaps survive it.** A committed lightmap is copied under the combine's name, or its cells are re-packed
  pixel-exact into one atlas; a mesh that had none is listed, and the next bake gives it one in that atlas.
- **Transfer moves textures by exact texel correspondence** between meshes of one topology: no rays, no cage, no
  bleed. **Overwrite target** rewrites each map where it is and creates no material.

## Reference

```python
import mayatk as mtk

tc = mtk.TextureCombine()
tc.combine(["|KEYS_GRP", "|SOCKET_WRENCH_GRP"], name="tools", map_size=4096)
tc.stale("tools")      # the source maps revised since
tc.recombine("tools")  # read them into the same layout
tc.restore("tools")    # the originals back
```

- The engine: `mtk.TextureCombine` and `btk.TextureCombine` (`api.describe`, or `help()`, for every call and
  option); the transfer's texture pass is `TextureTransfer.transfer`. The packing plan is pythontk's
  `ptk.UvCombine`, with no DCC.
- [Lightmap Baker](https://github.com/m3trik/mayatk/blob/main/docs/lightmap_baker.md), whose atlases a combine keeps.
