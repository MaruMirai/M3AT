"""The burka's veil front drawn in to the chest and up (2026-12-13, Maru: the front puffed out under the chin like a bib).

    python3 anim_scripts/burka_front_in.py <Burka.glb in> <Burka.glb out> [keep 0.5] [clear 0.45] [from 25] [to 65]
    python3 anim_scripts/burka_front_in.py <Burka.glb in> <Burka.glb out> --brush <cells> [from 25] [to 65]

Works on the made, painted Burka.glb (make_duster.py --burka, then paint_cloth.py and the tailor), so run it again after
those. The head piece is the loose part holding the top vertex; its columns below the jaw stand at fixed azimuths round the
neck (+z the front). In each, below its innermost point (the neck point, under the chin), the column is shortened to keep
of its length and its hem laid clear cells (rig units) off the burka's own chest under it, in a straight line from the neck
point (a little rounded there), instead of flaring out. The change is full up to from degrees off the front and none past
to, so the sides still fall over the shoulders, a dip left between them by the arm. Texture places and weights are kept; the
normals of the faces moved are worked out again (welded by place).

--brush (2026-12-13, Maru: the shortened columns packed the rings close, many small faces that the faceted shading shows):
the columns keep their heights and rings; each point below the neck point is only pushed in towards the neck's axis, by
the amount at the hem, easing from none at the neck point (smoothstep down the column), with the same fade round the
sides."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import glb_edit as g


def welded_parts(P, I):
    """Each vertex's place-welded id and the loose part (welded) it is in."""
    _, wid = np.unique(np.round(P, 3), axis=0, return_inverse=True)
    wid = wid.ravel()
    root = list(range(wid.max() + 1))
    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x
    for t in wid[I]:
        root[find(t[0])] = find(t[1])
        root[find(t[1])] = find(t[2])
    return wid, np.array([find(wid[i]) for i in range(len(P))])


def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def main(a):
    brush = None
    if '--brush' in a:
        k = a.index('--brush')
        brush = float(a[k + 1])
        a = a[:k] + a[k + 2:]
        a = a[:2] + ['1', '0'] + a[2:]
    src, dst = a[0], a[1]
    keep_share = float(a[2]) if len(a) > 2 else 0.5
    clear = float(a[3]) if len(a) > 3 else 0.45
    a0 = float(a[4]) if len(a) > 4 else 25
    a1 = float(a[5]) if len(a) > 5 else 65
    j, b = g.read_glb(src)
    pr = g.Prim(j, b, 0, j['meshes'][0]['primitives'][0])
    P, I = pr.attrs['POSITION'], pr.tri
    wid, part = welded_parts(P, I)
    head = part == part[np.argmax(P[:, 1])]
    zc = -0.1   # the neck's axis, front to back
    az = np.degrees(np.arctan2(P[:, 0], P[:, 2] - zc))
    rho = np.hypot(P[:, 0], P[:, 2] - zc)
    col = np.round(az / 2)
    coat = ~head
    caz, crho = az[coat], rho[coat]
    def coat_rho(at, y):
        near = np.hypot((caz - at) / 12, (P[coat, 1] - y) / 0.6) < 1
        return crho[near].max() if near.any() else None
    newP = P.copy()
    for c in np.unique(col[head]):
        wf = 1 - smoothstep((abs(c * 2) - a0) / (a1 - a0))
        k = np.where(head & (col == c) & (P[:, 1] < 21.2))[0]
        if wf <= 0 or len(k) < 3:
            continue
        n = k[np.argmin(rho[k])]
        yN, rN = P[n, 1], rho[n]
        below = k[P[k, 1] < yN - 1e-3]
        if len(below) == 0:
            continue
        length = yN - P[below, 1].min()
        keep = 1 - wf * (1 - keep_share)
        cr = coat_rho(az[n], yN - length * keep)
        rT = min(cr + clear, rN) if cr is not None else rN
        if brush is not None:
            for v in below:
                ro = rho[v] - wf * brush * smoothstep((yN - P[v, 1]) / length)
                ang = np.radians(az[v])
                newP[v] = [ro * np.sin(ang), P[v, 1], ro * np.cos(ang) + zc]
            print('column %4.0f: share %.2f, hem pushed in %.2f' % (c * 2, wf, wf * brush))
            continue
        for v in below:
            s = (yN - P[v, 1]) / length
            ro = rho[v] + wf * (rN + (rT - rN) * s ** 0.8 - rho[v])
            ang = np.radians(az[v])
            newP[v] = [ro * np.sin(ang), yN - s * length * keep, ro * np.cos(ang) + zc]
        print('column %4.0f: share %.2f, hem %.2f lower than the neck point, %.2f out (the coat %.2f)'
              % (c * 2, wf, length * keep, rT, cr if cr is not None else -1))
    moved = np.abs(newP - P).sum(1) > 1e-6
    fn = np.cross(newP[I[:, 1]] - newP[I[:, 0]], newP[I[:, 2]] - newP[I[:, 0]])
    nw = np.zeros((wid.max() + 1, 3))
    for i in range(3):
        np.add.at(nw, wid[I[:, i]], fn)
    touched = np.zeros(len(P), bool)
    touched[I[moved[I].any(1)].ravel()] = True
    N = nw[wid] / np.maximum(np.linalg.norm(nw[wid], axis=1, keepdims=True), 1e-9)
    pr.attrs['NORMAL'][touched] = N[touched]
    pr.attrs['POSITION'] = newP
    g.write(j, b, pr, dst)
    print('%d vertices moved -> %s' % (moved.sum(), dst))


if __name__ == '__main__':
    main(sys.argv[1:])
