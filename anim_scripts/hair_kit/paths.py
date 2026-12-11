"""Pictures of a mass's strips' paths over the art (front, side and back sprites): each strip's lines along it drawn
in the sprite's pixels, the parts facing the view bright, the rest faint, so the lock directions the mesh takes can be
set against the lines the art draws.

    python3 anim_scripts/hair_kit/paths.py <build folder> <out.png> <label=mass folder> [...] -- <style> [...]
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K
import score as S

Z = 3
CROP = 150     # pixels of the sprite either way of the head's middle shown (of 256)


def main():
    a = sys.argv[1:]
    cut = a.index('--')
    build, out, kits, ids = a[0], a[1], [k.split('=', 1) for k in a[2:cut]], a[cut + 1:]
    fr = K.read_frame(os.path.join(build, 'frame.txt'))
    H = K.Head(fr)
    rows = []
    for st in ids:
        sp = K.Sprites(os.path.join(build, 'sprites', st), fr)
        line = []
        for lab, folder in kits:
            mp, jp = os.path.join(folder, st + '.txt'), os.path.join(folder, st + '.kit.json')
            if not os.path.exists(jp):
                continue
            V, _ = S.read_mesh(mp)
            info = json.load(open(jp))
            for view in (0, 1, 2):
                if sp.rgb[view] is None:
                    continue
                al = sp.m[view][..., None]
                rgb = sp.rgb[view] * al + np.array([140, 150, 170]) * (1 - al)
                img = Image.fromarray(rgb.astype(np.uint8)).resize((256 * Z, 256 * Z), Image.NEAREST)
                dr = ImageDraw.Draw(img)
                X, Y, D = S.project(fr, fr['rows'], V, view)
                c = {0: H.c[2], 1: H.c[0], 2: -H.c[2]}[view]
                for k, (v0, n, across) in enumerate(info.get('strips', [])):
                    G = np.arange(v0, v0 + n).reshape(-1, across)
                    col = [(255, 60, 60), (40, 200, 255), (255, 200, 0), (120, 255, 90), (255, 90, 255)][k % 5]
                    for j in range(across):
                        idx = G[:, j]
                        for i0, i1 in zip(idx[:-1], idx[1:]):
                            near = (D[i0] + D[i1]) / 2 > c - 0.02
                            dr.line([(X[i0] * Z, Y[i0] * Z), (X[i1] * Z, Y[i1] * Z)],
                                    fill=col if near else tuple(int(x * 0.35 + 90) for x in col), width=2 if near else 1)
                dr.text((4, 4), '%s %s %s' % (st, lab, 'south east north'.split()[view]), fill=(0, 0, 0))
                cx = int(fr['midX'] * Z)
                img = img.crop((max(0, cx - CROP * Z // 2 - 60), 0, min(256 * Z, cx + CROP * Z // 2 + 60), 200 * Z))
                line.append(np.asarray(img))
        if line:
            h = max(t.shape[0] for t in line)
            rows.append(np.concatenate([np.pad(t, ((0, h - t.shape[0]), (0, 4), (0, 0)), constant_values=255) for t in line], 1))
    w = max(r.shape[1] for r in rows)
    rows = [np.pad(r, ((0, 0), (0, w - r.shape[1]), (0, 0)), constant_values=255) for r in rows]
    Image.fromarray(np.concatenate(rows, 0)).save(out)


if __name__ == '__main__':
    main()
