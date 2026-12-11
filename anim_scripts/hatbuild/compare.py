"""Before/after sheet of built hats: the sprites over the head, then each folder's render_<name>.png in a row of its own.
    python3 anim_scripts/hatbuild/compare.py <sprite folder> <out prefix> <label>=<folder> [<label>=<folder> ...] [-- name ...]
Writes <out prefix>_1.png ... (six hats a sheet)."""
import os, sys, glob
import numpy as np
from PIL import Image, ImageDraw

a = sys.argv[1:]
names = []
if '--' in a:
    names = a[a.index('--') + 1:]
    a = a[:a.index('--')]
sprites, dest = a[0], a[1]
cols = [x.split('=', 1) for x in a[2:]]
if not names:
    names = sorted(os.path.basename(f)[7:-4] for f in glob.glob(cols[-1][1] + '/render_*.png'))
blocks = []
for n in names:
    rs = [Image.open('%s/render_%s.png' % (f, n)).convert('RGB') for _, f in cols if os.path.exists('%s/render_%s.png' % (f, n))]
    if not rs:
        continue
    h, w = rs[0].height, rs[0].width
    side = Image.new('RGB', (h, h * len(rs)), (40, 40, 40))
    for i, v in enumerate(['south', 'east', 'north']):
        p = '%s/%s_%s.rgba' % (sprites, n, v)
        if not os.path.exists(p):
            continue
        hd = Image.fromarray(np.fromfile(os.path.expanduser('~/.cache/m3at-hatbuild/head_%s.rgba' % v), np.uint8).reshape(256, 256, 4), 'RGBA')
        hd.alpha_composite(Image.fromarray(np.fromfile(p, np.uint8).reshape(256, 256, 4), 'RGBA'))
        sz = min(h * len(rs) // 3, h)
        side.paste(hd.crop((40, 30, 216, 206)).resize((sz, sz)), (0, i * sz))
    blk = Image.new('RGB', (h + w, h * len(rs) + 18), (40, 40, 40))
    blk.paste(side, (0, 18))
    d = ImageDraw.Draw(blk)
    d.text((4, 3), n, fill=(255, 255, 120))
    for i, r in enumerate(rs):
        blk.paste(r, (h, 18 + i * h))
        d.text((h + 4, 20 + i * h), cols[i][0], fill=(160, 220, 255))
    blocks.append(blk)
per = 6
for k in range(0, len(blocks), per):
    part = blocks[k:k + per]
    sheet = Image.new('RGB', (max(p.width for p in part), sum(p.height for p in part)), (40, 40, 40))
    y = 0
    for p in part:
        sheet.paste(p, (0, y)); y += p.height
    sheet.save('%s_%d.png' % (dest, k // per + 1))
    print('%s_%d.png' % (dest, k // per + 1))
