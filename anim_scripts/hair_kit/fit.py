"""Fitting a kit mesh's silhouette to its sprites' (the drawn outline, ink less FIT_INK pixels): a smooth stretch of
the whole mesh about the head's middle, per view, so its outline lies where the art's does, without changing how the
locks are laid out. Used by mass2.py.

Per view (front and side; the back's x stretch blended with the front's by how far back a place is): above the head's
middle by angle round it (a fan of FIT_BIN degree bins: the outer edge's distance from the middle, art over mesh),
below it by row (each side's outer edge across, art over mesh). The ratios are smoothed, held to FIT_RANGE and
applied to each place's offset from the middle in that view's plane, a few rounds as the views share y.
"""
import math
import numpy as np

import score as S

FIT_INK = 2.0          # pixels of the art's outline ink left outside the mesh (the game draws its own outline)
FIT_BIN = 4            # degrees a bin of the fan above the middle
FIT_RANGE = (0.92, 1.35)  # a stretch held to this (taken in hard, the mass meets the head and it shows through)
FAN_LEAST = 1.0       # over the head never taken in (the mass would meet the scalp, which shows through)
KEEP_ABOVE = 0.03     # cells under the head's middle from which up nothing is taken in
FIT_ROUNDS = 3
FIT_SMOOTH = 3         # bins (or rows / 4) the ratios are smoothed over either way
FIT_FLOOR = 0.6        # share of the art's extent the mesh must reach in a bin or row to be stretched to it (less:
                       # the mesh has no hair there to stretch, e.g. a tail it didn't build)
BELOW_LEAST = 0.6     # under the chin a stretch may take hair in to this
BELOW_CHIN_PX = 4     # pixels under the chin from which
FIT_GAP = 0.010        # cells: a place is kept this far outside the head at least


def erode(m, px):
    """The mask shrunk by px pixels (a square step, rounded)."""
    m = m.copy()
    for _ in range(int(round(px))):
        e = m.copy()
        e[1:] &= m[:-1]
        e[:-1] &= m[1:]
        e[:, 1:] &= m[:, :-1]
        e[:, :-1] &= m[:, 1:]
        m = e
    return m


def plain(fr, V, F, view):
    """Where the mesh is in a view, ignoring the head (its outer outline is what is fitted)."""
    z = np.full((256, 256), -np.inf)
    ids = np.zeros((256, 256), np.int8)
    S.raster(S.project(fr, fr['rows'], V, view), F, z, ids, 2)
    return ids == 2


def fan(mask, cx, cy, nb):
    """Per bin of angle above the middle (0 = to the picture's right, going over the top), the outer edge's distance."""
    ys, xs = np.nonzero(mask)
    sel = ys <= cy
    dx, dy = xs[sel] - cx, cy - ys[sel]
    ang = np.degrees(np.arctan2(dy, dx))
    r = np.hypot(dx, dy)
    out = np.zeros(nb)
    b = np.clip((ang / FIT_BIN).astype(int), 0, nb - 1)
    np.maximum.at(out, b, r)
    return out


def rows(mask, cx):
    """Per row, the outer edge's distance from cx on the right (+) and on the left."""
    R = np.zeros(256)
    L = np.zeros(256)
    for y in range(256):
        xs = np.nonzero(mask[y])[0]
        if len(xs):
            R[y] = max(xs.max() + 0.5 - cx, 0)
            L[y] = max(cx - xs.min() + 0.5, 0)
    return R, L


def ratio(art, mesh, n_smooth, lo=None):
    ok = (mesh >= FIT_FLOOR * art) & (art > 2) & (mesh > 2)
    r = np.where(ok, art / np.maximum(mesh, 1e-6), np.nan)
    # Fill holes from neighbours and smooth.
    idx = np.arange(len(r))
    if (~np.isnan(r)).sum() < 2:
        return np.ones(len(r))
    r = np.where(np.isnan(r), np.interp(idx, idx[~np.isnan(r)], r[~np.isnan(r)]), r)
    # Where neither has hair, 1.
    none = (art <= 2) & (mesh <= 2)
    r[none] = 1.0
    for _ in range(n_smooth):
        r[1:-1] = (r[:-2] + r[1:-1] + r[2:]) / 3
    return np.clip(r, FIT_RANGE[0] if lo is None else lo, FIT_RANGE[1])


def view_fit(fr, V, F, art, view):
    """Per vertex (dx, dy) multipliers in this view's plane: (scale across, scale up) for places above the middle by
    the fan, across only below by rows."""
    H_c = fr['_head_c']
    X, Y, _ = S.project(fr, fr['rows'], V, view)
    cX, cY, _ = S.project(fr, fr['rows'], H_c[None], view)
    cX, cY = float(cX[0]), float(cY[0])
    mesh = plain(fr, V, F, view)
    target = erode(art, FIT_INK)
    nb = int(math.ceil(180 / FIT_BIN))
    fa = np.maximum(ratio(fan(target, cX, cY, nb), fan(mesh, cX, cY, nb), FIT_SMOOTH), FAN_LEAST)
    aR, aL = rows(target, cX)
    mR, mL = rows(mesh, cX)
    rR, rL = ratio(aR, mR, FIT_SMOOTH * 4), ratio(aL, mL, FIT_SMOOTH * 4)
    # Under the chin no head is in the way: hanging hair may be drawn in further (side locks hung in front of the
    # cheek where the side sprite has them behind the ear).
    chin = float(S.project(fr, fr['rows'], np.array([[H_c[0], fr['chin'], H_c[2]]]), view)[1][0])
    low = np.arange(256) > chin + BELOW_CHIN_PX
    rR = np.where(low, ratio(aR, mR, FIT_SMOOTH * 4, BELOW_LEAST), rR)
    rL = np.where(low, ratio(aL, mL, FIT_SMOOTH * 4, BELOW_LEAST), rL)
    # Per vertex.
    dx, dy = X - cX, cY - Y
    ang = np.degrees(np.arctan2(dy, dx))
    above = dy > 0
    fb = fa[np.clip((ang / FIT_BIN).astype(int), 0, nb - 1)]
    yi = np.clip(np.round(Y).astype(int), 0, 255)
    fr_ = np.where(dx >= 0, rR[yi], rL[yi])
    # Blend over the few pixels round the middle row, so the two rules meet without a seam.
    w = np.clip(dy / 6.0, 0, 1)
    across = fb * w + fr_ * (1 - w)
    up = np.where(above, fb * w + (1 - w), 1.0)
    return across, up


def fit(fr, H, V, F, art, groups=None):
    """V stretched so its silhouettes match art (S.art's masks). H: kit.Head. Returns the new places."""
    V = np.array(V, float)
    fr['_head_c'] = H.c
    c = H.c
    head_tri = H.tri
    for _ in range(FIT_ROUNDS):
        if 0 in art:
            ax0, up0 = view_fit(fr, V, F, art[0], 0)
        else:
            ax0, up0 = np.ones(len(V)), np.ones(len(V))
        if 2 in art:
            ax2, up2 = view_fit(fr, V, F, art[2], 2)
        else:
            ax2, up2 = ax0, up0
        if 1 in art:
            az1, up1 = view_fit(fr, V, F, art[1], 1)
        else:
            az1, up1 = np.ones(len(V)), np.ones(len(V))
        # Front against back by how far back the place is.
        wb = np.clip(0.5 - (V[:, 2] - c[2]) / (2 * H.r[2]), 0, 1)
        sx = ax0 * (1 - wb) + ax2 * wb
        upx = up0 * (1 - wb) + up2 * wb
        # y: the two views' stretches averaged (each sees the top).
        sy = (upx + up1) / 2
        high = V[:, 1] > c[1] - KEEP_ABOVE
        sx = np.where(high, np.maximum(sx, 1), sx)
        az1 = np.where(high, np.maximum(az1, 1), az1)
        sy = np.maximum(sy, 1)
        V[:, 0] = c[0] + (V[:, 0] - c[0]) * sx
        V[:, 2] = c[2] + (V[:, 2] - c[2]) * az1
        V[:, 1] = np.where(V[:, 1] > c[1], c[1] + (V[:, 1] - c[1]) * sy, V[:, 1])
        V = outside_head(H, V)
    return V


def outside_head(H, V):
    """Places pushed out to FIT_GAP outside the head where a stretch took them in."""
    import kit as K
    d = V - H.c
    n = np.linalg.norm(d, axis=1)
    u = d / (n[:, None] + 1e-12)
    near = n < np.max(H.r) * 1.25
    if not near.any():
        return V
    idx = np.nonzero(near)[0]
    hit = K.farthest(K.ray_hits(np.broadcast_to(H.c, (len(idx), 3)).copy(), u[idx], H.tri), 1.0)
    hit = np.where(np.isnan(hit), 0, hit)
    need = hit + FIT_GAP
    push = n[idx] < need
    V[idx[push]] = H.c + u[idx[push]] * need[push, None]
    return V


# ---- trimming: faces the art has no hair under in every view that sees them

TRIM_PX = 3.0          # pixels from the art's hair past which a face counts as having none under it
TRIM_SEES = 0.45       # least share of a face's outward direction toward a view for that view to have a say


def distance_out(mask):
    """Per pixel, the distance to the nearest pixel of mask (0 on it), a two-pass chamfer (3-4)."""
    big = 1e6
    d = np.where(mask, 0.0, big)
    h, w = d.shape
    for y in range(h):
        if y > 0:
            d[y] = np.minimum(d[y], d[y - 1] + 1)
            d[y, 1:] = np.minimum(d[y, 1:], d[y - 1, :-1] + 1.414)
            d[y, :-1] = np.minimum(d[y, :-1], d[y - 1, 1:] + 1.414)
        for x in range(1, w):
            d[y, x] = min(d[y, x], d[y, x - 1] + 1)
    for y in range(h - 1, -1, -1):
        if y < h - 1:
            d[y] = np.minimum(d[y], d[y + 1] + 1)
            d[y, 1:] = np.minimum(d[y, 1:], d[y + 1, :-1] + 1.414)
            d[y, :-1] = np.minimum(d[y, :-1], d[y + 1, 1:] + 1.414)
        for x in range(w - 2, -1, -1):
            d[y, x] = min(d[y, x], d[y, x + 1] + 1)
    return d


def trim(fr, H, V, F, art, keep=None):
    """Which faces to keep: a face goes where every view that sees it (its outward direction toward the view over
    TRIM_SEES) has no hair within TRIM_PX of it. keep: faces never trimmed (bool per face)."""
    V = np.asarray(V, float)
    F = np.asarray(F)
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    cen = (a + b + c) / 3
    n = np.cross(b - a, c - a)
    out = cen - np.c_[np.full(len(cen), H.c[0]), np.minimum(cen[:, 1], H.c[1]), np.full(len(cen), H.c[2])]
    n = np.where(((n * out).sum(1) < 0)[:, None], -n, n)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    seen = np.zeros(len(F), int)
    bare = np.zeros(len(F), int)
    for view, test in ((0, n[:, 2] > TRIM_SEES), (2, n[:, 2] < -TRIM_SEES), (1, np.abs(n[:, 0]) > TRIM_SEES)):
        if view not in art:
            continue
        D = distance_out(art[view])
        X, Y, _ = S.project(fr, fr['rows'], cen, view)
        xi, yi = np.clip(np.round(X).astype(int), 0, 255), np.clip(np.round(Y).astype(int), 0, 255)
        far = D[yi, xi] > TRIM_PX
        seen += test
        bare += test & far
    kill = (seen > 0) & (bare == seen)
    if keep is not None:
        kill &= ~keep
    return ~kill


# ---- under the chin: each row's span of hanging hair moved and scaled onto the art's (mass2.py's "below")

BELOW_BLEND = 10      # pixels under the chin over which this comes in
BELOW_SCALE = (0.6, 1.35)


def spans(mask):
    lo = np.full(256, np.nan)
    hi = np.full(256, np.nan)
    for y in range(256):
        xs = np.nonzero(mask[y])[0]
        if len(xs):
            lo[y], hi[y] = xs.min(), xs.max() + 1
    return lo, hi


def fill_smooth(a, n):
    idx = np.arange(len(a))
    ok = ~np.isnan(a)
    if ok.sum() < 2:
        return None
    a = np.interp(idx, idx[ok], a[ok])
    for _ in range(n):
        a[1:-1] = (a[:-2] + a[1:-1] + a[2:]) / 3
    return a


def fit_below(fr, H, V, F, art):
    V = np.array(V, float)
    for view, axis in ((0, 0), (1, 2)):
        if view not in art:
            continue
        X, Y, _ = S.project(fr, fr['rows'], V, view)
        chin = float(S.project(fr, fr['rows'], np.array([[H.c[0], fr['chin'], H.c[2]]]), view)[1][0]) + BELOW_CHIN_PX
        mesh = plain(fr, V, F, view)
        target = erode(art[view], FIT_INK)
        al, ah = spans(target)
        ml, mh = spans(mesh)
        rows = np.arange(256)
        both = ~np.isnan(al) & ~np.isnan(ml) & (rows > chin)
        if both.sum() < 4:
            continue
        # Per row: scale about the mesh span's middle and shift its middle onto the art's.
        sc = np.where(both, (ah - al) / np.maximum(mh - ml, 1), np.nan)
        sh = np.where(both, (al + ah) / 2 - (ml + mh) / 2, np.nan)
        mid = np.where(both, (ml + mh) / 2, np.nan)
        sc, sh, mid = fill_smooth(sc, 6), fill_smooth(sh, 6), fill_smooth(mid, 6)
        if sc is None:
            continue
        sc = np.clip(sc, *BELOW_SCALE)
        yi = np.clip(np.round(Y).astype(int), 0, 255)
        w = np.clip((Y - chin) / BELOW_BLEND, 0, 1)
        Xn = mid[yi] + (X - mid[yi]) * sc[yi] + sh[yi]
        dX = (Xn - X) * w
        # Pixels to cells (the front sprite's x runs against the game's).
        if view == 0:
            V[:, 0] -= dX * fr['sx']
        else:
            V[:, 2] += dX * fr['sz']
    return V


# ---- over the cheek: from the eyes to the chin nothing in front of the side sprite's front edge (mass2's "cheek")

CHEEK_SLACK = 2       # pixels in front of the art's front edge allowed
CHEEK_BLEND = 6       # rows over which it comes in at the top


def fit_cheek(fr, H, V, F, art):
    """Places between the head's middle row and the chin, in front of where the side sprite's hair ends in that row,
    taken back to it (side locks framing the face hung over the cheek; side sprites draw them behind it)."""
    V = np.array(V, float)
    if 1 not in art:
        return V
    target = erode(art[1], FIT_INK)
    X, Y, _ = S.project(fr, fr['rows'], V, 1)
    cY = float(S.project(fr, fr['rows'], H.c[None], 1)[1][0])
    chin = float(S.project(fr, fr['rows'], np.array([[H.c[0], fr['chin'], H.c[2]]]), 1)[1][0]) + BELOW_CHIN_PX
    front = np.full(256, np.nan)
    for y in range(256):
        xs = np.nonzero(target[y])[0]
        if len(xs):
            front[y] = xs.max() + 1
    yi = np.clip(np.round(Y).astype(int), 0, 255)
    edge = front[yi]
    w = np.clip((Y - cY) / CHEEK_BLEND, 0, 1) * (Y <= chin)
    over = ~np.isnan(edge) & (X > edge + CHEEK_SLACK) & (w > 0)
    dX = np.where(over, (edge + CHEEK_SLACK - X) * w, 0.0)
    V[:, 2] += dX * fr['sz']
    return outside_head(H, V)
