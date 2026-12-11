"""An under-layer for the mass (mass2.py's "under"): a coarse grid round the head from the crown pole to UNDER_TO, just
under the mass (UNDER_INSET) wherever it covers, so the scalp never shows through a slit between two strips (where
side locks part, Parted's top). Where the mass covers is found by rays from the head's middle; holes up to a cell or
two (the slits) are closed, the outer edge kept (a closing: grown then shrunk), so it never shows past a hem.
"""
import math
import numpy as np

import kit as K

UNDER_TO = math.radians(118)   # from the crown pole
UNDER_GRID = (11, 30)          # rows from the pole, columns round
UNDER_INSET = 0.007            # cells under the mass
UNDER_GAP = 0.004              # cells off the head at least
ALWAYS_NEAR = math.radians(12)   # radians round a must-cover direction its cells are covered within
CLOSE = 1                      # grid cells a hole may be across, either way, to be closed


def grow(m, wrap=True):
    g = m.copy()
    g[1:] |= m[:-1]
    g[:-1] |= m[1:]
    g |= np.roll(m, 1, 1) | np.roll(m, -1, 1)
    return g


def shrink(m):
    g = m.copy()
    g[1:] &= m[:-1]
    g[:-1] &= m[1:]
    g &= np.roll(m, 1, 1) & np.roll(m, -1, 1)
    return g


def build(kit, always=None):
    """always: unit directions from the head's middle whose cells (and the cells within ALWAYS_NEAR of them) are
    covered wherever the mass is (a parting's line: the two sides lean away from it and open a slit wider than CLOSE)."""
    H = kit.head
    V = np.array(kit.verts)
    F = np.array(kit.faces)
    tri = V[F]
    nt, nphi = UNDER_GRID
    th = np.linspace(0, UNDER_TO, nt)
    ph = np.linspace(0, 2 * np.pi, nphi, endpoint=False)
    T, P = np.meshgrid(th, ph, indexing='ij')
    D = H.dir(T, P).reshape(-1, 3)
    head = H.depth(H.c, D)
    head = np.where(np.isnan(head), 0.0, head)
    hits = K.ray_hits(np.tile(H.c, (len(D), 1)), D, tri)
    near = K.nearest(np.where(hits > head[:, None] + 1e-4, hits, np.inf))   # the mass's inner side
    has = ~np.isnan(near)
    r = np.where(has, near - UNDER_INSET, np.nan).reshape(nt, nphi)
    has = has.reshape(nt, nphi)
    cov = has.copy()
    for _ in range(CLOSE):
        cov = grow(cov)
    for _ in range(CLOSE):
        cov = shrink(cov)
    cov |= has
    if always is not None and len(always):
        A = np.asarray(always, float)
        near_line = (D @ A.T).max(1) >= math.cos(ALWAYS_NEAR)
        cov |= near_line.reshape(nt, nphi)
    cov[0] = cov[0].any()   # the pole row is one point
    # Radii where there was no hit (a closed hole) from the neighbours.
    r = K.smooth_grid(np.where(has, r, np.nan), has, 0)
    for _ in range(4):
        fill = K.smooth_grid(np.where(np.isnan(r), 0, r), ~np.isnan(r), 1)
        r = np.where(np.isnan(r) & cov, fill, r)
    head2 = head.reshape(nt, nphi)
    r = np.where(np.isnan(r), head2 + UNDER_GAP, r)
    r = np.maximum(r, head2 + UNDER_GAP)
    P3 = H.c + D.reshape(nt, nphi, 3) * r[..., None]
    N = D.reshape(nt, nphi, 3).copy()
    idx = np.arange(nt * nphi).reshape(nt, nphi)
    f = []
    for i in range(nt - 1):
        for j in range(nphi):
            j2 = (j + 1) % nphi
            if cov[i, j] and cov[i + 1, j] and cov[i, j2] and cov[i + 1, j2]:
                a, b, c, d = idx[i, j], idx[i + 1, j], idx[i + 1, j2], idx[i, j2]
                f += [(a, b, c), (a, c, d)]
    if not f:
        return
    # Only the vertices the faces use.
    F2 = np.array(f)
    used = np.unique(F2)
    remap = -np.ones(nt * nphi, int)
    remap[used] = np.arange(len(used))
    u = (P / (2 * np.pi)) * 4 % 1.0
    v = T / UNDER_TO
    uv = np.c_[u.ravel() * 0.999, K.CAP_V0 + v.ravel() * (K.CAP_V1 - K.CAP_V0)]
    kit.add(P3.reshape(-1, 3)[used], N.reshape(-1, 3)[used], uv[used], remap[F2])
    kit.parts.append({'part': 'under', 'cells': int(len(f) // 2)})
