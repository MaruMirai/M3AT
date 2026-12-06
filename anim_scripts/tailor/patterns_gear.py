"""The tailor's headwear without UVs and its flat-coloured gear (2026-12-05, the rest of the checklist). Paint these from
unwrap_gear.py's copies with tailor.py --colour: each part's colour comes from the copy's own image (f.base), so these
designs draw only the tones (seams, stitching, engraving, grain), and tell a dark strap from a pale pouch by it.
"""
import math

import numpy as np

from cloth import rounded_rect, line, smooth, bump, ink, crease, noise2, noise3, BASE
from patterns import design, cast_shadow
from patterns_hats import head_frame, round_from, seg_distance, mesh_creases, fur, rivet, straw
from patterns_more import bound_edge, motif_band, whip_stitch, buckle
import fabric


# ------------------------------------------------------------------------------------------------------- the mesh's parts
OPENING_LEAST = 5.0


class Mesh:
    """The garment's connected pieces and its edges: open ones, and folds sharper than an angle."""

    def __init__(self, f):
        g = f.tx.g
        w = g.welded()
        P = np.zeros((w.max() + 1, 3))
        P[w] = g.pos
        T = w[g.tri]
        parent = list(range(len(P)))

        def root(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for a, b, c in T:
            parent[root(a)] = root(b)
            parent[root(b)] = root(c)
        comp = np.array([root(t[0]) for t in T])
        self.f, self.P, self.T = f, P, T
        self.comp = comp[f.tx.tri]
        self.parts = []
        for k in np.unique(comp):
            tri = T[comp == k]
            v = P[np.unique(tri)]
            self.parts.append((k, len(tri), v.min(0), v.max(0)))
        self.parts.sort(key=lambda q: -q[1])
        edges = {}
        for a, b, c in T:
            for x, y in ((a, b), (b, c), (c, a)):
                edges[(min(x, y), max(x, y))] = edges.get((min(x, y), max(x, y)), 0) + 1
        E = np.array([e for e, n in edges.items() if n == 1], int).reshape(-1, 2)
        # A tiny gap left in a mesh (under OPENING_LEAST round) is no opening to hem.
        top = list(range(len(P)))

        def end(i):
            while top[i] != i:
                top[i] = top[top[i]]
                i = top[i]
            return i
        for x, y in E:
            top[end(x)] = end(y)
        length = {}
        for x, y in E:
            length[end(x)] = length.get(end(x), 0.0) + np.linalg.norm(P[x] - P[y])
        E = np.array([e for e in E if length[end(e[0])] >= OPENING_LEAST], int).reshape(-1, 2)
        n = len(f.p)
        if len(E):
            self.d_open, self.a_open = seg_distance(f.p, P[E[:, 0]], P[E[:, 1]], 2.5)
        else:
            self.d_open, self.a_open = np.full(n, np.inf), np.zeros(n)

    def on(self, k):
        return (self.comp == k) * 1.0

    def mid(self, k):
        for q in self.parts:
            if q[0] == k:
                return (q[2] + q[3]) / 2

    def box(self, k):
        for q in self.parts:
            if q[0] == k:
                return q[2], q[3]


def near(d, reach=99.0):
    return np.where(np.isfinite(d), d, reach)


def tone_of(f):
    return f.base.mean(1)


class Loop:
    """A band that goes round something (a hairband, a strap over a shoulder and under the other arm): the plane that
    fits it best, so s is the distance round, w across the band and out the distance from the loop's middle."""

    def __init__(self, f, mask):
        p = f.p[mask > 0.5]
        c = (p.min(0) + p.max(0)) / 2
        _, _, vt = np.linalg.svd(p - p.mean(0), full_matrices=False)
        a, b, n = vt
        q = f.p - c
        x, y = q @ a, q @ b
        self.out = np.hypot(x, y)
        self.s = np.arctan2(y, x) * np.median(self.out[mask > 0.5])
        self.w = q @ n
        rad = (np.outer(x, a) + np.outer(y, b)) / np.maximum(self.out, 1e-6)[:, None]
        self.outward = (f.n * rad).sum(1)


# --------------------------------------------------------------------------------------------------------- materials
def weave(c, f, m, kind='canvas', scale=1.0):
    z, az, r = head_frame(f)
    k = fabric.FABRICS[kind](z / scale, np.radians(az) * np.maximum(r, 0.5) / scale, f.p)
    c.g *= np.where(m > 0.5, k, 1.0)


def soft_folds(c, f, m, s, t, count=9, strength=0.16, seed=3):
    """Hanging folds: shaded troughs and lit ridges along t, spaced round s, wandering."""
    wob = noise3(f.p + seed, 1.4) - 0.5
    k = np.sin(s * count + wob * 1.3)
    deep = noise3(f.p + 2 * seed, 2.0)
    c.shade(m * strength * np.clip(k, 0, 1) ** 3 * (0.4 + deep))
    c.light(m * strength * 0.5 * np.clip(-k, 0, 1) ** 4)


def edge_hem(c, M, depth=0.34, mask=1.0, rows=2):
    d, a = near(M.d_open), M.a_open
    m = np.ones(len(d)) * mask
    c.shade(m * 0.25 * smooth(1 - d / 0.07))
    ink(c, d - depth, m * (d < depth + 0.2), width=0.014, tone=0.4)
    cast_shadow(c, d - depth, m * (d < depth + 0.2), 0.09, 0.16, line=0.014)
    for k in range(rows):
        c.stitches(d, a, depth * (0.62 - 0.32 * k), mask=m, dash=0.16)


def polished(c, f, m, seed=0, tone=1.0):
    """Polished metal: broad bands of sheen with a hard glint, the underside darker, fine scratches."""
    nx, ny, nz = f.n.T
    band = np.sin(np.arctan2(nx, -ny) * 3.0 + nz * 2.5 + seed)
    k = tone * (0.93 + 0.07 * band + 0.05 * nz)
    c.g = np.where(m > 0.5, c.g * k, c.g)
    c.glint(m * 0.22 * np.clip(band, 0, 1) ** 8)
    q = noise2(f.p[:, 0] + f.p[:, 1], f.p[:, 2], 0.9, 0.04, 51 + seed)
    c.light(m * 0.2 * line(q - 0.5, 0.008) * (noise3(f.p + seed, 0.5) > 0.6))


def gem(c, du, dv, m, rx=0.24, ry=0.3):
    """A cut stone in a raised setting: dark body, a bright facet high on one side."""
    r = np.hypot(du / rx, dv / ry) - 1
    sd = r * min(rx, ry)
    cast_shadow(c, sd - 0.06, m, 0.06, 0.3)
    c.light(m * 0.35 * (sd > 0) * (sd < 0.07))
    ink(c, sd - 0.07, m, width=0.014)
    c.g = np.where((sd < 0) & (m > 0.5), BASE * (0.40 + 0.25 * smooth(-dv / ry + 0.2)), c.g)
    ink(c, sd, m, width=0.016)
    fac = np.hypot((du + rx * 0.32) / rx, (dv - ry * 0.34) / ry) - 0.3
    c.light(m * 0.9 * smooth(-fac * 6) * (sd < 0))
    ink(c, (np.abs(du / rx) + np.abs(dv / ry) - 0.7) * min(rx, ry), m * (sd < 0), width=0.007, tone=0.6)


def engraved(c, sd, m, width=0.022):
    """A cut line in metal: dark, with a lit lip below it."""
    ink(c, sd, m, width=width, tone=0.4)
    c.light(m * 0.45 * line(sd - width * 2.2, width * 0.9))


def satin(c, f, m, across, half):
    """A satin ribbon: a soft sheen down its middle, its edges rolled darker."""
    c.light(m * 0.7 * bump(across - half * 0.25, half * 0.35))
    c.shade(m * 0.22 * smooth((np.abs(across) - half * 0.55) / (half * 0.45)))


# ----------------------------------------------------------------------------------------------------- cloth headwear
@design('headwrap')
def headwrap(f, c, ops):
    """A long cloth wound round the head: two sets of turns crossing at the front, each turn's edge casting on the one
    below, a loose weave."""
    M = Mesh(f)
    one = np.ones(len(f.p))
    weave(c, f, one, 'canvas', 1.0)
    x, y, z = f.p.T
    front = x >= 0
    # Turns: level planes tilted one way on each side of the head, meeting in a V at the front.
    h = z + np.where(front, 1.0, -1.0) * 0.38 * x + 0.16 * (y - 0.3) + 0.14 * (noise3(f.p, 2.0) - 0.5)
    step = 1.7
    k = np.mod(h, step) / step
    c.shade(0.24 * smooth((k - 0.55) / 0.45))        # each turn rolls under the one above
    c.light(0.35 * bump(k - 0.16, 0.13))
    ink(c, np.minimum(k, 1 - k) * step, one, width=0.014, tone=0.45)
    for off, n in ((0.38, 3), (0.68, 7)):             # creases pulled along a turn, broken
        run = noise3(f.p + n, 1.3) > 0.55
        c.shade(0.2 * run * line((k - off) * step + 0.25 * (noise3(f.p + 3 * n, 1.6) - 0.5), 0.035))
    edge_hem(c, M, 0.3, rows=1)


def cowl(f, c, band=True, folds=0.2):
    M = Mesh(f)
    one = np.ones(len(f.p))
    weave(c, f, one, 'canvas', 1.0)
    z, az, r = head_frame(f)
    soft_folds(c, f, (z < 26.5) * smooth((26.5 - z) / 2.0), np.radians(az), z, count=11, strength=folds)
    return M, z, az, r


@design('broadwrap')
def broadwrap(f, c, ops):
    """A desert wrap: hanging folds, a twisted cord bound round the brow, the face opening and the shoulder edge turned
    and trimmed with a woven stripe."""
    M, z, az, r = cowl(f, c)
    d, a = near(M.d_open), M.a_open
    motif_band(c, d, a, 0.26, 0.62, motif='zigzag', period=0.5)
    edge_hem(c, M, 0.2, rows=1)
    # The cord round the head, two twisted strands.
    sd = z - (27.1 - 0.18 * (1 - np.cos(np.radians(az))))
    on = (np.abs(sd) < 0.27) * 1.0
    cu = np.radians(az) * 4.8
    for centre in (0.13, -0.13):
        k = sd - centre
        tw = np.mod((cu + k * 1.2) / 0.28, 1.0)
        in_ = (np.abs(k) < 0.125) * 1.0
        c.g = np.where(in_ > 0.5, BASE * (0.52 + 0.2 * np.cos(k / 0.125 * 1.4)), c.g)
        ink(c, (np.abs(tw - 0.5) - 0.42) * 0.28, in_, width=0.014)
        ink(c, np.abs(k) - 0.125, one_like(f), width=0.012)
    cast_shadow(c, -sd - 0.26, 1 - on, 0.16, 0.25)


def one_like(f):
    return np.ones(len(f.p))


def hood_seam(c, f):
    x, y, z = f.p.T
    top = ((z > 27.5) | (y > 1.5)) * 1.0
    c.seam(np.abs(x), y + z, top=0, mask=top)
    c.stitches(np.abs(x), y + z, 0.16, mask=top)


@design('hatHood')
def hat_hood(f, c, ops):
    """A cloth hood: a seam over the crown, the face opening turned and twin stitched, the shoulder cape hemmed, a seam
    where the hood joins it."""
    M, z, az, r = cowl(f, c, folds=0.15)
    hood_seam(c, f)
    edge_hem(c, M, 0.42)
    c.seam(z - 20.55, np.radians(az) * 3.0, top=1, mask=(z < 21.4) * 1.0, signed=20.55 - z)


@design('ceremonialCultistMask')
def ceremonial_cultist(f, c, ops):
    """The cult's ceremonial hood: heavy cloth with a woven band of diamonds round every edge and a sigil on the brow;
    the dark mask inside carved with brow ridges and grooves, its eye holes rimmed with a pale line."""
    M, z, az, r = cowl(f, c, folds=0.2)
    dark = (tone_of(f) < 0.5) * 1.0
    cloth = 1 - dark
    hood_seam(c, f)
    d, a = near(M.d_open), M.a_open
    motif_band(c, d, a, 0.3, 0.86, motif='diamond', mask=cloth, period=0.62)
    edge_hem(c, M, 0.22, mask=cloth, rows=1)
    # The sigil: an eye in a ring with rays, on the hood over the brow.
    x = f.p[:, 0]
    front = cloth * (f.p[:, 1] < -1.5)
    du, dv = x, z - 28.0
    rr = np.hypot(du, dv)
    ink(c, rr - 0.72, front, width=0.03)
    eye = np.hypot(du, np.abs(dv) + 0.38) - 0.66
    ink(c, eye, front * (rr < 0.7), width=0.022)
    c.shade(front * 0.7 * smooth((0.14 - rr) / 0.03))
    ang = np.arctan2(du, dv)
    c.shade(front * 0.6 * ((rr > 0.86) & (rr < 1.2)) * smooth((0.035 - np.abs(np.mod(ang + math.pi / 8, math.pi / 4) - math.pi / 8) * rr) / 0.01))
    # The mask: the eye holes' rims, grooves down the cheeks and bridge, and its own folds.
    de = d
    c.glint(dark * 0.30 * line(de - 0.12, 0.035))
    c.glint(dark * 0.14 * line(de - 0.34, 0.02))
    dc, ac = mesh_creases(f, 28.0)
    c.glint(dark * 0.16 * line(near(dc), 0.028))
    ax = np.abs(x)
    for k in range(3):
        sd = ax - (1.0 + 0.45 * k) - 0.35 * (23.0 - z)
        c.glint(dark * 0.18 * line(sd, 0.03) * ((z < 22.2 - 0.2 * k) & (z > 20.4)))
    c.glint(dark * 0.2 * line(ax, 0.03) * ((z > 23.4) & (z < 25.4)))


@design('clothMask')
def cloth_mask(f, c, ops):
    """A sewn face mask: three pressed pleats, a centre seam, edges bound and stitched."""
    M = Mesh(f)
    one = one_like(f)
    weave(c, f, one, 'poplin', 1.0)
    x, y, z = f.p.T
    front = (np.abs(x) < 3.0) * (y < -1.5)
    for k, zz in enumerate((20.35, 20.95, 21.55)):
        sd = z - zz - 0.04 * x * x * 0.4
        ink(c, sd, front, width=0.016, tone=0.36)
        c.shade(front * 0.22 * smooth((sd + 0.28) / 0.28) * (sd < 0))
        c.light(front * 0.5 * bump(sd - 0.1, 0.07))
    bound_edge(c, near(M.d_open), M.a_open, width=0.26)


@design('flophat')
def flop_hat(f, c, ops):
    """A slouched cloth cap: six panels seamed to a covered button on top, a stitched headband round the opening."""
    M = Mesh(f)
    one = one_like(f)
    weave(c, f, one, 'twill', 1.0)
    z, az, r = head_frame(f)
    d, a = near(M.d_open), M.a_open
    panel = np.radians(np.abs(np.mod(az + 30, 60) - 30)) * np.maximum(r, 0.2)
    upper = (d > 0.9) * 1.0
    c.seam(panel, z, top=1, mask=upper)
    top = f.n[:, 2] > 0.8
    tx, ty = 0.0, -0.29
    rt = np.hypot(f.p[:, 0] - tx, f.p[:, 1] - ty)
    m = (rt < 0.8) * (z > 28.5) * 1.0
    c.g = np.where((rt < 0.36) & (m > 0.5), BASE * (0.8 + 0.15 * (0.36 - rt)), c.g)
    ink(c, rt - 0.36, m, width=0.018)
    cast_shadow(c, rt - 0.36, m, 0.12, 0.25)
    band = d - 0.72
    c.mul(0.9, d < 0.72)
    ink(c, band, (d < 1.0) * 1.0, width=0.018)
    cast_shadow(c, band, (d < 1.0) * 1.0, 0.12, 0.2)
    c.stitches(d, a, 0.14, dash=0.16)
    c.stitches(d, a, 0.56, dash=0.16)
    soft_folds(c, f, (d > 0.8) * 0.6, np.radians(az), z, count=5, strength=0.12)


@design('slicecap')
def slice_cap(f, c, ops):
    """A small slanted cap: two panels seamed along its middle, its edge bound, a little button."""
    M = Mesh(f)
    one = one_like(f)
    weave(c, f, one, 'twill', 1.0)
    d, a = near(M.d_open), M.a_open
    bound_edge(c, d, a, width=0.3)
    x, y, z = f.p.T
    sd = x - 2.2 - 0.12 * (y - 0.4)
    c.seam(np.abs(sd), y + z, top=1, mask=(d > 0.3) * 1.0)
    m = one * (z > 27.5)
    rr = np.hypot(sd, y - 0.4)
    rivet(c, sd, y - 0.4, m * (rr < 0.5), r=0.2)


@design('blindfold')
def blindfold(f, c, ops):
    """A band of cloth tied over the eyes: pressed creases running round it, both edges stitched, a knot's tucks at the
    back."""
    M = Mesh(f)
    one = one_like(f)
    weave(c, f, one, 'poplin', 1.0)
    d, a = near(M.d_open), M.a_open
    x, y, z = f.p.T
    az = np.arctan2(x, -(y + 0.29))
    wob = noise3(f.p, 1.2) - 0.5
    mid = 23.0 + 0.9 * (1 - np.cos(az)) * 0.5
    for off in (-0.35, 0.25):
        sd = z - mid - off - 0.4 * wob
        k = np.clip(noise3(f.p + 9 * off, 1.6) * 2 - 0.5, 0, 1)
        c.shade(0.28 * k * line(sd, 0.05))
        c.light(0.4 * k * bump(sd - 0.12, 0.07))
    back = (y > 3.5) * 1.0
    for s in (-1, 1):
        for dz in (-0.5, 0.0, 0.5):
            crease(c, x, z, (0.0, 24.7), (s * 2.0, 24.7 + dz), bend=0.1 * s, mask=back)
    edge_hem(c, M, 0.2, rows=1)


@design('hairband')
def hair_band(f, c, ops):
    """A satin-covered band: a sheen along it, a line of stitching down each side."""
    z, az, r = head_frame(f)
    L = Loop(f, one_like(f))
    satin(c, f, one_like(f), L.w, 0.22)
    c.stitches(np.abs(L.w), L.s, 0.1, dash=0.14, width=0.018)


@design('ribbon')
def ribbon_bow(f, c, ops):
    """A satin bow: sheen across each loop and tail, creases drawn into the knot, edges inked."""
    M = Mesh(f)
    knot = M.parts[-1][0]
    mid = M.mid(knot)
    q = f.p - mid
    rr = np.linalg.norm(q, axis=1)
    c.light(0.65 * bump(rr - 1.2, 0.35))
    c.shade(0.35 * smooth((0.9 - rr) / 0.5))
    dc, ac = mesh_creases(f, 45.0)
    ink(c, near(dc), width=0.02, tone=0.45)
    c.stitches(near(dc), ac, 0.11, dash=0.12, width=0.016, mask=smooth((rr - 0.6) / 0.3))
    ang = np.arctan2(q[:, 2], q[:, 0])
    c.shade(0.3 * smooth((1.15 - rr) / 0.4) * smooth((0.25 - np.abs(np.mod(ang * 5, 2 * math.pi) - math.pi)) / 0.2 + 0.5))
    on = M.on(knot)
    c.shade(on * 0.2 * smooth((np.abs(q[:, 0]) - 0.15) / 0.2))


@design('maidHeaddress')
def maid_headdress(f, c, ops):
    """A maid's headdress: the white frill gathered into pleats with a scalloped, stitched edge and eyelets, on a satin
    band."""
    M = Mesh(f)
    frill = M.parts[-1][0] if M.parts[-1][1] < M.parts[0][1] else M.parts[0][0]
    on = M.on(frill)
    x, y, z = f.p.T
    cz = 25.6
    ang = np.arctan2(x, z - cz)
    rad = np.hypot(x, z - cz)
    inner = np.percentile(rad[on > 0.5], 3)
    up = rad - inner
    k = np.sin(ang * 34)
    c.shade(on * 0.18 * np.clip(k, 0, 1) ** 2 * smooth(1 - up / 1.3))
    c.light(on * 0.5 * np.clip(-k, 0, 1) ** 3)
    ink(c, (np.mod(ang * 34 / (2 * math.pi), 1.0) - 0.25) * (2 * math.pi / 34) * rad, on * (up < 0.55), width=0.012, tone=0.5)
    ink(c, up - 0.18, on, width=0.016, tone=0.4)
    c.stitches(up, ang * rad, 0.33, mask=on, dash=0.12, width=0.018)
    step = 2 * math.pi / 34
    du = (np.mod(ang, step) - step / 2) * rad
    top = inner + np.percentile(up[on > 0.5], 80)
    hole = np.hypot(du, rad - (top - 0.18)) - 0.09
    c.shade(on * 0.6 * smooth(-hole / 0.02 + 0.5))
    band = 1 - on
    L = Loop(f, band)
    satin(c, f, band, L.w, 0.22)
    c.stitches(np.abs(L.w), L.s, 0.1, mask=band, dash=0.14, width=0.018)


@design('eltexSkullcap')
def eltex_skullcap(f, c, ops):
    """The psycaster's skullcap: a fine woven cap, its edges bound, eltex threads inlaid in lines from the brow to the
    nape that end in small set nodes."""
    M = Mesh(f)
    one = one_like(f)
    weave(c, f, one, 'poplin', 0.8)
    d, a = near(M.d_open), M.a_open
    bound_edge(c, d, a, width=0.28)
    x, y, z = f.p.T
    inlay = (d > 0.42) * 1.0
    # Arcs over the head: planes through the ear-to-ear axis at several x.
    for x0, bend in ((0.0, 0.0), (1.5, 0.5), (3.0, 0.7)):
        sd = np.abs(x) - x0 - bend * np.clip(1 - ((y - 0.3) / 4.5) ** 2, 0, 1)
        engraved(c, sd, inlay, width=0.026)
        if x0:
            c.light(inlay * 0.45 * line(sd + 0.14, 0.02))
    for nx_, ny_ in ((0.0, -3.2), (0.0, 1.0), (2.0, -1.2), (3.4, 1.6), (1.9, 3.3)):
        rr = np.hypot(np.abs(x) - nx_, y - ny_)
        m = inlay * (z > 25.5)
        c.g = np.where((rr < 0.27) & (m > 0.5), BASE * 0.5, c.g)
        ink(c, rr - 0.27, m, width=0.018)
        c.light(m * 0.9 * smooth((0.11 - rr) / 0.03))


# --------------------------------------------------------------------------------------------- crowns and hard headgear
def band_of(f, M, comp_mask, rise=2.2):
    """Round the head from the front, and up from the lower opening of a crown or helmet."""
    z, az, r = head_frame(f)
    lows = []
    bins = np.linspace(-180, 180, 25)
    sel = comp_mask > 0.5
    for i in range(24):
        inb = sel & (az >= bins[i] - 4) & (az < bins[i + 1] + 4)
        lows.append(z[inb].min() if inb.any() else np.nan)
    lows = np.array(lows)
    mids = (bins[:-1] + bins[1:]) / 2
    ok = np.isfinite(lows)
    A = np.concatenate([mids[ok] - 360, mids[ok], mids[ok] + 360])
    low = np.interp(az, A, np.concatenate([lows[ok]] * 3))
    return az, np.radians(az) * 5.2, z - low


@design('crown')
def crown(f, c, ops):
    """A gold crown: bordered band with set stones and beads between, engraved lines following each point, the pearls
    on the tips lit; the velvet cap inside quilted in gores."""
    M = Mesh(f)
    big = [q for q in M.parts if q[1] > 20]
    shell = max(big, key=lambda q: q[3][0])[0]
    cap = min(big, key=lambda q: q[3][0])[0]
    metal, velvet = M.on(shell), M.on(cap)
    polished(c, f, metal)
    az, u, v = band_of(f, M, metal)
    for line_v in (0.22, 0.42, 1.55, 1.75):
        engraved(c, v - line_v, metal)
    for k, a0 in enumerate((0, -45, 45, -90, 90, -135, 135, 180)):
        du = round_from(az, a0, 5.2)
        gem(c, du, v - 0.98, metal, rx=0.42 if k % 2 == 0 else 0.3, ry=0.4 if k % 2 == 0 else 0.3)
    for a0 in range(-180, 180, 45):
        du = round_from(az, a0 + 22.5, 5.2)
        for dv in (0.7, 1.28):
            rivet(c, du, v - dv, metal, r=0.13)
    d, a = near(M.d_open), M.a_open
    engraved(c, d - 0.28, metal * (v > 1.9))
    for q in M.parts:
        if q[1] <= 12:
            on = M.on(q[0])
            c.g = np.where(on > 0.5, BASE * 0.97, c.g)
            c.glint(on * 0.15 * np.clip(f.n[:, 2], 0, 1))
    # The velvet cap.
    c.g = np.where(velvet > 0.5, BASE * 0.66 * (1 + 0.1 * (noise3(f.p, 0.12) - 0.5)), c.g)
    z, azz, r = head_frame(f)
    gore = np.radians(np.abs(np.mod(azz + 22.5, 45) - 22.5)) * np.maximum(r, 0.2)
    c.shade(velvet * 0.3 * line(gore, 0.05))
    c.light(velvet * 0.25 * bump(gore - 0.4, 0.3))


@design('crownStellic')
def crown_stellic(f, c, ops):
    """The stellar crown: a smooth cap and tall fins in polished metal, each fin traced inside its edges, a rayed star
    set with a stone on the brow, a chased border round the rim."""
    M = Mesh(f)
    one = one_like(f)
    polished(c, f, one, seed=2)
    fins = (f.p[:, 2] > 27.55) * M.on(M.parts[1][0]) if len(M.parts) > 1 else one * 0
    cap = 1 - M.on(M.parts[1][0])
    d, a = near(M.d_open), M.a_open
    engraved(c, d - 0.28, cap)
    engraved(c, d - 0.9, cap)
    motif_band(c, d, a, 0.36, 0.82, motif='diamond', mask=cap, period=0.7)
    dc, ac = mesh_creases(f, 40.0)
    ink(c, near(dc), one, width=0.018, tone=0.5)
    engraved(c, near(dc) - 0.24, M.on(M.parts[1][0]))
    x, y, z = f.p.T
    front = cap * (y < -2.0)
    du, dv = x, z - 27.0
    rr = np.hypot(du, dv)
    ang = np.arctan2(du, dv)
    reach = 0.55 + 0.75 * np.clip(1 - np.abs(np.mod(ang + math.pi / 8, math.pi / 4) - math.pi / 8) / 0.2, 0, 1)
    reach = reach * np.where(np.abs(np.sin(ang * 2)) < 0.3, 1.0, 0.75)
    star = front * (d > 0.9)
    c.light(star * 0.5 * (rr < reach))
    engraved(c, rr - reach, star)
    gem(c, du, dv, front, rx=0.33, ry=0.42)


@design('coronet')
def coronet(f, c, ops):
    """A slim coronet: two engraved lines round the band, a stone under each point, the beads lit."""
    M = Mesh(f)
    shell = M.parts[0][0]
    on = M.on(shell)
    polished(c, f, one_like(f), seed=4)
    az, u, v = band_of(f, M, on)
    engraved(c, v - 0.12, on, width=0.016)
    engraved(c, v - 0.62, on, width=0.016)
    for a0 in (0, -38, 38, -76, 76):
        du = round_from(az, a0, 5.0)
        gem(c, du, v - 0.37, on * (f.p[:, 1] < 1.0), rx=0.26 if a0 == 0 else 0.16, ry=0.19 if a0 == 0 else 0.14)
    d, a = near(M.d_open), M.a_open
    engraved(c, d - 0.17, on * (v > 0.75), width=0.014)
    c.light((1 - on) * 0.35)


@design('visageMask')
def visage_mask(f, c, ops):
    """A noble's rigid mask: polished, a raised rim chased round it and round the eyes, scrollwork over the brow and
    down the cheeks, a stone between the eyes."""
    M = Mesh(f)
    one = one_like(f)
    polished(c, f, one, seed=1)
    d, a = near(M.d_open), M.a_open
    ink(c, d - 0.16, one * (d < 0.4), width=0.018, tone=0.4)
    c.light(0.6 * bump(d - 0.07, 0.05))
    engraved(c, d - 0.38, one, width=0.014)
    x, y, z = f.p.T
    ax = np.abs(x)
    clear = (d > 0.45) * 1.0

    def scroll(cx, cz, r0, turn):
        du, dv = ax - cx, z - cz
        rr = np.hypot(du, dv)
        th = np.mod(np.arctan2(dv, du) * turn, 2 * math.pi)
        spiral = r0 * (0.35 + 0.65 * th / (2 * math.pi))
        engraved(c, rr - spiral, clear * (rr < r0 * 1.1), width=0.02)
    scroll(1.05, 24.6, 0.55, 1)
    scroll(2.4, 21.9, 0.5, -1)
    scroll(0.75, 20.9, 0.34, 1)
    engraved(c, ax - 0.2 - 0.25 * np.clip(22.6 - z, 0, 3), clear * (z < 22.4), width=0.016)
    gem(c, x, z - 23.95, one * (y < -3.0), rx=0.22, ry=0.34)


@design('psyfocusHelmet')
def psyfocus_helmet(f, c, ops):
    """The eltex helmet: plates riveted round the rim, a raised crest with its own lines and set nodes, filaments cut
    in the side plates."""
    M = Mesh(f)
    one = one_like(f)
    crest = M.on(M.parts[1][0])
    shell = 1 - crest
    polished(c, f, one, seed=3)
    c.g = np.where(crest > 0.5, c.g * 1.06, c.g)
    d, a = near(M.d_open), M.a_open
    ink(c, d - 0.34, shell * (d < 0.6), width=0.018)
    cast_shadow(c, d - 0.34, shell * (d < 0.6), 0.1, 0.2)
    period = 1.5
    du = np.mod(a, period) - period / 2
    rivet(c, du, d - 0.17, shell * (d < 0.34), r=0.1)
    dc, ac = mesh_creases(f, 25.0)
    ink(c, near(dc), crest, width=0.016, tone=0.4)
    x, y, z = f.p.T
    engraved(c, np.abs(x) - 0.36, crest, width=0.016)
    for ny_ in (-3.6, -1.8, 0.2, 2.2, 4.0):
        rr = np.hypot(x, y - ny_)
        m = crest * (z > 25.0)
        c.g = np.where((rr < 0.2) & (m > 0.5), BASE * 0.45, c.g)
        ink(c, rr - 0.2, m, width=0.016)
        c.light(m * 0.9 * smooth((0.08 - rr) / 0.02))
    clear = shell * (d > 0.5)
    for z0, k in ((26.0, 0.25), (27.2, 0.12)):
        sd = z - z0 - k * y + 0.4 * (np.abs(x) < 3.0)
        engraved(c, sd, clear * (np.abs(x) > 1.8), width=0.022)
    engraved(c, y - 1.2 + 0.3 * (z - 26.0), clear * (np.abs(x) > 2.5), width=0.018)


@design('shadecone')
def shadecone(f, c, ops):
    """A broad conical sunshade: plaited straw sewn in rings, bound rim, a band round the crown knob."""
    M = Mesh(f)
    brim = M.on(M.parts[0][0])
    x, y, z = f.p.T
    dx, dy = x, y - 0.4
    rr = np.hypot(dx, dy)
    th = np.arctan2(dx, -dy)
    straw(c, rr + 0.8 * (31.0 - z), th * np.maximum(rr, 1.0), brim, row=0.62, plait=0.42)
    for k in range(12):
        sd = (np.mod(th - k * math.pi / 6 + math.pi, 2 * math.pi) - math.pi) * rr
        ink(c, sd, brim * ((rr > 1.6) & (np.abs(th - k * math.pi / 6) < 1.0)), width=0.02, tone=0.45)
    outer = np.percentile(rr[brim > 0.5], 99.5)
    edge = brim * (rr > outer - 0.45)
    c.g = np.where(edge > 0.5, BASE * 0.78, c.g)
    ink(c, rr - (outer - 0.45), brim, width=0.022)
    cast_shadow(c, (outer - 0.45) - rr, brim, 0.14, 0.2)
    c.stitches(rr - (outer - 0.45), th * outer, 0.2, mask=edge, dash=0.3, width=0.04)
    c.mul(0.82, (brim > 0.5) & (rr < 1.7))
    ink(c, rr - 1.7, brim, width=0.022)
    c.mul(0.85, brim < 0.5)
    whip_stitch(c, near(M.d_open), M.a_open, depth=0.25, step=0.4, mask=1 - brim)


# ------------------------------------------------------------------------------------------------------- caps
@design('tailcap')
def tail_cap(f, c, ops):
    """A fur trapper's cap: thick fur lying down from the crown, a leather turn-up band sewn round the brow, the tail
    ringed dark and light."""
    M = Mesh(f)
    tail = (tone_of(f) < 0.75) * 1.0
    cap = 1 - tail
    z, az, r = head_frame(f)
    fur(c, f, -z + 0.4 * r, np.radians(az) * 5.0, cap, length=0.75, width=0.1, cell=0.3, dark=0.36)
    fur(c, f, -z, f.p[:, 0] + f.p[:, 1], tail, length=0.8, width=0.1, cell=0.27, seed=3, dark=0.4)
    ring = np.mod((z + 0.25 * f.p[:, 1] + 0.2 * (noise3(f.p, 0.4) - 0.5)) / 1.7, 1.0)
    c.mul(0.55, (tail > 0.5) & (ring < 0.45))
    c.glint(tail * 0.22 * (ring >= 0.45))
    d, a = near(M.d_open), M.a_open
    band = cap * (d < 0.85)
    c.g = np.where(band > 0.5, BASE * 0.7 * fabric.leather(f.p[:, 0], z, f.p), c.g)
    ink(c, d - 0.85, cap * (d < 1.1), width=0.022)
    cast_shadow(c, d - 0.85, cap * (d < 1.1), 0.16, 0.25)
    c.stitches(d, a, 0.2, mask=band, dash=0.2, width=0.035)
    c.stitches(d, a, 0.66, mask=band, dash=0.2, width=0.035)


@design('authorityCap')
def authority_cap(f, c, ops):
    """A peaked officer's cap: gabardine crown with a piped top seam, a ribbed band with a chin cord and two buttons, a
    glossy peak with a stitched edge, a winged badge on the front."""
    tone = tone_of(f)
    peak = (tone < 0.45) * 1.0
    band = ((tone >= 0.45) & (tone < 0.8)) * 1.0
    crown_ = (tone >= 0.8) * 1.0
    z, az, r = head_frame(f)
    u = np.radians(az) * 5.4
    c.g *= np.where(crown_ > 0.5, fabric.twill(z, u, f.p), 1.0)
    dc, ac = mesh_creases(f, 30.0)
    d_c = near(dc)
    top = crown_ * (z > 29.0)
    ink(c, d_c, crown_, width=0.022)
    c.stitches(d_c, ac, 0.16, mask=top, dash=0.16)
    c.seam(np.abs(round_from(az, 180, r)), z, top=1, mask=crown_)
    # The band's ribbon and the cord over it.
    c.g *= np.where(band > 0.5, 1 + 0.08 * np.sin(u / 0.07 * math.pi), 1.0)
    zb = np.median(z[band > 0.5])
    front = band * (np.abs(az) < 80)
    sd = z - (zb - 0.28)
    c.glint(front * 0.32 * line(sd, 0.12))
    ink(c, np.abs(sd) - 0.12, front, width=0.014)
    c.glint(front * 0.2 * line(sd, 0.12) * (np.mod((u + sd) / 0.22, 1.0) < 0.5))
    for a0 in (-80, 80):
        du = round_from(az, a0, r)
        rr = np.hypot(du, z - (zb - 0.28))
        c.glint(band * 0.5 * smooth((0.3 - rr) / 0.03))
        ink(c, rr - 0.3, band, width=0.02)
        c.glint(band * 0.3 * smooth((0.1 - np.hypot(du + 0.08, z - (zb - 0.18))) / 0.03))
    # The peak: a gloss streak and a row of stitching in from its edge.
    rp = r
    c.glint(peak * 0.28 * bump(az - 22, 14.0))
    c.glint(peak * 0.12 * bump(az + 40, 8.0))
    dp = d_c
    c.glint(peak * 0.22 * line(dp - 0.22, 0.03))
    # The badge: a disc with a star between two wings, on the crown over the band.
    x = f.p[:, 0]
    zc = zb + 1.35
    m = (np.abs(az) < 45) * (1 - peak)
    wing = np.maximum(np.abs(z - zc - 0.25 * (np.abs(x) - 0.4)) - 0.36 * np.clip(1 - (np.abs(x) - 0.5) / 1.4, 0, 1),
                      np.abs(x) - 1.9)
    c.g = np.where((wing < 0) & (m > 0.5), BASE * 0.66, c.g)
    ink(c, wing, m, width=0.018)
    for off in (-0.1, 0.1):
        ink(c, z - zc - 0.25 * (np.abs(x) - 0.4) - off, m * (wing < 0), width=0.012, tone=0.4)
    rr = np.hypot(x, z - zc)
    c.g = np.where((rr < 0.6) & (m > 0.5), BASE * (0.9 + 0.12 * smooth((z - zc) / 0.5)), c.g)
    ink(c, rr - 0.6, m, width=0.024)
    ang = np.arctan2(x, z - zc)
    spoke = np.abs(np.mod(ang + math.pi / 5, 2 * math.pi / 5) - math.pi / 5) / (math.pi / 5)
    star = rr - (0.42 - 0.24 * spoke)
    c.g = np.where((star < 0) & (m > 0.5), BASE * 0.5, c.g)
    ink(c, star, m, width=0.012)


# ------------------------------------------------------------------------------------------------- scarf, straps, packs
@design('scarf')
def scarf(f, c, ops):
    """A knitted scarf: ribs running along it, the stripes edged, a fringe at the tail's end."""
    M = Mesh(f)
    x, y, z = f.p.T
    tail = ((z < 19.0) & (y < -1.0)) * 1.0
    z_, az, r = head_frame(f)
    s = np.where(tail > 0.5, x - 0.35 * (z - 16.0) * 0.4, z + 0.25 * np.sin(np.radians(az)))
    t = np.where(tail > 0.5, z, np.radians(az) * 2.6)
    rib = np.abs(np.mod(s / 0.34, 1.0) - 0.5) * 2
    c.shade(0.16 * smooth((rib - 0.55) / 0.4))
    stitch = np.abs(np.mod(t / 0.2 + np.abs(np.mod(s / 0.34, 1.0) - 0.5) * 1.6, 1.0) - 0.5) * 2
    c.shade(0.10 * smooth((stitch - 0.65) / 0.3) * (rib < 0.7))
    c.light(0.25 * smooth((0.3 - rib) / 0.2))
    soft_folds(c, f, 1 - tail, np.radians(az) * 0.6, z, count=7, strength=0.1)
    end = z[tail > 0.5].min()
    fr = tail * (z < end + 0.9)
    strand = np.abs(np.mod(x / 0.24, 1.0) - 0.5) * 2
    c.shade(fr * 0.6 * smooth((strand - 0.5) / 0.2))
    ink(c, z - (end + 0.9), tail, width=0.02)
    c.stitches(z - (end + 0.9), x, 0.16, mask=tail, dash=0.14)


def strap_work(c, f, M, m, rows=0.13, dark=False, ridged=False):
    """A strap or belt: inked edges and folds, a row of stitching in from each, webbing's cross ribs or leather's
    grain."""
    dc, ac = mesh_creases(f, 40.0)
    d = np.minimum(near(dc), near(M.d_open))
    a = np.where(near(dc) < near(M.d_open), ac, M.a_open)
    if dark:
        c.glint(m * 0.16 * line(d, 0.03))
        c.glint(m * 0.14 * line(d - rows, 0.022) * (np.mod(a / 0.18, 1.0) < 0.6))
    else:
        ink(c, d, m, width=0.016, tone=0.45)
        c.light(m * 0.5 * bump(d - 0.06, 0.035))
        c.stitches(d, a, rows, mask=m, dash=0.16, width=0.022)
    if ridged:
        k = np.sin((f.p[:, 2] + 0.6 * f.p[:, 0]) / 0.09 * math.pi)
        if dark:
            c.glint(m * 0.035 * np.clip(k, 0, 1))
        else:
            c.shade(m * 0.07 * np.clip(k, 0, 1))
    return d, a


def pouch(c, f, M, k, flap=0.68, snap=True):
    """A box pouch: its edges inked and stitched, a flap over the top with a shadow under it and a snap."""
    on = M.on(k)
    lo, hi = M.box(k)
    x, y, z = f.p.T
    mid = (lo + hi) / 2
    out = np.array([mid[0], mid[1], 0.0])
    out /= max(np.linalg.norm(out), 1e-6)
    side = np.array([-out[1], out[0], 0.0])
    q = f.p - mid
    u = q @ side
    front = on * ((f.n @ out) > 0.65)
    zf = lo[2] + (hi[2] - lo[2]) * flap
    sd = z - (zf - 0.16 * np.clip(1 - np.abs(u) / 0.45, 0, 1))
    c.g = np.where((on > 0.5) & (sd > 0), c.g * 0.93, c.g)
    ink(c, sd, on, width=0.022)
    cast_shadow(c, -sd, on, 0.2, 0.3)
    c.stitches(sd, u + f.p[:, 1], 0.12, mask=on, dash=0.14)
    dc, ac = mesh_creases(f, 40.0)
    c.stitches(near(dc), ac, 0.12, mask=on, dash=0.14, width=0.022)
    ink(c, near(dc), on, width=0.014, tone=0.5)
    if snap:
        rivet(c, u, z - (zf + 0.12), front, r=0.14)


@design('CE_TacVest')
def tac_vest(f, c, ops):
    """A tactical rig: black webbing woven and stitched, with plastic buckles on the shoulder straps; canvas pouches
    with snap flaps."""
    M = Mesh(f)
    dark = (tone_of(f) < 0.4) * 1.0
    pale = 1 - dark
    weave(c, f, pale, 'canvas', 1.0)
    strap_work(c, f, M, dark, rows=0.12, dark=True, ridged=True)
    harness = M.parts[0][0]
    for q in M.parts:
        if q[0] != harness and q[3][2] - q[2][2] > 0.6:
            pouch(c, f, M, q[0])
        elif q[0] != harness:
            c.mul(0.9, (M.comp == q[0]))
    x, y, z = f.p.T
    strap = dark * ((z > 16.0) & (z < 18.5) & (y < -0.5))
    for sx in (-1.0, 1.0):
        centre = np.abs(x) - 1.25
        du, dv = (x - sx * 1.25), z - 17.4
        sd = rounded_rect(du, dv, -0.36, 0.36, -0.26, 0.26, 0.08)
        c.glint(strap * 0.22 * smooth(-sd / 0.03))
        ink(c, sd, strap, width=0.018)
        ink(c, np.abs(dv) - 0.08, strap * (sd < 0), width=0.014)
    belt = dark * (z < 15.6)
    c.glint(belt * 0.08 * line(z - 14.65, 0.05))


@design('ShoulderBag')
def shoulder_bag(f, c, ops):
    """A satchel on a leather strap: the strap stitched along both edges with a sliding buckle, the bag's flap sewn and
    buckled."""
    M = Mesh(f)
    strap = M.on(M.parts[0][0])
    bag = 1 - strap
    c.g *= fabric.leather(f.p[:, 0], f.p[:, 2], f.p)
    strap_work(c, f, M, strap, rows=0.14)
    x, y, z = f.p.T
    buckle(c, x - np.interp(17.0, [10.7, 20.2], [-3.2, 1.4]), z - 17.0, strap * (y < -1.0), w=0.8, h=0.6)
    dc, ac = mesh_creases(f, 40.0)
    ink(c, near(dc), bag, width=0.016, tone=0.45)
    c.stitches(near(dc), ac, 0.15, mask=bag, dash=0.16)
    lo = f.p[bag > 0.5].min(0)
    hi = f.p[bag > 0.5].max(0)
    mid = (lo + hi) / 2
    sd = z - 11.0
    ink(c, sd, bag, width=0.024)
    cast_shadow(c, -sd, bag, 0.2, 0.3)
    c.stitches(sd, y + x, 0.14, mask=bag, dash=0.16)
    outer = bag * (f.n[:, 0] < -0.6)
    dv = z - 11.0
    du = y - mid[1]
    tab = rounded_rect(du, dv, -0.24, 0.24, -0.45, 0.75, 0.18)
    c.g = np.where((tab < 0) & (outer > 0.5), BASE * 0.82, c.g)
    ink(c, tab, outer, width=0.018)
    buckle(c, du, dv - 0.05, outer, w=0.62, h=0.42)


@design('Bandolier')
def bandolier(f, c, ops):
    """A plain leather bandolier, no rounds on it (Maru, 2026-12-05): grain and two rows of stitching in from each
    edge."""
    M = Mesh(f)
    one = one_like(f)
    c.g *= fabric.leather(f.p[:, 0], f.p[:, 2], f.p)
    d, a = strap_work(c, f, M, one, rows=0.14)
    c.stitches(d, a, 0.28, dash=0.16, width=0.022)


@design('collar')
def slave_collar(f, c, ops):
    """A locked steel-and-leather collar: stitched leather with raised studs, the steel plates riveted, the ring lit."""
    M = Mesh(f)
    tone = tone_of(f)
    z, az, r = head_frame(f)
    pale = (tone > 0.8) * 1.0
    steel = 1 - pale
    c.g *= np.where(pale > 0.5, fabric.leather(f.p[:, 0], z, f.p), 1.0)
    polished(c, f, steel * (tone > 0.3), seed=5)
    big = M.on(M.parts[0][0])
    zz = np.zeros(len(f.p))
    bins = np.linspace(-180, 180, 25)
    mids = (bins[:-1] + bins[1:]) / 2
    cz = []
    for i in range(24):
        inb = (big > 0.5) & (az >= bins[i] - 4) & (az < bins[i + 1] + 4)
        cz.append((z[inb].min() + z[inb].max()) / 2 if inb.any() else np.nan)
    cz = np.array(cz)
    ok = np.isfinite(cz)
    zz = z - np.interp(az, np.concatenate([mids[ok] - 360, mids[ok], mids[ok] + 360]), np.concatenate([cz[ok]] * 3))
    u = np.radians(az) * 1.5
    m = big * pale
    c.stitches(np.abs(zz), u, 0.24, mask=m, dash=0.14, width=0.02)
    for a0 in (-135, -75, -40, 40, 75, 135, 180):
        rivet(c, round_from(az, a0, 1.5), zz, m, r=0.085)
    ink(c, np.abs(zz) - 0.34, m, width=0.012, tone=0.5)
    dc, ac = mesh_creases(f, 40.0)
    ink(c, near(dc), (1 - big) * (tone > 0.3), width=0.01, tone=0.45)


@design('BodyStrap')
def body_strap(f, c, ops):
    """A leather harness: each strap stitched along both edges, rivets along the waist belt, the buckle and rings
    polished."""
    M = Mesh(f)
    one = one_like(f)
    c.g *= fabric.leather(f.p[:, 0], f.p[:, 2], f.p)
    metal = ((f.base[:, 2] > f.base[:, 0] + 0.01) * 1.0)
    leather_ = 1 - metal
    strap_work(c, f, M, leather_, rows=0.15)
    polished(c, f, metal, seed=6)
    x, y, z = f.p.T
    az = np.degrees(np.arctan2(x, -y))
    belt = leather_ * (z < 15.4)
    for a0 in (-150, -115, -75, -40, 40, 75, 115, 150, 180):
        rivet(c, round_from(az, a0, 2.8), z - 14.65, belt, r=0.15)


@design('CE_RadioPack')
def radio_pack(f, c, ops):
    """A field radio on its frame: canvas pack stitched and pocketed, the set on its back with a speaker grille, a
    dial and switches; straps ribbed."""
    M = Mesh(f)
    tone = tone_of(f)
    canvas_ = ((tone > 0.18) & (tone < 0.6)) * 1.0
    pale = (tone >= 0.6) * 1.0
    dark = (tone <= 0.18) * 1.0
    weave(c, f, canvas_ + pale, 'canvas', 0.9)
    dc, ac = mesh_creases(f, 35.0)
    d = near(dc)
    ink(c, d, canvas_, width=0.018, tone=0.4)
    c.stitches(d, ac, 0.15, mask=canvas_, dash=0.16, width=0.026)
    c.glint(dark * 0.12 * line(d, 0.025))
    x, y, z = f.p.T
    body = max((q for q in M.parts if q[1] == 40), key=lambda q: q[3][2] - q[2][2], default=M.parts[1])
    back = M.on(body[0]) * (f.n[:, 1] > 0.5)
    sd = rounded_rect(x, z, -1.75, 1.75, 15.0, 16.65, 0.25)
    ink(c, sd, back, width=0.022)
    cast_shadow(c, sd, back, 0.12, 0.25)
    c.stitches(-sd, x + z, 0.14, mask=back, dash=0.16)
    ink(c, z - 16.15, back * (sd < 0), width=0.018)
    rivet(c, x, z - 16.0, back, r=0.15)
    lug = [q for q in M.parts if q[1] == 12]
    if lug:
        k = lug[0][0]
        lo, hi = M.box(k)
        face = M.on(k) * (f.n[:, 1] > 0.5)
        mx, mz = (lo[0] + hi[0]) / 2, (lo[2] + hi[2]) / 2
        w, h = (hi[0] - lo[0]) / 2, (hi[2] - lo[2]) / 2
        frame = rounded_rect(x - mx, z - mz, -w + 0.12, w - 0.12, -h + 0.12, h - 0.12, 0.1)
        c.glint(face * 0.14 * line(frame, 0.025))
        for gz in np.arange(-0.32, 0.4, 0.18):
            c.glint(face * 0.16 * line(z - mz - gz, 0.03) * (np.abs(x - mx + w * 0.4) < w * 0.35))
        dial = np.hypot(x - mx - w * 0.42, z - mz - 0.14)
        c.glint(face * 0.38 * smooth((0.3 - dial) / 0.03))
        ink(c, dial - 0.3, face, width=0.022)
        ink(c, x - mx - w * 0.42, face * (dial < 0.28) * (z - mz > 0.14), width=0.025)
        for sx in (0.22, 0.62):
            c.glint(face * 0.3 * smooth((0.1 - np.hypot(x - mx - w * sx, z - mz + 0.34)) / 0.02))
