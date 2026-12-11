"""A grid for checking mass.py's parting detection by eye: front and back sprites of every 8th style, the parting
found drawn on the front in red and a seam down the back in blue; prints how many styles got each kind of source.

    python3 anim_scripts/hair_kit/partgrid.py <build folder> <out.png> [offset 0-7]
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K, mass as M
import numpy as np
from PIL import Image, ImageDraw
from collections import Counter

S, out = sys.argv[1], sys.argv[2]
off = int(sys.argv[3]) if len(sys.argv) > 3 else 0
fr = K.read_frame(S + '/frame.txt')
H = K.Head(fr)
names = sorted(f[:-11] for f in os.listdir(S + '/sprites') if f.endswith('_south.rgba') and not f.startswith('head'))
c = Counter()
for st in names:
    sp = K.Sprites(S + '/sprites/' + st, fr)
    src = M.Source(H, sp, fr)
    c[src.kind + ('+seam' if getattr(src, 'seam', False) else '')] += 1
print(c)
tiles = []
for st in names[off::8][:48]:
    sp = K.Sprites(S + '/sprites/' + st, fr)
    src = M.Source(H, sp, fr)
    row = []
    for v, view in ((0, 'south'), (2, 'north')):
        a = np.frombuffer(open(S + '/sprites/' + st + '_' + view + '.rgba', 'rb').read(), np.uint8).reshape(256, 256, 4).astype(float)
        al = a[..., 3:4] / 255
        im = Image.fromarray((a[..., :3] * al + 150 * (1 - al)).astype(np.uint8)).crop((48, 40, 208, 200))
        d = ImageDraw.Draw(im)
        if src.part_x is not None:
            cc = fr['midX'] + (fr['cx'] - src.part_x) / fr['sx'] - 48
            if v == 0:
                d.line([(cc, 0), (cc, 60)], fill=(255, 0, 0), width=2)
            elif src.seam:
                d.line([(160 - cc, 0), (160 - cc, 90)], fill=(0, 0, 255), width=2)
        d.text((2, 2), st.split('__')[1][:14], fill=(0, 0, 0))
        row.append(np.asarray(im))
    tiles.append(np.concatenate(row, 1))
rows = [np.concatenate(tiles[i:i + 6], 1) for i in range(0, len(tiles), 6)]
Image.fromarray(np.concatenate(rows, 0)).save(out)
