"""The hood-like head pieces side by side, at rest and with the head turned and nodded, to compare their shawls (the
cloth below the head round the neck and shoulders): how each hangs and how it stretches as the head moves.

  python3 anim_scripts/loop_garments/hood_lineup.py <out.png> <body.npz> <label>=<garment.glb> ... [--size px]

A label ending in * has export_frames.py's head_parts rule laid on (loose parts mostly on the head wholly on it).

The poses are made here from the rest pose's skinning matrices: the neck (spine.005) takes half of each turn about its
head, the head (spine.006) the rest about its own, as a look round does. The garments are fitted as the game fits them
(qa_lib.game_fit: the body's weights under each vertex, unless it keeps its own, as the burka does)."""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qa_lib import *
from qa import drawn_parts


def turn(axis, degrees, about):
    """A 4x4 turning by degrees about axis through the point about."""
    a = np.radians(degrees)
    x, y, z = np.asarray(axis, float) / np.linalg.norm(axis)
    c, s, C = np.cos(a), np.sin(a), 1 - np.cos(a)
    R = np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                  [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                  [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])
    M = np.eye(4)
    M[:3, :3] = R
    M[:3, 3] = about - R @ about
    return M


def head_pose(body, moves):
    """The rest pose's matrices with the neck and head turned by moves, (axis, degrees) in turn."""
    K = body.K[body.names.index('rest')].copy()
    neck, head = body.bi['spine.005'], body.bi['spine.006']
    M5, M6 = np.eye(4), np.eye(4)
    for axis, deg in moves:
        M5 = turn(axis, deg / 2, body.heads[neck]) @ M5
    p6 = (M5 @ np.append(body.heads[head], 1))[:3]
    M6 = M5.copy()
    for axis, deg in moves:
        M6 = turn(axis, deg / 2, p6) @ M6
    K[neck] = M5 @ K[neck]
    K[head] = M6 @ K[head]
    return K


def head_parts(g, body, share=0.5):
    """export_frames.py's head_parts: each loose part of g mostly on the head (more than share of its vertices more than
    half on spine.006) put wholly on it."""
    head = body.bi['spine.006']
    root = np.arange(len(g.V))
    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x
    for t in g.T:
        root[find(t[0])] = find(t[1])
        root[find(t[1])] = find(t[2])
    r = np.array([find(i) for i in range(len(g.V))])
    w = g.W / np.maximum(g.W.sum(1, keepdims=True), 1e-9)
    on = w[:, head] > 0.5
    parts = [p for p in set(r) if on[r == p].mean() > share]
    if len(parts) == len(set(r)):
        return g
    for p in parts:
        g.W[r == p] = 0
        g.W[r == p, head] = 1
    print('%s: %d of %d loose parts put on the head' % (g.name, len(parts), len(set(r))))
    return g


UP, SIDE = (0, 0, 1), (1, 0, 0)   # Blender: z up, the figure faces -y; +x turn about SIDE tips the face down
POSES = [('rest', [], ('front', 'left', 'back', 'fl')),
         ('turn 45', [(UP, 45)], ('front', 'fl')),
         ('nod 30', [(SIDE, 30)], ('front', 'left')),
         ('look up 25', [(SIDE, -25)], ('front', 'left')),
         ('turn 40 + nod 25', [(UP, 40), (SIDE, 25)], ('front', 'fr'))]


if __name__ == '__main__':
    a = sys.argv[1:]
    size = 260
    if '--size' in a:
        k = a.index('--size')
        size = int(a[k + 1])
        del a[k:k + 2]
    out, npz = a[:2]
    body, rows = Body(npz), []
    for spec in a[2:]:
        lab, path = spec.split('=', 1)
        g = game_fit(Garment(path, body), body)
        if lab.endswith('*'):   # with export_frames.py's head_parts
            g = head_parts(g, body)
        g = pin(g, body)
        parts = drawn_parts(body, [g])
        row = []
        for name, moves, views in POSES:
            K = head_pose(body, moves)
            shown = []
            for (m, keep, cov, grid_), c in zip(parts, ((225, 190, 165), (120, 160, 212))):
                P = m.posed(K, None) if hasattr(m, 'posed') else skin(shaped(m, None), m.W, K)
                shown.append((P, m.T[keep], c, (cov[keep] if cov is not None else None, grid_)))
            shown.append((skin(body.HV, body.HW, K), body.HT, (225, 190, 165)))
            box = (-6.5, 6.5, 13.5, 26.5)   # the same frame for every picture: head and shoulders (rig units)
            for v in views:
                way = VIEWS[v]
                row.append(label(draw(shown, way, size, box), '%s  %s  %s' % (lab, name, v)))
        rows.append(row)
    grid(rows).save(out)
    print(out)
