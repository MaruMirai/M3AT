"""Contact sheets of garments on their bodies, the triangles' edges drawn (outside Blender, on qa_dump.py's files).

  python3 qa_sheet.py <out.png> <view,view...> <size> <garment,garment...|all> <label>=<body.npz>:<folder> ...

A row a garment, its sets side by side (a set without the garment is left blank). 'all': every garment in the last set."""
import os, sys
from qa_lib import *

SKIN, HEAD, CLOTH = (225, 190, 165), (205, 170, 148), (120, 160, 212)


ROOM = float(os.environ.get('QA_ROOM', 0.8))   # rig units round the garment (try.py --room)


def crop(g, V):
    """The box round the garment as seen (with ROOM round it), never thinner than 5 units; None for the whole figure
    (QA_ROOM=whole)."""
    Q = g @ look_along(V).T
    lo, hi = Q.min(0) - ROOM, Q.max(0) + ROOM
    for a in (0, 1):
        short = 5 - (hi[a] - lo[a])
        if short > 0:
            lo[a] -= short / 2
            hi[a] += short / 2
    return lo[0], hi[0], lo[1], hi[1]


if __name__ == '__main__':
    out, views, size, names = sys.argv[1:5]
    views, size = views.split(','), int(size)
    sets = []
    for a in sys.argv[5:]:
        lab, rest = a.split('=', 1)
        npz, folder = rest.split(':', 1)
        sets.append((lab, Body(npz), folder))
    if names == 'all':
        names = sorted(f[:-4] for f in os.listdir(sets[-1][2]) if f.endswith('.glb'))
    else:
        names = names.split(',')
    rows = []
    for n in names:
        row = []
        boxes = {}
        have = []
        for lab, b, folder in sets:
            p = os.path.join(folder, n + '.glb')
            have.append(Garment(p, b) if os.path.exists(p) else None)
        pts = np.concatenate([g.V for g in have if g is not None])
        for v in views:
            boxes[v] = crop(pts, VIEWS[v])
        for (lab, b, folder), g in zip(sets, have):
            for v in views:
                x0, x1, y0, y1 = boxes[v]
                if g is None:
                    im = Image.new('RGB', (int(size * (x1 - x0) / (y1 - y0)), size), (235, 235, 235))
                    row.append(label(im, '%s %s: none' % (lab, n)))
                    continue
                im = draw([(b.V, b.T, SKIN), (b.HV, b.HT, HEAD), (g.V, g.T, CLOTH)], VIEWS[v], size, boxes[v], wire={2})
                row.append(label(im, '%s %s %d' % (lab, n, len(g.T))))
        rows.append(row)
    grid(rows).save(out)
