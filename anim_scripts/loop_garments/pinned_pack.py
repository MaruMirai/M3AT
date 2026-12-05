"""Checks how pinned hems reach the graphics card, outside the game: the packing (Source/PinnedHems.cs and PackedOf) and
the shader's sums (Skin in MarusSmooth.vert.glsl) redone in 32-bit floats, against the hem points posed exactly.

  python3 pinned_pack.py <qa_dump npz> <folder with .places.npz> [--bones n]

--bones: the bones kept from each end (6, half of PackedOf's 12). Prints the most any hem point is off over every pose
and body shape (rig units, about 24 to a cell). A copy of the C# and GLSL: keep it in step with them."""
import os, sys
import numpy as np
from qa_lib import *
from hem_weights import Hem

F = np.float32
MARK, STEP = F(128), F(0.0015)


def packed_bones(body, a, b, t, keep):
    """The vertex's 12 numbers (AddEnd for each end, then PackedOf)."""
    out = []
    for v, share, mark in ((a, 1 - t, 0.0), (b, t, 128.0)):
        order = [k for k in np.argsort(-body.W[v], kind='stable') if body.W[v, k] > 0][:keep]
        total = body.W[v, order].sum()
        out += [F(k) + F(mark) + F(min(body.W[v, k] / total * share, 1.0)) * F(0.5) for k in order]
    assert len(out) <= 12
    return np.array(out + [0.0] * (12 - len(out)), F)


def packed_edge(e):
    part = lambda v: F(np.clip(round(float(v) / float(STEP)) + 128, 1, 255))
    return part(e[0]) + F(256) * part(e[1]) + F(65536) * part(e[2])


def shader(slots, uv1w, pos, rows):
    """Skin(), one vertex: rows[bone] is the bone's top three rows."""
    pinned = uv1w > 0.5
    at = np.append(pos, F(1)).astype(F)
    edge = np.zeros(3, F)
    if pinned:
        e = np.uint32(uv1w + F(0.5))
        edge = (np.array([e & 255, (e >> 8) & 255, (e >> 16) & 255], F) - F(128)) * STEP
    moved, turnA, turnB = np.zeros(3, F), np.zeros(3, F), np.zeros(3, F)
    total = along = F(0)
    for p in slots:
        if p <= 0:
            continue
        second = p >= MARK
        bone = np.floor(p)
        w = (p - bone) * F(2)
        r = rows[int(bone) - (128 if second else 0)]
        moved += (r @ at) * w
        total += w
        if pinned:
            turn = (r[:, :3] @ edge) * w
            if second:
                turnB += turn
                along += w
            else:
                turnA += turn
    return moved - turnA * along + turnB * (F(1) - along) if total > 0 else pos


if __name__ == '__main__':
    a = sys.argv[1:]
    keep = 6
    if '--bones' in a:
        k = a.index('--bones')
        keep = int(a[k + 1])
        del a[k:k + 2]
    body = Body(a[0])
    c = body.cell
    poses = list(range(len(body.names)))[::9]
    worst, most, points, longest = 0.0, 0, 0, 0.0
    for f in sorted(os.listdir(a[1])):
        if not f.endswith('.places.npz'):
            continue
        g = Hem(os.path.join(a[1], f), body)
        g.method = 'pinned'
        hp = np.nonzero(g.hem)[0][::3]
        if not len(hp):
            continue
        ends = [[k for k in range(3) if g.s[p, k] > 1e-9] for p in hp]
        slots = [packed_bones(body, int(g.idx[p, e[0]]), int(g.idx[p, e[1]]), float(g.s[p, e[1]]), keep) for p, e in zip(hp, ends)]
        most = max(most, max(int((s > 0).sum()) for s in slots))
        points += len(hp)
        here = 0.0
        for key in (None, 'Fat', 'Hulk', 'Thin'):
            P, X = g.shape(key)
            edges = [(X[p, e[1]] - X[p, e[0]]) / c for p, e in zip(hp, ends)]
            longest = max(longest, max(np.abs(e).max() for e in edges))
            w = [packed_edge(e) for e in edges]
            for k in poses:
                rows = body.K[k][:, :3, :].astype(F).copy()
                rows[:, :, 3] /= F(c)                       # cells
                want = np.einsum('pk,pkx->px', g.s[hp], np.stack(
                    [skin(X[hp, e], body.W[g.idx[hp, e]], body.K[k]) for e in range(3)], 1))
                # (a lifted hem point is above its edge by its lift, turned by its weights as any vertex is)
                lift = P[hp] - np.einsum('pk,pkx->px', g.s[hp], X[hp])
                turn = np.einsum('pb,bij->pij', g.blended[hp], body.K[k][:, :3, :3])
                want = want + np.einsum('pij,pj->pi', turn, lift)
                got = np.array([shader(s, x, (P[p] / c).astype(F), rows) for s, x, p in zip(slots, w, hp)]) * c
                here = max(here, float(np.linalg.norm(got - want, axis=1).max()))
        print('%-24s %2d points: most off %.4f' % (f[:-11], len(hp), here))
        worst = max(worst, here)
    print('all: %d points, %d poses, 4 shapes: most off %.4f rig units (the cloth stands 0.1 off the skin); most bones a '
          'vertex %d of 12; longest edge part %.3f cells of %.3f' % (points, len(poses), worst, most, longest, 127 * float(STEP)))
