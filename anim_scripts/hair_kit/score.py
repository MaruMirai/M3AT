"""How closely a hair mesh's silhouette matches its sprites: the mesh drawn into each sprite's own pixels (front, side,
back, as HairBuilder's ToSprite maps a place; the head drawn too, so hair behind the face is hidden as in the art) and
compared with the sprite's hair (alpha over half, outline ink included).

    python3 anim_scripts/hair_kit/score.py <build folder> <out.tsv> <label=mesh folder> [...] [-- id ...] [--pics dir]

Writes one line per style and label: IoU per view (front, side, back), their mean, and the shares of the art missed
(art with no mesh over it) and overdrawn (mesh where the art has none). With --pics, an overlay per style and label:
grey both, red the art the mesh misses, blue mesh with no art. Also importable: `silhouettes(fr, V, F)`.
"""
import os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K

VIEWS = (0, 1, 2)   # south, east, north


def project(fr, sp_rows, V, view):
    """Pixel x, y and depth toward the viewer (bigger nearer) of places V in a sprite (see kit.Sprites.at)."""
    rt = sp_rows
    slope = 255.0 / (rt[0] - rt[-1])
    y = V[:, 1]
    Y = np.interp(-y, -rt, np.arange(256.0))
    Y = np.where(y > rt[0], (rt[0] - y) * slope, Y)
    Y = np.where(y < rt[-1], 255 + (rt[-1] - y) * slope, Y)
    if view == 0:
        X = fr['midX'] + (fr['cx'] - V[:, 0]) / fr['sx']
        D = V[:, 2]
    elif view == 2:
        X = 255 - (fr['midX'] + (fr['cx'] - V[:, 0]) / fr['sx'])   # HairBuilder: 255 less the front's column
        D = -V[:, 2]
    else:
        X = fr['hz0'] + (V[:, 2] - fr['back']) / fr['sz']
        D = V[:, 0]   # seen from the figure's right
    return X, Y, D


def raster(P, F, zbuf, idbuf, ident):
    """Draws triangles F of projected points P (x, y, depth) into a depth buffer, nearest wins; pixel centres."""
    X, Y, D = P
    for a, b, c in F:
        xa, xb, xc = X[a], X[b], X[c]
        ya, yb, yc = Y[a], Y[b], Y[c]
        x0, x1 = int(max(0, np.floor(min(xa, xb, xc)))), int(min(255, np.ceil(max(xa, xb, xc))))
        y0, y1 = int(max(0, np.floor(min(ya, yb, yc)))), int(min(255, np.ceil(max(ya, yb, yc))))
        if x0 > x1 or y0 > y1:
            continue
        den = (yb - yc) * (xa - xc) + (xc - xb) * (ya - yc)
        if abs(den) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.0, np.arange(y0, y1 + 1) + 0.0)
        l1 = ((yb - yc) * (gx - xc) + (xc - xb) * (gy - yc)) / den
        l2 = ((yc - ya) * (gx - xc) + (xa - xc) * (gy - yc)) / den
        l3 = 1 - l1 - l2
        inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
        if not inside.any():
            continue
        d = l1 * D[a] + l2 * D[b] + l3 * D[c]
        sub_z = zbuf[y0:y1 + 1, x0:x1 + 1]
        sub_i = idbuf[y0:y1 + 1, x0:x1 + 1]
        win = inside & (d > sub_z)
        sub_z[win] = d[win]
        sub_i[win] = ident


def silhouettes(fr, V, F, views=VIEWS):
    """Per view a 256x256 bool image: where the mesh is seen (in front of the head)."""
    out = {}
    hv, hf = fr['head_v'], fr['head_f']
    for view in views:
        z = np.full((256, 256), -np.inf)
        ids = np.zeros((256, 256), np.int8)
        raster(project(fr, fr['rows'], hv, view), hf, z, ids, 1)
        raster(project(fr, fr['rows'], V, view), F, z, ids, 2)
        out[view] = ids == 2
    return out


def art(prefix):
    m = {}
    for view, name in zip(VIEWS, ('south', 'east', 'north')):
        p = prefix + '_' + name + '.rgba'
        if os.path.exists(p):
            px = np.frombuffer(open(p, 'rb').read(), np.uint8).reshape(256, 256, 4)
            m[view] = px[..., 3] >= 128
    return m


def head_mask(fr):
    """Per view where the head is drawn (the art's hair over it is seen; the mesh's behind it isn't)."""
    out = {}
    for view in VIEWS:
        z = np.full((256, 256), -np.inf)
        ids = np.zeros((256, 256), np.int8)
        raster(project(fr, fr['rows'], fr['head_v'], view), fr['head_f'], z, ids, 1)
        out[view] = ids == 1
    return out


def read_mesh(path):
    V, F = [], []
    walls = None
    for line in open(path):
        if line.startswith('v '):
            V.append(tuple(map(float, line.split()[1:4])))
        elif line.startswith('f '):
            F.append(tuple(map(int, line.split()[1:4])))
        elif line.startswith('walls '):
            walls = int(line.split()[1])
    F = np.array(F)
    if walls is not None:
        F = F[:walls]
    return np.array(V), F


def compare(sil, ref):
    res = {}
    for view in VIEWS:
        if view not in ref or view not in sil:
            continue
        a, b = sil[view], ref[view]
        inter = (a & b).sum()
        uni = (a | b).sum()
        res[view] = (inter / max(uni, 1), (b & ~a).sum() / max(b.sum(), 1), (a & ~b).sum() / max(b.sum(), 1))
    return res


def overlay(sil, ref, view):
    a, b = sil.get(view, np.zeros((256, 256), bool)), ref.get(view, np.zeros((256, 256), bool))
    img = np.full((256, 256, 3), 235, np.uint8)
    img[a & b] = (120, 120, 120)
    img[b & ~a] = (220, 40, 40)
    img[a & ~b] = (40, 90, 220)
    return img


def main():
    a = sys.argv[1:]
    if len(a) < 3:
        raise SystemExit(__doc__)
    pics = None
    if '--pics' in a:
        i = a.index('--pics')
        pics = a[i + 1]
        del a[i:i + 2]
        os.makedirs(pics, exist_ok=True)
    ids = None
    if '--' in a:
        i = a.index('--')
        ids = a[i + 1:]
        a = a[:i]
    build, out, labels = a[0], a[1], [x.split('=', 1) for x in a[2:]]
    fr = K.read_frame(os.path.join(build, 'frame.txt'))
    if ids is None:
        ids = sorted(f[:-4] for f in os.listdir(labels[0][1]) if f.endswith('.txt'))
    lines = ['id\tlabel\tiou_front\tiou_side\tiou_back\tiou\tmissed\toverdrawn\ttris']
    for i in ids:
        ref = art(os.path.join(build, 'sprites', i))
        if not ref:
            continue
        row_pics = []
        for lab, folder in labels:
            p = os.path.join(folder, i + '.txt')
            if not os.path.exists(p):
                continue
            V, F = read_mesh(p)
            sil = silhouettes(fr, V, F)
            r = compare(sil, ref)
            if not r:
                continue
            ious = [r[v][0] if v in r else np.nan for v in VIEWS]
            lines.append('%s\t%s\t%s\t%.4f\t%.4f\t%.4f\t%d' % (i, lab, '\t'.join('%.4f' % x for x in ious), np.nanmean(ious),
                                                         np.mean([x[1] for x in r.values()]), np.mean([x[2] for x in r.values()]), len(F)))
            if pics:
                row_pics.append(np.concatenate([overlay(sil, ref, v) for v in VIEWS], 1))
        if pics and row_pics:
            Image.fromarray(np.concatenate(row_pics, 0)).save(os.path.join(pics, i + '.png'))
    open(out, 'w').write('\n'.join(lines) + '\n')
    # Means per label.
    import collections
    acc = collections.defaultdict(list)
    for l in lines[1:]:
        s = l.split('\t')
        acc[s[1]].append([float(x) for x in s[2:8]])
    for lab, v in acc.items():
        v = np.array(v)
        print('%-10s n=%d  iou front %.3f side %.3f back %.3f  mean %.3f  missed %.3f  overdrawn %.3f'
              % (lab, len(v), *np.nanmean(v, 0)))


if __name__ == '__main__':
    main()
