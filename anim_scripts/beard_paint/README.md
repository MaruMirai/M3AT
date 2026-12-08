# Painted flat beards (prototype, 2026-12-08; ported to the game as `Source/FlatBeards.cs`)

A rethink of the flat beard: our own paint, shaped by the sprite, on a patch of its own that wraps the jaw.

- `wrap.py <out> <name=Beard.flat.png> ...`: builds the beard patch from `skin.txt`: head triangles (head weight at least 0.5) below the eye line (rising toward the ears for sideburns), in front of the ears, without the ears (vertices `No_Human_Ears` moves more than 0.01). It lays them out round the head (u by angle times the mean radius, v by height, one scale). Coverage is read from the front-projected flat texture that `HairBuilder.FlatFace` writes (the harness's `--beard` `.flat.png`), then painted. Writes `wrap_mesh.json`, `<name>.png` and `<name>_cover.png`.
- `paint_beard.py`: the painter (`paint_cover`). Solid art (alpha over 0.72) is smoothed into a silhouette, and only holes too small for a 9-texel disc are filled. Strands run along a flow field: the moustache sweeps outward, the rest hangs down. They're drawn by line-integral convolution of noise. Where strands end, the edge is tufted with a hair-tone rim (0.5 times the hair colour, not black). Where the beard starts on the skin, it fades. Tones are stepped (base 0.84, shadow 0.72, highlight 1). A broad stretch of part-alpha art (the game's stubble, alpha about 0.5) becomes fine dark specks. The output is grey with alpha, multiplied by the hair colour as `MarusFace` mode 1 does. Run on its own (`paint_beard.py in.flat.png out.png`), it paints in the face patch's layout instead.
- `face.py` writes the stand-in face from the installed Facial Animation (`face_ctx.png`, `mouth_only.png`; not in git, being its art). `beard_look.py` (Blender): the body, the face patch with that stand-in face (`face_ctx.png`), and either the flat texture on the face patch or, with `WRAP=wrap_mesh.json`, the wrap patch with the mouth drawn over it (`mouth_only.png`). Views: front, 35°, 70°, from above, and one at game size (`SMALL`, 56 px).

Making flat textures: `anim_scripts/hairbuild/run.sh <out> --beard BeardFull` (one style a run: several in one run crashed the harness on the sixth, 2026-12-08).

Sheets: `previews/beards_2026-12-08/beards_now_vs_painted_{1,2}.png`.

The C# port differs from this prototype: the sides read the side sprite, and the front sprite is read only up to about 58 degrees round (`dev_notes/hair.md`, Beards). `beard_look.py` with `WRAP=<harness out>/beard_surface.json` shows the harness's `<style>.painted.png`. Faults the prototype had:
- Past the side of the face, front coverage is dragged back along the cheek (Anchor's tips, stray bits). The port should read the side sprite there (`ToSprite`'s Z, weighted by the surface's facing), as the 3D beard does.
- Long beards (Wizard, LongDutch) are cut at the jaw like the rest, so many styles look alike. The part below the chin could be a small 3D piece, or be dropped.
- At game size the beard is still faint.
