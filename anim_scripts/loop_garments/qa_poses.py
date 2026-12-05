"""Pictures of garments posed, as the game would draw them (covered skin left out): skin a garment covers at rest is
red where it shows (outside Blender, on qa_dump.py's file).

  python3 qa_poses.py <out.png> <body.npz> <pose,pose...> <size> <label>=<folder>:<garment+garment...> ... [--key Name]

A row an outfit (its garments from the inside out); per pose, from the front and the back. A pose is given by the start
of its name."""
import os, sys
from qa_lib import *
from qa import drawn_parts

def crop_box(P, way, room=1.5, least=7.0):
    """The box round points P as seen along way, with room round it, never narrower or shorter than least."""
    Q = P @ look_along(way).T
    lo, hi = Q.min(0)[:2] - room, Q.max(0)[:2] + room
    for k in (0, 1):
        short = least - (hi[k] - lo[k])
        if short > 0:
            lo[k] -= short / 2
            hi[k] += short / 2
    return lo[0], hi[0], lo[1], hi[1]


COLOURS = ((225, 190, 165), (120, 160, 212), (150, 200, 130), (205, 170, 95), (180, 140, 200))

if __name__ == '__main__':
    a = sys.argv[1:]
    key = None
    whole = '--whole' in a   # the whole figure; else each picture cropped to the garments (with some room)
    a = [x for x in a if x != '--whole']
    room = 1.5
    if '--room' in a:   # rig units round the garments in each picture (4: the knees and elbows near them too)
        k = a.index('--room')
        room = float(a[k + 1])
        del a[k:k + 2]
    views = ('front', 'back')
    if '--views' in a:   # qa_lib's VIEWS: front, back, left (the figure's left side), right, fl, br, ...
        k = a.index('--views')
        views = tuple(a[k + 1].split(','))
        del a[k:k + 2]
    if '--key' in a:
        k = a.index('--key')
        key = a[k + 1]
        del a[k:k + 2]
    out, npz, poses, size = a[:4]
    body, rows = Body(npz), []
    for spec in a[4:]:
        lab, rest = spec.split('=', 1)
        folder, names = rest.rsplit(':', 1)
        layers = [pin(game_fit(Garment(os.path.join(folder, n + '.glb'), body), body), body) for n in names.split('+')]
        parts = drawn_parts(body, layers)
        row = []
        for p in poses.split(','):
            i = next(i for i, n in enumerate(body.names) if n.startswith(p))
            K, shown = body.K[i], []
            for (m, keep, cov, g), c in zip(parts, COLOURS):
                P = m.posed(K, key) if hasattr(m, 'posed') else skin(shaped(m, key), m.W, K)
                shown.append((P, m.T[keep], c, (cov[keep] if cov is not None else None, g)))
            shown.append((skin(body.HV, body.HW, K), body.HT, (205, 170, 148)))
            cloth = np.concatenate([x[0] for x in shown[1:-1]]) if len(shown) > 2 else None
            for v in views:
                box = None if whole or cloth is None else crop_box(cloth, VIEWS[v], room)
                row.append(label(draw(shown, VIEWS[v], int(size), box), '%s %s %s' % (lab, body.names[i][:18], v)))
        rows.append(row)
    grid(rows).save(out)
