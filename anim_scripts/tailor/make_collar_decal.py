"""The Meshy jacket's collar front as a decal for the tailor (Maru, 2026-12-04: the collar's front is too finicky to
draw by hand, so paste Meshy's on anything with a collar and merge it into the tailor's stand round the sides).

    TAILOR_LIGHT=FLAT TAILOR_NOBODY=1 TAILOR_ALPHA=1 TAILOR_OUTLINE=0 blender -b Models/v2body.blend \
        --python anim_scripts/tailor/render.py -- <prefix> --px 1600 --z 18 21.2 Models/garments/Jacket.glb@1,1,1
    python3 anim_scripts/tailor/make_collar_decal.py <prefix>_0_front.png

The render is the Meshy-textured jacket (the round-neck Models/garments/Jacket.glb, its image carried from Meshy's)
seen flat from the front, unlit, untinted, alone. Writes decals/collar_meshy.png (grey, alpha) and .json (where it
lies: rig units per pixel, the x and z of its top-left pixel). Its tones are as a share of Meshy's cloth (the median
of what it covers), so the tailor multiplies them into its own cloth and grain. Edited out (alpha 0): the zip and the
dark V of the shirt beneath, a wedge up the middle from the zip's pull to the neck, so the decal serves a collar shirt
as well as a jacket, and on a garment with a real V the opening shows.
"""
import json
import os
import sys

import numpy as np
from PIL import Image

src = sys.argv[1]
PX, Z_LO, Z_HI = 1600, 18.0, 21.2          # as rendered (render.py's camera: ortho scale = height x max(1, w/h))
im = np.asarray(Image.open(src).convert('RGBA')).astype(float) / 255
H, W = im.shape[:2]
scale = (Z_HI - Z_LO) * max(1.0, W / H)    # rig units across the image
upp = scale / W                            # units a pixel
x0 = -W / 2 * upp
z_top = (Z_LO + Z_HI) / 2 + H / 2 * upp
cols = (np.arange(W) + 0.5) * upp + x0
rows = z_top - (np.arange(H) + 0.5) * upp
X, Z = np.meshgrid(cols, rows)
grey = im[..., :3].mean(-1)
alpha = im[..., 3]

# The V (Maru, 2026-12-04: keep the line running from each collar point down the opening, the zip's tape edge;
# only the zip's teeth and the shirt go). Traced by hand on the render (the V's edges curve, and the teeth, the
# shirt and the ink lines are too alike in tone to find by threshold), as distance out from the middle by height,
# the same both sides: the opening's edge (where the shirt ends and the teeth begin; above the collar's points,
# where the inside of the collar shows, the collar's own inner line) and the tape's ink line outside the teeth.
OPEN = [(18.09, 0.0), (18.30, 0.04), (18.48, 0.106), (18.74, 0.22), (19.01, 0.352), (19.27, 0.528), (19.58, 0.748),
        (19.97, 0.704), (20.32, 0.88), (20.8, 1.1)]
TAPE = [(18.09, 0.07), (18.30, 0.141), (18.48, 0.189), (18.74, 0.317), (19.01, 0.449), (19.27, 0.616), (19.58, 0.80)]
TEETH_TOP = 19.62                 # the teeth go under the collar's points here
PULL_Z = 18.09
cloth0 = np.median(grey[(alpha > 0.9) & (grey > 0.6)])
ax = np.abs(X)
oz, ox = zip(*OPEN)
tz, tx = zip(*TAPE)
open_x = np.interp(Z, oz, ox)
tape_x = np.interp(Z, tz, tx)
in_v = (Z > PULL_Z - 0.05) & (Z < 20.8)
alpha = np.where(in_v & (ax < open_x), 0.0, alpha)
teeth = (Z > PULL_Z - 0.05) & (Z < TEETH_TOP) & (ax >= open_x - 0.01) & (ax < tape_x - 0.025)
grey = np.where(teeth, cloth0, grey)
# The V's line on the edge itself (Maru, 2026-12-04: no white strip between the line and the opening), as the
# tailor draws it on down the V (patterns.py v_lines: half width EDGE_LINE / 2, ink INK): painted along the traced
# opening up to the collar's points, where it runs into the leaf's own bold line; the old tape line further out
# cleared below the points (near them it is the leaf's line, kept).
EDGE_LINE, INK_TONE = 0.056, 0.16
d_edge = ax - open_x
grey = np.where((Z < 19.40) & (d_edge >= EDGE_LINE) & (ax < tape_x + 0.04) & (Z > PULL_Z - 0.05), cloth0, grey)
soft = np.clip((EDGE_LINE - d_edge) / 0.012, 0, 1) * (d_edge > -0.01)
on_v = (Z > PULL_Z - 0.05) & (Z < TEETH_TOP)
grey = np.where(on_v, grey * (1 - soft) + cloth0 * INK_TONE * soft, grey)
# The pull and below: nothing of the zip.
alpha = np.where((ax < 0.25) & (Z < PULL_Z + 0.05), 0.0, alpha)
# Only the collar and the V: from just under the pull up, and below the collar's points (19.15) only a strip beside
# the V (Meshy's chest seam and pockets are lower down and the tailor draws its own).
alpha = np.where(Z < PULL_Z - 0.1, 0.0, alpha)
alpha = np.where((Z < 19.15) & (ax > tape_x + 0.12), 0.0, alpha)

# Only the collar's leaves and the start of the V's edge line (Maru, 2026-12-04, drawn round them on the decal):
# the leaf's lines from the hook at the shoulder round to its point, and the bold line on down the V to about
# z 19.0, where the tailor's own V line takes over. Traced on a 0.1-unit grid, the figure's right side (x < 0);
# the left is its mirror. The edge softened over a few pixels.
KEEP = [(-1.62, 20.02), (-1.50, 19.98), (-1.50, 19.64), (-1.10, 19.65), (-0.88, 19.69), (-0.72, 19.63),
        (-0.55, 19.38), (-0.43, 19.12), (-0.41, 18.98), (-0.58, 18.97), (-0.72, 19.22), (-0.90, 19.32),
        (-1.30, 19.27), (-1.80, 19.29), (-2.06, 19.42), (-2.02, 19.56), (-1.75, 19.86), (-1.67, 20.03)]
from PIL import ImageDraw, ImageFilter
keep = Image.new('L', (W, H), 0)
draw = ImageDraw.Draw(keep)
for sx in (1, -1):
    draw.polygon([((sx * x - x0) / upp, (z_top - z) / upp) for x, z in KEEP], fill=255)
keep = np.asarray(keep.filter(ImageFilter.GaussianBlur(2.0))).astype(float) / 255
alpha = alpha * keep

cloth = np.median(grey[(alpha > 0.9) & (grey > 0.6)])
tone = np.clip(grey / cloth, 0, 1.2)
out = np.zeros((H, W, 2))
out[..., 0] = np.clip(tone / 1.2, 0, 1)        # stored as tone / 1.2, so a touch lighter than the cloth survives
out[..., 1] = alpha
here = os.path.dirname(os.path.abspath(__file__))
Image.fromarray((out * 255 + 0.5).astype(np.uint8), 'LA').save(os.path.join(here, 'decals', 'collar_meshy.png'))
json.dump({'units_per_pixel': upp, 'x_left': x0, 'z_top': z_top, 'tone_scale': 1.2, 'cloth': float(cloth),
           'opening': OPEN, 'tape': TAPE, 'keep': KEEP, 'line_ends_z': 18.98,
           'from': 'Models/garments/Jacket.glb (Meshy image), flat front render'},
          open(os.path.join(here, 'decals', 'collar_meshy.json'), 'w'), indent=1)
print('DECAL %dx%d, %.4f units a pixel, cloth tone %.3f' % (W, H, upp, cloth))
