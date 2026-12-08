"""The tailor's hats and helmets (2026-12-05, Maru: tailor the garments still without a design; the checklist is
Models/unused/tailor/checklist.md). A hat has one opening, where the head goes in; its own frame is taken from that:
the axis square to the opening's plane, the angle round it (0 the front, +90 the figure's left) and the distance out
from it. The parts follow by rule, so the same code fits any hat of the kind:

- the crown's wall: within a little of the opening's own radius at that angle, above the opening;
- the brim: further out than that;
- the band: the crown's wall low down, just above the brim;
- the crown's top: the crown facing up the axis;
- underneath: anything facing down the axis or in toward it (the brim's underside, the inside of the crown).

A helmet is a shell with no brim: its rim is the opening itself.
"""
import math

import numpy as np

from cloth import rounded_rect, line, smooth, bump, ink, crease, noise2, noise3, BASE
from tailor import opening_distance
from patterns import design, cast_shadow, double_line
import fabric
from patterns_more import whip_stitch


def seg_distance(p, A, B, reach=3.0):
    """Distance from points p to the nearest of segments A[i]-B[i] (inf beyond reach), and the distance along a
    running total of the segments' lengths at the nearest point (for dashes; not continuous across gaps)."""
    d = np.full(len(p), np.inf)
    along = np.zeros(len(p))
    cum = np.concatenate([[0], np.cumsum(np.linalg.norm(B - A, axis=1))])
    for k in range(len(A)):
        lo = np.minimum(A[k], B[k]) - reach
        hi = np.maximum(A[k], B[k]) + reach
        idx = np.nonzero(((p >= lo) & (p <= hi)).all(1))[0]
        if not len(idx):
            continue
        ab = B[k] - A[k]
        L2 = max(ab @ ab, 1e-12)
        t = np.clip((p[idx] - A[k]) @ ab / L2, 0, 1)
        dd = np.linalg.norm(p[idx] - (A[k] + np.outer(t, ab)), axis=1)
        better = dd < d[idx]
        d[idx[better]] = dd[better]
        along[idx[better]] = cum[k] + t[better] * np.sqrt(L2)
    d[d > reach] = np.inf
    return d, along


class Hat:
    """A hat or helmet cut into patches at its creases (folds sharper than CREASE degrees), each texel knowing its
    patch. brimmed: the patches reaching the open edge are the brim (a sheet hat's one open edge is the brim's rim);
    the fold between brim and crown is the junction, and the axis is square to the junction's loop."""

    CREASE = 35.0

    def __init__(self, f, ops, brimmed=True, curl=1.0):
        self.f = f
        g = f.tx.g
        w = g.welded()
        P = np.zeros((w.max() + 1, 3))
        P[w] = g.pos
        T = w[g.tri]
        fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
        edges = {}
        for fi, t in enumerate(T):
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                edges.setdefault((min(a, b), max(a, b)), []).append(fi)
        parent = list(range(len(T)))

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        crease, open_faces, open_edges = [], set(), []
        for e, fs in edges.items():
            if len(fs) == 1:
                open_faces.add(fs[0])
                open_edges.append(e)
            elif len(fs) == 2:
                ang = np.degrees(np.arccos(np.clip(fn[fs[0]] @ fn[fs[1]], -1, 1)))
                if ang > self.CREASE:
                    crease.append((e, fs))
                else:
                    parent[root(fs[0])] = root(fs[1])
        patch = np.array([root(i) for i in range(len(T))])
        self.P, self.T, self.fn, self.patch = P, T, fn, patch
        rim_patches = {patch[i] for i in open_faces}
        on_brim = np.isin(patch, list(rim_patches)) if brimmed else np.zeros(len(T), bool)
        self.face_brim = on_brim
        # The junction: creases with brim on one side and crown on the other.
        J = [e for e, fs in crease if on_brim[fs[0]] != on_brim[fs[1]]]
        self.J = np.array(J, int).reshape(-1, 2)
        ring = P[np.unique(self.J)] if len(J) else P[np.unique(np.array(open_edges))]
        c = ring.mean(0)
        _, _, vt = np.linalg.svd(ring - c)
        N = vt[2]
        if N[2] < 0:
            N = -N
        self.c, self.N = c, N
        front = np.array([0, -1.0, 0]) - N * (-N[1])
        self.front = front / np.linalg.norm(front)
        self.left = np.cross(N, self.front)
        if self.left[0] < 0:
            self.left = -self.left
        # Per texel.
        tri = f.tx.tri
        self.brim = on_brim[tri]
        self.tpatch = patch[tri]
        self.h, self.az, self.r = self.place(f.p)
        self.up = f.n @ N
        if len(J):
            self.d_join, self.a_join = seg_distance(f.p, P[self.J[:, 0]], P[self.J[:, 1]], 20.0)
        else:
            self.d_join, self.a_join = np.full(len(f.p), np.inf), np.zeros(len(f.p))
        # Above the brim: the height up the axis over the brim's own top near the crown at that angle (a bowler's
        # brim curls up at the sides above its fold with the crown, so a band measured from the fold is hidden).
        self.above = self.h - self.brim_top(curl)
        OE = np.array(open_edges, int).reshape(-1, 2)
        self.d_rim, self.a_rim = seg_distance(f.p, P[OE[:, 0]], P[OE[:, 1]], 20.0) if len(OE) else (np.full(len(f.p), np.inf), np.zeros(len(f.p)))
        CE = np.array([e for e, fs in crease], int).reshape(-1, 2)
        self.d_crease, self.a_crease = seg_distance(f.p, P[CE[:, 0]], P[CE[:, 1]], 1.0) if len(CE) else (np.full(len(f.p), np.inf), np.zeros(len(f.p)))

    def brim_top(self, near=1.0):
        """At each texel's angle round the axis, the highest the brim reaches within near of the junction (or the
        junction's own height where the brim is lower)."""
        if not len(self.J):
            return np.full(len(self.f.p), self.h.min())
        P = self.P
        vh, vaz, _ = self.place(P)
        jv = np.unique(self.J)
        jd, _ = seg_distance(P, P[self.J[:, 0]], P[self.J[:, 1]], near)
        bv = np.unique(self.T[self.face_brim])
        bins = np.linspace(-180, 180, 37)
        top = np.full(36, np.nan)
        for i in range(36):
            def inbin(v):
                return v[((vaz[v] >= bins[i] - 5) & (vaz[v] < bins[i + 1] + 5))]
            cand = list(inbin(jv)) + [v for v in inbin(bv) if np.isfinite(jd[v])]
            if cand:
                top[i] = vh[cand].max()
        mids = (bins[:-1] + bins[1:]) / 2
        ok = np.isfinite(top)
        top = np.interp(mids, np.concatenate([mids[ok] - 360, mids[ok], mids[ok] + 360]), np.concatenate([top[ok]] * 3))
        # Smoothed round the hat (a band's edge runs level, not stepping with the mesh's vertices), never below the
        # bins' own heights by much.
        kern = np.array([1, 2, 3, 4, 3, 2, 1], float)
        kern /= kern.sum()
        sm = np.convolve(np.concatenate([top[-3:], top, top[:3]]), kern, 'valid')
        sm = np.maximum(sm, top - 0.15)
        sm = np.convolve(np.concatenate([sm[-3:], sm, sm[:3]]), kern, 'valid')
        A = np.concatenate([mids - 360, mids, mids + 360])
        return np.interp(self.az, A, np.concatenate([sm] * 3))

    def place(self, Q):
        q = Q - self.c
        h = q @ self.N
        flat = q - np.outer(h, self.N)
        az = np.degrees(np.arctan2(flat @ self.left, flat @ self.front))
        return h, az, np.linalg.norm(flat, axis=1)

    def top_patch(self):
        """The crown's top: the patch (not the brim) facing furthest up the axis on average; and its middle, the
        texel nearest the mean of the texels facing straight up."""
        best, top = -2, None
        for pk in np.unique(self.tpatch[~self.brim]):
            on = (self.tpatch == pk) & ~self.brim
            if on.sum() > 50 and self.up[on].mean() > best:
                best, top = self.up[on].mean(), on
        flat = self.up > np.percentile(self.up, 97)
        mid = self.f.p[flat].mean(0)
        k = np.argmin(np.linalg.norm(self.f.p - mid, axis=1) - 0.5 * self.up)
        return top, self.f.p[k]

    def round_at(self, az0):
        """Distance round the axis from the angle az0 (signed, units, at each texel's own radius)."""
        return np.radians((self.az - az0 + 180) % 360 - 180) * np.maximum(self.r, 0.5)


def debug_parts(f, c, ops):
    """Each part in its own tone, to check the frame: brim 0.5, band 0.7, crown top 0.95, wall 0.85, creases 0.2."""
    H = Hat(f, ops)
    c.g[:] = 0.85
    c.g[H.brim] = 0.5
    c.g[(~H.brim) & (H.d_join < 0.6)] = 0.7
    c.g[(~H.brim) & (H.up > 0.6)] = 0.95
    c.g[H.d_crease < 0.05] = 0.2


design('hat_debug')(debug_parts)


# ------------------------------------------------------------------------------------------------- shared pieces
def felt(u, v, p):
    """Felt: no threads; a soft cloud and a faint nap (lighter and darker drifts brushed one way)."""
    cloud = noise2(u, v, 0.9, 0.9, 21) - 0.5
    nap = noise2(u, v, 0.08, 0.6, 22) - 0.5
    fleck = np.clip(noise2(u, v, 0.04, 0.04, 23) - 0.75, 0, 1) / 0.25
    return 1 + 0.06 * cloud + 0.035 * nap - 0.05 * fleck


def straw(c, s, t, m, row=0.45, plait=0.3):
    """Plaited straw sewn in rows (a boater's or a sun hat's): s across the rows, t along them. Each row a braid of
    chevrons; the rows' joins darker, each strand lit along its middle."""
    k = np.mod(s / row, 1.0)
    phase = np.mod(t / plait + np.abs(k - 0.5) * 1.4 * np.sign(np.mod(np.floor(s / row), 2) - 0.5), 1.0)
    strand = np.abs(phase - 0.5) * 2          # 0 at a strand's middle, 1 at its edges
    c.shade(m * (0.24 * smooth((strand - 0.72) / 0.08) + 0.05 * (noise2(s, t, 0.2, 0.05, 31) - 0.5)))
    c.light(m * 0.08 * smooth((0.3 - strand) / 0.1))
    c.shade(m * 0.35 * line(np.abs(k - 0.5) - 0.5, 0.03))  # the row joins (k near 0 or 1)
    c.shade(m * 0.10 * line(np.minimum(k, 1 - k), 0.06))


def hat_grain(f, c, H, kind):
    around = H.round_at(0.0)
    if kind == 'felt':
        c.g *= felt(H.h, around, f.p)
    else:
        c.g *= fabric.FABRICS[kind](H.h, around, f.p)


def bound_brim(c, H, width=0.2, tone=0.86, stitch=0.13):
    """The brim's rim bound with ribbon: a band a touch darker, inked on its inner edge, stitched through."""
    m = H.brim * 1.0
    on = m * (H.d_rim < width)
    c.g = np.where(on > 0.5, c.g * tone, c.g)
    ink(c, H.d_rim - width, m, width=0.016)
    c.stitches(H.d_rim, H.a_rim, stitch, mask=m, dash=0.14)
    c.shade(m * 0.25 * smooth(1 - H.d_rim / 0.04))


def hat_band(c, f, H, height=0.55, tone=0.78, ribs=0.05, kind='grosgrain'):
    """A band round the crown from the junction up height: ribbon (grosgrain's fine ribs across it) or leather; inked
    top edge with a shadow on the crown above it. Returns the band's chart (round from the front, up)."""
    crown = (~H.brim) * 1.0
    sd = H.above - height
    on = crown * (sd < 0)
    u, v = H.round_at(0.0), H.above
    c.g = np.where(on > 0.5, BASE * tone, c.g)
    if kind == 'grosgrain':
        c.shade(on * 0.10 * (0.5 + 0.5 * np.cos(u / ribs * 2 * math.pi)))
        c.light(on * 0.08 * np.exp(-((v - height * 0.6) / (height * 0.25)) ** 2))   # the ribbon's sheen
    else:
        c.g *= np.where(on > 0.5, fabric.leather(u, v, f.p), 1.0)
        c.stitches(sd, u, -0.08, mask=on, dash=0.12)
        c.stitches(-sd, u, height - 0.08, mask=on, dash=0.12)
    cast_shadow(c, sd, crown, 0.07, 0.22)
    ink(c, sd, crown, width=0.018)
    return u, v, on


def bow(c, u, v, cu, cv, m, w=0.34, h=0.22):
    """A flat ribbon bow at (cu, cv) of a band's chart: two loops either side of a knot, two short tails below."""
    du, dv = u - cu, v - cv
    for sx in (1, -1):
        loop = np.hypot((du - sx * w * 0.62) / w * 1.6, dv / h) - 1
        c.g = np.where((loop < 0) & (m > 0.5), BASE * 0.8, c.g)
        c.shade(m * (loop < 0) * 0.25 * smooth((np.abs(du) - w * 0.95) / 0.1 + 0.5) * (np.abs(du) > w * 0.3))
        c.shade(m * (loop < 0) * 0.12 * np.clip(1 - np.abs(dv) / h, 0, 1) * (np.abs(du) < w * 0.5))
        cast_shadow(c, loop * h, m, 0.05, 0.25)
        ink(c, loop * h, m, width=0.016)
        tail = rounded_rect(du * sx, dv, w * 0.05, w * 0.4, -h * 2.2, -h * 0.3, 0.03)
    knot = rounded_rect(du, dv, -w * 0.2, w * 0.2, -h * 0.7, h * 0.7, 0.05)
    c.g = np.where((knot < 0) & (m > 0.5), BASE * 0.76, c.g)
    cast_shadow(c, knot, m, 0.04, 0.2)
    ink(c, knot, m, width=0.016)


def metal(c, f, H, tone=0.93, seed=0):
    """Pressed steel: smooth, a broad sheen where the shell faces half up, fine scratches and a few dents."""
    c.g[:] = BASE * tone
    c.light(0.16 * np.exp(-((H.up - 0.55) / 0.2) ** 2))
    c.shade(0.10 * np.clip(-H.up, 0, 1))
    c.g *= 1 + 0.05 * (noise3(f.p + seed, 0.6) - 0.5)
    # Scratches: thin streaks where a stretched noise crosses a level.
    for k, (sx, sz) in enumerate(((0.04, 0.9), (0.9, 0.04))):
        q = noise2(H.round_at(37.0 * k), H.h, sz, sx, 41 + k + seed)
        c.light(0.18 * line(q - 0.5, 0.006) * (noise3(f.p + 7 * k, 0.4) > 0.62))
    dent = np.clip(noise3(f.p * 1.0 + 3 + seed, 0.35) - 0.78, 0, 1) / 0.22
    c.shade(0.12 * dent)


def rivet(c, du, dv, m, r=0.13):
    rr = np.hypot(du, dv)
    c.shade(m * 0.35 * bump(np.hypot(du, dv + 0.05) - r, 0.05) * (rr > r))
    c.g = np.where((rr < r) & (m > 0.5), BASE * (0.6 + 0.35 * smooth(dv / (0.6 * r) + 0.3)), c.g)
    c.metal(m * smooth((r - rr) / 0.01 + 0.5))
    c.light(m * 0.5 * smooth((r * 0.35 - np.hypot(du + 0.25 * r, dv - 0.3 * r)) / 0.02))
    ink(c, rr - r, m, width=0.016)


# ------------------------------------------------------------------------------------------------------- designs
@design('cowboyHat')
def cowboy_hat(f, c, ops):
    """A felt cowboy hat: brushed felt, the crown's pinches and the brim's curl shaded along their folds, a stitched
    leather hatband with round conchos and a buckle on the left, the brim's edge sewn with two rows."""
    H = Hat(f, ops)
    hat_grain(f, c, H, 'felt')
    crown = (~H.brim) * 1.0
    # The pinches: soft shade along the crown's own folds (away from the band).
    c.shade(crown * (H.d_join > 0.7) * 0.18 * bump(H.d_crease, 0.12))
    ink(c, H.d_crease, crown * (H.d_join > 0.7) * 0.6, width=0.012)
    u, v, on = hat_band(c, f, H, height=0.8, tone=0.55, kind='leather')
    for az in (-150, -90, -30, 30, 150):
        du, dv = H.round_at(az), v - 0.4
        rr = np.hypot(du, dv)
        c.g = np.where((rr < 0.28) & (on > 0.5), BASE * (0.84 + 0.14 * smooth(dv / 0.12)), c.g)
        ink(c, rr - 0.28, on, width=0.02)
        ink(c, rr - 0.16, on, width=0.012, tone=0.5)
        c.shade(on * 0.35 * bump(np.hypot(du, dv + 0.05) - 0.28, 0.05) * (rr > 0.28))
    # The buckle: a square frame on the left side.
    du, dv = H.round_at(90.0), v - 0.4
    frame = np.maximum(np.abs(du), np.abs(dv)) - 0.33
    ring = np.abs(frame + 0.06) - 0.06
    c.g = np.where((ring < 0) & (on > 0.5), BASE * 0.9, c.g)
    ink(c, ring, on, width=0.012)
    c.shade(on * 0.25 * bump(frame - 0.03, 0.03) * (frame > 0))
    m = H.brim * 1.0
    c.stitches(H.d_rim, H.a_rim, 0.2, mask=m, dash=0.22, width=0.04)
    c.stitches(H.d_rim, H.a_rim, 0.4, mask=m, dash=0.22, width=0.04)
    c.shade(m * 0.3 * smooth(1 - H.d_rim / 0.05))
    c.shade(m * 0.12 * bump(H.d_join, 0.15))      # where the brim turns up from the crown


@design('bowlerHat')
def bowler_hat(f, c, ops):
    """A bowler: stiff smooth felt with a sheen on the dome, a grosgrain band with a flat bow on the left, the
    brim's rolled edge bound in ribbon."""
    H = Hat(f, ops, curl=2.2)
    hat_grain(f, c, H, 'felt')
    crown = (~H.brim) * 1.0
    c.light(crown * 0.12 * np.exp(-((H.up - 0.6) / 0.18) ** 2))
    u, v, on = hat_band(c, f, H, height=0.75, tone=0.6)
    bow(c, H.round_at(90.0), v, 0.0, 0.38, (~H.brim) * 1.0, w=0.7, h=0.36)
    bound_brim(c, H, width=0.3)


@design('hatTop')
def top_hat(f, c, ops):
    """A top hat: silk plush with long vertical sheen streaks, a broad grosgrain band, a sewn seam round the top's
    edge, the curled brim bound in ribbon."""
    H = Hat(f, ops)
    around = H.round_at(0.0)
    crown = (~H.brim) * 1.0
    c.g *= 1 + 0.035 * (noise2(H.h, around, 1.5, 0.12, 51) - 0.5)
    streak = noise2(H.h, around, 3.0, 0.5, 52)
    c.light(crown * (H.up < 0.5) * 0.16 * smooth((streak - 0.55) / 0.12))
    c.shade(crown * (H.up < 0.5) * 0.04 * smooth((0.4 - streak) / 0.2))
    top = crown * (H.d_join > 1.5)
    c.seam(H.d_crease, H.a_crease, mask=top)
    c.stitches(H.d_crease, H.a_crease, 0.1, mask=top * (H.up > 0.6))
    u, v, on = hat_band(c, f, H, height=1.1, tone=0.58)
    bound_brim(c, H, width=0.3)


@design('hatLadies')
def ladies_hat(f, c, ops):
    """A sun hat of plaited straw sewn in rows (rings on the brim, round and up the crown), a ribbon band with a
    rosette on the left, the brim's edge finished with a wired row."""
    H = Hat(f, ops, curl=2.0)
    crown = (~H.brim) * 1.0
    brim = H.brim * 1.0
    straw(c, H.d_rim, H.a_rim * 0 + H.round_at(0.0), brim)
    top, mid = H.top_patch()
    wall = crown * ~top
    straw(c, np.where(np.isfinite(H.d_join), H.d_join, H.h), H.round_at(0.0), wall)
    # The top: a spiral out from its middle, as a straw crown is sewn.
    q = f.p - mid
    rad = np.linalg.norm(q - np.outer(q @ H.N, H.N), axis=1)
    ang = np.arctan2(q @ H.left, q @ H.front)
    straw(c, rad + ang / (2 * math.pi) * 0.45, ang * np.maximum(rad, 0.3), top * 1.0)
    c.shade(brim * 0.2 * smooth(1 - H.d_rim / 0.05))
    u, v, on = hat_band(c, f, H, height=0.75, tone=0.62)
    # A rosette: petals round a button, sewn on the band at the left.
    du, dv = H.round_at(80.0), v - 0.45
    a = np.arctan2(dv, du)
    rr = np.hypot(du, dv)
    petal = rr - (0.55 + 0.13 * np.cos(5 * a))
    m = crown
    cast_shadow(c, petal, m, 0.06, 0.25)
    c.g = np.where((petal < 0) & (m > 0.5), BASE * (0.84 - 0.12 * np.abs(np.sin(2.5 * a))), c.g)
    ink(c, petal, m, width=0.016)
    for k in range(5):
        ang = (k + 0.5) * 2 * math.pi / 5
        ink(c, np.abs(du * np.sin(ang) - dv * np.cos(ang)), m * (petal < 0) * ((du * np.cos(ang) + dv * np.sin(ang)) > 0.1) * 0.5, width=0.008)
    c.button(du, dv, radius=0.18, mask=m, holes=0)


@design('beret')
def beret(f, c, ops):
    """A wool beret: soft felt, gathers fanning out from the stalk (the tuft at its middle), a leather band round the
    head opening, stitched."""
    H = Hat(f, ops, brimmed=False)
    around = H.round_at(0.0)
    c.g *= felt(H.h, around, f.p)
    # The stalk: where the axis comes through the top (the gathers fan out round the axis).
    top = f.p[np.argmin(np.where(H.up > 0.3, H.r, np.inf))]
    d = np.linalg.norm(f.p - top, axis=1)
    c.shade(0.06 * (0.5 + 0.5 * np.cos(np.radians(H.az) * 9)) * smooth((d - 0.6) / 0.3) * smooth((4.5 - d) / 1.0))
    st = d - 0.25
    cast_shadow(c, st, 1.0, 0.06, 0.3)
    c.g = np.where(st < 0, BASE * 0.7, c.g)
    ink(c, st, None, width=0.014)
    # The band round the opening: leather, stitched along its top.
    w = 0.6
    on = H.d_rim < w
    c.g = np.where(on, c.g * 0.72 * fabric.leather(around, H.d_rim, f.p), c.g)
    c.stitches(H.d_rim, around, w - 0.1, mask=on * 1.0, dash=0.13)
    ink(c, H.d_rim - w, None, width=0.016)
    cast_shadow(c, w - H.d_rim, (~on) * 1.0, 0.05, 0.15)
    c.shade(0.3 * smooth(1 - H.d_rim / 0.05))


@design('simpleHelmet')
def simple_helmet(f, c, ops):
    """A pressed steel helmet: a sheen and scuffs on the bowl, a rolled bead round the brim's edge, rivets round the
    bowl just above the brim holding the liner, and a chin-strap lug riveted at each side."""
    H = Hat(f, ops)
    metal(c, f, H, seed=1)
    brim = H.brim * 1.0
    c.light(brim * 0.35 * bump(H.d_rim - 0.1, 0.07))
    ink(c, H.d_rim - 0.22, brim, width=0.016)
    c.shade(brim * 0.2 * bump(H.d_rim - 0.28, 0.06))
    crown = (~H.brim) * 1.0
    c.shade(crown * 0.2 * bump(H.d_join, 0.08))
    for az in range(-150, 180, 60):
        rivet(c, H.round_at(az + 30.0), H.d_join - 0.45, crown)
    for sx in (1, -1):
        du, dv = H.round_at(90.0 * sx), H.d_join - 0.6
        lug = rounded_rect(du, dv, -0.35, 0.35, -0.6, 0.45, 0.12)
        cast_shadow(c, lug, crown, 0.06, 0.3)
        c.g = np.where((lug < 0) & (crown > 0.5), BASE * 0.8, c.g)
        ink(c, lug, crown, width=0.014)
        rivet(c, du, dv, crown, r=0.14)


# ------------------------------------------------------------------- more helmets and head wear (2026-12-05, later)
# Helmets that close round the face (the plate helm) or masks have openings that are not a hat's head hole, so these
# use the head's own frame instead of Hat's: height up, the angle round the head's upright line (0 the front, +90 the
# figure's left) and the distance round at the head's radius.
HEAD_Y = -0.29        # the head bone's line front to back (spine.006), and its middle's height
HEAD_Z = 25.0


def head_frame(f):
    x, y, z = f.p.T
    az = np.degrees(np.arctan2(x, -(y - HEAD_Y)))
    r = np.hypot(x, y - HEAD_Y)
    return z, az, r


def round_from(az, az0, r):
    return np.radians((az - az0 + 180) % 360 - 180) * np.maximum(r, 0.5)


def worley(p, cell, seed=0):
    """3D cell noise: for each point the nearest and second-nearest jittered cell centres' distances (in units) and
    the nearest's id, for facets (crumpled foil, scales)."""
    q = p / cell
    base = np.floor(q).astype(int)
    d1 = np.full(len(p), np.inf)
    d2 = np.full(len(p), np.inf)
    idx = np.zeros(len(p), np.int64)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                k = base + np.array([dx, dy, dz])
                h = (k[:, 0] * 73856093) ^ (k[:, 1] * 19349663) ^ (k[:, 2] * 83492791) ^ (seed * 2654435761)
                h = h & 0x7fffffff
                jit = np.stack([((h >> s) & 1023) / 1023.0 for s in (0, 10, 20)], 1)
                cpos = k + 0.15 + 0.7 * jit
                d = np.linalg.norm(q - cpos, axis=1)
                closer = d < d1
                d2 = np.where(closer, d1, np.minimum(d2, d))
                idx = np.where(closer, h, idx)
                d1 = np.where(closer, d, d1)
    return d1 * cell, d2 * cell, idx


def mesh_creases(f, angle=35.0, reach=1.0):
    """Distance to the mesh's own folds sharper than angle, and along them."""
    g = f.tx.g
    w = g.welded()
    P = np.zeros((w.max() + 1, 3))
    P[w] = g.pos
    T = w[g.tri]
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    edges = {}
    for fi, t in enumerate(T):
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            edges.setdefault((min(a, b), max(a, b)), []).append(fi)
    CE = [e for e, fs in edges.items() if len(fs) == 2 and fn[fs[0]] @ fn[fs[1]] < math.cos(math.radians(angle))]
    CE = np.array(CE, int).reshape(-1, 2)
    if not len(CE):
        return np.full(len(f.p), np.inf), np.zeros(len(f.p))
    return seg_distance(f.p, P[CE[:, 0]], P[CE[:, 1]], reach)


def screw(c, du, dv, m, r=0.09):
    """A flush hex screw: a dark ring, a lit face, a slot."""
    rr = np.hypot(du, dv)
    c.g = np.where((rr < r) & (m > 0.5), BASE * 0.78, c.g)
    ink(c, rr - r, m, width=0.012)
    c.shade(m * (rr < r * 0.8) * 0.5 * smooth((0.018 - np.abs(du + dv) * 0.7) / 0.008))


@design('advancedHelmet')
def advanced_helmet(f, c, ops):
    """A composite combat helmet: a matte shell with faint fibre mottling, a raised ridge band from the brow over the
    crown to the nape, panel seams round the crown, an ear guard on each side with vent slots and an accessory rail
    above it, a mount plate over the brow, a rubber edge trim, and an ID patch at the back."""
    H = Hat(f, ops, brimmed=False)
    x = f.p[:, 0]
    c.g[:] = BASE * 0.95
    c.g *= 1 + 0.04 * (noise3(f.p, 0.5) - 0.5) + 0.02 * (noise3(f.p * np.array([1, 1, 3.0]), 0.08) - 0.5)
    c.light(0.10 * np.exp(-((H.up - 0.5) / 0.25) ** 2))
    above = H.d_rim
    # The rubber trim round the edge.
    trim = 0.32
    c.g = np.where(above < trim, BASE * 0.55 * (1 + 0.05 * (noise3(f.p, 0.04) - 0.5)), c.g)
    ink(c, above - trim, None, width=0.016)
    cast_shadow(c, above - trim, 1.0, 0.05, 0.2)
    # Panel seams: a ring round the crown, and a line down each side from it to the edge in front of the ear guard.
    top_ring = H.h - (H.h.max() - 1.9)
    ink(c, top_ring, (above > trim) * 1.0, width=0.012, tone=0.4)
    c.light((top_ring > 0) * (top_ring < 0.06) * 0.25)
    for sx in (1, -1):
        ink(c, H.round_at(sx * 52.0), (top_ring < 0) * (above > trim) * 1.0, width=0.012, tone=0.4)
    # The ridge band: front to back over the crown.
    band = np.abs(x) - 0.42
    m = (above > trim) * 1.0
    cast_shadow(c, band, m, 0.06, 0.25)
    c.g = np.where((band < 0) & (m > 0.5), c.g * 1.04, c.g)
    double_line(c, band, m, inner=0.09)
    c.light(m * (band < 0) * 0.15 * smooth((0.1 - np.abs(x + 0.2)) / 0.05))
    # The mount plate over the brow: a rounded plate with three screws and a slot.
    du, dv = H.round_at(0.0), above - 1.05
    plate = rounded_rect(du, dv, -0.65, 0.65, -0.55, 0.5, 0.15)
    cast_shadow(c, plate, 1.0, 0.07, 0.35)
    c.g = np.where(plate < 0, BASE * 0.72, c.g)
    double_line(c, plate, 1.0, inner=0.08)
    slot = rounded_rect(du, dv, -0.28, 0.28, -0.12, 0.12, 0.1)
    c.g = np.where(slot < 0, BASE * 0.3, c.g)
    ink(c, slot, None, width=0.012)
    for sx in (-0.45, 0.0, 0.45):
        screw(c, du - sx, dv - (0.32 if sx else -0.36), (plate < 0) * 1.0, r=0.075)
    # Ear guards, vents and rails on each side.
    for sx in (1, -1):
        du, dv = H.round_at(90.0 * sx) * sx, above
        guard = rounded_rect(du, dv, -1.2, 1.2, -0.4, 1.55, 0.45)
        cast_shadow(c, guard, 1.0, 0.08, 0.35)
        c.g = np.where(guard < 0, BASE * 0.82, c.g)
        c.light((guard < 0) * 0.12 * smooth((dv - 1.0) / 0.3))
        double_line(c, guard, 1.0, inner=0.1)
        for k in range(4):
            vent = rounded_rect(du, dv, -0.65, 0.65, 0.35 + k * 0.24, 0.45 + k * 0.24, 0.05)
            c.g = np.where(vent < 0, BASE * 0.25, c.g)
            c.light((vent > 0) * (vent < 0.04) * (dv < 0.47 + k * 0.24) * 0.3)
        screw(c, du + 0.9, dv - 1.2, (guard < 0) * 1.0)
        screw(c, du - 0.9, dv - 1.2, (guard < 0) * 1.0)
        # The rail: a strip with notches above the guard.
        rail = np.maximum(np.abs(dv - 2.0) - 0.16, np.abs(du) - 1.5)
        cast_shadow(c, rail, 1.0, 0.05, 0.3)
        c.g = np.where(rail < 0, BASE * 0.6, c.g)
        ink(c, rail, None, width=0.014)
        notch = np.abs(np.mod(du, 0.3) - 0.15) < 0.05
        c.shade((rail < 0) * notch * 0.45)
    # The ID patch at the back: a hook-and-loop square with a stitched edge.
    du, dv = H.round_at(180.0), above - 1.0
    patch = rounded_rect(du, dv, -0.7, 0.7, -0.4, 0.4, 0.08)
    c.g = np.where(patch < 0, BASE * 0.7 * (1 + 0.12 * (noise3(f.p, 0.03) - 0.5)), c.g)
    ink(c, patch, None, width=0.014)
    c.stitches(-patch, du + dv, 0.07, mask=(patch < 0) * 1.0, dash=0.1)


# The plate helm's skull edge as Meshy's image draws it (traced off its bright line, same UVs, 2026-12-06): its height
# at each angle round the head (degrees: 0 the front, +-180 the back): up to a point over the eye slit, down each side
# to the visor's hinge just behind the ear, and round the back at about brow height.
HELM_EDGE = ((0, 28.6), (10, 28.45), (20, 28.3), (30, 28.0), (40, 27.6), (50, 27.25), (60, 26.65), (70, 26.25),
             (80, 25.85), (90, 25.55), (100, 25.4), (110, 25.6), (120, 25.85), (130, 26.1), (140, 26.5),
             (150, 26.85), (160, 27.1), (170, 27.3), (180, 27.4))
HELM_HINGE = 100.0          # degrees round from the front: the visor's pivot each side, on the edge


@design('CE_PlateHelmet')
def plate_helm(f, c, ops):
    """A closed plate helm laid out as the mesh and Meshy's image have it (Maru 2026-12-06): a skull plate whose
    riveted edge rises to a point over the eye slit and falls each side to the visor's ringed hinge behind the ear,
    then runs round the back; below it the visor in front and the neck plate behind, meeting in a seam straight down
    from each hinge; a raised ridge up the middle of the face from the chin to the skull's point, broken by the slit;
    the slit's edge rolled; rivets round the bottom edge. Polished steel, scratched."""
    z, az, r = head_frame(f)
    x, y = f.p[:, 0], f.p[:, 1]
    up = f.n[:, 2]
    c.g[:] = BASE * 0.93
    c.light(0.16 * np.exp(-((up - 0.5) / 0.22) ** 2))
    c.shade(0.12 * np.clip(-up, 0, 1))
    c.g *= 1 + 0.05 * (noise3(f.p + 4, 0.6) - 0.5)
    for k, (sx, sz) in enumerate(((0.04, 0.9), (0.9, 0.04))):
        q = noise2(round_from(az, 37.0 * k, r), z, sz, sx, 141 + k)
        c.light(0.16 * line(q - 0.5, 0.006) * (noise3(f.p + 7 * k, 0.4) > 0.62))
    E = np.array(HELM_EDGE, float)
    edge = np.interp(np.abs(az), E[:, 0], E[:, 1])
    side = np.abs(az)
    # The seams down from the hinges: the visor (in front) lapped over the neck plate, so the neck plate is shaded
    # beside it.
    seam = np.radians(side - HELM_HINGE) * np.maximum(r, 0.5)        # + behind the hinge (on the neck plate)
    below = z < edge
    cast_shadow(c, seam, below * 1.0, 0.08, 0.3)
    double_line(c, seam, below * 1.0, inner=0.1)
    c.light(below * 0.25 * bump(seam + 0.05, 0.03))
    # The face's ridge: up the middle from the chin to the skull's point, lit on the figure's left.
    d_slit, _ = opening_distance(f, ops, lambda o: True, reach=3.0)
    d_slit = np.where(np.isfinite(d_slit), d_slit, 3.0)
    face = (side < 60) * (d_slit > 0.3) * (z < edge)
    c.light(face * 0.25 * smooth((0.13 - np.abs(x)) / 0.05) * (x > 0))
    c.shade(face * 0.2 * smooth((0.13 - np.abs(x)) / 0.05) * (x < 0))
    ink(c, x, face * (z < edge + 0.1) * 1.0, width=0.009, tone=0.5)
    # The slit: a rolled lip round it.
    c.light(0.35 * bump(d_slit - 0.12, 0.08))
    ink(c, d_slit - 0.26, (d_slit < 0.5) * 1.0, width=0.014)
    c.shade(0.18 * bump(d_slit - 0.33, 0.06))
    # The skull plate: over the rest along its edge, its rim rolled and lit, a deep shadow cast below, rivets in a row
    # just under the rim.
    sd = edge - z
    cast_shadow(c, sd, 1.0, 0.12, 0.38)
    c.light((sd < 0) * 0.3 * bump(sd + 0.1, 0.06))
    double_line(c, sd, 1.0, inner=0.16)
    c.light((z > edge) * 0.08 * np.exp(-((up - 0.6) / 0.25) ** 2))     # the skull a touch brighter, polished
    arc = round_from(az, 0.0, r)
    step = 0.95
    for k in range(-14, 15):
        a = k * step
        ok = (np.abs(arc - a) < 0.5) * (sd > 0.05) * (sd < 0.6)
        rivet(c, arc - a, z - (edge - 0.3), ok * (np.abs(seam) > 0.35) * 1.0, r=0.1)
    # The hinges: a riveted boss on the edge with a ring hanging from it, as Meshy's.
    for sx in (1, -1):
        du = np.radians(((az - sx * HELM_HINGE) + 180) % 360 - 180) * np.maximum(r, 0.5)
        dv = z - np.interp(HELM_HINGE, E[:, 0], E[:, 1])
        boss = np.hypot(du, dv) - 0.4
        cast_shadow(c, boss, 1.0, 0.07, 0.35)
        c.g = np.where(boss < 0, BASE * (0.8 + 0.15 * smooth(dv / 0.3)), c.g)
        ink(c, boss, None, width=0.016)
        rivet(c, du, dv, (boss < 0) * 1.0, r=0.16)
        ring = np.abs(np.hypot(du, dv + 0.62) - 0.36) - 0.06
        c.shade(0.3 * bump(np.hypot(du, dv + 0.66) - 0.36, 0.06) * (boss > 0))
        c.g = np.where((ring < 0) & (boss > 0), BASE * (0.75 + 0.2 * smooth(-dv / 0.4)), c.g)
        ink(c, ring, (boss > 0) * 1.0, width=0.011)
    # The bottom edge (not level: low at the chin, high at the nape; its height per slice round the head): a rolled
    # bead and a row of rivets above it.
    mids = np.arange(-175, 180, 10.0)
    lows = np.array([z[(az >= m - 5) & (az < m + 5)].min() if ((az >= m - 5) & (az < m + 5)).any() else np.nan
                     for m in mids])
    ok_l = np.isfinite(lows)
    mids, lows = mids[ok_l], lows[ok_l]
    zlo = np.interp(az, np.concatenate([mids - 360, mids, mids + 360]), np.tile(lows, 3))
    bead = z - (zlo + 0.3)
    c.light((bead < 0) * 0.3 * bump(bead + 0.15, 0.08))
    ink(c, bead, (bead < 0.3) * 1.0, width=0.014)
    for k in range(-14, 15):
        a = k * 1.1 + 0.55
        ok = (np.abs(arc - a) < 0.5) * (np.abs(z - (zlo + 0.6)) < 0.4) * (np.abs(seam) > 0.35)
        rivet(c, arc - a, z - (zlo + 0.6), ok * 1.0, r=0.09)


@design('psychicFoilHelmet')
def foil_hat(f, c, ops):
    """A tinfoil hat: crumpled foil in small facets, each lit or shaded by its own random tilt, sharp creases inked
    thinly along the facets' edges and the mesh's own folds, bright glints, and the rim folded under in a crinkled
    band."""
    d1, d2, idx = worley(f.p, 0.62, seed=3)
    tilt = ((idx % 997) / 996.0 - 0.5) * 2
    tilt2 = (((idx // 997) % 991) / 990.0 - 0.5) * 2
    c.g[:] = BASE * (0.97 + 0.045 * tilt)
    c.light(0.45 * np.clip(tilt2 - 0.7, 0, 1) / 0.3)              # facets turned to the light: glints
    edge = d2 - d1
    c.shade(0.22 * smooth((0.03 - edge) / 0.012) * (tilt < 0.0))
    c.light(0.35 * smooth((0.03 - edge) / 0.012) * (tilt >= 0.0))
    # Finer crinkles on top, and the mesh's own folds.
    e1, e2, _ = worley(f.p, 0.22, seed=5)
    c.shade(0.07 * smooth((0.02 - (e2 - e1)) / 0.01))
    dc, _ = mesh_creases(f, 20.0, 0.5)
    ink(c, dc, None, width=0.012, tone=0.35)
    c.light(0.3 * bump(dc - 0.06, 0.03))
    # The folded rim.
    d, a = opening_distance(f, ops, lambda o: True, reach=2.0)
    rim = d < 0.35
    c.g = np.where(rim, c.g * (0.92 + 0.1 * np.sin(a / 0.11)), c.g)
    ink(c, d - 0.35, (d < 0.6) * 1.0, width=0.014)
    c.shade(0.3 * smooth(1 - d / 0.05))


def fur(c, f, s, w, m, length=0.42, width=0.07, cell=0.2, seed=0, dark=0.35):
    """Fur drawn as tufts: in each cell of the (w across, s along the lie of the fur) chart a tapered stroke along s,
    jittered, lit at its root and inked dark at its tip side, over a soft mottle."""
    c.g *= np.where(m > 0.5, 1 + 0.10 * (noise2(w, s, 0.6, 0.6, seed) - 0.5), 1.0)
    for off in ((0.0, 0.0), (0.5, 0.5)):
        cw = np.floor(w / cell + off[0])
        cs = np.floor(s / (length * 0.7) + off[1])
        h = (cw.astype(np.int64) * 92821 + cs.astype(np.int64) * 68917 + seed * 1931) & 0xffff
        jw = ((h % 101) / 100.0 - 0.5) * cell * 0.7
        js = (((h // 101) % 97) / 96.0 - 0.5) * length * 0.5
        lean = (((h // 9797) % 7) / 6.0 - 0.5) * 0.4
        cw0 = (cw - off[0] + 0.5) * cell + jw
        cs0 = (cs - off[1] + 0.5) * length * 0.7 + js
        along = (s - cs0) / length
        across = (w - cw0 - lean * (s - cs0)) / (width * np.clip(0.6 - along, 0.05, 1))
        stroke = (np.abs(across) < 1) & (along > -0.5) & (along < 0.5)
        c.shade(m * stroke * dark * smooth((along + 0.1) / 0.2))
        c.light(m * stroke * 0.18 * smooth((-0.2 - along) / 0.15))


@design('tribalHeaddress')
def tribal_headdress(f, c, ops):
    """A wolf's pelt worn as a hood: fur lying down from the crown toward the jagged edge and the snout, a darker
    saddle down the back, the ears' insides pale and short-haired with dark rims, the snout's middle stripe (as the
    game's sprite has), whipped edges and a beaded band where the pelt meets the brow."""
    z, az, r = head_frame(f)
    x, y = f.p[:, 0], f.p[:, 1]
    rim = [o for o in ops if len(o.pts) > 8]
    ears = [o for o in ops if len(o.pts) <= 8]
    d, a = opening_distance(f, rim, lambda o: True, reach=6.0)
    d = np.where(np.isfinite(d), d, 6.0)
    de, _ = opening_distance(f, ears, lambda o: True, reach=3.0)
    on_ear = (z > 27.4) & (np.abs(x) > 0.9) & (np.abs(x) < 3.8) & (np.isfinite(de))
    s = -z                        # the fur lies down the head
    w = round_from(az, 0.0, r)
    m = (~on_ear) * 1.0
    c.g *= 1 + 0.08 * (noise3(f.p, 0.8) - 0.5)
    c.shade(m * 0.22 * smooth((np.abs(az) - 110) / 30))           # the saddle down the back
    c.shade(m * 0.12 * smooth((z - 28.5) / 1.0))                    # darker over the crown
    # The snout's stripe: a paler blaze down the middle of the front.
    blaze = (np.abs(x) < 0.55 + 0.2 * smooth((26 - z) / 2)) & (az > -60) & (az < 60)
    c.light(blaze * 0.4)
    fur(c, f, s, w, m, length=0.8, width=0.11, cell=0.32, seed=11, dark=0.3)
    ink(c, np.abs(x) - (0.55 + 0.2 * smooth((26 - z) / 2)), (np.abs(az) < 60) * m * 0.5, width=0.01, tone=0.5)
    # Ears: pale inside (facing front), short fur, dark rims.
    inside = on_ear & (f.n[:, 1] < -0.2)
    c.g = np.where(inside, BASE * 0.97, c.g)
    fur(c, f, -z, x, inside * 1.0, length=0.2, width=0.04, cell=0.1, seed=12, dark=0.2)
    fur(c, f, -z, x + y, (on_ear & ~inside) * 1.0, length=0.3, width=0.06, cell=0.15, seed=13)
    dc, _ = mesh_creases(f, 50.0, 0.6)
    ink(c, dc, on_ear * 1.0, width=0.014)
    c.shade(on_ear * 0.25 * smooth((z - 30.5) / 0.6))              # the ear tips darker
    # The edge: whipped with a thong, and a band of beads a little in from it.
    whip_stitch(c, d, a, depth=0.18, step=0.3)
    bead_d = 0.5
    k = np.mod(a, 0.22) - 0.11
    bead = np.hypot(k, d - bead_d) - 0.075
    tone = np.where(np.mod(np.floor(a / 0.22), 4) < 2, 0.55, 0.95)
    band = (np.abs(d - bead_d) < 0.14)
    c.g = np.where(band & (bead < 0), BASE * tone, c.g)
    c.light(band * (bead < 0) * 0.4 * smooth((0.03 - np.hypot(k + 0.025, d - bead_d - 0.025)) / 0.015))
    ink(c, bead, band * 1.0, width=0.01)
    c.shade(band * (bead > 0) * 0.25)


@design('warMask')
def war_mask(f, c, ops):
    """A carved wooden war mask: wood grain running down the face, war paint (a dark band through the eyes, three
    claw stripes down each cheek, a zigzag across the brow, the horns' tips), a painted rim round the eye holes and
    the mouth, and the outer edge bound in hide, whipped."""
    z, az, r = head_frame(f)
    x = f.p[:, 0]
    loops = sorted(ops, key=lambda o: -len(o.pts))
    outer, eyes = loops[:1], loops[1:]
    d, a = opening_distance(f, outer, lambda o: True, reach=6.0)
    d = np.where(np.isfinite(d), d, 6.0)
    de, ae = opening_distance(f, eyes, lambda o: True, reach=3.0)
    de = np.where(np.isfinite(de), de, 3.0)
    # Wood: long streaks down the face and fine rings.
    w = round_from(az, 0.0, r)
    c.g *= 1 + 0.08 * (noise2(w, z, 0.08, 1.6, 71) - 0.5) + 0.02 * np.sin((w + 0.6 * noise2(w, z, 0.8, 0.8, 72)) / 0.16)
    dc, _ = mesh_creases(f, 30.0, 0.6)
    c.shade(0.2 * bump(dc, 0.05))
    ink(c, dc, None, width=0.01, tone=0.5)
    eye_z = np.mean([o.centre[2] for o in eyes]) if eyes else 22.8
    paint = BASE * 0.32
    # The band through the eyes.
    band = np.abs(z - eye_z) - 0.75 * np.clip(np.abs(x) / 1.4, 0.35, 1.0) - 0.1
    c.g = np.where((band < 0) & (d > 0.35), paint, c.g)
    # Claw stripes down the cheeks.
    for sx in (1, -1):
        for k in range(3):
            cx = sx * (1.3 + 0.55 * k)
            st = np.abs(x - cx - 0.15 * sx * (eye_z - 0.6 - z)) - 0.11 * np.clip((z - (eye_z - 3.2)) / 2.0, 0.1, 1)
            on = (z < eye_z - 0.6) & (z > eye_z - 3.2) & (st < 0) & (d > 0.35)
            c.g = np.where(on, paint, c.g)
    # A zigzag across the brow.
    zz = eye_z + 2.1 + 0.3 * (2 * np.abs(np.mod(x / 0.8, 1.0) - 0.5) * 2 - 1)
    c.g = np.where((np.abs(z - zz) < 0.12) & (d > 0.35) & (np.abs(x) < 2.6), paint, c.g)
    # The horn tips dark.
    c.g = np.where(z > 29.0, c.g * 0.5, c.g)
    # Rims round the eyes: pale paint.
    rim = (de < 0.28)
    c.g = np.where(rim, BASE * 0.96, c.g)
    ink(c, de - 0.28, (de < 0.5) * 1.0, width=0.014)
    c.shade(0.4 * smooth(1 - de / 0.05))
    # The paint is worn: a few chips of bare wood through it.
    chip = noise3(f.p, 0.12) > 0.72
    c.g = np.where(chip & (c.g < BASE * 0.5), c.g * 1.6, c.g)
    # The outer edge: hide binding, whipped.
    c.g = np.where(d < 0.3, BASE * 0.6 * (1 + 0.1 * (noise3(f.p, 0.05) - 0.5)), c.g)
    ink(c, d - 0.3, (d < 0.5) * 1.0, width=0.014)
    whip_stitch(c, d, a, depth=0.25, step=0.32)


@design('warVeil')
def war_veil(f, c, ops):
    """A war veil: loosely woven cloth hanging from a headband, the band embroidered with a diamond border, soft folds
    falling to the jagged hem, each point tipped with a bead."""
    z, az, r = head_frame(f)
    x = f.p[:, 0]
    loops = sorted(ops, key=lambda o: o.centre[2])
    hem, top = loops[:1], loops[1:]
    dh, ah = opening_distance(f, hem, lambda o: True, reach=8.0)
    dh = np.where(np.isfinite(dh), dh, 8.0)
    w = round_from(az, 0.0, r)
    # Loose weave: open threads both ways, slubs.
    k1 = np.abs(np.mod(w / 0.09, 1.0) - 0.5)
    k2 = np.abs(np.mod(z / 0.09, 1.0) - 0.5)
    c.shade(0.10 * smooth((k1 - 0.3) / 0.1) + 0.08 * smooth((k2 - 0.3) / 0.1))
    c.g *= 1 + 0.06 * (noise2(w, z, 0.04, 0.8, 81) - 0.5)
    # The band: the cloth above the face, a strip with a diamond border.
    band_lo = 22.9
    on_band = (z > band_lo) | (f.p[:, 1] > -0.5)
    sd = band_lo - z
    from patterns_more import motif_band
    m = on_band * 1.0
    c.g = np.where(on_band, BASE * 0.82, c.g)
    cast_shadow(c, -sd, (~on_band) * 1.0, 0.06, 0.25)
    ink(c, sd, None, width=0.016)
    dt, at_ = opening_distance(f, top, lambda o: True, reach=3.0)
    motif_band(c, np.where(np.isfinite(dt), dt, 9.0), at_, 0.06, 0.32, 'diamond', mask=m, period=0.4)
    # Folds falling to the hem.
    fold = np.sin(w / 0.55 + 0.6 * noise2(w, z, 1.0, 1.5, 83) * 3)
    deep = smooth((band_lo - 0.3 - z) / 1.2) * (~on_band)
    c.shade(deep * 0.12 * np.clip(-fold, 0, 1))
    c.light(deep * 0.06 * np.clip(fold - 0.6, 0, 1) / 0.4)
    # The hem: a rolled edge, and a bead at each point's tip.
    c.shade((~on_band) * 0.3 * smooth(1 - dh / 0.05))
    c.stitches(dh, ah, 0.12, mask=(~on_band) * 1.0, dash=0.12)
    tips = f.tx.g.pos
    hem_pts = hem[0].pts
    lows = [p for i, p in enumerate(hem_pts)
            if p[2] < hem_pts[i - 1][2] and p[2] < hem_pts[(i + 1) % len(hem_pts)][2]]
    for p in lows:
        dd = np.linalg.norm(f.p - (p + np.array([0, 0, 0.12])), axis=1) - 0.13
        c.g = np.where(dd < 0, BASE * 0.5, c.g)
        c.light((dd < 0) * 0.5 * smooth((0.04 - np.linalg.norm(f.p - (p + np.array([-0.04, -0.05, 0.17])), axis=1)) / 0.02))
        ink(c, dd, (dd < 0.1) * 1.0, width=0.01)
