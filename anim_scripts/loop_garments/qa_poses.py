"""Pictures of garments posed, as the game would draw them (covered skin left out): skin a garment covers at rest is
red where it shows (outside Blender, on qa_dump.py's file).

  python3 qa_poses.py <out.png> <body.npz> <pose,pose...> <size> <label>=<folder>:<garment+garment...> ... [--key Name]

A row an outfit (its garments from the inside out); per pose, from the front and the back. A pose is given by the start
of its name."""
import os, sys
from qa_lib import *
from qa import drawn_parts

COLOURS = ((225, 190, 165), (120, 160, 212), (150, 200, 130), (205, 170, 95), (180, 140, 200))

if __name__ == '__main__':
    a = sys.argv[1:]
    key = None
    if '--key' in a:
        k = a.index('--key')
        key = a[k + 1]
        del a[k:k + 2]
    out, npz, poses, size = a[:4]
    body, rows = Body(npz), []
    for spec in a[4:]:
        lab, rest = spec.split('=', 1)
        folder, names = rest.rsplit(':', 1)
        layers = [game_fit(Garment(os.path.join(folder, n + '.glb'), body), body) for n in names.split('+')]
        parts = drawn_parts(body, layers)
        row = []
        for p in poses.split(','):
            i = next(i for i, n in enumerate(body.names) if n.startswith(p))
            K, shown = body.K[i], []
            for (m, keep, cov, g), c in zip(parts, COLOURS):
                shown.append((skin(shaped(m, key), m.W, K), m.T[keep], c, (cov[keep] if cov is not None else None, g)))
            shown.append((skin(body.HV, body.HW, K), body.HT, (205, 170, 148)))
            for v in ('front', 'back'):
                row.append(label(draw(shown, VIEWS[v], int(size)), '%s %s %s' % (lab, body.names[i][:18], v)))
        rows.append(row)
    grid(rows).save(out)
