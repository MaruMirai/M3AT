"""More of the tailor's designs (night of 2026-12-05, Maru: the tailoring on as many garments as can be done, leaving the
Duster and the LabCoat, whose shapes need changing first): skirts, dresses, legwear, footwear, gloves, underwear,
robes, vests and armour, a puffer, rompers, a corset, a cape, a sash and hide garments. Each design is a function of
the texels' frame f, the canvas c and the openings ops, as in patterns.py, in the same style (ink outlines, cast
shadows flush to the line, wrinkles as tapered slashes); patterns.py imports this module at its end, so its entries
join DESIGNS.

Charts used here beside patterns.py's:
- the trunk's arc: the angle round the spine's line (f.trunk(), 0 the front, +90 the figure's left) times a radius, so
  distances round the body are about true;
- distances from the garment's own openings with a long reach (folds counted up from a hem);
- each foot's own frame (forward from heel to toe, out, up) for shoes, socks and boots;
- each hand's frame (along the hand, across it, the back of it) for gloves.
"""
import math
import os

import numpy as np

from cloth import (rounded_rect, polygon_sd, line, smooth, bump, angle_gap, ink, crease, near_polyline, noise2, noise3, stroke,
                   INK, INK_WIDTH, BASE)
from tailor import Sleeves, Opening, front_back, centre_line, level, field_seam, grain, opening_distance
import fabric
from patterns import (design, kind, edge_at, front_mask, back_mask, neck_front_z, hem_front_z, chest_z, surf,
                      on_piece, at, turned, cast_shadow, double_line, flap_pocket, welt_pocket, collar_band, placket,
                      zip_front, cuffs, back_yoke, sleeve_wrinkles, trunk_wrinkles, trouser_wrinkles, top_seams,
                      trouser_seams, waistband, jeans, tank, yoke_panel)

R_ARC = 2.6     # the radius the trunk's angle is scaled by, for distances round it (units)


# ------------------------------------------------------------------------------------------------------ more fabrics
def waffle(u, v, p):
    """Thermal knit (long johns): a grid of small sunken squares."""
    a = 0.5 + 0.5 * np.cos(u / 0.16 * 2 * math.pi)
    b = 0.5 + 0.5 * np.cos(v / 0.16 * 2 * math.pi)
    cell = (a * b) ** 0.6
    return 1 - 0.09 * cell + 0.03 * (noise2(u, v, 0.4, 0.4, 21) - 0.5)


def sheer(u, v, p):
    """A fine knit (tights, stockings): barely any texture, a soft mottle where the knit stretches."""
    return 1 - 0.02 * (0.5 + 0.5 * np.cos(v / 0.06 * 2 * math.pi)) + 0.03 * (noise2(u, v, 0.6, 0.3, 22) - 0.5)


def satin(u, v, p):
    """Satin: smooth, long soft sheen streaks along the warp."""
    streak = noise2(u, v, 2.2, 0.18, 23) - 0.5
    return 1 + 0.08 * streak


def hide(u, v, p):
    """A tanned hide: leather's grain with broad blotches and darker scars."""
    blotch = noise3(p, 0.9) - 0.5
    fine = noise3(p, 0.05) - 0.5
    scar = np.clip(noise3(p * np.array([1, 1, 4.0]), 0.35) - 0.78, 0, 1) / 0.22
    return 1 + 0.10 * blotch + 0.05 * fine - 0.12 * scar


def nylon(u, v, p):
    """A puffer's ripstop nylon: a faint square grid of thicker threads and a sheen."""
    grid = np.maximum(line(np.abs(np.mod(u + 0.12, 0.24) - 0.12), 0.012), line(np.abs(np.mod(v + 0.12, 0.24) - 0.12), 0.012))
    return 1 - 0.035 * grid + 0.05 * (noise2(u, v, 1.4, 1.4, 24) - 0.5)


def damask(u, v, p):
    """Damask (a royal robe's): a woven repeat of lozenges and small flowers, tone on tone."""
    pu, pv = 0.9, 1.2
    a = np.mod(u, pu) / pu - 0.5
    b = np.mod(v, pv) / pv - 0.5
    lozenge = np.abs(np.abs(a) + np.abs(b) - 0.36) < 0.035
    flower = np.hypot(a, b) < 0.09
    a2 = np.mod(u + pu / 2, pu) / pu - 0.5
    b2 = np.mod(v + pv / 2, pv) / pv - 0.5
    flower2 = np.hypot(a2, b2) < 0.06
    return 1 - 0.07 * (lozenge | flower | flower2) + 0.025 * (noise2(u, v, 0.8, 0.3, 25) - 0.5)


fabric.FABRICS.update(waffle=waffle, sheer=sheer, satin=satin, hide=hide, nylon=nylon, damask=damask)


# ----------------------------------------------------------------------------------------------------------- helpers
def by_place(ops):
    """The openings with their kinds made sure by where they are: an opening off the middle at the shoulders (a
    vest's, a dress's or a bra's armhole, named 'edge' or after the neck loop) is an armhole; the highest one in the
    middle above the shoulders' height is the neck."""
    out = []
    for o in ops:
        c = o.centre
        k = o.kind
        if k in ('edge', 'neck', 'top') and abs(c[0]) > 1.3 and 15.5 < c[2] < 20.0:
            k = 'armhole'
        out.append(Opening(o.pts, o.name, k))
    return out


def arc(f):
    """The trunk's arc chart: (u round the body from the front middle, + to the figure's left; z; the angle)."""
    z, phi, r = f.trunk()
    return np.radians(phi) * R_ARC, z, phi


def cover(c, where, tone=0.95):
    """Lay a piece over what is drawn beneath (a belt over a band's lines): its own plain tone there, the fabric's
    grain kept by keeping a fifth of what was there."""
    c.g = np.where(where, BASE * tone * 0.8 + c.g * 0.2, c.g)


def bound_edge(c, d, a, width=0.17, stitch=True, mask=None, tone=0.07):
    """A bound edge (bias binding round an armhole, a neck): the band a touch darker, its inner edge inked thinly,
    stitched along its middle."""
    m = np.ones(len(d)) if mask is None else mask
    c.shade(m * (1 - 0.80) * smooth(1 - d / 0.05))
    c.shade(m * tone * (d < width))
    ink(c, d - width, m * (d < width + 0.3), width=0.012, tone=0.45)
    if stitch:
        c.stitches(d, a, width * 0.55, mask=m)


def loop_height(f, name):
    """A loop of the rig's library (a ring round the trunk) as its height at each texel's angle round the trunk."""
    L = f.rig.loops[name]
    dy = L[:, 1] - f.centre_y(L[:, 2])
    ph = np.degrees(np.arctan2(L[:, 0], -dy))
    o = np.argsort(ph)
    ph, zz = ph[o], L[o, 2]
    ph = np.concatenate([ph - 360, ph, ph + 360])
    zz = np.concatenate([zz, zz, zz])
    _, phi, _ = f.trunk()
    return np.interp(phi, ph, zz)


def ring_seam(c, f, z_line, top=1, mask=None, below=True):
    """A seam round the trunk at height z_line (per texel), its allowance and stitching to one side (below: the
    skirt's side, as a waist seam is pressed down)."""
    u, z, _ = arc(f)
    sd = z - z_line
    c.seam(np.abs(sd), u, signed=-sd if below else sd, top=top, mask=mask)
    return sd


def angle_seam(c, f, phi0, top=1, mask=None):
    """A seam running down the trunk at an angle round it (a skirt's gore, a centre back): distance round to it."""
    _, phi, r = f.trunk()
    sd = np.radians(angle_gap(phi, phi0)) * np.maximum(r, 0.5)
    c.seam(np.abs(sd), f.p[:, 2], signed=sd, top=top, mask=mask)
    return sd


def flare_folds(c, f, d_hem, length, n=12, amount=1.0, seed=5, start=0.0):
    """Folds falling to a hem (a skirt's flare, a robe's): soft valleys round the body, deepening toward the hem, a
    lit ridge beside each, and an inked slash rising from the hem in most. d_hem: the distance up from the hem."""
    _, phi, r = f.trunk()
    t = np.clip(1 - (d_hem - start) / max(length, 0.1), 0, 1)
    t = np.where(np.isfinite(d_hem), t, 0.0)
    rng = np.random.default_rng(seed)
    dd = np.where(np.isfinite(d_hem), d_hem, 99.0)
    for k in range(n):
        p0 = -180 + (k + 0.5) * 360.0 / n + rng.uniform(-7, 7)
        dphi = angle_gap(phi, p0)
        w = 3.0 + 7.0 * t
        c.shade(amount * 0.10 * t ** 1.3 * np.exp(-(dphi / w) ** 2))
        c.light(amount * 0.06 * t ** 1.3 * np.exp(-((dphi - 1.7 * w) / w) ** 2))
        if rng.random() < 0.8:
            U = np.radians(dphi) * R_ARC
            ln = length * rng.uniform(0.28, 0.5)
            crease(c, U, -dd, (0.0, -0.1), (rng.uniform(-0.12, 0.12), -ln), bend=rng.uniform(-0.07, 0.07),
                   dark=0.38 * amount, mask=(np.abs(dphi) < 40) * 1.0)


def gathers(c, f, z_line, depth=0.9, n=26, amount=1.0, seed=8, mask=None):
    """Gathers below a waist seam: short creases fanning down from it all round."""
    _, phi, r = f.trunk()
    z = f.p[:, 2]
    rng = np.random.default_rng(seed)
    m0 = 1.0 if mask is None else mask
    below = z_line - z
    for k in range(n):
        p0 = -180 + (k + 0.5) * 360.0 / n + rng.uniform(-4, 4)
        dphi = angle_gap(phi, p0)
        U = np.radians(dphi) * R_ARC
        ln = depth * rng.uniform(0.6, 1.1)
        crease(c, U, -below, (0.0, -0.06), (rng.uniform(-0.1, 0.1), -ln), bend=rng.uniform(-0.05, 0.05),
               width=0.025, dark=0.30 * amount, soft=0.07, mask=m0 * (np.abs(dphi) < 25))


def princess_seams(c, f, z_waist, front=True, back=True, top=1, mask=None):
    """Unused since 2026-12-06 (Maru had them taken off the dresses and leotard). Princess seams over the bust from the armhole's front down to the waist, and straight back darts from the
    shoulder blades to the waist, shaping a fitted bodice."""
    x, y, z = f.p.T
    zs = np.array([z_waist - 0.3, z_waist + 0.6, 16.6, 17.4, 18.1, 18.4])
    m0 = np.ones(len(x)) if mask is None else mask
    for which, xs, msk in (('front', np.array([1.12, 1.15, 1.35, 1.6, 2.0, 2.3]), front_mask(f, 0.5)),
                           ('back', np.array([1.15, 1.18, 1.3, 1.4, 1.5, 1.55]), back_mask(f, 0.5))):
        if (which == 'front' and not front) or (which == 'back' and not back):
            continue
        g = np.interp(z, zs, xs)
        dg = np.gradient(xs, zs)
        dgz = np.interp(z, zs, dg)
        for sx in (1, -1):
            val = x * sx - g
            sd, along = field_seam(f, val, np.stack([np.full(len(x), sx), np.zeros(len(x)), -dgz], 1))
            top_z = 17.95 if which == 'front' else 17.6
            m = m0 * msk * (x * sx > 0.3) * smooth((top_z - z) / 0.25 + 0.5) * smooth((z - (z_waist - 0.1)) / 0.1)
            c.seam(np.abs(sd), along, signed=-sd * sx, top=top, mask=m)


def back_zip(c, f, top_z, low_z):
    """A concealed zip down the centre back: a seam with a small pull at its top."""
    x, y, z = f.p.T
    bk = back_mask(f, 0.4)
    sd, along = centre_line(f)
    span = bk * smooth((top_z - z) / 0.05 + 0.5) * smooth((z - low_z) / 0.1)
    c.seam(np.abs(sd), along, signed=sd, mask=span, top=0)
    ink(c, x, span, width=0.012, tone=0.4)
    pull = rounded_rect(x, z, -0.06, 0.06, top_z - 0.42, top_z - 0.12, 0.04)
    m = bk * (np.abs(x) < 0.3) * (np.abs(z - top_z) < 0.8)
    c.g = np.where((pull < 0) & (m > 0.5), c.g * 0.45, c.g)
    c.metal(m * smooth(-pull / 0.01 + 0.5))
    ink(c, pull, m, width=0.014)


def hem_distance(f, ops, test, reach=12.0):
    d, a = opening_distance(f, ops, test, reach=reach)
    return d, a


# ------------------------------------------------------------------------------------------------------------ skirts
def skirt_body(f, c, ops, waist_d, hem_d, hem_a, length, gores=True, folds=1.0, seed=5):
    """A skirt below its waist (a skirt's band or a dress's waist seam): gores (side seams and panel seams at 40 and
    140 degrees round), a twin-stitched hem and flare folds falling to it."""
    m = (waist_d > 0.05).astype(float)
    if gores:
        sd, along = front_back(f)
        c.seam(np.abs(sd), along, signed=-sd, mask=m, top=0)
        for p0 in (40, -40, 140, -140):
            angle_seam(c, f, p0, top=1, mask=m * 0.9)
    c.hem(hem_d, hem_a, depth=0.42, rows=2)
    flare_folds(c, f, hem_d, length, amount=folds, seed=seed)


@design('SkirtMini', 'Skirt', 'SkirtMedium', 'SkirtMidi', 'SkirtLong')
def skirt(f, c, ops):
    """A six-gore A-line skirt: a waistband with a button at the back, a zip in the left side seam, panel seams
    topstitched, a twin-stitched hem and folds falling to it."""
    grain(f, c, 'twill')
    x, y, z = f.p.T
    tops = [o for o in ops if o.kind != 'hem']
    waist = max(tops, key=lambda o: o.centre[2]) if tops else None
    hem = [o for o in ops if o.kind == 'hem']
    w_d, w_a = opening_distance(f, [waist] if waist else [], lambda o: True, reach=3.0)
    h_d, h_a = hem_distance(f, hem, lambda o: True)
    length = (waist.centre[2] - hem[0].centre[2]) if (waist and hem) else 4.0
    band = 0.42
    skirt_body(f, c, ops, w_d - band, h_d, h_a, length, folds=1.0)
    # The waistband.
    c.shade(0.04 * (w_d < band))
    c.seam(np.abs(w_d - band), w_a, signed=w_d - band, top=0)
    ink(c, w_d - band, (w_d < band + 0.3).astype(float), tone=0.5)
    c.stitches(w_d, w_a, band - 0.1)
    c.stitches(w_d, w_a, 0.09)
    c.shade(0.2 * smooth(1 - w_d / 0.05))
    # A button on the band's tab at the back, a zip in the left side seam.
    bz = waist.pts[:, 2].max() - band / 2 if waist else 14.8
    bk = back_mask(f, 0.3)
    c.button(x - 0.15, z - (bz - 0.03), radius=0.11, mask=bk * (np.abs(x) < 0.6), holes=4)
    ink(c, np.hypot(x - 0.15, z - (bz - 0.03)) - 0.11, bk * (np.abs(x) < 0.6), width=0.012)
    ink(c, x + 0.05, bk * (np.abs(z - bz) < band / 2) * (np.abs(x) < 0.3), width=0.014)      # the band's lapped end
    _, phi, r = f.trunk()
    side = np.radians(angle_gap(phi, 90.0)) * np.maximum(r, 0.5)
    zip_len = 1.6
    on = (np.abs(side) < 0.4) * (w_d > band) * (w_d < band + zip_len)
    ink(c, side + 0.09, on, width=0.010, tone=0.45)
    c.stitches(side + 0.09, z, 0.12, mask=on)
    c.stitches(side + 0.09, z, 0.0, mask=on * (np.abs(w_d - band - zip_len) < 0.08), dash=0.08)


# ------------------------------------------------------------------------------------------------------------ dresses
def dress(f, c, ops, sleeved):
    """A dress joined at the waist (the skirt masters' waist ring, skirt_waist): a plain bodice (no princess seams
    or back darts, Maru, 2026-12-06), a faced V neck, set-in short sleeves with hems (or bound armholes), a concealed zip down the
    centre back, the skirt gathered into the waist seam, its gores, hem and folds."""
    ops = by_place(ops)
    x, y, z = f.p.T
    sl = Sleeves(f) if sleeved else None
    grain(f, c, 'poplin', sleeves=sl)
    zw = loop_height(f, 'skirt_waist')
    above = (z > zw).astype(float)
    # Side and shoulder seams over the bodice; the skirt's own below.
    sd, along = front_back(f)
    trunk = np.ones(len(x)) if sl is None else (~sl.on).astype(float)
    c.seam(np.abs(sd), along, signed=-sd, mask=trunk * above)
    if sl is not None:
        sd2 = np.where(np.isfinite(sl.sd), sl.sd, 99)
        c.seam(np.abs(sd2), sl.along, signed=-sd2, mask=(np.abs(x) > 1.5).astype(float))
        d, t = sl.underarm()
        c.seam(np.abs(d), t, signed=d, mask=sl.on.astype(float))
    ring_seam(c, f, zw, top=1)
    gathers(c, f, zw, mask=(z < zw).astype(float), amount=0.8)
    hem = [o for o in ops if o.kind == 'hem']
    h_d, h_a = hem_distance(f, hem, lambda o: True)
    length = float(np.median(zw)) - (hem[0].centre[2] if hem else 10.0)
    skirt_body(f, c, ops, np.where(z < zw, zw - z, -1.0), h_d, h_a, length, gores=False, folds=0.9)
    sdb, alb = front_back(f)
    c.seam(np.abs(sdb), alb, signed=-sdb, mask=(z < zw).astype(float))
    # The neck faced and stitched, the armholes bound or the sleeves hemmed.
    d, a = opening_distance(f, ops, kind('neck'))
    c.hem(d, a, depth=0.24, rows=1)
    if sleeved:
        d, a = opening_distance(f, ops, kind('sleeve'))
        c.hem(d, a, depth=0.3, rows=1)
        sleeve_wrinkles(f, c, sl, long=False, amount=0.5)
    else:
        d, a = opening_distance(f, ops, kind('armhole'))
        bound_edge(c, d, a)
    nk = [o for o in ops if o.kind == 'neck']
    top_back = edge_at(nk[0], 'back')[2] - 0.1 if nk else 19.6
    back_zip(c, f, top_back, float(np.median(zw)) - 1.8)


@design('DressMini', 'DressShort', 'Dress', 'DressMidi', 'DressLong')
def dress_sleeved(f, c, ops):
    dress(f, c, ops, True)


@design('SleevelessDressMini', 'SleevelessDressShort', 'SleevelessDress', 'SleevelessDressMidi',
        'SleevelessDressLong')
def dress_sleeveless(f, c, ops):
    dress(f, c, ops, False)


# ---------------------------------------------------------------------------------------------------- feet and hands
def foot_frame(f):
    """Each texel in its own foot's frame: F forward from the ankle (the foot bone's head) toward the toe, level; L
    out from the foot's middle line (+ the outer side); the height z as it is. Also the foot's length to the toe tip."""
    x, y, z = f.p.T
    F, L = np.zeros(len(x)), np.zeros(len(x))
    tip = 0.0
    for s, sx in (('L', 1.0), ('R', -1.0)):
        a = f.rig.head('foot.' + s)
        t = f.rig.tail('toe.' + s)
        fw = t - a
        fw[2] = 0
        fw /= np.linalg.norm(fw)
        out = np.array([fw[1], -fw[0], 0.0])
        if out[0] * sx < 0:
            out = -out
        on = f.side == sx
        q = f.p[on] - a
        F[on] = q @ fw
        L[on] = q @ out
        tip = float((t - a) @ fw)
    return F, L, tip


def surface_path(f, F, L, sx, foot_pts, leg_z=None):
    """A line along the top of one foot (and up the front of the leg, for a boot): for each forward place in
    foot_pts the highest texel near the foot's middle line; for each height in leg_z the front-most texel near the
    leg's middle. Returns the 3D points, from the toe end up."""
    x, y, z = f.p.T
    on = f.side == sx
    P = []
    for F0 in foot_pts:
        m = on & (np.abs(F - F0) < 0.06) & (np.abs(L) < 0.12)
        if m.any():
            k = np.nonzero(m)[0][np.argmax(z[m])]
            P.append(f.p[k])
    if leg_z is not None:
        for z0 in leg_z:
            m = on & (np.abs(z - z0) < 0.05) & (f.facing_front() > 0) & (np.abs(L) < 0.15)
            if not m.any():
                continue
            k = np.nonzero(m)[0][np.argmin(y[m])]
            P.append(f.p[k])
    return np.array(P)


def lacing(c, f, P, sx, half=0.3, step=0.36, eyelet=0.06, mask=None, hooks_from=None):
    """Laces criss-crossing up a line on the garment (P, 3D, from its low end up): eyelets either side, half out
    from it, every step along it, laces crossed between them, the tongue's edges inked under them."""
    x = f.p[:, 0]
    on = (f.side == sx).astype(float) * (1.0 if mask is None else mask)
    d, along = near_polyline(f.p, f.n, P, 0.9)
    # Which side of the line: out from the foot (or the leg) or in.
    seg = np.clip(np.searchsorted(np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]),
                                  np.where(np.isfinite(along), along, 0)) - 1, 0, len(P) - 2)
    dirn = P[seg + 1] - P[seg]
    side_way = np.cross(dirn, f.n)
    side_way /= np.maximum(np.linalg.norm(side_way, axis=1, keepdims=True), 1e-9)
    sgn = np.sign(((f.p - P[seg]) * side_way).sum(1))
    u = np.where(np.isfinite(d), d * sgn, 9.0)          # across, signed
    v = np.where(np.isfinite(d), along, -9.0)           # along, from the low end
    total = float(np.sum(np.linalg.norm(np.diff(P, axis=0), axis=1)))
    span = on * (v > 0.1) * (v < total - 0.05)
    # The opening: the two facings' inner edges, the tongue beneath darker.
    c.shade(span * 0.18 * (np.abs(u) < half - 0.1))
    ink(c, np.abs(u) - (half - 0.1), span * (np.abs(u) < half + 0.4), width=0.016)
    c.stitches(np.abs(u), v, half + 0.12, mask=span * (np.abs(u) < half + 0.4))
    n = int((total - 0.3) / step)
    holes = []
    for k in range(n):
        v0 = 0.25 + k * step
        holes.append(v0)
        for e in (-1, 1):
            r = np.hypot(u - e * half, v - v0)
            m = span * (r < 0.3)
            c.g = np.where((r < eyelet) & (m > 0.5), c.g * 0.35, c.g)
            c.metal(m * smooth((eyelet + 0.025 - r) / 0.01))
            ink(c, r - eyelet - 0.025, m, width=0.012, tone=0.35)
    # The laces: from each eyelet to the opposite one a step up, both ways, the upper strand drawn last.
    for k in range(len(holes) - 1):
        for e in (-1, 1):
            p0 = np.array([e * half, holes[k]])
            p1 = np.array([-e * half, holes[k + 1]])
            dv = p1 - p0
            L2 = dv @ dv
            t = np.clip(((u - p0[0]) * dv[0] + (v - p0[1]) * dv[1]) / L2, 0, 1)
            dist = np.hypot(u - p0[0] - t * dv[0], v - p0[1] - t * dv[1])
            m = span * (np.abs(u) < half + 0.1)
            c.g = np.where((dist < 0.05) & (m > 0.5), c.g * 0.0 + BASE * 0.95, c.g)
            ink(c, dist - 0.05, m, width=0.012, tone=0.3)
    return u, v


def sole(c, f, z0, top=0.32, welt=True, dark=0.5):
    """A shoe's sole: the band up to top above the lowest point dark (the rubber), its top edge inked, the welt
    stitched just above it, a tread's grooves round its edge."""
    z = f.p[:, 2]
    zz = z - z0
    s = smooth((top - zz) / 0.02 + 0.5)
    c.mul(1 - (1 - dark) * s)
    ink(c, zz - top, (np.abs(zz - top) < 0.2).astype(float))
    if welt:
        c.stitches(zz - top, f.p[:, 0] + f.p[:, 1], 0.09, mask=(zz > top).astype(float))
    ink(c, zz - top * 0.45, s * 0.6, width=0.010, tone=0.5)


def toe_and_heel(c, f, F, L, tip, z0, cap=True, counter=True, kind='seam', mask=None):
    """A toe cap's seam curving across the front of the foot, and a heel counter's seam round the back: as sewn
    seams (kind 'seam', shoes) or as the reinforced knit's edge, the patch a touch darker (kind 'knit', socks)."""
    m0 = 1.0 if mask is None else mask
    z = f.p[:, 2] - z0
    if cap:
        fc = tip * 0.66 + 0.35 * (L / 0.9) ** 2
        sd = F - fc
        if kind == 'seam':
            c.seam(np.abs(sd), L + z, signed=sd, top=1, mask=m0 * np.ones(len(F)))
        else:
            c.shade(m0 * 0.10 * smooth(sd / 0.05 + 0.5))
            ink(c, sd, m0 * 1.0, width=0.012, tone=0.5)
    if counter:
        hz = 1.05 - 0.75 * np.clip((F + 0.6) / 1.6, 0, 1) ** 1.5
        sd = z - hz
        back = (F < 1.1).astype(float)
        if kind == 'seam':
            c.seam(np.abs(sd), F, signed=-sd, top=1, mask=m0 * back)
        else:
            c.shade(m0 * back * 0.10 * smooth(-sd / 0.05 + 0.5))
            ink(c, sd, m0 * back, width=0.012, tone=0.5)


def leg_back_seam(c, f, from_z, to_z, ink_line=True):
    """A seam up the back of each leg (a stocking's): along the leg chain at the back."""
    t, phi, r = f.leg()
    d = np.radians(angle_gap(phi, 180.0)) * np.maximum(r, 0.3)
    z = f.p[:, 2]
    m = smooth((z - from_z) / 0.1) * smooth((to_z - z) / 0.1)
    if ink_line:
        ink(c, d, m, width=0.018, tone=0.35)
    else:
        c.seam(np.abs(d), t, signed=d, mask=m)


@design('Socks')
def socks(f, c, ops):
    grain(f, c, 'jersey', legs=True)
    F, L, tip = foot_frame(f)
    z0 = f.p[:, 2].min()
    d, a = opening_distance(f, ops, kind('leg'))
    c.rib_band(d, a, 0.7, ribs_per_unit=3.2)
    toe_and_heel(c, f, F, L, tip, z0, kind='knit')
    # The toe's closing seam across the tip.
    ink(c, F - (tip + 0.15) + 0.05 * (L / 0.5) ** 2, (np.abs(L) < 0.7) * 1.0, width=0.012, tone=0.5)


@design('Stockings')
def stockings(f, c, ops):
    """Seamed stockings: a lace top band (scallops and a row of eyelets), a back seam up from a Cuban heel, a
    reinforced toe."""
    grain(f, c, 'sheer', legs=True)
    F, L, tip = foot_frame(f)
    z = f.p[:, 2]
    z0 = z.min()
    d, a = opening_distance(f, ops, kind('leg'))
    band = 0.75
    c.shade(0.10 * (d < band))
    # The lace: scallops along the band's lower edge, a row of open eyelets, a floral repeat.
    sc = band - 0.12 * np.abs(np.sin(a / 0.25 * math.pi))
    ink(c, d - sc, (d < band + 0.3).astype(float), width=0.014, tone=0.4)
    ph = np.mod(a, 0.25) - 0.125
    eye = np.hypot(ph, d - band * 0.55)
    c.light(0.5 * (eye < 0.045) * (d < band))
    ink(c, eye - 0.05, (d < band).astype(float), width=0.008, tone=0.45)
    petals = np.abs(np.hypot(ph, d - band * 0.22) - 0.06) < 0.012
    c.shade(0.3 * petals * (d < band))
    ink(c, d - 0.05, (d < 0.3).astype(float), width=0.01, tone=0.5)
    # The Cuban heel and the back seam up from it.
    hz = z - z0
    heel = np.maximum(F + 0.15, hz - (1.35 - 0.6 * np.abs(L) / 0.7))
    t, phi, r = f.leg()
    db = np.radians(angle_gap(phi, 180.0)) * np.maximum(r, 0.3)
    cuban = np.maximum(np.abs(db) - 0.28 * np.clip((1.9 - hz) / 0.5, 0, 1), hz - 1.9)
    shape = np.minimum(heel, np.where(hz > 1.0, cuban, 9))
    c.shade(0.22 * smooth(-shape / 0.03 + 0.5))
    ink(c, shape, (np.abs(shape) < 0.1) * 1.0, width=0.012, tone=0.45)
    top_z = float(np.median([o.centre[2] for o in ops])) - band
    leg_back_seam(c, f, z0 + 1.85, top_z)
    toe_and_heel(c, f, F, L, tip, z0, counter=False, kind='knit')


@design('Tights')
def tights(f, c, ops):
    """Tights: an elastic waistband, the panty part a touch denser with its edge across the top of the thighs, a
    centre seam front and back, a reinforced toe and heel."""
    grain(f, c, 'sheer', legs=True)
    x, y, z = f.p.T
    F, L, tip = foot_frame(f)
    z0 = z.min()
    d, a = opening_distance(f, ops, kind('waist'))
    c.rib_band(d, a, 0.5, ribs_per_unit=3.0)
    t, phi, r = f.leg()
    thigh_top = f.rig.head('thigh.L')[2] - 1.5
    edge = z - (thigh_top + 0.5 * np.cos(np.radians(phi)) ** 2 * 0)
    pant = z - (thigh_top - 0.25 * np.cos(np.radians(phi + 90)))
    c.shade(0.07 * smooth(pant / 0.05 + 0.5))
    ink(c, pant, (np.abs(pant) < 0.15) * 1.0, width=0.010, tone=0.55)
    sd, along = centre_line(f)
    c.seam(np.abs(sd), along, signed=sd, mask=(z > thigh_top - 1.2).astype(float) * (d > 0.5))
    toe_and_heel(c, f, F, L, tip, z0, kind='knit', mask=(z < 2.2).astype(float))


def shoe(f, c, ops, boot):
    """Leather shoes or boots: a dark sole with a stitched welt, a toe cap and a heel counter sewn on, laces up the
    instep (and the front of the leg, for boots), a padded collar round the top, a pull tab at the back of a boot."""
    grain(f, c, 'leather')
    x, y, z = f.p.T
    F, L, tip = foot_frame(f)
    z0 = z.min()
    up = (z - z0 > 0.4).astype(float)
    toe_and_heel(c, f, F, L, tip, z0, mask=up)
    d, a = opening_distance(f, ops, kind('leg', 'hem'))
    c.shade(0.12 * (d < 0.28))
    ink(c, d - 0.28, (d < 0.6).astype(float))
    c.stitches(d, a, 0.4)
    for s, sx in (('L', 1.0), ('R', -1.0)):
        top = max((o.pts[:, 2].min() for o in ops if np.sign(o.centre[0]) == sx), default=z.max())
        # Up the shoe's front face (the chibi's foot is short and steep: its top is hidden under the leg).
        P = surface_path(f, F, L, sx, [], np.linspace(z0 + (0.75 if boot else 0.6), top - 0.3, 8))
        if len(P) > 2:
            lacing(c, f, P, sx, half=0.26 if not boot else 0.3, step=0.34 if not boot else 0.4, mask=up)
        if boot:
            # A pull tab at the back of the collar.
            t, phi, r = f.leg()
            db = np.radians(angle_gap(phi, 180.0)) * np.maximum(r, 0.3)
            tab = rounded_rect(db, z, -0.13, 0.13, top - 0.45, top + 0.1, 0.05)
            m = (f.side == sx) * (np.abs(db) < 0.5) * (z > top - 0.9)
            c.light(m * 0.15 * (tab < 0))
            ink(c, tab, m * 1.0, width=0.016)
            c.stitches(-tab, z, 0.06, mask=m * 1.0)
    sole(c, f, z0, top=0.3 if not boot else 0.36)


@design('Shoes')
def shoes(f, c, ops):
    shoe(f, c, ops, False)


@design('Boots')
def boots(f, c, ops):
    shoe(f, c, ops, True)


@design('Sandals')
def sandals(f, c, ops):
    """Leather sandals: a stitched edge along each side, a dark sole."""
    grain(f, c, 'leather')
    z = f.p[:, 2]
    z0 = z.min()
    d, a = opening_distance(f, ops, lambda o: True)
    c.shade(0.12 * smooth(1 - d / 0.05))
    c.stitches(d, a, 0.13)
    ink(c, d - 0.24, (d < 0.5) * (z - z0 > 0.4) * 1.0, width=0.01, tone=0.5)
    sole(c, f, z0, top=0.28, welt=False)


def hand_frame(f):
    """Each texel in its own hand's frame: A along the hand from the wrist, T across it toward the thumb, B out of
    its back (+) or palm (-); and the knuckles' and the finger tips' places along it."""
    n = len(f.p)
    A, T, B = np.zeros(n), np.zeros(n), np.zeros(n)
    knuckle = tipA = 0.0
    for s, sx in (('L', 1.0), ('R', -1.0)):
        w = f.rig.head('hand.' + s)
        tip = f.rig.tail('hand.' + s + '.002') if ('hand.' + s + '.002') in f.rig.index else f.rig.tail('hand.' + s)
        ax = tip - w
        ax /= np.linalg.norm(ax)
        th = f.rig.head('thumb.' + s) - w
        th = th - ax * (th @ ax)
        th /= np.linalg.norm(th)
        bk = np.cross(ax, th)
        if bk[2] < 0:
            bk = -bk
        on = f.side == sx
        q = f.p[on] - w
        A[on], T[on], B[on] = q @ ax, q @ th, q @ bk
        knuckle = float((f.rig.head('hand.' + s + '.001') - w) @ ax) if ('hand.' + s + '.001') in f.rig.index else 1.0
        tipA = float((tip - w) @ ax)
    return A, T, B, knuckle, tipA


@design('Gloves')
def gloves(f, c, ops):
    """Leather gloves: a cuff band with a snap strap, three lines of points stitching down the back, the fingers
    parted by inked seams from the knuckles to the tips, a seam round the thumb."""
    grain(f, c, 'leather')
    A, T, B, knuckle, tipA = hand_frame(f)
    d, a = opening_distance(f, ops, kind('cuff', 'sleeve', 'leg', 'hem', 'edge'))
    c.shade(0.10 * (d < 0.3))
    ink(c, d - 0.3, (d < 0.6) * 1.0, width=0.016)
    c.stitches(d, a, 0.12)
    back = smooth(B / 0.08 + 0.5)
    # Across the hand: its width at the knuckles, from the texels there.
    near = (np.abs(A - knuckle) < 0.08) & (np.abs(B) < 0.6)
    if near.any():
        lo, hi = np.percentile(T[near], [3, 97])
    else:
        lo, hi = -0.4, 0.4
    mid = (lo + hi) / 2
    # Points: three stitched lines down the back from the knuckles toward the wrist.
    for k in (-1, 0, 1):
        tk = mid + k * (hi - lo) * 0.2
        m = back * (A > 0.45) * (A < knuckle - 0.1)
        c.stitches(T - tk, A, 0.0, mask=m, dash=0.08)
        c.stitches(T - tk, A, 0.06, mask=m, dash=0.08)
    # The fingers: seams parting them from the knuckles to the tips, front and back.
    for k in (1, 2, 3):
        tk = lo + (hi - lo) * (0.08 + 0.84 * k / 4)
        m = (A > knuckle - 0.05) * smooth((tipA + 0.2 - A) / 0.1)
        ink(c, T - tk, m * 1.0, width=0.016, tone=0.25)
        c.shade(m * 0.12 * bump(T - tk, 0.07))
    # The thumb's seam: round the thumb's root.
    for s, sx in (('L', 1.0), ('R', -1.0)):
        h0 = f.rig.head('thumb.' + s)
        rr = np.linalg.norm(f.p - h0, axis=1)
        m = (f.side == sx) * 1.0
        c.seam(np.abs(rr - 0.32), A, signed=rr - 0.32, top=1, mask=m * (rr < 0.7))
    # A snap strap across the back of the cuff.
    sd = rounded_rect(T - mid, A - 0.3, -0.35, 0.35, -0.12, 0.12, 0.06)
    m = back * (np.abs(A - 0.3) < 0.4)
    cast_shadow(c, sd, m, 0.05, 0.15)
    double_line(c, sd, m, inner=0.05)
    c.button(T - mid - 0.22, A - 0.3, radius=0.07, mask=m, holes=0)


# --------------------------------------------------------------------------------------------------------- underwear
@design('Bra')
def bra(f, c, ops):
    """A soft bra: an elastic underband, bound edges, a seam up each cup, a centre gore with a small bow."""
    ops = by_place(ops)
    grain(f, c, 'jersey')
    x, y, z = f.p.T
    d, a = opening_distance(f, ops, kind('hem'))
    c.rib_band(d, a, 0.42, ribs_per_unit=3.2)
    d, a = opening_distance(f, ops, kind('neck', 'armhole'))
    bound_edge(c, d, a, width=0.14)
    fr = front_mask(f, 0.3)
    hd, _ = opening_distance(f, ops, kind('hem'))
    for sx in (1, -1):
        sd, along = field_seam(f, x * sx - 1.15 - 0.15 * (z - 17.0), np.array([sx, 0, -0.15]))
        c.seam(np.abs(sd), along, signed=sd * sx, top=1, mask=fr * (hd > 0.42) * (x * sx > 0.4))
    # The bow at the gore's top: two loops and a knot.
    nk = [o for o in ops if o.kind == 'neck']
    gz = edge_at(nk[0], 'front')[2] - 0.12 if nk else 18.0
    for sx in (1, -1):
        loop = np.hypot((x - sx * 0.13) / 1.6, z - gz) - 0.07
        ink(c, loop, fr * (np.abs(z - gz) < 0.3), width=0.014, tone=0.3)
    c.button(x, z - gz, radius=0.05, mask=fr * (np.abs(z - gz) < 0.3), holes=0)


@design('Chestwrap')
def chestwrap(f, c, ops):
    """A cloth wrapped round the chest: strips spiralling round it, each lapping the one below, a tucked end."""
    grain(f, c, 'canvas')
    u, z, phi = arc(f)
    s = z + 0.16 * u
    ph = np.mod(s, 0.62)
    c.shade(0.14 * smooth((0.12 - ph) / 0.12))
    ink(c, ph - 0.0, None, width=0.014, tone=0.4)
    ink(c, 0.62 - ph, None, width=0.014, tone=0.4)
    d, a = opening_distance(f, ops, lambda o: True)
    c.shade(0.2 * smooth(1 - d / 0.05))
    # The tucked end at the front left: a slanted edge with a shadow under it.
    x = f.p[:, 0]
    end = (x - 1.1) - 0.5 * (z - 16.8)
    m = front_mask(f, 0.3) * (np.abs(x - 1.1) < 0.8)
    cast_shadow(c, -end, m, 0.07, 0.2)
    ink(c, end, m)


@design('Leotard')
def leotard(f, c, ops):
    """A leotard: bound neck, armholes and leg openings, side seams (no princess seams, Maru, 2026-12-06), a crotch
    seam."""
    ops = by_place(ops)
    grain(f, c, 'jersey')
    x, y, z = f.p.T
    sd, along = front_back(f)
    c.seam(np.abs(sd), along, signed=-sd)
    d, a = opening_distance(f, ops, kind('neck', 'armhole', 'leg'))
    bound_edge(c, d, a, width=0.15)
    trunk_wrinkles(f, c, ops, amount=0.35)


@design('Corset')
def corset(f, c, ops):
    """A corset: boning channels round it (pairs of stitched lines), a front busk with its studs, lacing up the
    centre back through grommets, bound top and bottom edges, a waist tape's stitching."""
    grain(f, c, 'satin')
    x, y, z = f.p.T
    _, phi, r = f.trunk()
    d, a = opening_distance(f, ops, lambda o: True)
    bound_edge(c, d, a, width=0.2, tone=0.10)
    for p0 in (25, 55, 88, 120, 150):
        for sx in (1, -1):
            sd = np.radians(angle_gap(phi, sx * p0)) * np.maximum(r, 0.5)
            m = (d > 0.2) * (np.abs(sd) < 0.4)
            c.stitches(np.abs(sd), z, 0.07, mask=m * 1.0, dash=0.12)
            c.shade(m * 0.08 * (np.abs(sd) < 0.07))
            c.shade(m * 0.06 * bump(np.abs(sd) - 0.14, 0.05))
    # The busk: two lapped edges down the front with studs.
    fr = front_mask(f, 0.3)
    ink(c, x, fr * (d > 0.2), width=0.018)
    c.stitches(np.abs(x), z, 0.14, mask=fr * (d > 0.2), dash=0.12)
    lo, hi = z[fr > 0.5].min() if (fr > 0.5).any() else 13.8, 17.6
    for k in range(5):
        bz = lo + 0.55 + k * 0.62
        c.button(x - 0.06, z - bz, radius=0.06, mask=fr, holes=0)
    # The waist tape: a stitched line round at the waist.
    zw = f.rig.head('spine.002')[2] - 0.2
    c.stitches(z - zw, phi * 0.05, 0.0, mask=(d > 0.2) * 1.0, dash=0.12)
    # The lacing up the back.
    bk = f.facing_front() < 0
    P = []
    for z0 in np.linspace(z[bk].min() + 0.3, z[bk].max() - 0.35, 9):
        m = bk & (np.abs(z - z0) < 0.04) & (np.abs(x) < 0.12)
        if m.any():
            k = np.nonzero(m)[0][np.argmax(y[m])]
            P.append(f.p[k])
    if len(P) > 2:
        P = np.array(P)
        for sx in (1.0, -1.0):
            lacing(c, f, P, sx, half=0.28, step=0.42, eyelet=0.055, mask=back_mask(f, 0.3))


# ----------------------------------------------------------------------------------------------------- one-pieces
def leg_seams(c, f, below, top=0):
    """Outseams and inseams down each leg from below a height (a one-piece's legs)."""
    t, phi, r = f.leg()
    rr = np.maximum(r, 0.3)
    out_d = np.radians(angle_gap(phi, 90.0)) * rr
    in_d = np.radians(angle_gap(phi, -90.0)) * rr
    z = f.p[:, 2]
    m = smooth((below - z) / 0.3 + 0.5)
    c.seam(np.abs(out_d), -t, signed=out_d, top=0, mask=m)
    c.seam(np.abs(in_d), -t, signed=-in_d, top=top, mask=m * smooth((below - 0.9 - z) / 0.3 + 0.5))


def heart_sd(u, v, cu, cv, s):
    """A heart (s its half width), point down: two circles over a turned square."""
    a = np.hypot(u - (cu - 0.5 * s), v - (cv + 0.3 * s)) - 0.55 * s
    b = np.hypot(u - (cu + 0.5 * s), v - (cv + 0.3 * s)) - 0.55 * s
    du, dv = u - cu, v - (cv - 0.25 * s)
    q = np.maximum(np.abs(du + dv), np.abs(du - dv)) / math.sqrt(2) - 0.62 * s
    sq = np.where(v < cv + 0.3 * s, q, 9)
    return np.minimum(np.minimum(a, b), sq)


@design('LongJohns')
def long_johns(f, c, ops):
    """A union suit in waffle knit: a rib neck, a henley placket with three buttons, rib cuffs at the wrists and
    ankles, set-in sleeves, leg seams, and the buttoned drop seat at the back."""
    grain(f, c, 'waffle')
    x, y, z = f.p.T
    sl = Sleeves(f)
    hip = f.rig.head('thigh.L')[2]
    top_seams(f, c, sl)
    leg_seams(c, f, hip - 0.6)
    sd, along = centre_line(f)
    c.seam(np.abs(sd), along, signed=sd, mask=smooth((hip - 0.3 - z) / 0.3 + 0.5))
    d, a = opening_distance(f, ops, kind('neck'))
    c.rib_band(d, a, 0.32)
    for k in ('sleeve', 'leg'):
        d, a = opening_distance(f, ops, kind(k))
        c.rib_band(d, a, 0.55)
    nz = neck_front_z(ops)
    placket(f, c, nz - 0.3, nz - 2.6, half=0.2, buttons=3, radius=0.11)
    # The drop seat: a rounded flap over the seat, buttoned at its top corners and middle.
    xs, zs = surf(f)
    top = hip + 1.3
    sdp = rounded_rect(xs, zs, -1.8, 1.8, top - 2.2, top, 0.5)
    sdp = np.maximum(sdp, zs - top)
    bk = back_mask(f, 0.3)
    cast_shadow(c, sdp, bk, 0.07, 0.15)
    double_line(c, sdp, bk)
    for bx in (-1.45, 0.0, 1.45):
        c.button(xs - bx, zs - (top - 0.25), radius=0.1, mask=bk, holes=4)
    sleeve_wrinkles(f, c, sl, amount=0.5)
    trouser_wrinkles(f, c, ops, amount=0.5)


@design('BabyRomper')
def baby_romper(f, c, ops):
    """A baby's romper: bound neck, armholes and legs, a row of snaps down the front, snaps across the crotch, a
    heart sewn on the chest."""
    ops = by_place(ops)
    grain(f, c, 'jersey')
    x, y, z = f.p.T
    sd, along = front_back(f)
    c.seam(np.abs(sd), along, signed=-sd)
    d, a = opening_distance(f, ops, kind('neck', 'armhole', 'leg'))
    bound_edge(c, d, a, width=0.16)
    fr = front_mask(f, 0.3)
    nz = neck_front_z(ops)
    # The snap placket.
    span = fr * (z < nz - 0.1) * (z > nz - 2.6)
    cast_shadow(c, -(x + 0.2), span, 0.06, 0.12)
    ink(c, x + 0.2, span)
    c.stitches(x, z, -0.11, mask=span)
    for k in range(3):
        bz = nz - 0.45 - k * 0.75
        c.button(x, z - bz, radius=0.09, mask=fr, holes=0)
        ink(c, np.hypot(x, z - bz) - 0.09, fr, width=0.012)
    # The crotch snaps: along the lowest strip between the legs.
    crotch = (np.abs(x) < 0.9) & (z < f.rig.head('thigh.L')[2] - 0.6)
    if crotch.any():
        zc = z[crotch].min() + 0.25
        for bx in (-0.35, 0.0, 0.35):
            c.button(x - bx, z - zc, radius=0.08, mask=fr * 1.0, holes=0)
    hs = heart_sd(x, z, 1.05, chest_z(f) + 0.6, 0.38)
    m = fr * (x > 0.2)
    c.light(m * 0.25 * (hs < 0))
    ink(c, hs, m, width=0.016)
    c.stitches(-hs, x + z, 0.07, mask=m * (hs < 0), dash=0.1)
    trunk_wrinkles(f, c, ops, amount=0.35)


# ------------------------------------------------------------------------------------------------- robes and capes
def motif_band(c, d, a, d0, d1, motif='diamond', mask=None, period=0.55):
    """A woven or embroidered band between distances d0 and d1 in from an edge: bordered by thin ink lines, a touch
    lighter, filled with a repeat (diamonds with dots, a zigzag, or a key)."""
    m = (np.ones(len(d)) if mask is None else mask) * np.isfinite(d)
    dd = np.where(np.isfinite(d), d, 99)
    inside = (dd > d0) & (dd < d1)
    h = d1 - d0
    mid = (d0 + d1) / 2
    c.light(m * 0.10 * inside)
    ink(c, dd - d0, m * (dd < d1 + 0.2), width=0.012, tone=0.4)
    ink(c, dd - d1, m * (dd < d1 + 0.2), width=0.012, tone=0.4)
    ph = np.mod(a, period) - period / 2
    if motif == 'diamond':
        dia = np.abs(ph) / (period / 2) + np.abs(dd - mid) / (h * 0.38) - 1
        ink(c, dia * h * 0.3, m * inside, width=0.012, tone=0.35)
        c.shade(m * inside * 0.35 * (np.hypot(ph, dd - mid) < h * 0.08))
        ph2 = np.mod(a + period / 2, period) - period / 2
        c.shade(m * inside * 0.25 * (np.hypot(ph2, dd - mid) < h * 0.05))
    elif motif == 'zigzag':
        zz = mid + (h * 0.3) * (2 * np.abs(np.mod(a / period, 1.0) - 0.5) * 2 - 1)
        ink(c, dd - zz, m * inside, width=0.016, tone=0.3)
    elif motif == 'key':
        q = np.mod(a, period) / period
        k = ((q < 0.15) | ((q > 0.15) & (q < 0.75) & (np.abs(dd - (d0 + h * 0.8)) < h * 0.08)) |
             ((q > 0.6) & (q < 0.75) & (dd > d0 + h * 0.35)) | ((q > 0.3) & (q < 0.75) & (np.abs(dd - (d0 + h * 0.35)) < h * 0.08)))
        c.shade(m * inside * 0.35 * k * (dd > d0 + h * 0.15) * (dd < d1 - h * 0.12))


def front_band(c, f, ops, z_from, width=0.38, motif=None, mask=None):
    """A robe's band: round the neck and on down the front's middle, where the two fronts lap (the right over the
    left), inked edges and stitching, optionally embroidered."""
    x, y, z = f.p.T
    fr = front_mask(f, 0.3) if mask is None else mask
    d, a = opening_distance(f, ops, kind('neck'))
    nd = np.where(np.isfinite(d), d, 99)
    # Down the front: from the V's bottom, the band's edges each side of x 0.
    lap = (z < z_from + 0.05) * fr
    xd = np.abs(x) + 0.0
    band = np.where(z < z_from, xd, nd)
    on = (band < width + 0.4)
    c.light(on * 0.08 * (band < width) * np.where(z < z_from, lap, 1.0))
    ink(c, band - width, on * np.where(z < z_from, lap, 1.0) * 1.0)
    c.stitches(band, z + x, width - 0.1, mask=on * np.where(z < z_from, lap, 1.0))
    ink(c, x + 0.0, lap * (z < z_from - 0.02), width=0.02)          # the lapped front edge
    cast_shadow(c, -x, lap * (z < z_from - 0.02) * (x < 0), 0.06, 0.15)
    if motif:
        aa = np.where(z < z_from, z, a)
        motif_band(c, band, aa, 0.08, width - 0.08, motif, mask=on * np.where(z < z_from, lap, 1.0), period=0.5)


def sash_belt(c, f, zb, width=0.55, knot_x=0.9):
    """A cloth belt round the waist, tied at the front with two hanging ends."""
    x, y, z = f.p.T
    u, _, _ = arc(f)
    sd = np.abs(z - zb) - width / 2
    cast_shadow(c, sd, (np.abs(z - zb) < width / 2 + 0.3) * (z < zb) * 1.0, 0.1, 0.25)
    cover(c, sd < 0, 0.95)
    ink(c, sd, (np.abs(sd) < 0.2) * 1.0)
    for k in range(3):
        crease(c, u, z, (knot_x * R_ARC / 2.4 + 0.5 + 0.6 * k, zb - 0.15), (knot_x * R_ARC / 2.4 + 0.9 + 0.6 * k, zb + 0.15),
               0.03, width=0.02, dark=0.3, mask=(sd < 0) * 1.0)
    fr = front_mask(f, 0.3)
    xs, zs = surf(f)
    m = fr * (np.abs(xs - knot_x) < 1.4) * (zs > zb - 3.4) * (zs < zb + 0.8)
    # Two broad tails hanging from the knot, splayed a little, their ends cut square.
    for e, lean, ln in ((1, 0.14, 2.5), (-1, -0.18, 2.0)):
        cx = knot_x + e * 0.16
        u, v = turned(xs, zs, cx, zb, lean)
        tail = rounded_rect(u, v, cx - 0.2, cx + 0.2, zb - ln, zb, 0.04)
        cast_shadow(c, tail, m, 0.08, 0.22)
        cover(c, (tail < 0) & (m > 0.5), 0.93)
        ink(c, tail, m)
        crease(c, u, v, (cx - 0.02, zb - 0.45), (cx + 0.04, zb - ln * 0.75), 0.03, width=0.018,
               dark=0.25, mask=m * (tail < 0))
    knot = rounded_rect(xs, zs, knot_x - 0.3, knot_x + 0.3, zb - 0.36, zb + 0.36, 0.14)
    cast_shadow(c, knot, m, 0.07, 0.25)
    cover(c, (knot < 0) & (m > 0.5), 0.98)
    ink(c, knot, m)
    crease(c, xs, zs, (knot_x - 0.2, zb + 0.2), (knot_x + 0.18, zb - 0.2), 0.05, width=0.02, dark=0.35,
           mask=m * (knot < 0))


def robe(f, c, ops, royal=False):
    sl = Sleeves(f)
    grain(f, c, 'damask' if royal else 'wool', sleeves=sl)
    x, y, z = f.p.T
    top_seams(f, c, sl)
    nk = [o for o in ops if o.kind == 'neck']
    vz = edge_at(nk[0], 'front')[2] if nk else 18.5
    front_band(c, f, ops, vz, width=0.62 if royal else 0.38, motif='diamond' if royal else None)
    hm = [o for o in ops if o.kind == 'hem']
    h_d, h_a = hem_distance(f, hm, lambda o: True)
    c.hem(h_d, h_a, depth=0.3, rows=1)
    motif_band(c, h_d, h_a, 0.45, 1.25 if royal else 1.0, 'diamond' if royal else 'zigzag')
    if royal:
        motif_band(c, h_d, h_a, 1.45, 1.75, 'key', period=0.6)
    d, a = opening_distance(f, ops, kind('sleeve'))
    c.hem(d, a, depth=0.25, rows=1)
    motif_band(c, d, a, 0.35, 0.95, 'diamond' if royal else 'zigzag')
    zb = f.rig.head('spine.001')[2] + 0.4
    length = zb - (hm[0].centre[2] if hm else 3.0)
    flare_folds(c, f, h_d, length * 0.9, n=14, amount=0.9)
    if not royal:
        sash_belt(c, f, zb)
    sleeve_wrinkles(f, c, sl, amount=0.5)


@design('Robe')
def plain_robe(f, c, ops):
    """A wool robe: a band round the neck and down the lapped front, a woven zigzag border at the hem and cuffs,
    a cloth belt tied at the front, folds falling to the hem."""
    robe(f, c, ops)


@design('RobeRoyal')
def royal_robe(f, c, ops):
    """A royal robe in damask: a wide embroidered band round the neck and down the front, embroidered borders at the
    hem (with a key band above) and the cuffs, folds falling to the hem."""
    robe(f, c, ops, royal=True)


@design('Burka')
def burka(f, c, ops):
    """A burqa: light cloth falling from the head, an embroidered band across the brow over the face opening, the
    short cape over the shoulders hemmed, the sleeves and hem stitched, long folds."""
    sl = Sleeves(f)
    grain(f, c, 'poplin', sleeves=sl)
    x, y, z = f.p.T
    face = [o for o in ops if o.kind == 'neck']
    d, a = opening_distance(f, face, lambda o: True)
    bound_edge(c, d, a, width=0.2)
    motif_band(c, d, a, 0.3, 0.75, 'diamond', mask=(z > (face[0].centre[2] if face else 22) - 0.3) * 1.0)
    cape = [o for o in ops if o.kind == 'edge' and o.centre[2] < 19.0]
    d, a = opening_distance(f, cape, lambda o: True)
    c.hem(d, a, depth=0.3, rows=1)
    d, a = opening_distance(f, ops, kind('sleeve'))
    c.hem(d, a, depth=0.3, rows=1)
    hm = [o for o in ops if o.kind == 'hem']
    h_d, h_a = hem_distance(f, hm, lambda o: True, reach=16.0)
    c.hem(h_d, h_a, depth=0.4, rows=2)
    flare_folds(c, f, h_d, 12.0, n=16, amount=1.0, seed=9)


@design('Cape')
def cape(f, c, ops):
    """A wool cape: a trim band inside its edge all round, a brooch at each top corner, folds falling from the
    shoulders, a seam over each shoulder."""
    grain(f, c, 'wool')
    x, y, z = f.p.T
    d, a = opening_distance(f, ops, lambda o: True)
    c.hem(d, a, depth=0.25, rows=1)
    motif_band(c, d, a, 0.35, 0.75, 'key', period=0.6)
    zmin = z.min()
    flare_folds(c, f, z - zmin, (z.max() - zmin) * 0.85, n=18, amount=1.0, seed=4)
    # The brooches: at the edge's highest points toward the front, either side.
    P = ops[0].pts if ops else None
    if P is not None:
        for sx in (1, -1):
            Q = P[(P[:, 0] * sx > 0.3)]
            if not len(Q):
                continue
            q = Q[np.argmax(Q[:, 2] - 0.3 * Q[:, 1])]
            k = np.argmin(np.linalg.norm(f.p - q, axis=1))
            bx, bz = x[k] - sx * 0.25, z[k] - 0.35
            r = np.hypot(x - bx, z - bz)
            m = (r < 0.6) * (np.abs(y - y[k]) < 1.0)
            c.button(x - bx, z - bz, radius=0.2, mask=m * 1.0, holes=0)
            ink(c, r - 0.2, m * 1.0, width=0.018)
            ink(c, r - 0.13, m * 1.0, width=0.008, tone=0.45)
    sd, along = front_back(f, shift=0.8)
    c.seam(np.abs(sd), along, signed=-sd, mask=(z > 17.5) * 1.0, top=0)


@design('Sash')
def sash(f, c, ops):
    """A ceremonial sash in satin: two trim lines inside each long edge, a medal pinned where it crosses the chest."""
    grain(f, c, 'satin')
    x, y, z = f.p.T
    d, a = opening_distance(f, ops, lambda o: True)
    c.shade(0.2 * smooth(1 - d / 0.05))
    for off in (0.14, 0.24):
        ink(c, d - off, (d < 0.5) * 1.0, width=0.012, tone=0.4)
    c.light(0.12 * (d > 0.14) * (d < 0.24))
    # The medal, on the front where the band crosses the chest.
    fr = front_mask(f, 0.3)
    cz = chest_z(f) - 0.2
    on = (fr > 0.5) & (np.abs(z - cz) < 0.3)
    if on.any():
        bx = float(np.median(x[on]))
        r = np.hypot(x - bx, z - cz)
        th = np.arctan2(z - cz, x - bx)
        star = r - (0.24 + 0.1 * np.cos(8 * th))
        m = fr * (r < 0.6)
        cast_shadow(c, star, m, 0.05, 0.2)
        c.light(m * 0.2 * (star < 0))
        ink(c, star, m, width=0.014)
        c.button(x - bx, z - cz, radius=0.12, mask=m, holes=0)
        ink(c, r - 0.12, m, width=0.012)


# -------------------------------------------------------------------------------------------------------- hide wear
def whip_stitch(c, d, a, depth=0.2, step=0.28, mask=None):
    """A thong whipped over an edge: short slanted strokes across it."""
    m = np.ones(len(d)) if mask is None else mask
    dd = np.where(np.isfinite(d), d, 99)
    s = np.mod(a + dd * 0.7, step) - step / 2
    k = (dd < depth) * smooth((0.035 - np.abs(s)) / 0.012 + 0.5)
    c.shade(m * 0.55 * k)
    c.light(m * 0.15 * (dd < depth) * smooth((0.02 - np.abs(s + 0.05)) / 0.01 + 0.5))
    hole = np.hypot(s - 0.0, dd - depth) < 0.035
    c.shade(m * 0.5 * hole)


@design('TribalA')
def tribal_a(f, c, ops):
    """A hide shift: whip-stitched edges, lacing up the left side, a painted zigzag band above the jagged hem."""
    ops = by_place(ops)
    grain(f, c, 'hide')
    x, y, z = f.p.T
    d, a = opening_distance(f, ops, kind('neck', 'armhole'))
    whip_stitch(c, d, a)
    hm = [o for o in ops if o.kind == 'hem']
    h_d, h_a = hem_distance(f, hm, lambda o: True, reach=4.0)
    motif_band(c, h_d, h_a, 0.9, 1.5, 'zigzag', period=0.6)
    whip_stitch(c, h_d, h_a, depth=0.15, step=0.35)
    # Lacing up the figure's right side (the bare shoulder's side), from the hip up.
    P = []
    for z0 in np.linspace(12.5, 16.0, 8):
        m = (np.abs(z - z0) < 0.04) & (x < -1.0) & (np.abs(f.facing_front()) < 0.6)
        if m.any():
            k = np.nonzero(m)[0][np.argmin(x[m])]
            P.append(f.p[k])
    if len(P) > 2:
        lacing(c, f, np.array(P), -1.0, half=0.22, step=0.45, eyelet=0.05)
    sd, along = front_back(f)
    c.seam(np.abs(sd), along, signed=-sd, mask=(x > 0) * 1.0)
    flare_folds(c, f, h_d, 3.0, n=10, amount=0.6)


@design('Loincloth')
def loincloth(f, c, ops):
    """A hide loincloth: a twisted cord round the top, whip-stitched edges."""
    grain(f, c, 'hide')
    x, y, z = f.p.T
    top = [o for o in ops if o.kind == 'edge' and len(o.pts) > 5]
    d, a = opening_distance(f, top, lambda o: True)
    band = (d < 0.3)
    tw = np.mod(a + d * 1.2, 0.22) / 0.22
    c.shade(band * (0.1 + 0.25 * smooth(np.abs(tw - 0.5) * 2)))
    ink(c, d - 0.3, (d < 0.5) * 1.0, width=0.014)
    d2, a2 = opening_distance(f, [o for o in ops if o.kind == 'hem'], lambda o: True)
    whip_stitch(c, d2, a2, depth=0.15, step=0.3, mask=(d > 0.35) * 1.0)


# ------------------------------------------------------------------------------------------------ gear: vests, armour
def panel(c, sd, m, light=0.12, shadow=0.18, inner=0.08):
    """A panel sewn on (a plate pocket, a pad): its own plain tone over what is beneath, a cast shadow, the Meshy
    jacket's double line."""
    cast_shadow(c, sd, m, 0.08, shadow)
    c.g = np.where((sd < 0) & (m > 0.5), c.g + (1 - c.g) * light, c.g)
    double_line(c, sd, m, inner=inner)


def webbing(c, u, v, u0, u1, v_rows, m, height=0.22, tack=0.42):
    """Rows of webbing (MOLLE) across a panel: each a band with inked edges, a touch lighter, bar-tacked down at
    even steps."""
    for v0 in v_rows:
        sd = np.maximum(np.abs(v - v0) - height / 2, np.maximum(u0 - u, u - u1))
        mm = m * (np.abs(v - v0) < height)
        cast_shadow(c, sd, mm, 0.04, 0.15)
        c.g = np.where((sd < 0) & (mm > 0.5), c.g + (1 - c.g) * 0.1, c.g)
        ink(c, sd, mm, width=0.016)
        ph = np.mod(u - u0, tack)
        c.shade(mm * (sd < 0) * 0.45 * smooth((0.025 - np.abs(ph)) / 0.01 + 0.5))


def channels(c, s, m, step=0.5, amount=1.0, stitched=True, along=None):
    """Quilting: stitched lines every step along s, the padding puffed between them (darker into each line, lit in
    the middle)."""
    fr = np.mod(s, step) / step
    c.shade(m * amount * 0.16 * (1 - np.sin(np.pi * fr)) ** 3)
    c.light(m * amount * 0.07 * np.sin(np.pi * fr) ** 6)
    if stitched:
        dl = (fr - np.round(fr)) * step
        c.stitches(dl, s * 0 + (along if along is not None else 0), 0.0, mask=m, dash=0.12)


def buckle(c, du, dv, m, w=0.32, h=0.24):
    """A flat buckle: a rounded frame inked, its bar across the middle."""
    sd = rounded_rect(du, dv, -w / 2, w / 2, -h / 2, h / 2, 0.05)
    inner = rounded_rect(du, dv, -w / 2 + 0.06, w / 2 - 0.06, -h / 2 + 0.06, h / 2 - 0.06, 0.03)
    frame = np.maximum(sd, -inner)
    c.g = np.where((frame < 0) & (m > 0.5), c.g * 0.55, c.g)
    c.metal(m * smooth(-frame / 0.01 + 0.5))
    ink(c, sd, m, width=0.014)
    ink(c, inner, m, width=0.01)
    c.light(m * 0.3 * line(dv - h / 4, 0.02) * (frame < 0))


def shoulder_straps(c, f, cz, half=0.36, buckles=True):
    """Two straps over the shoulders, front and back, each a band with inked, stitched edges, a buckle on the
    front of each."""
    x, y, z = f.p.T
    for sx in (1, -1):
        sd = np.abs(x * sx - 1.35) - half
        m = (z > cz + 0.45) * (x * sx > 0.4)
        cast_shadow(c, sd, m, 0.07, 0.2)
        c.g = np.where((sd < 0) & (m > 0.5), c.g + (1 - c.g) * 0.1, c.g)
        ink(c, sd, m)
        c.stitches(-sd, z, 0.09, mask=m * (sd < 0))
        if buckles:
            fr = front_mask(f, 0.3)
            buckle(c, x - sx * 1.35, z - (cz + 1.0), fr * (np.abs(x * sx - 1.35) < 0.5) * (np.abs(z - cz - 1.0) < 0.4))


def side_straps(c, f, cz, rows=(-1.3, -2.1)):
    """Elastic straps across each side (a vest's or a plate carrier's cummerbund): bands round the sides."""
    _, phi, r = f.trunk()
    z = f.p[:, 2]
    side = (np.abs(np.abs(phi) - 90) < 28).astype(float)
    for dz in rows:
        sd = np.abs(z - (cz + dz)) - 0.18
        m = side * (np.abs(z - (cz + dz)) < 0.5)
        cast_shadow(c, sd, m, 0.05, 0.18)
        c.g = np.where((sd < 0) & (m > 0.5), c.g * 0.9, c.g)
        ink(c, sd, m, width=0.016)
        c.stitches(-sd, phi * 0.05, 0.06, mask=m * (sd < 0))


@design('FlakVest')
def flak_vest(f, c, ops):
    """A flak vest: quilted padding in vertical channels, a storm flap down the front, shoulder straps with buckles,
    webbing rows over the belly, elastic straps at the sides, bound edges."""
    ops = by_place(ops)
    grain(f, c, 'canvas')
    x, y, z = f.p.T
    cz = chest_z(f)
    u, _, phi = arc(f)
    d, a = opening_distance(f, ops, lambda o: True)
    channels(c, u, (d > 0.25) * 1.0, step=0.55, along=z)
    sd, along = front_back(f)
    c.seam(np.abs(sd), along, signed=-sd, top=1)
    bound_edge(c, d, a, width=0.22, tone=0.12)
    fr = front_mask(f, 0.3)
    # The storm flap: a band down the front's middle, lapped over to the figure's right.
    flap = np.abs(x + 0.05) - 0.3
    m = fr * (d > 0.2)
    panel(c, flap, m, light=0.1)
    for k in range(4):
        bz = cz + 0.8 - k * 1.0
        c.button(x + 0.05, z - bz, radius=0.08, mask=m, holes=0)
    xs, zs = surf(f)
    for sx in (1, -1):
        mm = fr * (x * sx > 0.45) * (d > 0.2)
        webbing(c, xs * sx, zs, 0.55, 2.2, [cz - 1.4, cz - 2.0, cz - 2.6], mm)
    shoulder_straps(c, f, cz)
    side_straps(c, f, cz)


@design('CE_CompositeVest')
def plate_carrier(f, c, ops):
    """A plate carrier: front and back plate pockets covered in webbing, a kangaroo pouch with a flap at the bottom
    of the front, padded shoulder straps, a cummerbund of webbing at the sides, a drag handle at the back."""
    ops = by_place(ops)
    grain(f, c, 'canvas')
    x, y, z = f.p.T
    cz = chest_z(f)
    d, a = opening_distance(f, ops, lambda o: True)
    sd, along = front_back(f)
    c.seam(np.abs(sd), along, signed=-sd, top=1)
    bound_edge(c, d, a, width=0.2, tone=0.12)
    xs, zs = surf(f)
    fr, bk = front_mask(f, 0.3), back_mask(f, 0.3)
    for msk, lo in ((fr, cz - 2.2), (bk, cz - 2.6)):
        plate = rounded_rect(xs, zs, -1.75, 1.75, lo, cz + 1.1, 0.35)
        m = msk * (d > 0.1)
        panel(c, plate, m)
        webbing(c, xs, zs, -1.45, 1.45, [cz + 0.55, cz - 0.05, cz - 0.65] + ([] if msk is fr else [cz - 1.25, cz - 1.85]),
                m * (plate < -0.1))
    # The kangaroo pouch: across the lower front, with a flap.
    flap_pocket(f, c, 0.0, cz - 1.15, 3.0, 1.0, flap=0.42, snap=True, mask=fr * (d > 0.1), round_bottom=0.15,
                anchored=False)
    # The drag handle at the top of the back.
    hnd = rounded_rect(xs, zs, -0.45, 0.45, cz + 1.15, cz + 1.5, 0.12)
    hole = rounded_rect(xs, zs, -0.32, 0.32, cz + 1.24, cz + 1.4, 0.06)
    m = bk * (np.abs(xs) < 0.8)
    cast_shadow(c, hnd, m, 0.05, 0.2)
    ink(c, hnd, m)
    c.g = np.where((hole < 0) & (m > 0.5), c.g * 0.6, c.g)
    ink(c, hole, m, width=0.012)
    shoulder_straps(c, f, cz, half=0.42, buckles=False)
    _, phi, r = f.trunk()
    side = (np.abs(np.abs(phi) - 90) < 30).astype(float)
    u, _, _ = arc(f)
    webbing(c, np.abs(u), z, 0, 99, [cz - 1.0, cz - 1.6, cz - 2.2], side * (d > 0.15))


@design('VestRoyal')
def royal_vest(f, c, ops):
    """A waistcoat: a damask front buttoned down its middle to a pointed hem, two welt pockets, topstitched edges;
    a satin back with a half belt and buckle."""
    ops = by_place(ops)
    x, y, z = f.p.T
    bk = back_mask(f, 0.2)
    u = z
    front = fabric.FABRICS['damask'](z, x, f.p)
    back = fabric.FABRICS['satin'](z, x, f.p)
    c.g *= front * (1 - bk) + back * bk
    cz = chest_z(f)
    sd, along = front_back(f)
    c.seam(np.abs(sd), along, signed=-sd, top=1)
    d, a = opening_distance(f, ops, lambda o: True)
    c.hem(d, a, depth=0.18, rows=1)
    nz = neck_front_z(ops)
    hz = hem_front_z(ops)
    fr = front_mask(f, 0.3)
    span = fr * (z < nz + 0.05)
    cast_shadow(c, -(x + 0.02), span * (x < 0), 0.06, 0.18)
    ink(c, x + 0.02, span)
    c.stitches(x + 0.02, z, 0.13, mask=span)
    for k in range(5):
        bz = nz - 0.35 - k * (nz - 0.35 - hz - 0.6) / 4
        c.button(x - 0.32, z - bz, radius=0.1, mask=fr, holes=4)
        ink(c, np.hypot(x - 0.32, z - bz) - 0.1, fr, width=0.012)
        c.buttonhole(x + 0.12, z - bz, length=0.22, mask=fr * (x < 0.4))
    for sx in (1, -1):
        welt_pocket(f, c, sx * 1.45, cz - 1.9, length=1.0, lean=84, half=0.1,
                    mask=fr * (x * sx > 0.4))
    sdp, alp = centre_line(f)
    c.seam(np.abs(sdp), alp, signed=sdp, mask=bk)
    zb = cz - 2.0
    xs, zs = surf(f)
    for sx in (1, -1):
        belt = rounded_rect(xs * sx, zs, 0.05, 1.9, zb - 0.16, zb + 0.16, 0.08)
        m = bk * (x * sx > -0.1)
        panel(c, belt, m, light=0.05, inner=0.05)
    buckle(c, xs, zs - zb, bk * (np.abs(xs) < 0.5), w=0.34, h=0.3)


def seigaiha(u, v, p):
    """A brocade of overlapping waves (the psyfocus vest's): rows of concentric arcs, each row half a step over from
    the last, tone on tone, a soft mottle."""
    pu, pv = 0.52, 0.26
    row = np.floor(v / pv)
    uu = u + (np.mod(row, 2) * 0.5) * pu
    a = np.mod(uu, pu) - pu / 2
    b = np.mod(v, pv)
    r = np.hypot(a, b) / (pu / 2)
    rings = (np.abs(np.mod(r * 3.0, 1.0) - 0.5) > 0.36) & (r < 1.0)
    return 1 - 0.06 * rings + 0.025 * (noise2(u, v, 0.7, 0.3, 26) - 0.5)


fabric.FABRICS.update(seigaiha=seigaiha)


def wave_motif(c, d, a, d0, d1, mask=None, period=0.6):
    """An embroidered running wave with a dot in each curl (the psyfocus vest's trim): bordered by thin ink lines, a
    touch lighter, a sine of thread between them and a bead at each crest and trough."""
    m = (np.ones(len(d)) if mask is None else mask) * np.isfinite(d)
    dd = np.where(np.isfinite(d), d, 99)
    inside = (dd > d0) & (dd < d1)
    h = d1 - d0
    mid = (d0 + d1) / 2
    c.light(m * 0.16 * inside)
    ink(c, dd - d0, m * (dd < d1 + 0.2), width=0.013, tone=0.35)
    ink(c, dd - d1, m * (dd < d1 + 0.2), width=0.013, tone=0.35)
    w = mid + h * 0.26 * np.sin(a / period * 2 * math.pi)
    ink(c, dd - w, m * inside, width=0.014, tone=0.3)
    ph = np.mod(a / period + 0.25, 0.5) * period - period / 4       # crests and troughs, alternately up and down
    up = np.mod(np.floor(a / period * 2 + 0.5), 2) * 2 - 1
    dot = np.hypot(ph, dd - (mid - up * h * 0.2)) - h * 0.09
    c.shade(m * inside * 0.45 * (dot < 0))


def cord(c, sd, m, half=0.035):
    """A raised braided cord along sd == 0 (frogging, soutache): a light core, inked edges, a shadow cast below it,
    the braid's twist as faint slants along it."""
    k = np.abs(sd)
    cast_shadow(c, k - half, m * (k < half + 0.1), 0.04, 0.12)
    c.g = np.where((k < half) & (m > 0.5), c.g + (1 - c.g) * 0.45, c.g)
    ink(c, k - half, m * (k < half + 0.04), width=0.011, tone=0.25)


def frog(c, x, z, bz, m, half_w=0.92):
    """A frog closure across the front at height bz: a long loop of cord with three small rings (a trefoil) at each
    end, and a toggle on the lapped edge holding it."""
    mm = m * (np.abs(x) < half_w + 0.6) * (np.abs(z - bz) < 0.5)
    bar = rounded_rect(x, z, -half_w, half_w, bz - 0.13, bz + 0.13, 0.13)
    cord(c, bar, mm)
    for sx in (1, -1):
        cx = sx * (half_w + 0.1)
        for ox, oz in ((0.0, 0.16), (0.0, -0.16), (sx * 0.16, 0.0)):
            cord(c, np.hypot(x - cx - ox, z - bz - oz) - 0.08, mm, half=0.028)
    tg = rounded_rect(x, z, -0.2, 0.16, bz - 0.065, bz + 0.065, 0.065)
    cast_shadow(c, tg, mm, 0.05, 0.3)
    c.g = np.where((tg < 0) & (mm > 0.5), BASE * (0.55 + 0.3 * smooth((z - bz) / 0.05 + 0.5)), c.g)
    ink(c, tg, mm, width=0.014)


def eye_emblem(c, u, v, m, r=0.55):
    """An embroidered psychic eye: an almond eye with its iris and pupil, inside a ring, rays between ring and a
    pointed outer star, all in thread, a touch lighter than the cloth."""
    rr = np.hypot(u, v)
    ang = np.arctan2(v, u)
    disc = rr - r
    c.light(m * 0.12 * (disc < 0))
    ink(c, disc, m, width=0.016, tone=0.3)
    ink(c, rr - r * 0.86, m, width=0.01, tone=0.45)
    # Twelve rays beyond the ring, long and short in turn.
    k = np.mod(ang / (2 * math.pi) * 12 + 0.5, 1.0) - 0.5
    long_ = np.mod(np.floor(ang / (2 * math.pi) * 12 + 0.5), 2) == 0
    reach = np.where(long_, r * 1.55, r * 1.3)
    ray = (np.abs(k) * rr * 2 * math.pi / 12 < 0.03 * (1 - (rr - r) / (reach - r))) & (rr > r + 0.05) & (rr < reach)
    c.shade(m * 0.5 * ray)
    # The eye.
    lid = np.abs(v) - r * 0.42 * np.clip(1 - (u / (r * 0.78)) ** 2, 0, 1)
    ink(c, np.maximum(lid, np.abs(u) - r * 0.78), m * (disc < 0), width=0.015, tone=0.3)
    iris = np.hypot(u, v) - r * 0.27
    ink(c, iris, m * (disc < 0), width=0.012, tone=0.35)
    c.shade(m * 0.65 * (np.hypot(u, v) < r * 0.12))
    c.light(m * 0.6 * (np.hypot(u + r * 0.06, v - r * 0.07) < r * 0.04))


def watch_chain(c, x, z, p0, p1, sag, m, link=0.15):
    """A fob chain hung between two points on the front (a button to a pocket): a sagging curve of small oval links,
    lit, each inked."""
    x0, z0 = p0
    x1, z1 = p1
    t = np.clip((x - x0) / (x1 - x0), 0, 1)
    zc = z0 + (z1 - z0) * t - sag * 4 * t * (1 - t)
    on = (t > 0) & (t < 1) & (np.abs(z - zc) < 0.14)
    s = t * np.hypot(x1 - x0, z1 - z0) / link
    ph = np.mod(s, 1.0) - 0.5
    flat = np.mod(np.floor(s), 2) == 0                     # links alternate seen flat and edge on
    du = ph * link
    dv = z - zc
    oval = np.where(flat, np.hypot(du / 0.62, dv / 0.5) - link * 0.5, np.hypot(du / 0.66, dv / 0.24) - link * 0.45)
    mm = m * on
    cast_shadow(c, oval, mm, 0.03, 0.25)
    c.g = np.where((oval < 0) & (mm > 0.5), c.g + (1 - c.g) * 0.55, c.g)
    ink(c, oval, mm, width=0.01, tone=0.3)
    c.shade(mm * 0.6 * (oval < -0.022) * flat)


@design('PsyfocusVest')
def psyfocus_vest(f, c, ops):
    """A psyfocus vest, made a waistcoat as the royal vest is (Maru, 2026-12-05: closer to the royal vest, with
    different decoration): a wave brocade front, closed by four corded frogs with toggles rather than buttons, an
    embroidered running-wave trim round the V, down the lapped edge and round the hem, two welt pockets with a fob
    chain between them, bound armholes; a satin back with a half belt and buckle and a large embroidered psychic eye
    across the shoulders."""
    ops = by_place(ops)
    x, y, z = f.p.T
    bk = back_mask(f, 0.2)
    front = fabric.FABRICS['seigaiha'](z, x, f.p)
    back = fabric.FABRICS['satin'](z, x, f.p)
    c.g *= front * (1 - bk) + back * bk
    cz = chest_z(f)
    sd, along = front_back(f)
    c.seam(np.abs(sd), along, signed=-sd, top=1)
    nz, hz = neck_front_z(ops), hem_front_z(ops)
    fr = front_mask(f, 0.3)
    # Edges: armholes bound, the neck and hem turned.
    d_arm, a_arm = opening_distance(f, ops, kind('armhole'))
    bound_edge(c, d_arm, a_arm, width=0.16, tone=0.1)
    d_nh, a_nh = opening_distance(f, ops, kind('neck', 'hem'))
    c.hem(d_nh, a_nh, depth=0.12, rows=0)
    # The lapped front edge, the figure's left over its right, as on the royal vest.
    span = fr * (z < nz + 0.05)
    cast_shadow(c, -(x + 0.02), span * (x < 0), 0.06, 0.2)
    ink(c, x + 0.02, span)
    # The trim: round the neck and hem from their edges, and down the lapped edge on the overlapping front.
    lap = np.where(x > -0.02, x + 0.02, np.inf)
    band = np.where((z < nz) & (fr > 0.5), np.minimum(lap, d_nh), d_nh)
    aa = np.where((z < nz) & (lap < d_nh), z, a_nh)
    wave_motif(c, band, aa, 0.08, 0.36, mask=(band < 0.6) * 1.0)
    # Frogs across the chest, between the V's bottom and the pockets.
    xs, zs = surf(f)
    for k in range(4):
        frog(c, x, z, nz - 0.5 - k * 0.68, fr * (z < nz - 0.1))
    # Welt pockets, a fob chain from the lowest frog's toggle down to the left one.
    for sx in (1, -1):
        welt_pocket(f, c, sx * 1.45, cz - 1.9, length=1.0, lean=84, half=0.1, mask=fr * (x * sx > 0.4))
    low = nz - 0.5 - 3 * 0.68
    watch_chain(c, x, z, (0.22, low - 0.02), (1.0, cz - 1.86), 0.3, fr)
    # The back: a centre seam, the half belt and buckle, the eye across the shoulders.
    sdp, alp = centre_line(f)
    c.seam(np.abs(sdp), alp, signed=sdp, mask=bk * (z < cz + 0.2))
    zb = cz - 2.0
    for sx in (1, -1):
        belt = rounded_rect(xs * sx, zs, 0.05, 1.9, zb - 0.16, zb + 0.16, 0.08)
        panel(c, belt, bk * (x * sx > -0.1), light=0.05, inner=0.05)
    buckle(c, xs, zs - zb, bk * (np.abs(xs) < 0.5), w=0.34, h=0.3)
    ez = cz + 0.75
    eye_emblem(c, xs, zs - ez, bk * (np.abs(xs) < 1.4) * (np.abs(zs - ez) < 1.2), r=0.55)
    # A ring of the wave trim round the eye.
    rr = np.hypot(xs, zs - ez)
    wave_motif(c, rr - 0.98, np.arctan2(zs - ez, xs) * 1.1, 0.0, 0.26, mask=bk * (np.abs(rr - 1.1) < 0.4),
               period=1.1 * 2 * math.pi / 14)


def hard_plate(c, f, sd, m, v, v_mid, v_half, rivets=(), wear_seed=0, tone=0.97):
    """A rigid armour plate over the cloth (sd < 0 inside, v the chart's up, v_mid/v_half its middle and half
    height): its own smooth tone with little grain, a bevelled rim lit along the top and shaded along the bottom, a
    soft sheen band across it, a deep cast shadow, the Meshy jacket's double line, scuffs on the rim and rivets."""
    inside = (sd < 0) & (m > 0.5)
    cast_shadow(c, sd, m, 0.11, 0.32)
    c.g = np.where(inside, BASE * tone * 0.88 + c.g * 0.12, c.g)
    rim = m * (sd < 0) * smooth((sd + 0.15) / 0.03 + 0.5)
    up = np.clip((v - v_mid) / max(v_half, 1e-3), -1, 1)
    c.light(rim * 0.5 * np.clip(up + 0.2, 0, 1))
    c.shade(rim * 0.35 * np.clip(-up + 0.1, 0, 1))
    # The sheen: a soft lit band across the plate a little above its middle.
    c.light(m * (sd < -0.13) * 0.14 * np.exp(-((v - v_mid - v_half * 0.25) / (v_half * 0.25 + 0.05)) ** 2))
    # Scuffs: light nicks where noise peaks on the rim.
    nick = np.clip(noise3(f.p * np.array([1, 1, 1.0]) + wear_seed, 0.07) - 0.72, 0, 1) / 0.28
    c.light(m * (sd < 0) * (sd > -0.1) * 0.6 * nick)
    double_line(c, sd, m, inner=0.13)
    for du, dv in rivets:
        r = np.hypot(du, dv)
        c.shade(m * 0.3 * bump(np.hypot(du, dv + 0.025) - 0.06, 0.025) * (r > 0.06))
        c.g = np.where((r < 0.06) & (m > 0.5), BASE * (0.62 + 0.3 * smooth(dv / 0.04 + 0.3)), c.g)
        c.metal(m * smooth((0.06 - r) / 0.01 + 0.5))
        ink(c, r - 0.06, m, width=0.011)


def lames(c, f, u, v, u0, u1, tops, depth, m, r=0.12, seed=0, rivet_at=None):
    """Overlapping armour bands (lames) stacked down a chart, the lowest drawn first so each overlaps the one below:
    tops the top of each band from the highest, depth each band's height."""
    for k in reversed(range(len(tops))):
        t = tops[k]
        sd = rounded_rect(u, v, u0, u1, t - depth, t, r)
        rv = [] if rivet_at is None else [(u - ru, v - (t - depth / 2)) for ru in rivet_at]
        hard_plate(c, f, sd, m, v, t - depth / 2, depth / 2, rivets=rv, wear_seed=seed + k)


@design('FlakJacket')
def flak_jacket(f, c, ops):
    """A flak jacket with an armoured look (Maru, 2026-12-05: more armoured): a rigid trauma plate on each side of
    the chest, overlapping lames down the belly, one broad plate and lames on the back, each plate bevelled, scuffed
    and riveted; quilted ballistic cloth between them; a zip under a storm flap; layered pauldrons over the shoulders
    and a riveted cop at each elbow; a padded collar stand, rib cuffs and hem band."""
    sl = Sleeves(f)
    grain(f, c, 'twill', sleeves=sl)
    top_seams(f, c, sl, top=1)
    x, y, z = f.p.T
    cz = chest_z(f)
    nz, hz = neck_front_z(ops), hem_front_z(ops)
    xs, zs = surf(f)
    fr, bk = front_mask(f, 0.3), back_mask(f, 0.3)
    trunk = (~sl.on).astype(float)
    d_hem, _ = opening_distance(f, ops, kind('hem'))
    clear = trunk * (np.where(np.isfinite(d_hem), d_hem, 9) > 0.6)
    # The quilted ballistic cloth beneath: diamond quilting over the trunk.
    q1, q2 = np.mod(xs + zs, 0.6), np.mod(xs - zs, 0.6)
    c.stitches(q1 - 0.3, zs, 0.0, mask=clear, dash=0.1)
    c.stitches(q2 - 0.3, zs, 0.0, mask=clear, dash=0.1)
    c.shade(clear * 0.06 * (np.minimum(np.abs(q1 - 0.3), np.abs(q2 - 0.3)) > 0.18))
    # Front: a trauma plate each side of the zip, lames below.
    top_p, low_p = cz + 1.05, cz - 0.75
    lame_tops = [low_p - 0.05, low_p - 0.8, low_p - 1.55]
    for sx in (1, -1):
        m = fr * trunk * (xs * sx > 0.1)
        sd = rounded_rect(xs * sx, zs, 0.5, 2.25, low_p, top_p, 0.28)
        mid = (top_p + low_p) / 2
        hard_plate(c, f, sd, m, zs, mid, (top_p - low_p) / 2, wear_seed=sx * 3,
                   rivets=[(xs * sx - 0.72, zs - (top_p - 0.22)), (xs * sx - 2.03, zs - (top_p - 0.22)),
                           (xs * sx - 0.72, zs - (low_p + 0.22)), (xs * sx - 2.03, zs - (low_p + 0.22))])
        lames(c, f, xs * sx, zs, 0.5, 2.2, lame_tops, 0.86, m * (zs < low_p + 0.2), seed=10 + sx * 5,
              rivet_at=(0.72, 1.98))
    # Back: one broad plate across the shoulder blades, lames below.
    top_b, low_b = cz + 1.15, cz - 0.85
    m = bk * trunk
    sd = rounded_rect(xs, zs, -1.75, 1.75, low_b, top_b, 0.32)
    hard_plate(c, f, sd, m, zs, (top_b + low_b) / 2, (top_b - low_b) / 2, wear_seed=30,
               rivets=[(xs - ex, zs - ez) for ex in (-1.5, 1.5) for ez in (top_b - 0.24, low_b + 0.24)])
    lames(c, f, xs, zs, -1.7, 1.7, [low_b - 0.05, low_b - 0.8, low_b - 1.55], 0.86, m * (zs < low_b + 0.2), seed=40,
          rivet_at=(-1.45, 1.45))
    # The zip under a storm flap.
    zip_front(f, c, nz, hz)
    flap = (x + 0.02) - 0.34
    m = fr * (np.abs(x) < 0.7) * (z < nz)
    cast_shadow(c, flap, m * (x > 0), 0.06, 0.2)
    c.g = np.where((flap < 0) & (x > -0.02) & (m > 0.5), BASE * 0.9, c.g)
    ink(c, flap, m)
    c.stitches(flap, z, -0.1, mask=m * (flap < 0))
    for k in range(5):
        c.button(x - 0.17, z - (nz - 0.4 - k * (nz - hz - 1.0) / 4), radius=0.075, mask=fr, holes=0)
    collar_band(f, c, ops, depth=0.55)
    d_n, a_n = opening_distance(f, ops, kind('neck'))
    channels(c, a_n, (d_n < 0.5) * 1.0, step=0.22, amount=0.7, stitched=False)
    # Pauldrons: three lames down each shoulder, the top one overlapping the next; a cop at each elbow.
    t, phi, r = f.arm()
    ua = np.linalg.norm(f.rig.tail('upper_arm.L') - f.rig.head('upper_arm.L'))
    b = np.radians(angle_gap(phi, 90.0)) * np.maximum(r, 0.4)
    sh = sl.on * (np.abs(b) < 1.8) * (t < 2.3)
    lames(c, f, b, -t, -1.3, 1.3, [0.45, -0.2, -0.85], 0.82, sh, r=0.26, seed=60, rivet_at=(-1.08, 1.08))
    be = np.radians(angle_gap(phi, 180.0)) * np.maximum(r, 0.4)
    el = sl.on * (np.abs(t - ua) < 1.0)
    sd = np.hypot((t - ua) / 1.0, be / 1.05) - 0.5
    hard_plate(c, f, sd, el, t - ua, 0.0, 0.5, wear_seed=70,
               rivets=[(be - 0.38, t - ua), (be + 0.38, t - ua)])
    channels(c, t, sl.on * (t > 1.9) * (np.abs(t - ua) > 0.6), step=0.4, amount=0.6, along=b)
    cuffs(f, c, ops, depth=0.5, rib=True)
    d, a = opening_distance(f, ops, kind('hem'))
    c.rib_band(d, a, 0.55)
    sleeve_wrinkles(f, c, sl, amount=0.5)


R_SHADE = 1.5


def inner_leg_shadows(f, c, t, phi, rr, knee, keep=1.0, amount=1.0, seed=11, strip=None):
    """The Meshy flak pants' painted shading down the legs (2026-12-06, Maru: more of its creases and inside-leg
    shadow, then "lots of small detailed streaks coming off a central shadow", not big lobes): a ragged toon shadow
    strip down the front-inner side of each leg, and many short streaks feathering off both its sides, each tapering
    to a point and sloping a little down, a thin ink whisker beside some of their tips; under it a faint shade along
    the inseam. Crisp-edged shapes, all one tone (overlaps don't darken further), as the image's are. keep: 0 where
    nothing is drawn (a knee cap); amount, how strong (the FlakPants' 1, lighter on thin cloth). In units round the
    leg from the inseam (+ toward the front; at a fixed radius R_SHADE, as the trouser legs stand 1.1-2.3 out from
    the bone, so the front is about 2.1 all the way down) and t down it."""
    if os.environ.get('TAILOR_INNER') == '0':     # TAILOR_INNER=0: painted without it, for before/after sheets
        return
    if strip is None:    # strip: the central strip drawn (TAILOR_STRIP=1), or the streaks alone (Maru's trial, 2026-12-06)
        strip = os.environ.get('TAILOR_STRIP') == '1'
    a = np.radians(angle_gap(phi, -90.0)) * R_SHADE
    # Only on the legs (a one-piece suit's arms are on the same sides, with t running on past the hip too).
    m = keep * smooth((t - 0.6) / 0.3 + 0.5) * amount * np.clip(f.leg_weight() * 2 - 0.5, 0, 1)
    c.shade(m * 0.10 * smooth((0.6 - np.abs(a)) / 0.3 + 0.5))           # the inseam's own soft shade
    # The central strip: its middle wanders from the crotch out over the front of the thigh, back in at the knee and
    # out a little down the shin; ragged in width.
    tk = [0.6, 1.4, 2.6, 4.0, knee, knee + 1.5, knee + 3.0, knee + 5.0]
    ak = [0.35, 0.8, 1.05, 0.8, 0.55, 0.7, 0.9, 0.8]
    mid = np.interp(t, tk, ak)
    hw = (0.28 * (0.45 + 1.1 * noise2(t, t * 0.0, 0.8, 1.0, seed=seed))
          + 0.08 * (noise2(t, a, 0.22, 0.3, seed=seed + 1) - 0.5))       # blotchy, its edge ragged
    # Narrower over the front of the thigh above the knee, its streaks shorter there (Maru: it bulged out there).
    def slim(tv):
        return 1 - 0.55 * np.exp(-((tv - 3.7) / 1.0) ** 2)
    hw = hw * slim(t)
    dark = smooth((hw - np.abs(a - mid)) / 0.03 + 0.5) if strip else np.zeros(len(t))
    inks = np.zeros(len(t))
    near = (m > 0) & (np.abs(a - mid) < 1.8)
    idx = np.nonzero(near)[0]
    aa, ta = a[idx], t[idx]
    dk, ik = np.zeros(len(idx)), np.zeros(len(idx))
    k = 0
    t0 = 0.9
    while t0 < knee + 4.6:
        k += 1
        h = [_hash(k, seed + j) for j in range(7)]
        t0 += 0.18 + 0.45 * h[0]                     # uneven spacing, some in clusters
        side = 1 if h[1] < 0.72 else -1              # mostly out over the front
        tr = t0
        c0 = float(np.interp(tr, tk, ak))
        root = (c0 if strip else c0 + side * 0.1 + (h[6] - 0.5) * 0.5, tr)   # no strip: starts scattered
        length = (0.45 + 0.95 * h[2] ** 1.5) * (1.0 if side > 0 else 0.6) * (float(slim(tr)) if strip else 1.0)
        ang = np.radians(-12 + 45 * h[3])            # mostly sloping down, a few up
        tip = (root[0] + side * length * np.cos(ang), root[1] + length * np.sin(ang))
        box = (np.abs(ta - (root[1] + tip[1]) / 2) < length) & (np.abs(aa - (root[0] + tip[0]) / 2) < length)
        if not box.any():
            continue
        tt, across, _ = stroke(aa[box], ta[box], root, tip, side * (0.12 if strip else 0.2) * (h[4] - 0.5))
        width = (0.09 + 0.13 * h[4]) * (1 - np.clip(tt, 0, 1)) ** 1.1 * ((tt > -0.3) & (tt < 1))
        if not strip:    # no strip to grow from: a slash, tapered at both ends, widest a third along
            width = (0.08 + 0.1 * h[4]) * np.sin(np.pi * np.clip(tt, 0, 1)) ** 0.8 \
                * (1 - 0.35 * np.clip(tt, 0, 1)) * ((tt > 0) & (tt < 1))
        dk[box] = np.maximum(dk[box], smooth((width - np.abs(across)) / 0.025 + 0.5))
        if h[5] > 0.55:     # a whisker out in the open cloth past the tip, roughly along it
            off = (h[6] - 0.5) * 0.3
            p0 = (tip[0] + side * (0.08 + 0.1 * h[6]), tip[1] + off)
            p1 = (p0[0] + side * (0.25 + 0.35 * h[2]), p0[1] + 0.05 + 0.1 * (h[3] - 0.3))
            box2 = (np.abs(aa - (p0[0] + p1[0]) / 2) < 0.6) & (np.abs(ta - p0[1]) < 0.4)
            if box2.any():
                tt, across, taper = stroke(aa[box2], ta[box2], p0, p1, 0.02)
                ik[box2] = np.maximum(ik[box2], line(across, 0.018 * taper + 1e-4) * taper)
    dark[idx] = np.maximum(dark[idx], dk)
    inks[idx] = ik
    c.shade(m * 0.30 * dark)
    c.shade(m * 0.5 * inks)


@design('FlakPants')
def flak_pants(f, c, ops):
    """Armoured cargo trousers, after the Meshy image they replace (2026-12-06, Maru: carry more of its detail over):
    belt loops and a fly; on each thigh's front-outer side a hip pocket under a wide flap (a pen pocket's flap beside
    it) above a long bellows cargo pocket with a box pleat, down to just over the knee; hard knee caps (a sewn-on rim
    round a darker shell, lit along its lower curve) held by a strap round the leg, buckled at the outseam; flap
    pockets at the back, stacked folds at the hems, creases behind the knees."""
    grain(f, c, 'twill', legs=True)
    x, y, z = f.p.T
    crotch_z = trouser_seams(f, c, top=2)
    waistband(f, c, ops, 0.55)
    wl = [o for o in ops if o.kind == 'waist']
    front_z = edge_at(wl[0], 'front')[2] if wl else z.max()
    fr, bk = front_mask(f), back_mask(f)
    w_d, _ = opening_distance(f, ops, kind('waist'))
    fly_w, fly_low = 0.42, crotch_z + 0.55
    fly = np.where(z > fly_low + fly_w, np.abs(x - fly_w), np.abs(np.hypot(x, z - (fly_low + fly_w)) - fly_w))
    on_fly = fr * ((w_d > 0.6) & (z > fly_low - 0.1) & (x > -0.05)).astype(float)
    c.stitches(fly, z + x, 0.0, mask=on_fly)
    c.stitches(fly, z + x, 0.12, mask=on_fly)
    t, phi, r = f.leg()
    rr = np.maximum(r, 0.4)
    out = np.radians(angle_gap(phi, 90.0)) * rr          # round from the outseam, + toward the back
    knee = np.linalg.norm(f.rig.tail('thigh.L') - f.rig.head('thigh.L'))
    below_band = smooth((w_d - 0.62) / 0.03 + 0.5)       # nothing drawn over the waistband
    # The cargo pockets, wrapped round the thigh's front-outer side (centred 40 degrees round from the front, as the
    # Meshy image's are, so they show from the front and the side alike). q round the leg (+ toward the back), v up.
    q = np.radians(angle_gap(phi, 40.0)) * rr
    v = -t
    hw = 1.05
    near = (np.abs(q) < hw + 0.5) * below_band
    # The hip pocket: a patch from just under the waistband to the crotch's height, its flap across the top, and a
    # narrower pen pocket's flap stitched over the front edge of it.
    h_top, h_low = 0.75, -1.05
    m = near * (v > h_low - 0.5) * (v < h_top + 0.5)
    hp = rounded_rect(q, v, -hw, hw, h_low, h_top + 0.4, 0.14)
    hp = np.maximum(hp, v - h_top)
    cast_shadow(c, hp, m, 0.06, 0.12)
    double_line(c, hp, m)
    hf = rounded_rect(q, v, -hw - 0.05, hw + 0.05, h_top - 0.62, h_top + 0.06, 0.1)
    cast_shadow(c, hf, m * (hp < 0), 0.09, 0.16)
    c.g = np.where((hf < 0) & (m > 0.5), c.g + (1 - c.g) * 0.14, c.g)
    double_line(c, hf, m)
    pen = rounded_rect(q, v, -hw + 0.12, -hw + 0.58, h_top - 0.95, h_top - 0.5, 0.06)
    pen = np.maximum(pen, -hf - 0.04)                    # tucked under the big flap's edge
    cast_shadow(c, pen, m * (hf > 0), 0.05, 0.12)
    double_line(c, pen, m * (hf > 0))
    for e in (-1, 1):
        c.button(q - e * 0.55 - 0.15, v - (h_top - 0.3), radius=0.07, mask=m, holes=0)
    # The long bellows pocket below it, to a hand over the knee pad: its gusset folds down the sides, a box pleat
    # down the middle, a flap with two snaps.
    l_top, l_low = -1.25, -3.65
    m = near * (v > l_low - 0.5) * (v < l_top + 0.5)
    pk = rounded_rect(q, v, -hw + 0.05, hw - 0.05, l_low, l_top + 0.3, 0.16)
    pk = np.maximum(pk, v - l_top)
    panel(c, pk, m, light=0.05)
    ink(c, pk + 0.13, m * (pk < 0) * (np.abs(q) > hw - 0.3), width=0.01, tone=0.45)    # the gussets' folds
    lf = rounded_rect(q, v, -hw, hw, l_top - 0.62, l_top + 0.06, 0.1)
    pleat = m * (pk < 0) * (lf > 0)
    for e in (-1, 1):
        ink(c, q - e * 0.28, pleat, width=0.011, tone=0.4)
    c.shade(pleat * 0.10 * smooth((0.28 - np.abs(q)) / 0.05 + 0.5) * (np.abs(q) > 0.2))
    cast_shadow(c, lf, m * (pk < 0), 0.09, 0.16)
    c.g = np.where((lf < 0) & (m > 0.5), c.g + (1 - c.g) * 0.12, c.g)
    double_line(c, lf, m)
    for e in (-1, 1):
        c.button(q - e * 0.6, v - (l_top - 0.3), radius=0.07, mask=m, holes=0)
    c.button(q + hw + 0.18, v - (l_low + 0.15), radius=0.06, mask=near, holes=0)       # a rivet by its front corner
    # The knee caps: a rim sewn on round a darker hard shell, the shell lit along its lower curve (it rounds forward
    # over the knee), cast shadows under both. fk round from the front, + to the outer side.
    fk = np.radians(angle_gap(phi, 0.0)) * rr
    pad_top, pad_low = knee - 1.6, knee + 0.85
    km = (np.abs(fk) < 1.6) * (t > pad_top - 0.6) * (t < pad_low + 0.6)
    kp = rounded_rect(fk, -t, -1.05, 1.05, -pad_low, -pad_top, 0.85)
    # The strap round the leg first, under the cap: dark webbing with inked edges, a buckle at the outseam.
    st, sh = knee - 0.82, 0.13
    sm = (np.abs(t - st) < 0.6) * (t > 1.0) * smooth((kp - 0.02) / 0.02 + 0.5)
    ssd = np.abs(t - st) - sh
    cast_shadow(c, ssd, sm * (t > st), 0.05, 0.18)
    c.g = np.where((ssd < 0) & (sm > 0.5), c.g * 0.62, c.g)
    ink(c, ssd, sm, width=0.016)
    c.stitches(np.abs(t - st) - sh + 0.05, out, 0.0, mask=sm * (ssd < 0), dash=0.1)
    buckle(c, out + 0.05, -(t - st), sm * (np.abs(out) < 0.4), w=0.34, h=0.34)
    panel(c, kp, km, light=0.05, shadow=0.22)
    shell = kp + 0.2
    c.g = np.where((shell < 0) & (km > 0.5), c.g * 0.74, c.g)
    c.light(km * (shell < 0) * 0.35 * smooth((t - (knee - 0.2)) / 0.35) * smooth(-shell / 0.1) * smooth((shell + 0.5) / 0.15))
    c.shade(km * (shell < 0) * 0.12 * smooth((knee - 0.95 - t) / 0.3) * smooth(-shell / 0.1))
    ink(c, shell, km, width=0.016)
    c.stitches(kp + 0.09, fk - t, 0.0, mask=km * (shell > 0) * (kp < 0), dash=0.1)
    # Back flap pockets.
    for sx in (1, -1):
        cx = sx * 1.4
        flap_pocket(f, c, cx, front_z - 1.2, 1.3, 1.3, flap=0.42, mask=bk * (np.abs(x - cx) < 1.1), anchored=False)
    d, a = opening_distance(f, ops, kind('leg', 'hem'))
    c.hem(d, a, depth=0.36, rows=2)
    trouser_wrinkles(f, c, ops, amount=1.3)
    inner_leg_shadows(f, c, t, phi, rr, knee, keep=smooth((kp - 0.05) / 0.03 + 0.5))
    # The Meshy image's extra folds: toon shadow bands where the cloth gathers under the knee cap and stacks above
    # the hem, each tapered across the front of the leg, an ink crease along some.
    hd = np.where(np.isfinite(d), d, 99)
    folds = [((-1.6, knee + 1.05), (1.4, knee + 1.0), 0.1, 0.14, t), ((-1.4, knee + 1.5), (1.0, knee + 1.6), -0.08, 0.09, t),
             ((-1.8, 0.62), (1.6, 0.55), 0.09, 0.12, -hd), ((-1.3, 1.05), (1.4, 1.1), -0.08, 0.09, -hd)]
    for p0, p1, bend, wd, along in folds:
        tt, across, taper = stroke(fk, along if along is t else hd, p0, p1, bend)
        c.shade(fr * 0.32 * smooth((wd * 1.4 * taper - np.abs(across)) / 0.04 + 0.5) * (taper > 0) * (kp > 0.05))
    for k in range(2):
        crease(c, t, fk, (knee + 1.0 + 0.5 * k, -1.2), (knee + 1.1 + 0.5 * k, 1.0), 0.1 * (-1) ** k,
               mask=fr * (np.abs(fk) < 1.6) * (kp > 0.05), dark=0.45)


class _On:
    """Stands in for a Sleeves where only .on is read (grain())."""
    def __init__(self, on):
        self.on = on


def _hash(k, seed):
    """A repeatable random number in [0, 1) for each integer k."""
    return np.mod(np.sin(k * 12.9898 + seed * 78.233) * 43758.5453, 1.0)


def quilt_at(c, s, seams, m, along, seed=0, rise=None, crease_mask=1.0):
    """Quilting at the places `seams` (rising) along s, drawn as the Meshy parka's are: each seam a solid ink line in
    a pinch of the mesh, a little wobbly and uneven in weight, with short tapered creases branching off it on either
    side where the padding is gathered into the seam (PUCKER_*), and the padding between shaded as channels() shades
    it. `along` is distance along the seams (units), for the wobble and the creases' spacing. Lines only where m.
    rise: how steeply s climbs across the surface (1 straight up it, 0 level), so a distance in s becomes one across the
    cloth: where a band's puff turns nearly level (by the armpit), a whole patch was within a little height of a seam
    and the creases smeared into rows of dashes; where it is under RISE_MIN the creases are left out. crease_mask
    leaves the creases out (not the seam) where other creases would cross them. Gives the distance to the nearest
    seam across the cloth."""
    seams = np.asarray(seams, float)
    k = np.clip(np.searchsorted(seams, s) - 1, 0, len(seams) - 2)
    lo, hi = seams[k], seams[k + 1]
    span = hi - lo
    fr = np.clip((s - lo) / span, 0.0, 1.0)
    c.shade(m * 0.16 * (1 - np.sin(np.pi * fr)) ** 3)
    c.light(m * 0.07 * np.sin(np.pi * fr) ** 6)
    near = np.where(fr < 0.5, s - lo, s - hi)   # signed distance to the nearest seam, in units
    if rise is not None:
        near = near / np.maximum(rise, RISE_MIN)
    which = np.where(fr < 0.5, k, k + 1) + seed * 31   # which seam, so each has its own creases
    close = m * (np.abs(near) < 0.5)
    wob = ((noise2(along, which * 1.0, 0.7, 1.0, seed=3) - 0.5) * 2 * SEAM_WOBBLE
           + (noise2(along, which * 1.0, 0.18, 1.0, seed=5) - 0.5) * SEAM_WOBBLE)
    weight = 0.75 + 0.5 * noise2(along, which * 1.0, 0.5, 1.0, seed=4)
    ink(c, near - wob, close * (np.abs(near) < 0.2), width=SEAM_INK, tone=SEAM_TONE)
    c.shade(close * 0.5 * line(near - wob, SEAM_INK * 1.8 * weight) * np.clip(weight - 0.9, 0, 1))   # heavier in places
    c.shade(close * 0.16 * bump(near - wob, 0.09))   # the pinch's soft shadow
    puckers(c, near, along, close * crease_mask, which, wob, rise)
    return np.abs(near)


def puckers(c, near, along, m, which, wob=0.0, rise=None, side=None, length_by=1.0, dark_by=1.0, soft_by=1.0):
    """Creases off an edge or seam (near == 0, signed): one to a cell PUCKER_STEP long `along` it, at a place, length,
    side and slant of its own (hashed by cell and `which`), tapered and a little curved, as the Meshy parka draws where
    the padding is gathered in. side +1 puts them all on the near > 0 side (off an edge, into the padding); None picks
    per crease (either side, now and then both). length_by, dark_by and soft_by scale the creases' lengths, their
    darkness, and how far their edges blur (wider and fainter, the same ink)."""
    cell0 = np.floor(along / PUCKER_STEP)
    # At least a texel across, lighter by as much (as ink() does): thinner, a slanted crease broke up into dots.
    unit = getattr(getattr(c.f, 'tx', None), 'unit', 0.0)
    width = max(PUCKER_WIDTH, 0.8 * unit) * soft_by
    dark = PUCKER_DARK * PUCKER_WIDTH / width * dark_by
    for dk in (-1, 0, 1):
        cell = cell0 + dk
        key = cell * 7.0 + which * 1013.0
        h1, h2, h3, h4 = (_hash(key, sd) for sd in (1, 2, 3, 4))
        a0 = (cell + 0.15 + 0.7 * h1) * PUCKER_STEP
        length = (PUCKER_SHORT + (PUCKER_LONG - PUCKER_SHORT) * h2 ** 1.5) * length_by
        if side is None:
            sides = np.where(h3 < 0.45, -1.0, np.where(h3 < 0.9, 1.0, 0.0))   # 0: both sides
            out = np.where(sides == 0, np.abs(near), near * sides)
        else:
            out = near * side
        tilt = (h4 - 0.5) * PUCKER_SLANT
        bend = (h1 - 0.5) * PUCKER_BEND   # each a little curved, as a fold is
        u = along - a0 - out * tilt - bend * out * out / length - wob
        taper = np.clip(1 - out / length, 0, 1) * (out > 0)
        mark = m * (np.abs(u) < 0.16) * (out < length)
        if rise is not None:
            mark = mark * smooth((rise - RISE_MIN) / 0.15)
        c.shade(mark * dark * line(u, width * (0.4 + 0.6 * taper)) * np.sqrt(taper))
        c.shade(mark * 0.12 * bump(u + 0.04, 0.06 * soft_by) * taper)


SEAM_INK = 0.014         # a seam's ink half width (units), and how far it wanders either way
SEAM_WOBBLE = 0.035
SEAM_TONE = 0.3         # the seam's ink, lighter than the outlines' (0 black)
PUCKER_STEP = 0.22       # units along a seam to each crease, and their lengths off it, half width and darkness
PUCKER_SHORT = 0.12
PUCKER_LONG = 0.6
PUCKER_WIDTH = 0.02
PUCKER_DARK = 0.5
PUCKER_SLANT = 1.1       # how far a crease leans along the seam per unit off it, either way
PUCKER_BEND = 0.5        # and how much it curves
STRIP_LEFT = -0.13       # the front strip's edges (x): the zip tape's edge on the left, the storm flap's edge on the right
STRIP_RIGHT = 0.34
STRIP_CREASE_LENGTH = 0.75   # the strip's creases against the seams': shorter, fainter and softer (Maru: they looked
STRIP_CREASE_DARK = 0.7      # sharper than the others)
STRIP_CREASE_SOFT = 1.5
FLAP_LEFT = -0.09        # the Parka's storm flap's left edge (x), over the zip's teeth (half width 0.07)
CREASE_CLEAR = 0.2       # creases off one line fade out from this far from another (units), over 0.2 more
RISE_MIN = 0.3           # quilt_at's least rise counted (and no creases below it)


def parka_quilt(f, c, ops, q):
    """The Parka on make_parka.py's mesh, which carries where its quilting is (its 'quilt' property): the lines drawn
    in the pinches between its baffles, round the trunk at its seam heights and round each sleeve at its seam rings, so
    paint and shape agree. A texel is on a sleeve if it is within that sleeve's radius of its axis and faces out from
    it (the barrel inside a sleeve's root is hidden by it; the barrel's side showing beside the root faces along the
    arm, and painted as sleeve it took the creases as rows of dashes). No set-in seam: the sleeves come out of the barrel."""
    x, y, z = f.p.T
    on = np.zeros(len(x), bool)
    sleeve_t = np.zeros(len(x))
    sleeve_end = np.zeros(len(x))
    sleeve_phi = np.zeros(len(x))
    sleeve_rise = np.ones(len(x))
    seams_of = []
    for sv in q['sleeves']:
        start, axis = np.array(sv['start']), np.array(sv['axis'])
        rings = np.array(sv['rings'], float)
        d = f.p - start
        t = d @ axis
        r = np.linalg.norm(d - np.outer(t, axis), axis=1)
        here = (t > rings[0, 0]) & (t <= rings[-1, 0] + 0.1) & (r < np.interp(t, rings[:, 0], rings[:, 1]) + 0.25)
        here &= np.sign(x) == np.sign(start[0])
        here &= np.abs(f.n @ axis) < 0.6   # a sleeve faces out from the arm; the barrel's side by its root faces along it
        up = np.array([0.0, 0.0, 1.0]) - axis * axis[2]
        up /= np.linalg.norm(up)
        across = np.cross(axis, up)
        phi = np.arctan2(d @ across, d @ up)
        on |= here
        sleeve_t = np.where(here, t, sleeve_t)
        sleeve_end = np.where(here, rings[-1, 0], sleeve_end)
        sleeve_phi = np.where(here, phi, sleeve_phi)
        sleeve_rise = np.where(here, np.sqrt(np.clip(1 - (f.n @ axis) ** 2, 0, 1)), sleeve_rise)
        seams_of.append((here, rings[rings[:, 2] > 0, 0][:-2] if (rings[:, 2] > 0).sum() > 3 else rings[rings[:, 2] > 0, 0]))
    grain(f, c, 'nylon', sleeves=_On(on))
    trunk = (~on).astype(float)
    top = q['collar_z']
    seams = list(q['trunk_seams'])
    around = np.arctan2(x, -(y - f.centre_y(z))) * 2.6   # roughly distance round the barrel
    rise_z = np.sqrt(np.clip(1 - f.n[:, 2] ** 2, 0, 1))   # how steeply height climbs across the cloth
    hem = [o for o in ops if o.kind == 'hem']
    hz = hem[0].centre[2] if hem else z.min()
    fr = front_mask(f, 0.3)
    # The front strip (the zip's tape and the storm flap over it): the band seams stop at it, as the Meshy parka's stop
    # at its zip, and its long edges pucker into the padding either side.
    span = fr * (z < z.max() - 0.15) * (z > hz)
    strip = span * (x > STRIP_LEFT) * (x < STRIP_RIGHT)
    rise_x = np.sqrt(np.clip(1 - f.n[:, 0] ** 2, 0, 1))
    edge_d = np.minimum(np.abs(x - STRIP_LEFT), np.abs(x - STRIP_RIGHT)) / np.maximum(rise_x, RISE_MIN)
    # Each set of creases fades out where it nears the other's line: a seam's run up and down, the strip's across, and
    # crossing they muddled which way the surface turns.
    near_strip = span * (1 - smooth((edge_d - CREASE_CLEAR) / 0.2)) * (x > STRIP_LEFT - 0.6) * (x < STRIP_RIGHT + 0.6)
    seam_d = quilt_at(c, z, seams, trunk * (z < top) * (1 - strip), around, rise=rise_z, crease_mask=1 - near_strip)
    off_seams = smooth((seam_d - CREASE_CLEAR) / 0.2)
    for k, (edge, side) in enumerate(((STRIP_LEFT, -1.0), (STRIP_RIGHT, 1.0))):
        near = (x - edge) / np.maximum(rise_x, RISE_MIN)
        m = span * trunk * (z < top) * (np.abs(near) < 0.7)
        c.shade(m * 0.16 * bump(near, 0.09) * (near * side > 0))   # the soft shadow the band seams have
        puckers(c, near, z, m * off_seams, 900 + k, rise=rise_x, side=side,
                length_by=STRIP_CREASE_LENGTH, dark_by=STRIP_CREASE_DARK, soft_by=STRIP_CREASE_SOFT)
    for n, (here, ts) in enumerate(seams_of):   # the sleeve's seams up to the cuff (its last two rings are the cuff's)
        quilt_at(c, sleeve_t, list(ts), here * (sleeve_t < ts[-1]) * 1.0, sleeve_phi * 1.4, seed=n + 1,
                 rise=sleeve_rise)
    # Cuffs: a rib band from each sleeve's end to its last seam.
    c.rib_band(np.where(on, sleeve_end - sleeve_t, 99), sleeve_phi * 0.5, 0.55)
    h_d, h_a = opening_distance(f, hem, lambda o: True)
    c.rib_band(h_d, h_a, 0.55)
    # The collar above the barrel's last seam, its seam inked.
    cl = z - top
    c.shade((cl > 0) * 0.04 * trunk)
    ink(c, cl, (np.abs(cl) < 0.3) * trunk)
    zip_front(f, c, z.max() - 0.15, hz, stitched=False)
    flap = (x + 0.02) - 0.34
    m = fr * (np.abs(x) < 0.7) * trunk
    cast_shadow(c, flap, m * (x > 0), 0.06, 0.18)
    # The flap reaches over the zip's teeth (from -0.02 they showed beside it as a dotted line), a sliver of tape left.
    c.g = np.where((flap < 0) & (x > FLAP_LEFT) & (m > 0.5), BASE * 0.92, c.g)
    ink(c, flap, m)
    ink(c, x - FLAP_LEFT, m * (flap < 0), width=0.01, tone=0.4)
    for k in range(5):
        c.button(x - 0.17, z - (z.max() - 0.6 - k * (z.max() - hz - 1.4) / 4), radius=0.07, mask=fr * trunk, holes=0)


@design('Parka')
def parka(f, c, ops):
    """A puffer parka: ripstop nylon quilted in level baffles round the trunk and rings round the sleeves, a zip under
    a storm flap, a high collar, rib cuffs and a rib hem. On make_parka.py's mesh (its 'quilt' property) the quilting
    follows the mesh's own baffles (parka_quilt); otherwise it is drawn at its own spacing."""
    if f.extras.get('quilt'):
        import json
        return parka_quilt(f, c, ops, json.loads(f.extras['quilt']))
    sl = Sleeves(f)
    grain(f, c, 'nylon', sleeves=sl)
    x, y, z = f.p.T
    t, phi, r = f.arm()
    on = sl.on.astype(float)
    hem = [o for o in ops if o.kind == 'hem']
    h_d, h_a = opening_distance(f, hem, lambda o: True)
    hz = hem[0].centre[2] if hem else z.min()
    channels(c, z - hz - 0.55, (1 - on) * (z < 19.3) * 1.0, step=0.8, along=x)
    ua = np.linalg.norm(f.rig.tail('upper_arm.L') - f.rig.head('upper_arm.L'))
    fa = np.linalg.norm(f.rig.tail('forearm.L') - f.rig.head('forearm.L'))
    end = float(np.percentile(t[sl.on], 99.5)) if sl.on.any() else ua + fa
    channels(c, t, on * (t < end - 0.55), step=0.7, along=phi * 0.03)
    c.seam(np.abs(sl.sd), sl.along, signed=-sl.sd, mask=(np.abs(x) > 1.5) * np.isfinite(sl.sd) * 1.0)
    # Cuffs: a rib band at each sleeve's end.
    cd = end - t
    c.rib_band(np.where(sl.on, cd, 99), phi * 0.03, 0.55)
    c.rib_band(h_d, h_a, 0.55)
    # The high collar above the shoulders, its seam inked.
    cl = z - 19.3
    c.shade((cl > 0) * 0.04 * (1 - on))
    ink(c, cl, (np.abs(cl) < 0.3) * (1 - on))
    fr = front_mask(f, 0.3)
    zip_front(f, c, z.max() - 0.15, hz)
    flap = (x + 0.02) - 0.34
    m = fr * (np.abs(x) < 0.7)
    cast_shadow(c, flap, m * (x > 0), 0.06, 0.18)
    # The flap reaches over the zip's teeth (from -0.02 they showed beside it as a dotted line), a sliver of tape left.
    c.g = np.where((flap < 0) & (x > FLAP_LEFT) & (m > 0.5), BASE * 0.92, c.g)
    ink(c, flap, m)
    ink(c, x - FLAP_LEFT, m * (flap < 0), width=0.01, tone=0.4)
    for k in range(5):
        c.button(x - 0.17, z - (z.max() - 0.6 - k * (z.max() - hz - 1.4) / 4), radius=0.07, mask=fr, holes=0)


@design('Vacsuit')
def vacsuit(f, c, ops):
    """A vacsuit: panel seams, sealed rings at the neck, wrists and ankles, darker gloves and boots beyond them with
    soles, a chest unit with vents and a port, a belt, pads on the knees and elbows, a pocket on the right thigh."""
    sl = Sleeves(f)
    grain(f, c, 'canvas', sleeves=sl)
    x, y, z = f.p.T
    cz = chest_z(f)
    hip = f.rig.head('thigh.L')[2]
    top_seams(f, c, sl, top=1)
    leg_seams(c, f, hip - 0.6, top=1)
    sd, along = centre_line(f)
    c.seam(np.abs(sd), along, signed=sd, mask=smooth((hip - 0.3 - z) / 0.3 + 0.5))
    t, phi, r = f.arm()
    ua = np.linalg.norm(f.rig.tail('upper_arm.L') - f.rig.head('upper_arm.L'))
    fa = np.linalg.norm(f.rig.tail('forearm.L') - f.rig.head('forearm.L'))
    wrist = ua + fa
    z0 = z.min()
    ankle = z0 + 2.7

    def ring(sd_, m):
        c.g = np.where((np.abs(sd_) < 0.18) & (m > 0.5), c.g * 0.7, c.g)
        ink(c, np.abs(sd_) - 0.18, m * (np.abs(sd_) < 0.4))
        c.light(m * 0.35 * line(sd_ - 0.06, 0.03))
        ink(c, sd_, m * (np.abs(sd_) < 0.2), width=0.008, tone=0.4)
    arm = sl.on.astype(float)
    ring(t - wrist, arm)
    c.mul(np.where(arm * (t > wrist + 0.18) > 0.5, 0.72, 1.0))
    legm = (np.abs(x) > 0.3) * (z < hip - 1.0)
    ring(z - ankle, legm * 1.0)
    c.mul(np.where(legm * (z < ankle - 0.18) > 0.5, 0.72, 1.0))
    sole(c, f, z0, top=0.32, welt=False, dark=0.6)
    d, a = opening_distance(f, ops, kind('neck'))
    c.g = np.where(d < 0.4, c.g * 0.72, c.g)
    ink(c, d - 0.4, (d < 0.7) * 1.0)
    c.light(0.35 * line(d - 0.15, 0.04))
    xs, zs = surf(f)
    fr, bk = front_mask(f, 0.3), back_mask(f, 0.3)
    # The chest unit: a rounded box with vents and a round port.
    box = rounded_rect(xs, zs, -0.95, 0.95, cz - 0.3, cz + 0.85, 0.2)
    m = fr * (np.abs(xs) < 1.4) * (np.abs(zs - cz - 0.3) < 1.2)
    panel(c, box, m, light=0.08)
    for k in range(4):
        ink(c, zs - (cz + 0.05 + 0.13 * k), m * (box < -0.1) * (xs < 0.15), width=0.016, tone=0.3)
    pr = np.hypot(xs - 0.5, zs - (cz + 0.3))
    c.g = np.where((pr < 0.22) & (m > 0.5), c.g * 0.55, c.g)
    ink(c, pr - 0.22, m, width=0.016)
    ink(c, pr - 0.12, m, width=0.01, tone=0.4)
    # A tank pack's mounting plate on the back.
    plate = rounded_rect(xs, zs, -1.2, 1.2, cz - 1.6, cz + 0.9, 0.25)
    panel(c, plate, bk * (np.abs(xs) < 1.6), light=0.06)
    # The belt with its buckle.
    zb = hip + 1.6
    bsd = np.abs(z - zb) - 0.25
    trunk = (~sl.on).astype(float) * (z > zb - 1)
    cast_shadow(c, bsd, trunk * (z < zb), 0.07, 0.2)
    c.g = np.where((bsd < 0) & (trunk > 0.5), c.g * 0.8, c.g)
    ink(c, bsd, trunk * (np.abs(bsd) < 0.2))
    buckle(c, xs, zs - zb, fr * (np.abs(xs) < 0.5) * (np.abs(zs - zb) < 0.5), w=0.5, h=0.42)
    # Pads.
    lt, lphi, lr = f.leg()
    knee = np.linalg.norm(f.rig.tail('thigh.L') - f.rig.head('thigh.L'))
    fk = np.radians(angle_gap(lphi, 0.0)) * np.maximum(lr, 0.4)
    kp = rounded_rect(fk, lt, -0.7, 0.7, knee - 0.8, knee + 0.8, 0.35)
    panel(c, kp, (np.abs(fk) < 1.2) * (np.abs(lt - knee) < 1.3) * legm)
    be = np.radians(angle_gap(phi, 180.0)) * np.maximum(r, 0.4)
    ep = rounded_rect(t, be, ua - 0.5, ua + 0.55, -0.55, 0.55, 0.3)
    panel(c, ep, arm * (np.abs(t - ua) < 1.0))
    # The thigh pocket, on the right thigh's outside.
    out = np.radians(angle_gap(lphi, 90.0)) * np.maximum(lr, 0.4)
    pk = rounded_rect(out, -lt, -0.6, 0.6, -knee * 0.4 - 1.4, -knee * 0.4, 0.15)
    m = (x < 0) * (np.abs(out) < 1.0) * (lt < knee) * legm
    panel(c, pk, m)
    ink(c, -lt + knee * 0.4 + 0.35, m * (pk < 0), width=0.014)
    sleeve_wrinkles(f, c, sl, amount=0.4)
    trouser_wrinkles(f, c, [o for o in ops], amount=0.3)


@design('ShirtRuffle')
def ruffle_shirt(f, c, ops):
    """A frilled shirt: a jabot of pleated frills down the front and frills at the cuffs, a collar stand, set-in
    sleeves, a back yoke, buttons below the jabot."""
    sl = Sleeves(f)
    grain(f, c, 'poplin', sleeves=sl)
    top_seams(f, c, sl, top=1)
    x, y, z = f.p.T
    cz = chest_z(f)
    back_yoke(f, c, cz + 1.6)
    neck = [o for o in ops if o.kind == 'neck' and o.centre[1] > -0.5]
    collar_band(f, c, neck, depth=0.42) if neck else None
    # The frills: the open edges in front of the chest and beyond the wrists, pleated (light and dark folds along
    # the edge, inked in the valleys), their edge rolled.
    frills = [o for o in ops if (o.kind in ('edge', 'neck') and o.centre[1] < -0.5) or
              (o.kind == 'sleeve' and abs(o.centre[0]) > 7.55)]
    d, a = opening_distance(f, frills, lambda o: True, reach=0.9)
    near = np.isfinite(d) * smooth((0.85 - np.where(np.isfinite(d), d, 9)) / 0.2)
    ph = np.mod(a, 0.26) / 0.26
    c.shade(near * 0.16 * (0.5 + 0.5 * np.cos(2 * np.pi * ph)))
    c.light(near * 0.10 * smooth(np.sin(2 * np.pi * ph)))
    ink(c, (ph - 0.5) * 0.26, near * smooth((0.6 - np.where(np.isfinite(d), d, 9)) / 0.2), width=0.01, tone=0.5)
    c.hem(d, a, depth=0.12, rows=1)
    ends = [o for o in ops if o.kind == 'sleeve' and abs(o.centre[0]) <= 7.55] + \
        [o for o in ops if o.kind == 'hem']
    d, a = opening_distance(f, ends, lambda o: True)
    c.hem(d, a, depth=0.22, rows=1)
    hz = hem_front_z(ops)
    placket(f, c, 17.6, hz, buttons=4)
    sleeve_wrinkles(f, c, sl, amount=0.6)
    trunk_wrinkles(f, c, ops, amount=0.5)
