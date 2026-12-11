"""How much of each built hat dips under the head's skin: points sampled over every triangle (corners, edge middles,
middle), each one's signed distance to the nearest body triangle above the neck (negative: inside).
    python3 anim_scripts/hatbuild/clipcheck.py <built folder> [name ...]
Prints per hat: share of points inside, the deepest (cells), the share within the clearance (0.012)."""
import os, sys
import numpy as np

def read_obj(path):
    V, F = [], []
    for line in open(path):
        t = line.split()
        if not t:
            continue
        if t[0] == 'v':
            V.append([float(x) for x in t[1:4]])
        elif t[0] == 'f':
            F.append([int(s.split('/')[0]) - 1 for s in t[1:4]])
    return np.array(V), np.array(F)

def closest(P, A, B, C):
    """Closest points on triangles (A,B,C) (m,3) to points P (n,3): returns distance (n,m) and points."""
    # Ericson's closest-point-on-triangle, vectorised over pairs.
    p = P[:, None, :]
    a, b, c = A[None], B[None], C[None]
    ab, ac, ap = b - a, c - a, p - a
    d1 = (ab * ap).sum(-1); d2 = (ac * ap).sum(-1)
    bp = p - b; d3 = (ab * bp).sum(-1); d4 = (ac * bp).sum(-1)
    cp = p - c; d5 = (ab * cp).sum(-1); d6 = (ac * cp).sum(-1)
    va = d3 * d6 - d5 * d4; vb = d5 * d2 - d1 * d6; vc = d1 * d4 - d3 * d2
    denom = np.where(np.abs(va + vb + vc) < 1e-12, 1e-12, va + vb + vc)
    v = vb / denom; w = vc / denom
    q = a + ab * v[..., None] + ac * w[..., None]
    # Regions.
    q = np.where(((d1 <= 0) & (d2 <= 0))[..., None], a, q)
    q = np.where(((d3 >= 0) & (d4 <= d3))[..., None], b, q)
    q = np.where(((d6 >= 0) & (d5 <= d6))[..., None], c, q)
    t = np.clip(d1 / np.where(d1 - d3 == 0, 1e-12, d1 - d3), 0, 1)
    q = np.where(((vc <= 0) & (d1 >= 0) & (d3 <= 0))[..., None], a + ab * t[..., None], q)
    t = np.clip(d2 / np.where(d2 - d6 == 0, 1e-12, d2 - d6), 0, 1)
    q = np.where(((vb <= 0) & (d2 >= 0) & (d6 <= 0))[..., None], a + ac * t[..., None], q)
    t = np.clip((d4 - d3) / np.where((d4 - d3) + (d5 - d6) == 0, 1e-12, (d4 - d3) + (d5 - d6)), 0, 1)
    q = np.where(((va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0))[..., None], b + (c - b) * t[..., None], q)
    return np.linalg.norm(p - q, axis=-1), q

def inside_parity(P, A, B, C):
    """Whether each point is inside the closed body: crossings of a ray along +x (slightly tilted), odd inside."""
    d = np.array([1.0, 0.0123, 0.0071]); d /= np.linalg.norm(d)
    e1, e2 = B - A, C - A
    pv = np.cross(d, e2)
    det = (e1 * pv).sum(1)
    ok = np.abs(det) > 1e-12
    e1, e2, A, pv, det = e1[ok], e2[ok], A[ok], pv[ok], det[ok]
    inv = 1 / det
    out = np.zeros(len(P), bool)
    for s in range(0, len(P), 300):
        p = P[s:s + 300][:, None, :]
        tv = p - A[None]
        u = (tv * pv[None]).sum(-1) * inv[None]
        qv = np.cross(tv, e1[None])
        v = (qv * d).sum(-1) * inv[None]
        t = (qv * e2[None]).sum(-1) * inv[None]
        hit = (u >= 0) & (u <= 1) & (v >= 0) & (u + v <= 1) & (t > 0)
        out[s:s + 300] = hit.sum(1) % 2 == 1
    return out


def main():
    folder = sys.argv[1]
    names = sys.argv[2:] or sorted(f[:-4] for f in os.listdir(folder) if f.endswith('.obj') and f != 'body.obj')
    BV, BF = read_obj(os.path.join(folder, 'body.obj'))
    A, B, C = BV[BF[:, 0]], BV[BF[:, 1]], BV[BF[:, 2]]
    near_head = ((A + B + C) / 3)[:, 1] > 0.8
    for n in names:
        V, F = read_obj(os.path.join(folder, n + '.obj'))
        a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
        pts = np.concatenate([a, b, c, (a + b) / 2, (b + c) / 2, (c + a) / 2, (a + b + c) / 3,
                              (2 * a + b + c) / 4, (a + 2 * b + c) / 4, (a + b + 2 * c) / 4])
        ins = inside_parity(pts, A, B, C)
        depth = np.zeros(len(pts))
        idx = np.nonzero(ins)[0]
        for s in range(0, len(idx), 400):
            d, _ = closest(pts[idx[s:s + 400]], A[near_head], B[near_head], C[near_head])
            depth[idx[s:s + 400]] = d.min(1)
        tri_in = ins.reshape(10, -1).any(0)
        print('%-34s points inside %5.1f%%  triangles touching %5.1f%%  deepest %.4f  mean depth %.4f' % (
            n, 100 * ins.mean(), 100 * tri_in.mean(), depth.max(), depth[ins].mean() if ins.any() else 0))


main()
