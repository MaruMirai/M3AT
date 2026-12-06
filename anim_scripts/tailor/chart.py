"""Pattern pieces: the garment's trunk cut into its pieces (the left and right fronts and the back, as a real garment's
pattern is) and each laid flat by a least-squares conformal map, so details drawn on a piece follow the cloth as it
turns round the body instead of being projected flat from the front (where a pocket on the hip's flare came out
skewed). Each flattened piece is then turned, moved and scaled onto the body's own front (or back) view (x across,
z up) as nearly as it can be near the piece's middle, so a place given in those units lands where it would have; away
from the middle the piece keeps the cloth's own lengths.

    U, V = pattern_chart(f, sleeves)   per texel, in rig units (NaN on the sleeves)
"""
import numpy as np


def flatten(P, T):
    """A least-squares conformal map of the triangles T (indices into P, 3D) to 2D: an (n, 2) array, NaN for vertices
    no triangle uses. Two far-apart vertices are pinned to their places seen from the front (x, z)."""
    used = np.unique(T)
    idx = -np.ones(len(P), int)
    idx[used] = np.arange(len(used))
    n = len(used)
    rows = []
    for a, b, c in T:
        p0, p1, p2 = P[a], P[b], P[c]
        e1 = p1 - p0
        nrm = np.cross(e1, p2 - p0)
        area = np.linalg.norm(nrm) / 2
        if area < 1e-9:
            continue
        e1 = e1 / np.linalg.norm(e1)
        e2 = np.cross(nrm / (2 * area), e1)
        q1 = np.array([(p1 - p0) @ e1, (p1 - p0) @ e2])
        q2 = np.array([(p2 - p0) @ e1, (p2 - p0) @ e2])
        G = np.linalg.inv(np.array([q1, q2])) @ np.array([[-1.0, 1, 0], [-1.0, 0, 1]])   # gradient of a linear field
        w = np.sqrt(area)
        ia = [idx[a], idx[b], idx[c]]
        # du/dx - dv/dy = 0, du/dy + dv/dx = 0 (u at columns 0..n-1, v at n..2n-1)
        r1 = np.zeros(2 * n); r2 = np.zeros(2 * n)
        for k in range(3):
            r1[ia[k]] += w * G[0, k]; r1[n + ia[k]] -= w * G[1, k]
            r2[ia[k]] += w * G[1, k]; r2[n + ia[k]] += w * G[0, k]
        rows += [r1, r2]
    A = np.array(rows)
    Q = P[used]
    # Pins: the two vertices furthest apart, at their front-view places.
    i0 = np.argmin(Q[:, 2]); i1 = np.argmax(np.linalg.norm(Q - Q[i0], axis=1))
    pins = {i0: (Q[i0, 0], Q[i0, 2]), i1: (Q[i1, 0], Q[i1, 2])}
    free = [k for k in range(2 * n) if (k % n) not in pins]
    rhs = np.zeros(len(A))
    for k, (pu, pv) in pins.items():
        rhs -= A[:, k] * pu + A[:, n + k] * pv
    sol, *_ = np.linalg.lstsq(A[:, free], rhs, rcond=None)
    x = np.zeros(2 * n)
    x[free] = sol
    for k, (pu, pv) in pins.items():
        x[k], x[n + k] = pu, pv
    out = np.full((len(P), 2), np.nan)
    out[used] = np.stack([x[:n], x[n:]], 1)
    return out


def fit_onto(flat, target, weight):
    """The similarity (turn, scale, move; a mirror if need be) taking flat onto target best where weight is high,
    the scale then set to keep the cloth's own size (the conformal map's scale is free)."""
    w = weight / weight.sum()
    mf, mt = w @ flat, w @ target
    A, B = flat - mf, target - mt
    H = (A * w[:, None]).T @ B
    U, S, Vt = np.linalg.svd(H)
    R = U @ Vt
    return mf, mt, R


def pattern_chart(f, sleeves=None, anchor_z=None):
    g = f.tx.g
    wi = g.welded()
    P = np.zeros((wi.max() + 1, 3))
    P[wi] = g.pos
    T = wi[g.tri]
    cent = P[T].mean(1)
    # Which piece each triangle is on: a sleeve (past the armhole), else the front or back by the side seam's split,
    # the fronts by side.
    front = cent[:, 1] - f.centre_y(cent[:, 2]) < 0
    on_sleeve = np.zeros(len(T), bool)
    if sleeves is not None:
        # A triangle is on a sleeve if most of its texels are.
        tex_tri = f.tx.tri
        counts = np.bincount(tex_tri, minlength=len(T)).astype(float)
        on = np.bincount(tex_tri, weights=sleeves.on.astype(float), minlength=len(T))
        on_sleeve = on > 0.5 * np.maximum(counts, 1)
    piece = np.where(on_sleeve, -1, np.where(front, np.where(cent[:, 0] >= 0, 0, 1), 2))
    UV = np.full((len(P), 3, 2), np.nan)     # per piece, so a vertex on two pieces has a place on each
    flat_of = {}
    az = anchor_z if anchor_z is not None else f.rig.head('spine.003')[2]
    for k in (0, 1, 2):
        Tk = T[piece == k]
        if not len(Tk):
            continue
        # Each connected part of a piece is laid flat on its own, triangles joined only where they share an edge: two
        # parts touching at a single corner have a similarity each that costs nothing, so with one pin in each the
        # conformal map shrank the larger to a point (the open-to-the-neck coats' fronts, 2026-12-05: no pockets).
        parent = {}
        def find(a):
            while parent.get(a, a) != a:
                a = parent[a]
            return a
        by_edge = {}
        for t, (a, b, c) in enumerate(Tk):
            for x, y in ((a, b), (b, c), (c, a)):
                e = (min(x, y), max(x, y))
                if e in by_edge:
                    rx, ry = find(t), find(by_edge[e])
                    if rx != ry:
                        parent[rx] = ry
                else:
                    by_edge[e] = t
        comp = np.array([find(t) for t in range(len(Tk))])
        for cpt in np.unique(comp):
            Tc = Tk[comp == cpt]
            if len(Tc) < 3:
                continue
            flat = flatten(P, Tc)
            used = np.unique(Tc)
            tgt = np.stack([P[used, 0], P[used, 2]], 1)
            # Near the piece's middle front (or back) at chest height the place matches the front view.
            mid_x = 0.0
            wgt = np.exp(-((P[used, 0] - mid_x * 0) ** 2 / 6.0 + (P[used, 2] - az) ** 2 / 6.0))
            mf, mt, R = fit_onto(flat[used], tgt, wgt + 1e-3)
            moved = (flat[used] - mf) @ R + mt
            UV[used, k] = moved
    # Per texel: its triangle's piece, its corners' places on that piece, mixed by its barycentric weights.
    tp = piece[f.tx.tri]
    corners = T[f.tx.tri]
    U = np.full(len(f.p), np.nan)
    V = np.full(len(f.p), np.nan)
    ok = tp >= 0
    cu = UV[corners[ok], tp[ok][:, None].repeat(3, 1)]          # (m, 3, 2)
    uv = (f.tx.bary[ok][:, :, None] * cu).sum(1)
    U[ok], V[ok] = uv[:, 0], uv[:, 1]
    return U, V, tp, UV, piece
