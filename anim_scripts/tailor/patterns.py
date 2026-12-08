"""Each garment's design for the tailor (tailor.py): which seams it has, how its openings are finished, its fabric, the
details drawn on top and its wrinkles. A design is a function of the texels' frame f, the canvas c and the openings ops.
Lengths in the rig's units; places from the bones (f.rig.head('spine.003') and so on), so they follow the body.

The details are drawn in the style of the Meshy jacket's best parts (2026-12-04, Maru): bold ink outlines with a
stitched line inside, flap pockets with a pointed flap and a snap, slanted welt pockets, a pointed collar, chunky zip
teeth, wrinkles as tapered ink slashes with a soft shade.
"""
import numpy as np

from cloth import (rounded_rect, pointed_pocket, polygon_sd, rounded_polygon_sd, line, smooth, bump, angle_gap, ink, crease,
                   near_polyline, INK, INK_WIDTH)
from tailor import (Sleeves, front_back, centre_line, level, field_seam, grain, opening_distance)

DESIGNS = {}


def design(*names):
    def put(fn):
        for n in names:
            DESIGNS[n] = fn
        return fn
    return put


def kind(*ks):
    return lambda o: o.kind in ks


def edge_at(o, where):
    """An opening's point at its front middle ('front') or back middle ('back')."""
    p = o.pts
    mid = np.abs(p[:, 0]) < 0.6
    q = p[mid] if mid.any() else p
    return q[np.argmin(q[:, 1])] if where == 'front' else q[np.argmax(q[:, 1])]


def front_mask(f, soft=0.25):
    return smooth(f.facing_front() / soft + 0.5)


def back_mask(f, soft=0.25):
    return smooth(-f.facing_front() / soft + 0.5)


def neck_front_z(ops):
    nk = [o for o in ops if o.kind == 'neck']
    return edge_at(nk[0], 'front')[2] if nk else 19.5


def hem_front_z(ops):
    hm = [o for o in ops if o.kind == 'hem']
    return edge_at(hm[0], 'front')[2] if hm else 12.8


def chest_z(f):
    return f.rig.head('spine.003')[2]


def surf(f):
    """Each texel's place on its pattern piece (chart.py): x across and z up as on the body's front or back view near
    the piece's middle, but measured along the cloth, so details drawn in it follow the cloth round the body. Off the
    trunk's pieces (the sleeves) the plain x and z."""
    if 'surf' not in f._cache:
        from chart import pattern_chart
        U, V, tp, UV, piece = pattern_chart(f, Sleeves(f))
        x, z = f.p[:, 0], f.p[:, 2]
        f._cache['surf'] = (np.where(np.isfinite(U), U, x), np.where(np.isfinite(V), V, z))
        f._cache['pieces'] = (UV, piece)
    return f._cache['surf']


def chart_of(f, P3):
    """Places on the garment (3D points near its vertices) as places on their pattern pieces, and the piece."""
    surf(f)
    UV, piece = f._cache['pieces']
    g = f.tx.g
    wi = g.welded()
    Pw = np.zeros((wi.max() + 1, 3))
    Pw[wi] = g.pos
    out = []
    for q in P3:
        k = np.argmin(np.linalg.norm(Pw - q, axis=1))
        tri_pieces = piece[np.any(wi[g.tri] == k, axis=1)]
        pk = [p for p in tri_pieces if p >= 0]
        out.append(UV[k, pk[0]] if pk else (np.nan, np.nan))
    return np.array(out, float)


def at(f, x0, z0, back=False):
    """The pattern-piece place of the cloth seen at (x0, z0) from the front (or back): so a detail placed by the body's
    own heights is drawn on the piece from where it really lies, not shifted by the piece's longer run over curves."""
    U, V = surf(f)
    facing = f.facing_front() * (-1 if back else 1) > 0.3
    d = np.where(facing, (f.p[:, 0] - x0) ** 2 + (f.p[:, 2] - z0) ** 2, np.inf)
    k = np.argmin(d)
    return U[k], V[k]


def on_piece(f, x0, z0, back=False):
    """surf's places moved so that the cloth seen at (x0, z0) from the front is at (x0, z0)."""
    U, V = surf(f)
    cu, cv = at(f, x0, z0, back)
    return U - cu + x0, V - cv + z0


def turned(u, v, cu, cv, angle):
    """(u, v) turned by angle (radians, + counter-clockwise) about (cu, cv): a shape drawn upright in the result
    stands at that angle on the piece."""
    ca, sa = np.cos(angle), np.sin(angle)
    du, dv = u - cu, v - cv
    return cu + du * ca + dv * sa, cv - du * sa + dv * ca


def cast_shadow(c, sd, m, width, strength, line=INK_WIDTH):
    """A shadow cast on the cloth beside an inked edge (sd > 0 its outside), starting right at the line's outer edge
    (no white strip between, Maru 2026-12-04, as on the collar) and fading out at width beyond it."""
    k = smooth((width - (sd - line)) / 0.035 + 0.5) * (sd > 0)
    c.shade(m * strength * k)


def double_line(c, sd, m, inner=0.1):
    """The Meshy jacket's edge: a bold ink line, a thin one inside it."""
    ink(c, sd, m)
    ink(c, sd + inner, m, width=0.009, tone=0.45)


# --------------------------------------------------------------------------------------------------------- pockets
def flap_pocket(f, c, cx, top, w, h, flap=0.42, snap=True, mask=None, round_bottom=0.2, angle=0.0, anchored=True,
                under_flap=True):
    """The Meshy jacket's chest pocket: a patch with rounded bottom corners, a flap over its top coming to a shallow
    point at the middle, a snap on the flap, a shadow cast under the flap; ink outlines, a stitched line inside each.
    flap 0: a plain patch pocket with a turned, stitched top edge. Drawn on the pattern piece (surf), turned by angle
    (radians) about its middle, so it can stand parallel to a coat's opening. anchored: (cx, top) are as seen on the
    body from the front (on_piece); else places on the piece itself."""
    x, z = on_piece(f, cx, top - h / 2) if anchored else surf(f)
    x, z = turned(x, z, cx, top - h / 2, angle)
    m = front_mask(f) if mask is None else mask
    m = m * (np.abs(x - cx) < w) * (z > top - h - 0.5) * (z < top + 0.5)
    body = rounded_rect(x, z, cx - w / 2, cx + w / 2, top - h, top + 0.3, round_bottom)
    body = np.maximum(body, z - top)     # its top edge straight
    inside = body < 0
    fs = None
    if flap:
        lo = top - flap
        pts = [(cx - w / 2 - 0.05, top + 0.06), (cx + w / 2 + 0.05, top + 0.06), (cx + w / 2 + 0.05, lo + flap * 0.3),
               (cx, lo), (cx - w / 2 - 0.05, lo + flap * 0.3)]
        fs = polygon_sd(x, z, pts)
    # under_flap False: the pocket's outline left out where the flap covers it. Only 0.05 inside the flap's, it read as
    # a ghost second outline on the lab coat's coarser texels (2026-12-05); the jacket keeps both, as Maru approved.
    mb = m if (under_flap or fs is None) else m * smooth((fs - 0.03) / 0.02 + 0.5)
    if flap:
        cast_shadow(c, body, mb, 0.06, 0.10)                          # it stands off the cloth
        double_line(c, body, mb)
    else:
        # An open top: no shadow cast up from it, and the fold line below it the only inner line there (the outline's
        # inner line, the fold line and the shadow made three lines along it, 2026-12-05).
        below = smooth((top - 0.12 - z) / 0.04 + 0.5)
        cast_shadow(c, body, m * smooth((top - 0.03 - z) / 0.03 + 0.5), 0.06, 0.10)
        ink(c, body, m)
        ink(c, body + 0.1, m * below, width=0.009, tone=0.45)
    if flap:
        cast_shadow(c, fs, m * inside, 0.09, 0.16)                        # the flap's shadow on the pocket
        c.g = np.where((fs < 0) & (m > 0.5), c.g + (1 - c.g) * 0.2 * m, c.g)
        double_line(c, fs, m)
        if snap:
            c.button(x - cx, z - (lo + flap * 0.42), radius=0.10, mask=m, holes=0)
            ink(c, np.hypot(x - cx, z - (lo + flap * 0.42)) - 0.10, m, width=0.014)
    else:
        # The turned top edge in the jacket's manner: one thin fold line, the band above it a touch lighter (it was
        # two thin lines beside the outline's own inner line, four lines in 0.26 that read as a smudge, 2026-12-05).
        band = inside & (z > top - 0.2)
        c.g = np.where(band & (m > 0.5), c.g + (1 - c.g) * 0.12 * m, c.g)
        ink(c, z - (top - 0.2), m * inside, width=0.009, tone=0.45)


def welt_pocket(f, c, cx, cz, length=1.15, lean=22.0, mask=None, half=0.17):
    """The Meshy jacket's hand pocket: a slanted welt (leaning out at the top by lean degrees), inked, its opening a
    dark slit along it, bar tacks at its ends."""
    x, z = on_piece(f, cx, cz)
    m = front_mask(f) if mask is None else mask
    a = -np.radians(lean) * np.sign(cx)                     # the top leans in toward the middle
    s = (x - cx) * np.sin(a) + (z - cz) * np.cos(a)        # along the welt
    n = (x - cx) * np.cos(a) - (z - cz) * np.sin(a)        # across it
    m = m * (np.abs(s) < length) * (np.abs(n) < 0.6)
    sd = rounded_rect(n, s, -half, half, -length / 2, length / 2, 0.05)
    cast_shadow(c, sd, m, 0.05, 0.10)
    c.g = np.where((sd < 0) & (m > 0.5), c.g + (1 - c.g) * 0.15, c.g)
    double_line(c, sd, m, inner=0.07)
    ink(c, n, m * (np.abs(s) < length / 2 - 0.06), width=0.02, tone=0.15)        # the opening
    ink(c, np.abs(n) - half * 0.5, m * (np.abs(s) < length / 2 - 0.08), width=0.01, tone=0.45)   # the lips' edges
    for e in (-1, 1):
        c.shade(m * 0.5 * line(s - e * (length / 2 - 0.08), 0.025) * (np.abs(n) < half))


# ----------------------------------------------------------------------------------------------- collars, lapels
def neck_part(ops, above=None):
    """The neck opening, or (above a height) only its round part, as openings: a V's edges left out, so a collar's
    stand wraps the back and sides and doesn't follow the V down (each run of kept points its own polyline)."""
    from tailor import Opening
    out = []
    for o in ops:
        if o.kind != 'neck':
            continue
        if above is None:
            out.append(o)
            continue
        keep = o.pts[:, 2] > above
        idx = np.nonzero(keep)[0]
        if not len(idx):
            continue
        runs = np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1)
        if len(runs) > 1 and runs[0][0] == 0 and runs[-1][-1] == len(o.pts) - 1:
            runs = [np.concatenate([runs[-1], runs[0]])] + runs[1:-1]
        for r in runs:
            if len(r) > 1:
                out.append(Opening(o.pts[r], o.name, 'neck'))
    return out


def collar_band(f, c, ops, depth=0.42, above=None, mask=None):
    """The collar's stand round the neck (all a collar shows at the back): inked, with a thin line inside. above: only
    round the neck's part above that height (a V neck's edges left to the collar's leaves and the zip)."""
    d, a = opening_distance(f, neck_part(ops, above), lambda o: True)
    near = (d < depth + 0.4).astype(float) * (1 if mask is None else mask)
    c.g = np.where(d < depth, c.g + (1 - c.g) * 0.12 * near, c.g)
    cast_shadow(c, d - depth, near, 0.09, 0.2)
    double_line(c, d - depth, near)
    return d


def collar_leaves(f, c, leaf, mask=None, anchor=None, round_by=0.0):
    """A collar's two front leaves, leaf the left one's corners in the front chart (x, z); the right one its mirror.
    Lying on top: lit, a shadow under the edge, inked with a thin line inside. anchor (x, z): the piece is pinned to
    the body's front view there (on_piece), so corners measured off a front view land where they were measured."""
    x, z = surf(f) if anchor is None else on_piece(f, *anchor)
    m0 = front_mask(f) if mask is None else mask
    for sx in (1, -1):
        sd = rounded_polygon_sd(x * sx, z, leaf, round_by) if round_by else polygon_sd(x * sx, z, leaf)
        m = m0 * (x * sx > -0.05)
        c.g = np.where((sd < 0) & (m > 0.5), c.g + (1 - c.g) * 0.3, c.g)
        cast_shadow(c, sd, m, 0.06, 0.12)
        double_line(c, sd, m)


def shirt_collar(f, c, ops):
    nz = neck_front_z(ops)
    collar_band(f, c, ops)
    collar_leaves(f, c, [(0.04, nz - 0.08), (1.0, nz + 0.4), (0.45, nz - 1.05)])


def open_neck(f, c, ops, low_z, half_top=0.75, collar=True):
    """An open neck (the Meshy jacket's): a V from the neck's front down to low_z, its inside dark (the shirt beneath),
    the collar's leaves lying open either side of it, the collar's stand round the back. The V is drawn by the true
    middle line (x), as the two fronts are laid flat apart; the leaves on the pieces."""
    x, y, z = f.p.T
    nz = neck_front_z(ops)
    front = front_mask(f)
    vee = np.abs(x) - (0.02 + (z - low_z) / max(nz - low_z, 0.1) * half_top)
    inside = (vee < 0) & (z > low_z) & (z < nz + 0.6)
    c.g = np.where(inside & (front > 0.5), c.g * 0.32, c.g)
    if not collar:
        return
    collar_band(f, c, ops, depth=0.45)
    collar_leaves(f, c, [(half_top * 0.7, nz + 0.35), (1.75, nz + 0.1), (1.45, nz - 1.05),
                         (0.1 + half_top * 0.2, low_z + 0.1)])


def lapels(f, c, ops, top_button_z, width=0.85, notch=0.55):
    """A coat's lapels: each front edge turned back from the top button up to the collar, wider toward the top, with a
    notch where it meets the collar; drawn from the coat's own front edge."""
    x, y, z = f.p.T
    hm = [o for o in ops if o.kind == 'hem']
    if not hm:
        return
    P = hm[0].pts
    fine = []
    for a, b in zip(P[:-1], P[1:]):
        k = max(1, int(np.linalg.norm(b - a) / 0.05))
        fine.append(a + (b - a) * np.linspace(0, 1, k, endpoint=False)[:, None])
    fine = np.vstack(fine)
    nz = neck_front_z(ops)
    edge = fine[(fine[:, 2] > top_button_z - 0.4) & (np.abs(fine[:, 0]) < 2.2) & (fine[:, 2] < nz + 0.2)]
    if not len(edge):
        return
    front = front_mask(f)
    for sx in (1, -1):
        E = edge[edge[:, 0] * sx > 0]
        if len(E) < 2:
            continue
        E = E[np.argsort(E[:, 2])]
        d, along = near_polyline(f.p, f.n, E, 2.0)
        w = width * np.clip((z - top_button_z) / max(nz - 0.8 - top_button_z, 0.1), 0, 1)
        sd = np.where(np.isfinite(d), d - w, 9)
        m = front * (x * sx > -0.2) * (z > top_button_z - 0.1) * (z < nz + 0.3) * np.isfinite(d)
        c.g = np.where((sd < 0) & (m > 0.5), c.g + (1 - c.g) * 0.25, c.g)
        cast_shadow(c, sd, m, 0.11, 0.25)
        ink(c, sd, m)
        c.stitches(-sd, along, 0.11, mask=m * (sd < 0))
        # The notch: a nick in from the lapel's outer edge where it meets the collar.
        nzz = nz - notch - 0.3
        ink(c, z - nzz, m * (sd < 0.02) * (sd > -0.35))


# ---------------------------------------------------------------------------------------------------------- closures
def placket(f, c, top_z, low_z, half=0.22, buttons=5, holes=4, radius=0.12):
    """A button placket down the front middle: the lapped edge inked, stitched each side, buttons spaced down it.
    By the true middle line (x), as the two fronts are laid flat apart."""
    x, y, z = f.p.T
    front = front_mask(f)
    span = ((z < top_z) & (z > low_z)).astype(float) * front
    cast_shadow(c, -(x + half), span, 0.08, 0.16)
    ink(c, x + half, span)
    c.stitches(x, z, half - 0.09, mask=span)
    c.stitches(x, z, -half + 0.09, mask=span)
    for k in range(buttons):
        bz = top_z - 0.35 - k * (top_z - 0.35 - low_z - 0.3) / max(1, buttons - 1)
        c.button(x, z - bz, radius=radius, mask=front, holes=holes)
        ink(c, np.hypot(x, z - bz) - radius, front, width=0.013)


def zip_front(f, c, top_z, low_z, teeth=0.09, half=0.07, tape=0.13, stitched=True):
    """The Meshy jacket's zip: chunky interlocking teeth down the middle on dark tape, inked tape edges, a pull. By
    the true middle line (x)."""
    x, y, z = f.p.T
    front = front_mask(f)
    span = ((z < top_z) & (z > low_z)).astype(float) * front
    c.shade(span * 0.25 * (np.abs(x) < tape))
    ink(c, np.abs(x) - tape, span, width=0.014)
    ph = np.mod(z / teeth + (x > 0) * 0.5, 1.0)
    tooth = (np.abs(x) < half) & (ph < 0.6)
    c.g = np.where((span > 0.5) & tooth, c.g * 0.25, c.g)
    c.g = np.where((span > 0.5) & tooth & (np.abs(ph - 0.15) < 0.08), c.g + 0.22, c.g)   # each tooth's lit edge
    c.metal(span * (np.abs(x) < half))
    if stitched:   # (the Parka leaves them out: its tape's edges pucker into the padding instead)
        c.stitches(np.abs(x), z, tape + 0.1, mask=span)
    pull = rounded_rect(x, z, -0.08, 0.08, top_z - 0.55, top_z - 0.1, 0.06)
    m = front * (np.abs(x) < 0.4) * (z > top_z - 0.9) * (z < top_z + 0.1)
    c.g = np.where((pull < 0) & (m > 0.5), c.g * 0.35, c.g)
    c.metal(m * smooth(-pull / 0.01 + 0.5))
    ink(c, pull, m)
    c.light(m * 0.5 * line(np.hypot(x, z - (top_z - 0.48)) - 0.04, 0.02))


def cuffs(f, c, ops, depth=0.45, button=True, rib=False):
    d, a = opening_distance(f, ops, kind('sleeve'))
    if rib:
        c.rib_band(d, a, depth)
        return
    near = (d < depth + 0.4).astype(float)
    cast_shadow(c, d - depth, near, 0.08, 0.18)
    ink(c, d - depth, near)
    c.stitches(d, a, depth - 0.1)
    c.stitches(d, a, 0.1)
    if button:
        t, phi, r = f.arm()
        du = np.radians(angle_gap(phi, 60.0)) * np.maximum(r, 0.3)
        c.button(du, d - depth / 2, radius=0.1, mask=(d < depth + 0.3).astype(float), holes=4)


def back_yoke(f, c, z0, dip=0.15):
    x, y, z = f.p.T
    yk = z - (z0 - dip * np.cos(np.clip(x / 2.6, -1, 1) * np.pi / 2))
    sl = (np.abs(x) < 2.9).astype(float) * back_mask(f, 0.6)
    c.seam(np.abs(yk), x, signed=-yk, top=1, mask=sl)


# ------------------------------------------------------------------------------------------------------------ wrinkles
def sleeve_wrinkles(f, c, sleeves, long=True, seed=3, amount=1.0):
    """Creases on each sleeve, drawn in the arm's own chart (along it from the shoulder; round it from the front,
    + over the top): folds from the armpit, a fan at the inner elbow, slashes over the elbow and forearm, bunching
    above the cuff. The same on both arms, mirrored."""
    t, phi, r = f.arm()
    b = np.radians(angle_gap(phi, 0.0)) * np.maximum(r, 0.4)
    m = sleeves.on.astype(float) * amount
    ua = np.linalg.norm(f.rig.tail('upper_arm.L') - f.rig.head('upper_arm.L'))
    fa = np.linalg.norm(f.rig.tail('forearm.L') - f.rig.head('forearm.L'))
    rng = np.random.default_rng(seed)
    S = []
    for k in range(2):
        S.append(((0.5 + 0.3 * k, -1.0 - 0.25 * k), (1.4 + 0.3 * k, -0.6 - 0.3 * k), 0.08))
    if long:
        for k, off in enumerate((-0.35, -0.05, 0.25)):
            S.append(((ua + off - 0.15, -0.9), (ua + off + 0.12, 0.35 + 0.1 * k), 0.10 * (1 if k % 2 else -1)))
        for k in range(3):
            a0 = ua + 0.3 + 0.75 * k + rng.uniform(-0.1, 0.1)
            S.append(((a0, 0.2), (a0 + 0.35, 1.05), 0.06))
        end = ua + fa
        for k in range(2):
            a0 = end - 0.75 - 0.35 * k
            S.append(((a0, -0.6), (a0 + 0.15, 0.6), -0.08))
    for p0, p1, bend in S:
        crease(c, t, b, p0, p1, bend, mask=m)


def trunk_wrinkles(f, c, ops, band=False, amount=1.0):
    """Creases on the trunk: from each armpit in toward the chest, and at the sides of the waist (bunching into a
    hem band, when the garment has one)."""
    x, y, z = f.p.T
    cz = chest_z(f)
    hz = hem_front_z(ops)
    fr, bk = front_mask(f) * amount, back_mask(f) * amount
    for sx in (1, -1):
        X = x * sx
        for m in (fr, bk):
            mm = m * (X > 0)
            crease(c, X, z, (2.55, cz + 0.55), (1.75, cz - 0.25), 0.1, mask=mm)
            crease(c, X, z, (2.45, cz + 0.05), (1.9, cz - 0.6), 0.06, mask=mm)
            if band:
                for k in range(3):
                    crease(c, X, z, (2.5, hz + 0.55 + 0.3 * k), (1.65 - 0.1 * k, hz + 0.75 + 0.35 * k), -0.08, mask=mm)


def trouser_wrinkles(f, c, ops, amount=1.0):
    """Whiskers fanning from the crotch over the front of the thighs, creases at the back of each knee, and folds
    stacked above the hems."""
    x, y, z = f.p.T
    crotch = f.rig.head('thigh.L')[2] - 0.9
    fr, bk = front_mask(f) * amount, back_mask(f) * amount
    for sx in (1, -1):
        X = x * sx
        for k in range(3):
            crease(c, X, z, (0.35, crotch + 0.15 + 0.3 * k), (1.35 + 0.15 * k, crotch + 0.55 + 0.45 * k), 0.06,
                   mask=fr * (X > 0), dark=0.35)
    t, phi, r = f.leg()
    b = np.radians(angle_gap(phi, 180.0)) * np.maximum(r, 0.4)
    knee = np.linalg.norm(f.rig.tail('thigh.L') - f.rig.head('thigh.L'))
    for k in range(3):
        crease(c, t, b, (knee - 0.25 + 0.2 * k, -0.6), (knee - 0.2 + 0.2 * k, 0.6), 0.1 * (-1) ** k,
               mask=bk, dark=0.35)
    d, a = opening_distance(f, ops, kind('leg', 'hem'), reach=2.5)
    phi_f = np.radians(angle_gap(phi, 0.0)) * np.maximum(r, 0.4)
    dd = np.where(np.isfinite(d), d, 99)
    for k in range(2):
        crease(c, dd, phi_f, (0.65 + 0.4 * k, -0.7), (0.75 + 0.4 * k, 0.7), 0.12, mask=np.isfinite(d) * amount,
               dark=0.3)


# ------------------------------------------------------------------------------------------------------------ tops
def top_seams(f, c, sl=None, top=0):
    """Side and shoulder seams, and set-in sleeves (sl, a Sleeves) with their underarm seams."""
    sd, along = front_back(f)
    trunk = np.ones(len(f.p)) if sl is None else (~sl.on).astype(float)
    c.seam(np.abs(sd), along, signed=-sd, mask=trunk, top=top)
    if sl is not None:
        sd2 = np.where(np.isfinite(sl.sd), sl.sd, 99)
        c.seam(np.abs(sd2), sl.along, signed=-sd2, top=top, mask=(np.abs(f.p[:, 0]) > 1.5).astype(float))
        d, t = sl.underarm()
        c.seam(np.abs(d), t, signed=d, mask=sl.on.astype(float))


@design('BasicShirt')
def tshirt(f, c, ops):
    sl = Sleeves(f)
    grain(f, c, 'jersey', sleeves=sl)
    top_seams(f, c, sl)
    d, a = opening_distance(f, ops, kind('neck'))
    c.rib_band(d, a, 0.32)
    for k in ('sleeve', 'hem'):
        d, a = opening_distance(f, ops, kind(k))
        c.hem(d, a, depth=0.34, rows=2)
    sleeve_wrinkles(f, c, sl, long=False, amount=0.6)
    trunk_wrinkles(f, c, ops, amount=0.5)


@design('CollarShirt')
def collar_shirt(f, c, ops):
    sl = Sleeves(f)
    grain(f, c, 'poplin', sleeves=sl)
    top_seams(f, c, sl, top=1)
    back_yoke(f, c, chest_z(f) + 1.6)
    nz, hz = neck_front_z(ops), hem_front_z(ops)
    placket(f, c, nz - 0.1, hz, buttons=6)
    x = f.p[:, 0]
    flap_pocket(f, c, 1.25, chest_z(f) + 0.75, 1.0, 1.15, flap=0.38, snap=True, mask=front_mask(f) * (x > 0))
    # The collar: the Meshy jacket's, drawn (meshy_collar; the decal dropped, Maru 2026-12-04), its V line down the
    # opening's edge.
    meshy_collar(f, c, ops)
    v_edge_line(f, c, ops)
    cuffs(f, c, ops)
    d, a = opening_distance(f, ops, kind('hem'))
    c.hem(d, a, depth=0.2, rows=1)
    sleeve_wrinkles(f, c, sl, amount=0.7)
    trunk_wrinkles(f, c, ops, amount=0.6)


@design('Tanktop', 'CropTop')
def tank(f, c, ops):
    grain(f, c, 'rib')
    sd, along = front_back(f)
    x, y, z = f.p.T
    c.seam(np.abs(sd), along, signed=-sd, mask=(z < chest_z(f) + 0.8).astype(float))
    d, a = opening_distance(f, ops, kind('neck', 'armhole'))
    c.shade((d < 0.22) * 0.07)
    c.shade(0.2 * line(d - 0.22, 0.035))
    c.stitches(d, a, 0.13)
    d, a = opening_distance(f, ops, kind('hem'))
    c.hem(d, a, depth=0.3, rows=2)
    trunk_wrinkles(f, c, ops, amount=0.4)


def yoke_panel(f, c, z_mid, z_out, x_out=2.7, mask=None):
    """A front yoke as the Meshy jacket's: a panel over the top of the chest whose lower edge lies over the cloth
    below (a bold edge, a thin line just above it on the yoke, a soft shadow cast below it), level in the middle
    (z_mid) and rising a little to z_out at x_out, where it runs into the armhole. Drawn on the pattern pieces,
    pinned to the body's front view at the middle of each half."""
    m0 = front_mask(f, 0.4) if mask is None else mask
    for sx in (1, -1):
        u, v = on_piece(f, sx * x_out * 0.5, z_mid)
        X = u * sx
        edge = z_mid + (z_out - z_mid) * np.clip(X / x_out, 0, 1.0) ** 3
        sd = v - edge                                  # above the edge (on the yoke) positive
        m = m0 * (f.p[:, 0] * sx > 0) * (X < x_out + 0.4)
        cast_shadow(c, -sd, m, 0.08, 0.14)
        ink(c, sd, m)
        ink(c, sd - 0.1, m, width=0.009, tone=0.45)


def open_zip(f, c, ops, low_z, high_z, teeth=0.11, half=0.1, tape=0.16):
    """A zip opened above its pull (the Meshy jacket's): each half's teeth and tape running up its side of the V,
    from the V's bottom (low_z) to under the collar (high_z), along the garment's own edge."""
    nk = [o for o in ops if o.kind == 'neck']
    if not nk:
        return
    P = nk[0].pts
    front = P[:, 1] < f.centre_y(P[:, 2])
    for sx in (1, -1):
        E = P[front & (P[:, 0] * sx >= -0.01) & (P[:, 2] <= high_z + 0.2)]
        if len(E) < 2:
            continue
        E = E[np.argsort(E[:, 2])]
        d, along = near_polyline(f.p, f.n, E, 0.5)
        m = (np.isfinite(d) & (f.p[:, 0] * sx > -0.02) & (f.p[:, 2] < high_z) & (f.p[:, 2] > low_z - 0.1)).astype(float)
        d = np.where(np.isfinite(d), d, 9)
        c.shade(m * 0.25 * (d < tape))
        ink(c, d - tape, m, width=0.014)
        ph = np.mod(along / teeth, 1.0)
        tooth = (d < half) & (ph < 0.6)
        c.g = np.where((m > 0.5) & tooth, c.g * 0.25, c.g)
        c.g = np.where((m > 0.5) & tooth & (np.abs(ph - 0.15) < 0.08), c.g + 0.22, c.g)
        c.metal(m * (d < half))
        c.stitches(d, along, tape + 0.1, mask=m)


def v_collar(f, c, ops, stand=0.42, low=19.4, out=1.82, top_out=1.5, r=0.14):
    """A collar round a real V neck (the garment's own opening, neck_jacket_v), as the Meshy jacket's: one shape
    hugging the neck, a stand round the back and sides widening on each side of the front into a leaf that lies on
    the shoulder and chest, down to a nearly level lower edge (low) out to a rounded outer corner (out), its outer
    edge running back up to the shoulder (top_out); the tip where the lower edge meets the V's edge. Measured off the
    Meshy jacket's flat render; the upper edge is the opening itself. One outline round the whole collar."""
    d, a = opening_distance(f, neck_part(ops, None), lambda o: True)
    d = np.where(np.isfinite(d), d, 9)
    band = d - stand
    x, z = on_piece(f, 1.0, 19.6)
    X = np.abs(x)
    leaf = rounded_polygon_sd(X, z, [(-0.3, low + 0.02), (out, low - 0.02), (top_out, low + 1.3), (-0.3, low + 1.3)], r)
    front = front_mask(f, 0.5)
    # Below the leaves' lower edge the V's edges are the open zip's, not the collar's: the stand stops there, so each
    # leaf ends in a point where its lower edge meets the V.
    band = np.where((front > 0.5) & (z < low), np.maximum(band, low - z), band)
    sd = np.where(front > 0.5, np.minimum(band, leaf), band)
    near = (sd < 0.4).astype(float)
    c.g = np.where(sd < 0, c.g + (1 - c.g) * 0.25, c.g)
    c.shade(near * 0.12 * bump(sd - 0.06, 0.04) * (sd > 0))
    double_line(c, sd, near)


def collar_decal(f, c, ops, name='collar_meshy', full=1.95, gone=2.35):
    """Pastes the Meshy jacket's collar front (make_collar_decal.py) onto the front of a garment: its tones
    multiplied into the cloth, full strength out to |x| full and fading out by gone, where the tailor's own stand
    takes over round the sides and back. On a garment with a real V neck each row is shifted toward the middle so
    the decal's cut edge (where its zip and dark V were edited out) lands on the garment's own V edge, and the collar's
    points meet the V. Returns its strength per texel, for the tailor's own collar to be drawn under it (1 - w)."""
    import json, os
    from PIL import Image
    here = os.path.dirname(os.path.abspath(__file__))
    meta = json.load(open(os.path.join(here, 'decals', name + '.json')))
    im = np.asarray(Image.open(os.path.join(here, 'decals', name + '.png')).convert('LA')).astype(float) / 255
    H, W = im.shape[:2]
    x, y, z = f.p.T
    X = np.abs(x)
    # The garment's own V edge, if it has one: its front neck points below the decal's top, as x by height.
    nk = [o for o in ops if o.kind == 'neck']
    shift = np.zeros(len(x))
    if nk:
        P = nk[0].pts
        fr = P[(P[:, 1] < f.centre_y(P[:, 2])) & (P[:, 0] >= -1e-3)]
        fr = fr[np.argsort(fr[:, 2])]
        if len(fr) > 1 and fr[0, 2] < 19.3:          # a V (a round neck's front is above 19.5)
            oz, ox = zip(*meta['opening'])
            zb, top = fr[0, 2], 19.6
            vedge = np.interp(z, fr[:, 2], fr[:, 0])
            fade = np.clip((1.6 - X) / np.maximum(1.6 - vedge, 0.1), 0, 1)
            # Heights stretched so the decal's pull (its V's bottom) lands on the garment's V's bottom, up to the
            # collar's points; then each row shifted so the decal's opening edge lands on the garment's.
            zd = np.where(z < top, oz[0] + (z - zb) * (top - oz[0]) / max(top - zb, 0.1), z)
            zd = z + (zd - z) * fade
            shift = (np.interp(zd, oz, ox) - vedge) * fade
            z = zd
    u = (X + shift) * np.sign(x + 1e-9)
    col = (u - meta['x_left']) / meta['units_per_pixel'] - 0.5
    row = (meta['z_top'] - z) / meta['units_per_pixel'] - 0.5   # z: the decal's height (stretched on a V)
    inside = (col >= 0) & (col < W - 1) & (row >= 0) & (row < H - 1)
    c0 = np.clip(np.floor(col).astype(int), 0, W - 2)
    r0 = np.clip(np.floor(row).astype(int), 0, H - 2)
    fc, fr_ = col - c0, row - r0
    def sample(v):
        a = v[r0, c0] * (1 - fc) + v[r0, c0 + 1] * fc
        b = v[r0 + 1, c0] * (1 - fc) + v[r0 + 1, c0 + 1] * fc
        return a * (1 - fr_) + b * fr_
    A = sample(im[..., 1])
    # The tone weighted by alpha, so the edited-out pixels' tone doesn't bleed into the edge.
    tone = sample(im[..., 0] * im[..., 1]) / np.maximum(A, 1e-3) * meta['tone_scale']
    alpha = A * inside
    facing = smooth((-f.n[:, 1]) / 0.3)             # only cloth facing the front, as the decal was seen
    w = alpha * facing * np.clip((gone - X) / (gone - full), 0, 1)
    tone = np.where(alpha > 0.01, tone, 1.0)
    c.g = c.g * (1 + w * (tone - 1))
    return w


def v_lines(f, c, ops, placket_half=0.22, off=0.028, width=0.028):
    """The V's own edge lines, under where the collar decal's ends: a bold ink line along each side of the garment's
    V, right on the opening's edge (off: its middle, its half width in; no white strip between, Maru), from where the decal's line stops (its line_ends_z, through the same
    height stretch) down to the V's bottom; and the placket's lapped edge (left of the buttons) carried on up from
    the V's bottom until it meets that line (Maru, 2026-12-04)."""
    import json, os
    nk = [o for o in ops if o.kind == 'neck']
    if not nk:
        return
    P = nk[0].pts
    fr = P[(P[:, 1] < f.centre_y(P[:, 2]))]
    zb = fr[:, 2].min()
    meta = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'decals', 'collar_meshy.json')))
    oz0 = meta['opening'][0][0]
    top = 19.6
    z_join = zb + (meta['line_ends_z'] - oz0) * (top - zb) / (top - oz0)
    x, y, z = f.p.T
    front = front_mask(f)
    dv = np.full(len(x), np.inf)
    for sx in (1, -1):
        E = fr[(fr[:, 0] * sx >= -1e-3) & (fr[:, 2] < z_join + 0.4)]
        E = E[np.argsort(E[:, 2])]
        if len(E) < 2:
            continue
        d, _ = near_polyline(f.p, f.n, E, 0.6)
        side = x * sx >= 0
        dv = np.where(side & (d < dv), d, dv)
    # Run up under the decal, drawn only as the decal fades (its strength w), so the decal's line hands over to this
    # one with no gap.
    w = decal_strength(f, ops)
    on = front * (z < z_join + 0.4) * (z > zb - 0.3) * (1 - w)
    ink(c, np.where(np.isfinite(dv), dv - off, 9), on, width=width)
    # The placket's edge, up from the V's bottom to the V line.
    up = front * (z >= zb - 0.4) * (z < z_join) * (np.where(np.isfinite(dv), dv, 9) > off)
    ink(c, x + placket_half, up)


def smooth_path(pts, n=8):
    """A polyline through pts as a smooth curve (Catmull-Rom, n steps a span), its ends kept."""
    P = np.asarray(pts, float)
    Q = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(Q) - 2):
        p0, p1, p2, p3 = Q[i - 1], Q[i], Q[i + 1], Q[i + 2]
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (3 * p1 - p0 - 3 * p2 + p3) * t3))
    out.append(P[-1])
    return np.array(out)


def path_d(u, v, P):
    """Distance from each (u, v) to the 2D polyline P, and the share along it (0 at its start, 1 at its end) of the
    nearest point."""
    d = np.full(len(u), np.inf)
    s = np.zeros(len(u))
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    for k in range(len(P) - 1):
        a, ab = P[k], P[k + 1] - P[k]
        L2 = ab @ ab
        if L2 < 1e-12:
            continue
        t = np.clip(((u - a[0]) * ab[0] + (v - a[1]) * ab[1]) / L2, 0, 1)
        dd = np.hypot(u - a[0] - t * ab[0], v - a[1] - t * ab[1])
        better = dd < d
        d = np.where(better, dd, d)
        s = np.where(better, (cum[k] + t * np.sqrt(L2)) / cum[-1], s)
    return d, s


def poly_sd(u, v, P):
    """Signed distance to a closed polygon P (any simple shape, not only convex; below 0 inside)."""
    Q = np.vstack([P, P[:1]])
    d, _ = path_d(u, v, Q)
    inside = np.zeros(len(u), bool)
    for k in range(len(P)):
        (x1, y1), (x2, y2) = Q[k], Q[k + 1]
        crosses = (y1 > v) != (y2 > v)
        xi = x1 + (v - y1) * (x2 - x1) / np.where(y2 != y1, y2 - y1, 1e-9)
        inside ^= crosses & (u < xi)
    return np.where(inside, -d, d)


# The Meshy jacket's collar leaf, read off its flat front render on a 0.1-unit grid (previews/tailor_2026-12-04/
# v10/meshy_leaf_grid.png): the figure's right side, as distance out from the middle (X) and height, on Meshy's own
# V. Three nested lines and a fourth up the opening:
LEAF_OUTER = [(1.50, 20.06), (1.62, 19.87), (1.71, 19.72), (1.80, 19.60), (1.86, 19.52), (1.89, 19.46), (1.86, 19.40),
              (1.78, 19.35), (1.60, 19.34), (1.40, 19.345), (1.20, 19.37), (1.10, 19.42), (1.00, 19.455), (0.94, 19.47)]
"""The bold outline: from over the shoulder (where it runs into the stand's edge) down to a rounded outer corner,
along the nearly level lower edge, rising the last 0.25 or so to a rounded peak, the point, where it bends on down
the V (the drawing carries it down the garment's own V edge, LEAF_DOWN, so the bend is one curve)."""
V_GAP, V_GAP_RUN = 0.25, 0.45
"""Meshy's opening curves away from its bold line below the collar's point, showing the inside of the garment (Maru,
2026-12-04): the line lies on the V's edge low down and leaves it over the last V_GAP_RUN below the point, easing out
to V_GAP (sideways) at the point. Measured off Meshy's render, less its zip (about 0.1): 0.12 at 19.1, 0.19 at
19.3, 0.32 at the point."""



LEAF_POINT = (0.94, 19.47)
"""Meshy's point (the outline's peak where it bends down the V)."""
PEAK_LIFT = 0.18
"""The point raised above Meshy's (Maru, 2026-12-04: a little higher, by carrying the peel-away curve on longer): the
point and the rise to it lifted, the V's curve (v_gap) continued the same way up to it, so the gap there is wider."""
PEAK_Z = LEAF_POINT[1] + PEAK_LIFT
OPEN_RISE = 0.22
"""The thin line from the junction just past the point to the opening (Meshy's, circled by Maru): how far it rises."""
V_SHADOW = (0.24, 0.20, 1.5)
"""The collar's shadow on the cloth beside the V's line and under the point (Meshy's grey band; Maru 2026-12-04: no
white between it and the line, thicker where the line is higher): its strength, its width at the point, and how it
thins below (its width the point's times the share of the way up from the V's bottom, to this power); along the
lower edge it thins out over SHADOW_RUN from the point."""
SHADOW_RUN = 0.9
JACKET_LAYER = 0.3
"""The collar's places (measured off Meshy's jacket) are on a Shell garment's surface, this far out from the body
(loop_cut.py's LAYER_OFFSET): a garment on another layer is placed as if pushed out to it, so the collar shirt's
collar lies where the jacket's does (Maru, 2026-12-04: the same collar on both)."""


def shadow_width(z, zb, X=None, Xpk=None):
    """The collar's shadow's width beside the line at height z (zb the V's bottom); along the lower edge, X out from
    the point at Xpk (chart X), thinning out over SHADOW_RUN."""
    h = np.clip((np.asarray(z, float) - zb) / max(PEAK_Z - zb, 0.1), 0, 1)
    w = V_SHADOW[1] * h ** V_SHADOW[2]
    if X is not None:
        w = w * np.clip(1 - (X - Xpk) / SHADOW_RUN, 0, 1)
    return w


def layer_offset(f):
    """The garment's distance out from the body (its layer in garments.json, loop_cut.py's offsets)."""
    if 'layer_off' not in f._cache:
        import json, os
        here = os.path.dirname(os.path.abspath(__file__))
        try:
            spec = json.load(open(os.path.join(here, '..', 'loop_garments', 'garments.json'))).get(f.tx.g.name, {})
        except (OSError, ValueError):
            spec = {}
        f._cache['layer_off'] = spec.get('offset', {'OnSkin': 0.1, 'Middle': 0.2, 'Shell': 0.3,
                                                    'Webbing': 0.4}.get(spec.get('layer', 'Shell'), 0.3))
    return f._cache['layer_off']


def jacket_place(f, P=None):
    """Texels (or points P on the garment) as if pushed out along their normals to a Shell garment's surface
    (JACKET_LAYER), where the collar's measured places are."""
    push = JACKET_LAYER - layer_offset(f)
    if P is None:
        return f.p + f.n * push
    out = []
    for q in P:
        k = np.argmin(((f.p - q) ** 2).sum(1))
        out.append(q + f.n[k] * push)
    return np.array(out)


SHOULDER_TURN_FACING = 0.04
"""The leaf's arm turns back over the shoulder where the cloth still faces the front this much (facing_front, units):
just short of the ridge, the leaf being drawn on the front piece only."""
SHOULDER_BACK = 150.0
"""How far round (degrees from the front) the straight edge over the shoulder meets the stand behind the neck."""
LEAF_INSET = 0.14
"""The inner line's distance inside the collar's outline (Meshy's chevron: 0.11 to 0.17 in from it)."""
LEAF_BLEND = 0.18
"""How far (units) the leaf's outline and the stand's are rounded into one another where they meet."""


ARM_FROM = 0.55
ARM_SCALE = 0.55
"""The path's distances in the leaf's scale (the flattened piece near the shoulder runs at about this share of the
cloth's true distances, so the leaf's lines come out wider): the outline's weight kept over the shoulder."""
ARM_INSET = 1.1
"""The inner line's inset over the shoulder as a share of LEAF_INSET when it can't be measured off the leaf."""
"""The arm's outline is taken from the leaf up to where the cloth faces the front this much (facing_front, units); on
from there it is drawn in 3D (shoulder_path), the flattened piece placing it badly near the shoulder seam."""


def shoulder_path(f, sd_lf, d, ff, phi, stand, sx, mine):
    """The collar's edge over the shoulder, as 3D points: the arm's outline at ARM_FROM, on up the arm's line to the
    shoulder seam (facing 0) and straight back to the stand's edge SHOULDER_BACK degrees round."""
    def outline_at(face, tol=0.04):
        c_ = mine & (np.abs(sd_lf) < 0.03) & (np.abs(ff - face) < tol) & (d < 1.3)
        if not c_.any():
            return None
        ks = np.nonzero(c_)[0]
        return f.p[ks[np.argmax(d[ks])]]
    A1, A0 = outline_at(ARM_FROM), outline_at(ARM_FROM + 0.2)
    if A1 is None or A0 is None:
        return None
    u = (A1 - A0) / np.linalg.norm(A1 - A0)
    top = mine & (np.abs(ff) < 0.03) & (d < 1.3)
    if not top.any():
        return None
    q = f.p[top] - A1
    off = q - np.outer(q @ u, u)
    A2 = f.p[top][np.argmin(np.linalg.norm(off, axis=1) - 0.0 * (q @ u))]
    rim = mine & (np.abs(d - stand) < 0.04) & (np.abs(phi * sx - SHOULDER_BACK) < 8)
    if not rim.any():
        return None
    B = f.p[rim].mean(0)
    # The stretch over the shoulder laid on the cloth (the straight chord runs up to 0.1 under the rounded shoulder):
    # points along it moved to the nearest cloth, then evened out a little.
    seg = [A2 + (B - A2) * t for t in np.linspace(0, 1, 24)]
    on = np.array([f.p[np.argmin(((f.p - q) ** 2).sum(1))] for q in seg])
    for _ in range(2):
        on[1:-1] = 0.5 * on[1:-1] + 0.25 * (on[:-2] + on[2:])
    return np.vstack([A1, on])


def path_sd3(f, P, d):
    """Signed distance (texels' 3D places) to the open path P, negative on the neck's side, its distance along from
    P[0] and the path's length."""
    best = np.full(len(f.p), np.inf)
    sgn = np.ones(len(f.p))
    along = np.zeros(len(f.p))
    start = 0.0
    for a, b in zip(P[:-1], P[1:]):
        ab = b - a
        L2 = ab @ ab
        t = np.clip((f.p - a) @ ab / L2, 0, 1)
        c_ = a + np.outer(t, ab)
        dd = np.linalg.norm(f.p - c_, axis=1)
        # Outside: further from the neck's line (seen from above) than the path's nearest point.
        r_p = np.hypot(f.p[:, 0], f.p[:, 1] - f.centre_y(f.p[:, 2]))
        r_c = np.hypot(c_[:, 0], c_[:, 1] - f.centre_y(c_[:, 2]))
        sg = np.where(r_p >= r_c, 1.0, -1.0)
        better = dd < best
        best = np.where(better, dd, best)
        sgn = np.where(better, sg, sgn)
        along = np.where(better, start + t * np.sqrt(L2), along)
        start += np.sqrt(L2)
    return best * sgn, along, start


def smooth_min(a, b, k):
    """A minimum of two signed distances rounded over k where they are near equal (polynomial smooth minimum)."""
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def v_gap(z):
    """How far (sideways, units) the V's line lies out from the garment's edge at height z: on the edge until
    V_GAP_RUN below Meshy's point, then easing out (V_GAP at Meshy's point's height), on up to the raised one."""
    z = np.asarray(z, float)
    t = np.clip((z - (LEAF_POINT[1] - V_GAP_RUN)) / V_GAP_RUN, 0, 1)
    # Above Meshy's point the curve goes on up, levelling off by the raised point (carried on with its own slope it
    # ran far out, 0.49 at a 0.18 lift, the point pushed out and the run down from it shallow and kinked).
    u = np.clip(z - LEAF_POINT[1], 0, PEAK_LIFT)
    rate = 2 * V_GAP / V_GAP_RUN
    return V_GAP * t * t + rate * (u - u * u / (2 * max(PEAK_LIFT, 1e-6)))


LEAF_DOWN = tuple(np.arange(0.06, (V_GAP_RUN + PEAK_LIFT) * 0.9, 0.06))
"""Below the point, the heights (down from it) at which the outline is carried on down the V, out from its edge by
v_gap, before the V line (v_edge_line) takes over: Meshy's bold line bends at the point and runs on down the V."""
LEAF_SHIFT = 0.30
"""Within this of Meshy's V the leaf is slid sideways, not stretched, so the point's chevron keeps Meshy's shape on a
V narrower than Meshy's; only the flatter run beyond it, out to LEAF_STRETCH, is stretched."""
LEAF_MIDDLE = [(1.80, 19.50), (1.80, 19.46), (1.74, 19.44), (1.60, 19.435), (1.40, 19.445), (1.20, 19.47), (1.00, 19.53),
               (0.92, 19.547), (0.85, 19.52)]
"""The middle line: a curl at the corner, then along inside the lower edge to the point, where it meets the inner line
up the opening (LEAF_OPENING)."""
LEAF_INNER = [(1.45, 20.02), (1.50, 19.89), (1.58, 19.72), (1.64, 19.60), (1.70, 19.52), (1.72, 19.50), (1.60, 19.50),
              (1.40, 19.51), (1.20, 19.55), (1.00, 19.60), (0.82, 19.585)]
"""The inner chevron: down from the shoulder parallel to the outline, a tighter corner, along to a tapered end short
of the point."""
LEAF_OPENING = [(0.86, 19.51), (0.80, 19.60), (0.74, 19.69), (0.71, 19.80)]
"""The thin line from the point up along the collar's inner edge, fading into the opening."""
LEAF_RAMP = 1.4
"""The point's region widened by this: the pattern piece is stretched near the middle (its places there 0.1 to 0.16
further out than the front view's), so slid as it is the rise to the point came out shorter and steeper than
Meshy's."""
LEAF_STRETCH = 1.45
"""Out to this X the leaf is stretched sideways so Meshy's point lands on the garment's own V (narrower than Meshy's
at that height; the flat lower edge between LEAF_SHIFT and here takes it up); beyond it, Meshy's places as
they are."""


def meshy_v_x(z):
    """Where Meshy's leaf meets its V by height: down the V the bold line beside its zip, above the point the collar's
    inner edge along the opening (X, as LEAF_*)."""
    return np.interp(z, [18.8, 19.30, 19.47, 19.51, 19.69, 20.0, 20.3], [0.45, 0.71, 0.94, 0.86, 0.74, 0.72, 0.88])


def v_edge(f, ops, sx):
    """The garment's own V edge on one side (sx +1 the figure's left), as 3D points from its bottom up, and as places
    on the front pattern piece (surf) by height; None on a round neck."""
    nk = [o for o in ops if o.kind == 'neck']
    if not nk:
        return None
    P = nk[0].pts
    fr = P[(P[:, 1] < f.centre_y(P[:, 2])) & (P[:, 0] * sx >= -1e-3)]
    fr = fr[np.argsort(fr[:, 2])]
    if len(fr) < 2 or fr[0, 2] > 19.3:               # a round neck's front is above 19.5
        return None
    return fr


def meshy_collar(f, c, ops, stand=0.42, side_stand=0.75, w_outer=0.027, w_middle=0.019, w_inner=0.018, w_open=0.011):
    """The Meshy jacket's open collar, drawn (Maru, 2026-12-04, in place of the decal): one shape, a stand round the
    back and sides of the neck (stand units deep from the opening) widening on each side of the front into a leaf on
    the shoulder and chest, its point on the garment's own V. The leaf as Meshy's: a bold outline (the shape's own,
    so it runs on round the stand), a middle line inside the lower edge, an inner chevron, a thin line up the
    opening from the point; lit a touch, a light shadow under its edge. Its lines are Meshy's measured ones
    (LEAF_*), the inner part stretched sideways so the point lands where the V line (v_edge_line) meets it. On a
    round neck the V's places are taken as Meshy's. Returns the shape's signed distance."""
    x3, y3, z3 = jacket_place(f).T                # places as on the jacket's surface (JACKET_LAYER)
    d, a = opening_distance(f, neck_part(ops, 19.9), lambda o: True)
    # The stand is deeper over the shoulders (side_stand at the sides, easing to stand by the back's middle), so the
    # leaf's outline, climbing over the shoulder, runs into the stand's edge and the collar is one shape all round.
    z_, phi, _ = f.trunk()
    # The extra depth only over the shoulders, and the stand a little shallower at the very front, where the leaves
    # cover it: on the collar shirt's lower neck the stand's edge ran below the leaf's raised point and hid it.
    ap = np.abs(phi)
    depth = stand - 0.12 * smooth((40 - ap) / 15)
    band = np.where(np.isfinite(d), d - depth, 9.0)
    sd = band.copy()
    front = front_mask(f, 0.3)
    lines = []                                       # (signed distance or distance, mask, width, taper)
    insides = []
    inner_ok = 1 - front                             # where the inner line is drawn (round the back: all of it)
    inset_k = np.ones(len(f.p))                      # the inner line's inset, as a share of LEAF_INSET
    in_w = np.zeros(len(f.p))                        # over the shoulder the inner line is the path's own (in_sd)
    in_sd = np.zeros(len(f.p))
    for sx in (1, -1):
        u, v = on_piece(f, sx * 1.3, 19.5)
        X = u * sx
        side = front * (x3 * sx > -0.02)
        E = v_edge(f, ops, sx)
        if E is not None:
            Er = jacket_place(f, E)
            ez, ex = Er[:, 2], Er[:, 0] * sx
        else:
            ez, ex = np.array([18.0, 21.0]), meshy_v_x(np.array([18.0, 21.0]))
        cu0, cv0 = at(f, sx * 1.3, 19.5)
        U, V = surf(f)
        seen = (f.facing_front() > 0.3) & (x3 * sx > 0) & (z3 > 18.3) & (z3 < 20.8) & (np.abs(x3) < 2.6)
        x3s, z3s, offu, offv = x3[seen], z3[seen], (U - x3)[seen], (V - z3)[seen]

        def place(pts, line_on_edge=0.028, down=()):
            """Meshy's places (X, z, as seen from the front) on this garment's piece: near Meshy's V slid sideways so
            it meets ours (plus the V line's half width, the line lying on the edge), the run beyond stretched to meet
            Meshy's own places at LEAF_STRETCH; then each taken to where the cloth seen there lies on the piece (at),
            so the leaf looks from the front as Meshy's does and its lines still follow the cloth between those
            places. down: heights below the last point at which to carry the line on along our V edge."""
            P = np.asarray(pts, float)
            X0, z0 = P[:, 0], P[:, 1]
            # The point and the rise to it lifted (PEAK_LIFT), easing off along the lower edge.
            z0 = z0 + PEAK_LIFT * np.clip(1 - (X0 - LEAF_POINT[0]) / 0.45, 0, 1) * (z0 < 19.66)
            # One slide for the whole point (Meshy's point onto ours): measured from each height's V instead, the
            # chevron was sheared flat, Meshy's V sloping otherwise than ours.
            em = meshy_v_x(LEAF_POINT[1])
            slide = em - (np.interp(PEAK_Z, ez, ex) + line_on_edge + v_gap(PEAK_Z))
            near_v = X0 - em
            a = em - slide + LEAF_SHIFT * LEAF_RAMP
            k = np.clip((X0 - em - LEAF_SHIFT) / (LEAF_STRETCH - em - LEAF_SHIFT), 0, 1)
            Xn = np.where(near_v < LEAF_SHIFT, em - slide + near_v * LEAF_RAMP, a + k * (LEAF_STRETCH - a))
            Xn = np.where(X0 >= LEAF_STRETCH, X0, Xn)
            # Only the lower edge and the point move: the arms up over the shoulder stay where Meshy has them.
            lower = np.clip((19.66 - z0) / 0.10, 0, 1)
            Xn = np.where(near_v < LEAF_SHIFT, Xn, X0 + (Xn - X0) * lower)
            if len(down):
                zd = z0[-1] - np.asarray(down, float)
                zd = zd[zd > ez[0] + 0.1]
                Xn = np.concatenate([Xn, np.interp(zd, ez, ex) + line_on_edge + v_gap(zd)])
                z0 = np.concatenate([z0, zd])
            return np.stack([Xn, z0], 1)

        def to_piece(F, n=6):
            """Front-view places (X, z) as a smooth line on this garment's piece."""
            # Smoothed in the front view and every point of it taken to the piece: the piece stretches unevenly near
            # the middle, so a curve smoothed on the piece between a few taken points came out stepped.
            dense = smooth_path(F, n) if n > 1 else np.asarray(F, float)
            out = []
            for xx, zz in dense:
                # The piece's offset from the front view, averaged over the cloth seen near the place (one texel's
                # jumps made the lines wobble).
                near = (x3s - sx * xx) ** 2 + (z3s - zz) ** 2 < 0.07 ** 2
                if near.sum() < 3:
                    pu, pv = at(f, sx * xx, zz)
                else:
                    pu, pv = sx * xx + offu[near].mean(), zz + offv[near].mean()
                out.append(((pu - cu0) * sx + 1.3, pv - cv0 + 19.5))
            return np.array(out)

        def ours(pts, **kw):
            return to_piece(place(pts, **kw))

        outer = ours(LEAF_OUTER, down=LEAF_DOWN)
        top = outer[0]
        # Closed through the neck's hole (no cloth there to ink): from the point in across the V, up the opening and
        # back out over the shoulder to the outline's top.
        pz = outer[-1, 1]
        hole = [(outer[-1, 0] - 0.4, pz), (np.interp(19.9, ez, ex) - 0.4, 19.9), (0.6, 20.7), (top[0] - 0.1, 20.7)]
        leaf = poly_sd(X, v, np.vstack([outer, hole]))
        # The collar's shadow on the cloth under the point and down the outside of the V's curve (Meshy's grey band;
        # the garment's inside, between the curve and the edge, left plain, Maru 2026-12-04).
        near_mid = outer[:, 0] < outer[-1, 0] + 0.5
        apex = np.nonzero(near_mid)[0][np.argmax(outer[near_mid, 1])]
        run = outer[apex:][outer[apex:, 0] < 9]
        under = outer[(np.arange(len(outer)) < apex) & (outer[:, 0] < outer[apex, 0] + SHADOW_RUN)]
        if len(run) > 1:
            dr, _ = path_d(X, v, np.vstack([under, run]))
            wsh = shadow_width(z3, ez[0], X, outer[apex, 0])
            insides.append((side, dr, wsh))
        ff = f.facing_front()
        # Over the shoulder the collar's edge goes back in one straight line, as Meshy's (Maru, 2026-12-05): seen from
        # above, from the top of the leaf's arm (SHOULDER_TURN, where Meshy's arm meets the shoulder's top) to the
        # stand's edge behind the neck (SHOULDER_BACK degrees round), the collar all the cloth between that line
        # and the neck; the leaf cut off behind its arm's top.
        mine = x3 * sx > -0.02
        # Leaf and the rest joined by a smooth minimum (LEAF_BLEND), so the outline rounds from one into the other.
        on_side = (ff > 0.0) & mine
        sd = np.where(on_side, smooth_min(sd, leaf, LEAF_BLEND), sd)
        sd_lf = sd
        # Meshy's arm goes up to the top of the shoulder and turns straight back to the stand behind the neck (Maru,
        # 2026-12-05). Drawn in 3D from where the flattened front piece still places the leaf well (the arm's outline
        # at ARM_FROM facing): on up the arm's own line to the shoulder seam, then straight back to the stand's edge
        # (SHOULDER_BACK degrees round); the collar's edge there is the distance from that path, signed by side.
        P3 = shoulder_path(f, sd_lf, d, ff, phi, stand, sx, mine)
        if P3 is not None:
            sp, s_along, total = path_sd3(f, P3, d)
            # Handed over as the cloth turns from the front, done just before the front piece ends (the leaf is drawn
            # on it; beyond, on the back piece, its places mean nothing): all the path's edge there.
            near_p = (smooth((total - 0.05 - s_along) / 0.1) * smooth((1.3 - d) / 0.1) * mine * (np.abs(sp) < 0.5)
                      * smooth(s_along / 0.03))
            surf(f)
            tp = f._cache['pieces'][1][f.tx.tri]
            w = near_p * np.where(tp == 2, 1.0, smooth((ARM_FROM - ff) / 0.45))
            sp = sp * ARM_SCALE
            # The inner line's inset over the shoulder measured from the leaf's own where the hand-over starts: the
            # path's value on the leaf's inner line there (a guessed share left a notch where the two met).
            at_in = mine & (np.abs(sd_lf + LEAF_INSET) < 0.012) & (np.abs(ff - ARM_FROM) < 0.08) & (np.abs(sp) < 0.5)
            k_in = float(np.clip(-np.median(sp[at_in]) / LEAF_INSET, 0.6, 2.0)) if at_in.sum() > 5 else ARM_INSET
            sd = sd * (1 - w) + sp * w
            inset_k = inset_k * (1 - w) + k_in * w
            # The inner line handed over quickly, where the two lie together (k_in measured there): mixed over the
            # outline's longer hand-over it bulged, the leaf's inner line bending away from the path's.
            wi = near_p * np.where(tp == 2, 1.0, smooth((ARM_FROM + 0.02 - ff) / 0.08))
            in_sd = np.where(wi > in_w, sp + LEAF_INSET * k_in, in_sd)
            in_w = np.maximum(in_w, wi)
        m = side * (X > 0.1)
        # Meshy's junction just past the point (Maru, 2026-12-04): the middle line comes down onto the outline there,
        # and a thin straight line runs from it up and in to the opening (LEAF_OPENING's slope); the inner chevron
        # stops where it meets that line, so the point stays open at the top.
        Fo = place(LEAF_OUTER)
        pk = Fo[-1]
        jz = pk[1] - 0.012
        J = np.array([np.interp(jz, ez, ex) + 0.028 + v_gap(jz) - 0.02, jz])
        # Meshy's middle line along inside the lower edge is left out (Maru, 2026-12-04): LEAF_MIDDLE kept, undrawn.
        # It reaches the opening OPEN_RISE above the junction, as long as Meshy's (a fixed slope ran long on a
        # wider gap), and goes on a little into the hole so it meets the edge cleanly.
        ez_end = J[1] + OPEN_RISE
        E_end = np.array([np.interp(ez_end, ez, ex), ez_end])
        Ft = np.array([J + (E_end - J) * k for k in np.linspace(0, 1.15, 8)])
        slope = (E_end[0] - J[0]) / (E_end[1] - J[1])
        Ftc = to_piece(Ft, n=1)
        dt, _ = path_d(X, v, Ftc)
        lines.append((dt, m, w_open, None))
        # The inner line (one line all round, drawn after the loop): on this leaf only on the shoulder's side of that
        # thin line (straight down from the junction below it, on along its slope above it), and where the leaf
        # makes the collar or over the shoulder, not along the opening at the front.
        sl = (Ftc[-1, 0] - Ftc[0, 0]) / max(Ftc[-1, 1] - Ftc[0, 1], 1e-3)
        xl = Ftc[0, 0] + sl * np.clip(v - Ftc[0, 1], 0, None)
        keep = (X > xl + 0.015) & ((leaf < band + 0.05) | (ap > 50))
        inner_ok = np.where(side > 0.5, keep * smooth((X - xl - 0.015) / 0.03), inner_ok)
    near = (sd < 0.45).astype(float)
    c.g = np.where(sd < 0, c.g + (1 - c.g) * 0.2, c.g)                     # it lies on top: lit a touch
    # A light shadow under the stand's edge round the sides and back; at the front the leaf's own (V_SHADOW): from
    # the line's edge out, no white between, thicker where the line is higher.
    cast_shadow(c, sd, near * (1 - front), 0.07, 0.12, line=w_outer)
    for m_, dr, wsh in insides:
        k = smooth((wsh - (dr - w_outer)) / 0.04 + 0.5) * (wsh > 0.004)
        c.shade(m_ * (sd > 0) * V_SHADOW[0] * k)
    ink(c, sd, near, width=w_outer)
    # The inner line, one line at LEAF_INSET inside the whole outline (Maru, 2026-12-04: the leaf's inner chevron and
    # the stand's thin line merged): the leaf's chevron at the front, carried over the shoulder and round the back as
    # the stand's, easing from the chevron's weight to the stand's lighter line.
    fs = smooth((front - 0.2) / 0.6)
    ink(c, (sd + LEAF_INSET * inset_k) * (1 - in_w) + in_sd * in_w, near * inner_ok, width=0.009 + (w_inner - 0.009) * fs, tone=0.45 + (INK - 0.45) * fs)
    for dd, m, w, taper in lines:
        ink(c, dd, m, width=w if taper is None else w * taper)
    return sd


def v_edge_line(f, c, ops, placket_half=0.22, off=0.028, width=0.027, slant=0.82):
    """The V's own edge line: a bold ink line along each side of the garment's V, on the opening's edge low down (off:
    its middle, its half width in; no white strip there, Maru), curving away from the edge toward the collar's point
    (v_gap; the leaf's outline carries it the rest of the way), leaving the garment's inside showing between itself
    and the edge, the collar's shadow on the cloth beside it (V_SHADOW; Meshy's, Maru 2026-12-04); and the placket's lapped edge (left of the buttons) carried on
    up from the V's bottom until it meets that line. slant: the V's sideways gap as a distance across the edge (the
    edge leans about 35 degrees)."""
    x, y, z = f.p.T
    front = front_mask(f)
    dv = np.full(len(x), np.inf)
    zb = None
    zp = PEAK_Z
    for sx in (1, -1):
        E = v_edge(f, ops, sx)
        if E is None:
            return
        zb = E[0, 2]
        E = E[E[:, 2] < zp + 0.3]
        d, _ = near_polyline(f.p, f.n, E, 0.8)
        dv = np.where((x * sx >= 0) & (d < dv), d, dv)
    dv = np.where(np.isfinite(dv), dv, 9)
    zr = jacket_place(f)[:, 2]                       # heights as on the jacket's surface, as the collar's
    gap = v_gap(zr) * slant
    low = zp - (V_GAP_RUN + PEAK_LIFT) * 0.8         # above this the leaf's outline carries the line (LEAF_DOWN)
    on = front * (zr < low) * (z > zb - 0.3)
    # The collar's shadow on the cloth beside the line (Meshy's grey band), on down the V, from the line's edge out,
    # thinning to nothing at the V's bottom.
    wsh = shadow_width(zr, zb)
    c.shade(on * (dv > off + gap) * V_SHADOW[0] * smooth((wsh - (dv - off - gap - width)) / 0.04 + 0.5) * (wsh > 0.004))
    ink(c, dv - off - gap, on, width=width)
    up = front * (z >= zb - 0.4) * (z < zp) * (dv > off + gap)
    ink(c, x + placket_half, up)


def decal_strength(f, ops, name='collar_meshy'):
    """collar_decal's strength without painting (to draw the tailor's own collar under it first)."""
    from cloth import Canvas
    scratch = Canvas(f)
    return collar_decal(f, scratch, ops, name)


@design('Jacket')
def jacket(f, c, ops):
    """The Meshy jacket's design redrawn: a pointed collar round a slight V neck (or, on a round neck, open in a
    painted V above the zip), a front yoke panel low over the chest with the flap pockets hanging from it, the
    back yoke, long slanted welt hand pockets, rib cuffs and a rib hem band, wrinkled sleeves and waist. Places and
    sizes measured off the Meshy jacket's flat render (previews/tailor_2026-12-04/v3/jacket_flat_meshy.png)."""
    sl = Sleeves(f)
    grain(f, c, 'twill', sleeves=sl)
    top_seams(f, c, sl, top=1)
    x, y, z = f.p.T
    cz = chest_z(f)
    nz, hz = neck_front_z(ops), hem_front_z(ops)
    real_v = v_edge(f, ops, 1) is not None          # its own V neck (a round neck's front is above 19.3)
    yoke_panel(f, c, cz + 1.02, cz + 1.08)
    back_yoke(f, c, cz + 1.3)
    zip_top = nz if real_v else cz + 0.85
    for sx in (1, -1):
        # Their tops at chest + 0.68, clear of the yoke's edge (Maru, 2026-12-05; was 0.83).
        flap_pocket(f, c, sx * 1.47, cz + 0.68, 1.45, 1.7, flap=0.6, mask=front_mask(f) * (x * sx > 0))
        welt_pocket(f, c, sx * 2.2, cz - 2.4, length=2.0, lean=28, half=0.15, mask=front_mask(f) * (x * sx > 0))
    # The collar: the Meshy jacket's, drawn (meshy_collar; the decal dropped, Maru 2026-12-04). No zip (Maru,
    # 2026-12-04): the shirt's buttoned placket from the V down.
    if not real_v:
        open_neck(f, c, ops, zip_top, collar=False)
    meshy_collar(f, c, ops)
    placket(f, c, zip_top, hz, buttons=5)
    if real_v:
        v_edge_line(f, c, ops)
    cuffs(f, c, ops, depth=0.5, rib=True)
    d, a = opening_distance(f, ops, kind('hem'))
    c.rib_band(d, a, 0.6)
    sleeve_wrinkles(f, c, sl)
    trunk_wrinkles(f, c, ops, band=True)


# ------------------------------------------------------------------------------------------------------- trousers
def trouser_seams(f, c, top=1):
    t, phi, r = f.leg()
    rr = np.maximum(r, 0.3)
    out_d = np.radians(angle_gap(phi, 90.0)) * rr
    in_d = np.radians(angle_gap(phi, -90.0)) * rr
    z = f.p[:, 2]
    crotch_z = f.rig.head('thigh.L')[2] - 0.9
    c.seam(np.abs(out_d), -t, signed=out_d, top=0)
    c.seam(np.abs(in_d), -t, signed=-in_d, top=top, mask=smooth((crotch_z - z) / 0.3 + 0.5))
    sd, along = centre_line(f)
    c.seam(np.abs(sd), along, signed=sd, top=2)
    return crotch_z


def waistband(f, c, ops, band=0.55, loops=True):
    x, y, z = f.p.T
    w_d, w_a = opening_distance(f, ops, kind('waist'))
    c.shade(0.05 * (w_d < band))
    c.seam(np.abs(w_d - band), w_a, signed=w_d - band, top=0)
    ink(c, w_d - band, (w_d < band + 0.3).astype(float), tone=0.5)
    c.stitches(w_d, w_a, band - 0.1)
    c.stitches(w_d, w_a, 0.1)
    if loops:
        for lx in (-2.05, -0.95, 0.95, 2.05):
            for msk in (front_mask(f), back_mask(f)):
                lp = rounded_rect(x, -w_d, lx - 0.11, lx + 0.11, -band - 0.12, 0.05, 0.04)
                mm = msk * (np.abs(x - lx) < 0.4)
                cast_shadow(c, lp, mm, 0.07, 0.2)
                ink(c, lp, mm)
                c.stitches(w_d - band + 0.02, x, 0.0, mask=mm * (lp < 0))
    return w_d


SCOOP_TOP, SCOOP_DEPTH, SCOOP_ANGLE, SCOOP_DROP, SCOOP_SWEEP = 3.5, 1.6, 22.0, 1.15, 1.0
"""The jeans' front pocket opening, in (u, v): u along the cloth from the side seam toward the front, v below the
waistband's lower edge. It leaves the band at u SCOOP_TOP (just in front of the front belt loop) heading straight down,
and meets the side seam SCOOP_DEPTH below the band at SCOOP_ANGLE degrees below level, as real jeans' scoops meet the
outseam on a slant. A cubic: SCOOP_DROP and SCOOP_SWEEP are its handles' lengths at the band and at the seam (a
smoothed polyline this wide and shallow went flat along the hip and read as a shelf)."""


def scoop_curve(n=40):
    a = np.radians(SCOOP_ANGLE)
    P0, P3 = np.array([SCOOP_TOP, 0.05]), np.array([0.0, -SCOOP_DEPTH])
    P1 = P0 + [0.0, -SCOOP_DROP]
    P2 = P3 + SCOOP_SWEEP * np.array([np.cos(a), np.sin(a)])
    t = np.linspace(0, 1, n)[:, None]
    C = (1 - t) ** 3 * P0 + 3 * (1 - t) ** 2 * t * P1 + 3 * (1 - t) * t ** 2 * P2 + t ** 3 * P3
    # Carried just past the seam, onto its line.
    return np.vstack([C, P3 + 0.06 * np.array([-np.cos(a), -np.sin(a)])])


@design('Pants', 'Shorts', 'ShortShorts')
def jeans(f, c, ops):
    grain(f, c, 'denim', legs=True)
    x, y, z = f.p.T
    wl = [o for o in ops if o.kind == 'waist']
    front_z = edge_at(wl[0], 'front')[2] if wl else z.max()
    band = 0.55
    front, back = front_mask(f), back_mask(f)
    w_d, _ = opening_distance(f, ops, kind('waist'))
    # The back yoke: a V from the sides down to the middle, hung from the waist edge.
    yk = (w_d - band) - (0.55 + 0.45 * (1 - np.clip(np.abs(x) / 2.4, 0, 1)))
    c.seam(np.abs(yk), x, signed=yk, top=2, mask=back * (np.abs(yk) < 0.4))
    crotch_z = trouser_seams(f, c, top=2)
    waistband(f, c, ops, band)
    # The fly: a J of double stitching on the wearer's left of the middle.
    fly_w, fly_low = 0.42, crotch_z + 0.55
    fly = np.where(z > fly_low + fly_w, np.abs(x - fly_w), np.abs(np.hypot(x, z - (fly_low + fly_w)) - fly_w))
    on_fly = front * ((w_d > band + 0.05) & (z > fly_low - 0.1) & (x > -0.05)).astype(float)
    c.stitches(fly, z + x, 0.0, mask=on_fly)
    c.stitches(fly, z + x, 0.12, mask=on_fly)
    c.button(x, z - (front_z - band / 2), radius=0.17, mask=front, holes=0)
    ink(c, np.hypot(x, z - (front_z - band / 2)) - 0.17, front, width=0.016)
    # Front scoop pockets, inked, with a rivet at the opening's top. Each runs from the waistband round the hip into
    # the side seam, as on real jeans (Maru, 2026-12-05/06). Drawn as a curve (SCOOP) in the leg's own places: u the
    # distance along the cloth from the side seam toward the front (trouser_seams' out_d), v the distance below the
    # waistband (from the waist edge, so it follows the band's slope round the hip). It leaves the band steeply,
    # swings out, and runs into the seam at an angle (a quarter ellipse met it flat, so it seemed to slide along the
    # hip and fade out short of the seam); its end is carried a little past the seam, onto the seam's own line.
    t, phi, r = f.leg()
    u = -np.radians(angle_gap(phi, 90.0)) * np.maximum(r, 0.3)    # 0 on the side seam, growing toward the front
    w_far, _ = opening_distance(f, ops, kind('waist'), reach=band + 2.5)
    v = band - np.minimum(w_far, 99.0)                             # 0 at the band's lower edge, below it negative
    curve = scoop_curve()
    d, _ = path_d(u, v, curve)
    # Inside (the pocket's facing, between the curve, the band and the seam) negative.
    corner = np.vstack([curve, [[curve[-1][0], 1.0], [curve[0][0], 1.0]]])
    rr = np.where(poly_sd(u, v, corner) < 0, -d, d)
    for sx in (1, -1):
        on = (np.sign(x) == sx) * (w_d > band) * (u > curve[-1][0] - 0.01) * (u < SCOOP_TOP + 0.3) \
            * (v > curve[-1][1] - 0.3)
        ink(c, rr, on)
        # The opening's topstitching, on the front panel's side (its edge), stopping short of the seam.
        c.stitches(rr, x + z, 0.12, mask=on * smooth((u - 0.12) / 0.05))
        near = (np.sign(x) == sx) & (np.abs(u - (SCOOP_TOP - 0.12)) < 0.06) & (np.abs(v + 0.1) < 0.06) \
            & (front > 0.5)
        if near.any():
            i = np.nonzero(near)[0][np.argmin(np.abs(u[near] - (SCOOP_TOP - 0.12)))]
            rx0, rz0 = x[i], z[i]
            c.button(x - rx0, z - rz0, radius=0.06, mask=front * (np.sign(x) == sx), holes=0)
    # Back patch pockets, pointed at the bottom, under the yoke.
    xs, zs = surf(f)
    for sx in (1, -1):
        cx = sx * 1.5          # out from 1.25 toward the sides (Maru, 2026-12-05)
        top_v = front_z - band - 0.5
        sdp = pointed_pocket(xs, zs, cx - 0.72, cx + 0.72, top_v - 1.35, top_v, 0.25)
        mm = back * (np.abs(x - cx) < 1.2)
        cast_shadow(c, sdp, mm, 0.07, 0.2)
        double_line(c, sdp, mm)
        arc = zs - (top_v - 0.75 + 0.18 * np.cos((xs - cx) / 0.72 * 1.4))
        c.stitches(arc, xs, 0.0, mask=mm * (sdp < -0.1))
        c.stitches(arc, xs, 0.12, mask=mm * (sdp < -0.1))
    d, a = opening_distance(f, ops, kind('leg', 'hem'))
    c.hem(d, a, depth=0.36, rows=1)
    trouser_wrinkles(f, c, ops)


# ------------------------------------------------------------------------------------------------------------- coats
def coat_neck(f, ops, low=19.8, ahead=0.35):
    """A coat open to the neck has one opening from hem to hem round the neck (named 'hem'): its part round the back
    and sides of the neck (above low, no further forward than ahead in front of the body's middle) given back as a
    'neck' opening, so the collar's stand goes round it. The hem's own points are kept, so the front edge's details
    (buttons, pockets, lapels) still find it."""
    if any(o.kind == 'neck' for o in ops):
        return ops
    from tailor import Opening
    out = list(ops)
    for o in ops:
        if o.kind != 'hem':
            continue
        P = o.pts
        keep = (P[:, 2] > low) & (P[:, 1] > f.centre_y(P[:, 2]) - ahead)
        idx = np.nonzero(keep)[0]
        if len(idx) < 2:
            continue
        runs = np.split(idx, np.nonzero(np.diff(idx) > 1)[0] + 1)
        if len(runs) > 1 and runs[0][0] == 0 and runs[-1][-1] == len(P) - 1:
            runs = [np.concatenate([runs[-1], runs[0]])] + runs[1:-1]
        for r in runs:
            if len(r) > 1:
                out.append(Opening(P[r], 'coat_neck', 'neck'))
    return out


def front_edge_buttons(f, c, ops, z_list, inset=0.38, side=1, radius=0.13):
    """Buttons down one front edge of an open coat, inset from it, placed from the coat's own open edge."""
    x, y, z = f.p.T
    hm = [o for o in ops if o.kind == 'hem']
    if not hm:
        return
    P = hm[0].pts
    fr = P[(P[:, 1] < f.centre_y(P[:, 2]) - 0.5) & (P[:, 0] * side > 0)]
    for bz in z_list:
        k = np.argmin(np.abs(fr[:, 2] - bz) + 0.3 * np.abs(fr[:, 0]))
        e = fr[k]
        c.button(x - (e[0] + side * inset), z - e[2], radius=radius, mask=front_mask(f), holes=4)
        ink(c, np.hypot(x - (e[0] + side * inset), z - e[2]) - radius, front_mask(f), width=0.013)


def coat_pockets(f, c, ops, top, w, h, inset, flap, snap, under_flap=True):
    """Hip pockets on a coat, each stood parallel to the coat's front edge beside it, inset from it along the cloth
    (both measured on the pattern piece, so they follow the cloth round the hip and down the flare)."""
    hm = [o for o in ops if o.kind == 'hem']
    if not hm:
        return
    P = hm[0].pts
    x = f.p[:, 0]
    for sx in (1, -1):
        E = P[(P[:, 1] < f.centre_y(P[:, 2]) - 0.3) & (P[:, 0] * sx > 0) & (np.abs(P[:, 0]) < 2.6)
              & (P[:, 2] > top - h - 1.0) & (P[:, 2] < top + 1.0)]
        if len(E) < 2:
            continue
        Q = chart_of(f, E)
        Q = Q[np.isfinite(Q[:, 0])]
        Q = Q[np.argsort(Q[:, 1])]
        d = Q[-1] - Q[0]
        d = d / np.linalg.norm(d)                       # the edge's way up the piece
        angle = np.arctan2(-d[0], d[1])                 # its lean from upright
        # The pocket's middle: level with the pocket on the edge, then inset across the piece.
        mid_v = top - h / 2
        e0 = Q.mean(0)
        e = e0 + d * (mid_v - e0[1]) / d[1]             # on the edge's line, level with the pocket's middle
        across = np.array([d[1], -d[0]]) * sx
        if across[0] * sx < 0:
            across = -across
        cu, cv = e + across * (inset + w / 2)
        flap_pocket(f, c, cu, cv + h / 2, w, h, flap=flap, snap=snap, angle=angle, anchored=False,
                    mask=front_mask(f, 0.4) * (x * sx > 0), under_flap=under_flap)


@design('LabCoat')
def lab_coat(f, c, ops):
    sl = Sleeves(f)
    grain(f, c, 'poplin', sleeves=sl)
    top_seams(f, c, sl, top=1)
    x, y, z = f.p.T
    cz = chest_z(f)
    sd, along = centre_line(f)
    c.seam(np.abs(sd), along, signed=sd, mask=back_mask(f, 0.6))
    d, a = opening_distance(f, ops, kind('hem', 'neck'))
    c.hem(d, a, depth=0.32, rows=1)
    cuffs(f, c, ops, depth=0.35, button=False)
    collar_band(f, c, coat_neck(f, ops))      # open to the neck since 2026-12-05: the stand round the back
    lapels(f, c, ops, cz - 0.4)
    # The lowest button raised clear of the hip pocket's flap (was cz - 4.6, on it).
    front_edge_buttons(f, c, ops, [cz - 0.6, cz - 1.75, cz - 2.9, cz - 4.05])
    # The jacket's pockets (Maru, 2026-12-05: in place of the plain patch pockets): a pointed flap with a snap, its
    # depth in the same share of the pocket's height as the jacket's (0.6 of 1.7).
    # Out to 2.0 (was 1.45) since the coat opened to the neck (2026-12-05): its edge at the chest moved out to ~1.0
    # and the pocket ran into the buttons.
    flap_pocket(f, c, 2.0, cz + 0.6, 0.85, 0.95, flap=0.34, mask=front_mask(f) * (x > 0),
                under_flap=False)
    # Hip pockets without the flap (Maru, 2026-12-05): the jacket's outline and shadow, a turned top edge.
    coat_pockets(f, c, ops, cz - 4.8, 1.5, 2.1, inset=0.45, flap=0, snap=False)
    sleeve_wrinkles(f, c, sl, amount=0.6)
    trunk_wrinkles(f, c, ops, amount=0.5)


@design('Duster')
def duster(f, c, ops):
    sl = Sleeves(f)
    grain(f, c, 'canvas', sleeves=sl)
    top_seams(f, c, sl, top=2)
    x, y, z = f.p.T
    cz = chest_z(f)
    sd, along = centre_line(f)
    c.seam(np.abs(sd), along, signed=sd, mask=back_mask(f, 0.6), top=1)
    back_yoke(f, c, cz + 1.0, dip=0.35)
    d, a = opening_distance(f, ops, kind('hem', 'neck'))
    c.hem(d, a, depth=0.4, rows=2)
    cuffs(f, c, ops, depth=0.55, button=True)
    collar_band(f, c, coat_neck(f, ops), depth=0.5)
    lapels(f, c, ops, cz - 0.9, width=1.0)
    coat_pockets(f, c, ops, cz - 4.9, 1.5, 2.0, inset=0.5, flap=0.5, snap=True)
    sleeve_wrinkles(f, c, sl)
    trunk_wrinkles(f, c, ops)


# -------------------------------------------------------------------------------------------- anything else (auto)
@design('auto')
def auto(f, c, ops):
    """A garment with no design of its own (another mod's): a pair of trousers if it has a waist and legs, else a top
    (set-in sleeves if it has sleeves), plain hems at every opening."""
    kinds = {o.kind for o in ops}
    if 'waist' in kinds and 'leg' in kinds:
        grain(f, c, 'twill', legs=True)
        trouser_seams(f, c)
        waistband(f, c, ops, loops=False)
        d, a = opening_distance(f, ops, kind('leg', 'hem'))
        c.hem(d, a)
        trouser_wrinkles(f, c, ops, amount=0.6)
        return
    sl = Sleeves(f) if 'sleeve' in kinds else None
    grain(f, c, 'twill' if sl is not None else 'jersey', sleeves=sl)
    top_seams(f, c, sl)
    d, a = opening_distance(f, ops, lambda o: True)
    c.hem(d, a)
    if sl is not None:
        sleeve_wrinkles(f, c, sl, amount=0.6)
    trunk_wrinkles(f, c, ops, amount=0.5)


@design('grid')
def grid(f, c, ops):
    """A check of the pattern pieces' charts: lines every half unit on each piece (tailor.py --design grid)."""
    from chart import pattern_chart
    sl = Sleeves(f)
    U, V, tp, _, _ = pattern_chart(f, sl)
    ok = np.isfinite(U)
    gu = np.where(ok, np.abs(np.mod(U + 0.25, 0.5) - 0.25), 9)
    gv = np.where(ok, np.abs(np.mod(V + 0.25, 0.5) - 0.25), 9)
    c.shade(0.6 * (line(gu, 0.03) + line(gv, 0.03)).clip(0, 1))
    c.shade(0.3 * (tp == 1) + 0.15 * (tp == 2))


# The other garments' designs (night of 2026-12-05): skirts, dresses, legwear, footwear, underwear, robes, vests...
import patterns_more  # noqa: E402,F401  (registers its designs in DESIGNS)

# Hats and helmets (2026-12-05).
import patterns_hats  # noqa: E402,F401

# Hard armour (2026-12-05): plate armour.
import patterns_armour  # noqa: E402,F401

# Headwear without UVs and flat-coloured gear (2026-12-05): painted with tailor.py --colour on unwrap_gear.py's copies.
import patterns_gear  # noqa: E402,F401
