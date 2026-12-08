"""The tailor's drawing kit: where each texel sits on the body (the trunk's and each limb's own coordinates), the seams,
hems and bands drawn as distances from lines on the garment, the fabric's grain laid along each pattern piece, and the
details (pockets, buttons, plackets, zips, belt loops) drawn in a chart of the body's front or back.

Every length is in the rig's units (the figure is about 21.9 tall, a map cell about 23.7; Blender's axes: x the
figure's left, y back, z up). A texel is about 0.015 to 0.03 of them, far finer than the game ever shows it (about a
tenth of a unit to a pixel close up), so lines are drawn a tenth of a unit wide or more, like the backpack's.

The image is a grey near white, as the game multiplies it by the apparel's colour: tone 1 is the apparel's colour
itself; darker is shade, a touch lighter (up to 1) is a highlight.
"""
import math

import numpy as np

# Tones
BASE = 0.90             # the cloth
SEAM_DARK = 0.68        # the seam's own line (the fold where two pieces meet)
SEAM_WIDTH = 0.045      # its half width
PUCKER = 0.07           # the soft shade either side of a seam
PUCKER_WIDTH = 0.16
RIDGE = 0.05            # the seam allowance's raised side, a touch lighter
STITCH_DARK = 0.62      # a line of stitching
STITCH_WIDTH = 0.032    # its half width
STITCH_DASH = 0.20      # one stitch and its gap (the stitch takes STITCH_FILL of it)
STITCH_FILL = 0.62
STITCH_OFF = 0.13       # topstitching's distance from its seam
HEM_DEPTH = 0.32        # a turned hem's depth, stitched along its top
EDGE_DARK = 0.80        # the very edge of an opening, rolled under


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def line(d, half):
    """1 on d == 0 falling to 0 at half, with a soft edge."""
    return smooth(1.5 - np.abs(d) / half * 1.0 - 0.5)


def bump(d, half):
    return np.exp(-(d / half) ** 2)


rng = np.random.default_rng(11)
LATTICE = rng.random((97, 97, 97)).astype(np.float32)


def noise3(p, scale):
    """Smooth value noise in [0, 1] at points p (n, 3), features scale units across."""
    q = p / scale
    i0 = np.floor(q).astype(int)
    f = q - i0
    f = f * f * (3 - 2 * f)
    out = np.zeros(len(p), np.float32)
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                out += w * LATTICE[(i0[:, 0] + dx) % 97, (i0[:, 1] + dy) % 97, (i0[:, 2] + dz) % 97]
    return out


def noise2(u, v, su, sv, seed=0):
    p = np.stack([u / su, v / sv, np.full(len(u), seed * 13.7)], 1)
    return noise3(p, 1.0)


class Frame:
    """The texels of one garment, with the body's coordinates worked out where asked."""

    def __init__(self, tx, rig):
        self.tx, self.rig = tx, rig
        self.p, self.n = tx.p, tx.n
        self.side = np.where(self.p[:, 0] >= 0, 1.0, -1.0)   # +1 the figure's left (.L), -1 its right
        ys = [rig.head(b) for b in ('spine', 'spine.001', 'spine.002', 'spine.003', 'spine.004', 'spine.005')]
        ys = np.array(ys)
        self._spine_z, self._spine_y = ys[:, 2], ys[:, 1]
        self._cache = {}
        self.extras = {}   # the garment's own custom properties (tailor.paint sets them), for designs that read them
        if not tx.g.weights:
            self.borrow_weights()

    def borrow_weights(self):
        """A garment with no bone weights in its file (the plate armour, some hard gear: weighted at export) takes
        each vertex's from the body's three nearest vertices, nearer ones counting more, so arm_weight and leg_weight
        still tell its limbs from its trunk."""
        g, rig = self.tx.g, self.rig
        B = rig.body_co
        W = np.zeros((len(g.pos), rig.body_w.shape[1]))
        for s in range(0, len(g.pos), 2000):
            q = g.pos[s:s + 2000]
            d = np.linalg.norm(q[:, None, :] - B[None, :, :], axis=2)
            k = np.argsort(d, axis=1)[:, :3]
            dk = np.take_along_axis(d, k, 1)
            w = 1.0 / np.maximum(dk, 1e-3)
            w /= w.sum(1, keepdims=True)
            W[s:s + 2000] = (rig.body_w[k] * w[:, :, None]).sum(1)
        for i, n in enumerate(rig.names):
            if W[:, i].max() > 1e-4:
                g.weights[n] = W[:, i]

    def centre_y(self, z):
        """The trunk's middle front to back at height z (the spine's line)."""
        return np.interp(z, self._spine_z, self._spine_y)

    def trunk(self):
        """Height z, the angle round the trunk (0 the front, +90 the figure's left side, +-180 the back; degrees) and
        the distance out from the spine's line."""
        if 'trunk' not in self._cache:
            x, y, z = self.p.T
            dy = y - self.centre_y(z)
            phi = np.degrees(np.arctan2(x, -dy))
            self._cache['trunk'] = (z, phi, np.hypot(x, dy))
        return self._cache['trunk']

    def facing_front(self):
        return -(self.p[:, 1] - self.centre_y(self.p[:, 2]))

    def limb(self, chain):
        """Along a chain of bones (each side's: chain names without .L/.R), for each texel on its own side: distance
        along the chain from its first bone's head (units), angle round it (degrees: 0 the front, +90 the top of an
        arm or the outer side of a leg, -90 under the arm or the leg's inner side) and the distance out from its line."""
        key = 'limb:' + ','.join(chain)
        if key in self._cache:
            return self._cache[key]
        n = len(self.p)
        T, PHI, R = np.zeros(n), np.zeros(n), np.zeros(n)
        for s, sx in (('L', 1.0), ('R', -1.0)):
            on = self.side == sx
            p = self.p[on]
            best = np.full(len(p), np.inf)
            t_out, phi_out, r_out = np.zeros(len(p)), np.zeros(len(p)), np.zeros(len(p))
            start = 0.0
            for k, b in enumerate(chain):
                a, c = self.rig.head(b + '.' + s), self.rig.tail(b + '.' + s)
                axis = c - a
                ln = np.linalg.norm(axis)
                axis = axis / ln
                q = p - a
                t = q @ axis
                lo = -np.inf if k == 0 else 0.0
                hi = np.inf if k == len(chain) - 1 else ln
                tc = np.clip(t, lo, hi)
                off = q - np.outer(tc, axis)
                d = np.linalg.norm(off, axis=1)
                better = d < best - 1e-9
                # The angle's references: the front (-y) across the bone, and a second way: up for a limb going out
                # sideways (an arm), outward for one going down (a leg).
                front = np.array([0, -1.0, 0]) - axis * (-axis[1])
                front /= np.linalg.norm(front)
                second = np.cross(axis, front)
                if abs(axis[2]) < 0.75:   # an arm: the second way is its top
                    if second[2] < 0:
                        second = -second
                else:                     # a leg: the outer side
                    if second[0] * sx < 0:
                        second = -second
                rad = q - np.outer(t, axis)
                phi = np.degrees(np.arctan2(rad @ second, rad @ front))
                t_out[better] = start + t[better]
                phi_out[better] = phi[better]
                r_out[better] = np.linalg.norm(rad, axis=1)[better]
                best = np.minimum(best, d)
                start += ln
            T[on], PHI[on], R[on] = t_out, phi_out, r_out
        self._cache[key] = (T, PHI, R)
        return self._cache[key]

    def arm(self):
        return self.limb(['upper_arm', 'forearm', 'hand'])

    def leg(self):
        return self.limb(['thigh', 'shin', 'foot'])

    def arm_weight(self):
        if 'armw' not in self._cache:
            self._cache['armw'] = self.tx.weight_of(lambda b: b.split('.')[0] in (
                'upper_arm', 'arm_mid', 'arm_roll', 'forearm', 'elbow_crease', 'elbow_half', 'fore_roll', 'wrist_half',
                'hand', 'thumb'))
        return self._cache['armw']

    def leg_weight(self):
        if 'legw' not in self._cache:
            self._cache['legw'] = self.tx.weight_of(lambda b: b.split('.')[0] in (
                'thigh', 'shin', 'knee_half', 'knee_crease', 'foot', 'toe'))
        return self._cache['legw']


def angle_gap(a, b):
    """a - b in degrees, wrapped into -180..180."""
    return (a - b + 180.0) % 360.0 - 180.0


def near_polyline(p, n, pts, reach, gap=0.0):
    """For points p (with normals n), the distance to a polyline pts, and the distance along the polyline at the
    nearest point; inf beyond reach. gap: up to this much of the offset along the normal is forgiven (a loop lying on
    the body under a garment pushed out from it); 0 for the garment's own edges. Done in chunks of the line, each only over the points near
    it."""
    d = np.full(len(p), np.inf)
    along = np.zeros(len(p))
    seg_a, seg_b = pts[:-1], pts[1:]
    lens = np.linalg.norm(seg_b - seg_a, axis=1)
    cum = np.concatenate([[0], np.cumsum(lens)])
    for k in range(0, len(seg_a), 24):
        A, B = seg_a[k:k + 24], seg_b[k:k + 24]
        lo = np.minimum(A, B).min(0) - reach - 1.0
        hi = np.maximum(A, B).max(0) + reach + 1.0
        idx = np.nonzero(((p >= lo) & (p <= hi)).all(1))[0]
        if not len(idx):
            continue
        q, nq = p[idx], n[idx]
        for m in range(len(A)):
            ab = B[m] - A[m]
            L2 = ab @ ab
            if L2 < 1e-12:
                continue
            t = np.clip((q - A[m]) @ ab / L2, 0, 1)
            off = q - (A[m] + np.outer(t, ab))
            if gap > 0:
                on_n = (off * nq).sum(1)
                tang = off - nq * on_n[:, None]
                dd = np.sqrt((tang * tang).sum(1) + np.maximum(np.abs(on_n) - gap, 0) ** 2)
            else:
                dd = np.linalg.norm(off, axis=1)
            better = dd < d[idx]
            sel = idx[better]
            d[sel] = dd[better]
            along[sel] = cum[k + m] + t[better] * np.sqrt(L2)
    d[d > reach] = np.inf
    return d, along


class Canvas:
    """The garment's grey image as it is painted: tone per texel, and a mask of what is drawn over the base (pockets
    and plackets sit on top of the grain)."""

    def __init__(self, f):
        self.f = f
        self.g = np.full(len(f.p), BASE)
        self.hi = None   # glints added over the colours (tailor.py --colour)
        # How much of each texel keeps its own painted tone rather than taking the apparel's colour in the game (0 cloth,
        # 1 metal: zip teeth, pulls, rivets, buckles, eyelets, snaps; buttons part way). Written as the image's alpha
        # inverted (alpha = the colour's share) when anything is kept, with the garment's tint_mask (tailor.py).
        self.keep = np.zeros(len(f.p))

    def metal(self, amount):
        """Marks texels as hardware that keeps its own tone (amount 0..1, the share kept)."""
        self.keep = np.maximum(self.keep, np.clip(amount, 0, 1))

    def glint(self, amount):
        """A highlight added on top of the part's own colour, which light() can't give a near-black part."""
        self.hi = amount if self.hi is None else self.hi + amount

    def mul(self, k, where=None):
        if where is None:
            self.g *= k
        else:
            self.g = np.where(where, self.g * k, self.g)

    def shade(self, amount):
        """Darken by amount (0..1) where given, as a share."""
        self.g *= 1 - np.clip(amount, 0, 1)

    def light(self, amount):
        self.g = self.g + (1 - self.g) * np.clip(amount, 0, 1)

    def stitches(self, d, along, offset=0.0, dash=STITCH_DASH, width=STITCH_WIDTH, dark=STITCH_DARK, mask=None):
        """A dashed line of stitching where d == offset; along is the distance along the line, for the dashes."""
        ph = np.mod(along / dash, 1.0)
        on = smooth((STITCH_FILL - ph) / 0.08) * smooth(ph / 0.08 + 0.3)
        k = line(d - offset, width) * on * (1 - dark)
        if mask is not None:
            k = k * mask
        self.shade(k)

    def seam(self, d, along, top=0, signed=None, mask=None, strength=1.0):
        """A sewn seam along d == 0: its dark line, a soft pucker either side, the allowance's ridge on one side, and
        topstitching (top: 0 none, 1 one row, 2 two rows) on that side. signed: d with a sign, saying the sides
        (the allowance and stitches go to the positive side); else both."""
        m = np.ones(len(d)) if mask is None else mask
        m = m * strength
        ad = np.abs(d)
        self.shade(m * (1 - SEAM_DARK) * line(ad, SEAM_WIDTH))
        self.shade(m * PUCKER * bump(ad, PUCKER_WIDTH))
        sd = signed if signed is not None else ad
        self.light(m * RIDGE * bump(sd - 0.07, 0.04))
        if top >= 1:
            self.stitches(sd, along, STITCH_OFF, mask=m)
        if top >= 2:
            self.stitches(sd, along, STITCH_OFF + 0.12, mask=m)

    def hem(self, d, along, depth=HEM_DEPTH, rows=1, edge=True, mask=None, band_shade=0.0):
        """A turned hem at an opening: d is the distance in from the edge. Its fold rolled darker at the very edge,
        the doubled cloth a touch darker, stitched along its top (two rows: twin needle)."""
        m = np.ones(len(d)) if mask is None else mask
        if edge:
            self.shade(m * (1 - EDGE_DARK) * smooth(1 - d / 0.06))
        if band_shade:
            self.shade(m * band_shade * smooth((depth - d) / 0.04))
        self.shade(m * 0.10 * line(d - depth - 0.02, 0.05))   # the turned edge underneath shows a step
        if rows >= 1:
            self.stitches(d, along, depth - 0.07, mask=m)
        if rows >= 2:
            self.stitches(d, along, depth - 0.07 - 0.12, mask=m)

    def rib_band(self, d, along, depth, ribs_per_unit=2.6, mask=None):
        """A knitted rib band at an opening (a T-shirt's neck, a cuff): ribs across the band, its join line."""
        m = (d < depth).astype(float) * (1 if mask is None else mask)
        rib = 0.5 + 0.5 * np.cos(along * ribs_per_unit * 2 * math.pi)
        self.shade(m * (0.05 + 0.22 * rib))
        self.shade(m * (1 - EDGE_DARK) * smooth(1 - d / 0.05))
        self.seam(d - depth, along, mask=(d < depth + 0.4).astype(float) * (1 if mask is None else mask), signed=d - depth, top=1)

    # ---------------------------------------------------------------- shapes in a flat chart (u across, v up; units)
    def outline(self, sd, along_u, along_v, mask=None, stitched=True, raised=0.10, dark=0.45, fill=0.0):
        """A shape with signed distance sd (below 0 inside) sewn on top: a dark edge, a shadow just outside it (it
        stands off the cloth), a highlight just inside, topstitching inside, and an optional shade of its whole inside."""
        m = np.ones(len(sd)) if mask is None else mask
        along = along_u + along_v
        self.shade(m * fill * (sd < 0))
        self.shade(m * raised * bump(sd - 0.07, 0.06) * (sd > 0))
        self.shade(m * (1 - dark) * line(sd, 0.035))
        self.light(m * 0.10 * bump(sd + 0.06, 0.03))
        if stitched:
            self.stitches(-sd, along, 0.12, mask=m)

    def button(self, du, dv, radius=0.14, mask=None, holes=4):
        """A button centred at (0, 0) of the chart: a dark rim, a shadow below, its face lit from above, holes."""
        m = np.ones(len(du)) if mask is None else mask
        r = np.hypot(du, dv)
        inside = smooth((radius - r) / 0.02)
        self.metal(m * inside * (1.0 if holes == 0 else 0.6))   # a snap is metal; a sewn button keeps a little of the cloth's colour
        self.shade(m * 0.25 * bump(np.hypot(du, dv + 0.04) - radius, 0.04) * (r > radius))  # its shadow below
        face = 0.82 + 0.12 * np.clip(dv / radius, -1, 1)
        self.g = np.where(m * inside > 0.01, self.g * (1 - m * inside) + m * inside * face * BASE, self.g)
        self.shade(m * 0.55 * line(r - radius, 0.025))
        self.shade(m * 0.25 * line(r - radius * 0.72, 0.018))
        if holes == 4:
            for hx, hy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
                self.shade(m * 0.6 * smooth((0.028 - np.hypot(du - hx * radius * 0.28, dv - hy * radius * 0.28)) / 0.012))
        elif holes == 2:
            for hx in (1, -1):
                self.shade(m * 0.6 * smooth((0.03 - np.hypot(du - hx * radius * 0.3, dv)) / 0.012))
        elif holes == 0:   # a shank button or a snap: a dome highlight
            self.light(m * 0.35 * smooth((radius * 0.45 - np.hypot(du + 0.03, dv - 0.04)) / 0.03))

    def buttonhole(self, du, dv, length=0.26, mask=None, across=True):
        """A bound slit beside a button: a dark slit with stitched lips."""
        m = np.ones(len(du)) if mask is None else mask
        a, b = (du, dv) if across else (dv, du)
        inside = (np.abs(a) < length / 2)
        self.shade(m * inside * 0.5 * line(b, 0.022))
        self.shade(m * 0.25 * smooth((length / 2 + 0.05 - np.abs(a)) / 0.02) * line(np.abs(b) - 0.04, 0.03))

    def image(self, size, fill=BASE, values=None):
        """The tones (or values given per texel) as a size-square image (rows down), grown a few texels past each island."""
        tx = self.f.tx
        img = np.full((size, size), np.nan)
        img[tx.rows, tx.cols] = np.clip(self.g if values is None else values, 0, 1)
        have = ~np.isnan(img)
        for _ in range(8):
            acc = np.zeros_like(img)
            cnt = np.zeros_like(img)
            v = np.where(have, img, 0)
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                acc += np.roll(np.roll(v, dy, 0), dx, 1)
                cnt += np.roll(np.roll(have.astype(float), dy, 0), dx, 1)
            new = ~have & (cnt > 0)
            img[new] = acc[new] / cnt[new]
            have |= new
        img[~have] = fill
        return img


def rounded_rect(u, v, u0, u1, v0, v1, r):
    """Signed distance to a rounded rectangle (below 0 inside)."""
    cu, cv = (u0 + u1) / 2, (v0 + v1) / 2
    hu, hv = (u1 - u0) / 2 - r, (v1 - v0) / 2 - r
    du, dv = np.abs(u - cu) - hu, np.abs(v - cv) - hv
    out = np.hypot(np.maximum(du, 0), np.maximum(dv, 0))
    return out + np.minimum(np.maximum(du, dv), 0) - r


def pointed_pocket(u, v, u0, u1, v0, v1, point):
    """A patch pocket with a pointed bottom (a jeans back pocket): the rectangle's lower edge comes down to a point
    point units below its corners. Signed distance, roughly."""
    cu = (u0 + u1) / 2
    hw = (u1 - u0) / 2
    box = np.maximum(np.maximum(np.abs(u - cu) - hw, v - v1), v0 - v)
    # The V bottom: a line from each lower corner to the point.
    slope = point / hw
    bottom = (v0 - point + slope * np.abs(u - cu)) - v
    bottom = bottom / math.sqrt(1 + slope * slope)
    return np.maximum(np.maximum(np.maximum(np.abs(u - cu) - hw, v - v1), bottom), -np.inf)


INK = 0.16              # the ink outlines' tone (as the Meshy jacket's drawn lines, near black)
INK_WIDTH = 0.022
INK_COARSE = 0.02   # rig units a texel past which ink lines are widened (ink)


def polygon_sd(u, v, pts):
    """Signed distance (below 0 inside, exact enough near the edges) to a convex polygon given counter-clockwise or
    clockwise; the sign is fixed from the polygon's own middle."""
    pts = np.asarray(pts, float)
    mid = pts.mean(0)
    out = np.full(len(u), -np.inf)
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        e = b - a
        n = np.array([e[1], -e[0]]) / np.linalg.norm(e)
        if (mid - a) @ n > 0:
            n = -n
        out = np.maximum(out, (u - a[0]) * n[0] + (v - a[1]) * n[1])
    return out


def ink(c, sd, mask=None, width=INK_WIDTH, tone=INK, soft=0.012):
    """An ink line along sd == 0, width its half width: solid across, with only a soft-pixel edge (a line that fades
    across its whole width reads grey and blurred beside the Meshy jacket's crisp drawing)."""
    m = 1.0 if mask is None else mask
    # On a garment whose texels are coarser than INK_COARSE (the long coats, the romper: 0.026-0.030 units a texel
    # at 1024), lines a touch wider and their edges a touch softer, to the texel size: drawn at the jacket's width
    # they were under two texels across and stair-stepped into what looked like doubled outlines (Maru, 2026-12-05:
    # keep 1024 images, thicken a little). The jacket, shirts and shorts are finer, so unchanged.
    unit = getattr(getattr(c.f, 'tx', None), 'unit', 0.0)
    if unit > INK_COARSE:
        width = width * min(unit / INK_COARSE, 1.3)
        soft = max(soft, 0.45 * unit)
        if width < 0.5 * unit:       # a thin line under a texel across: as wide as one, lighter by as much
            tone = 1 - (1 - tone) * width / (0.5 * unit)
            width = 0.5 * unit
    k = smooth((width - np.abs(sd)) / (2 * soft) + 0.5)
    c.shade(m * (1 - tone) * k)


def stroke(a, b, p0, p1, bend=0.0):
    """A stroke from p0 to p1 in a chart (a, b), bowed bend units to its left at the middle: each texel's share along
    it (0..1 on it), its distance across it and the stroke's taper (1 in the middle, 0 at the ends)."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    e = p1 - p0
    L = np.linalg.norm(e)
    e = e / L
    n = np.array([-e[1], e[0]])
    da, db = a - p0[0], b - p0[1]
    t = (da * e[0] + db * e[1]) / L
    across = da * n[0] + db * n[1] - bend * 4 * t * (1 - t)
    taper = np.sin(np.pi * np.clip(t, 0, 1)) ** 0.7 * ((t > 0) & (t < 1))
    return t, across, taper


def crease(c, a, b, p0, p1, bend=0.0, width=0.035, dark=0.45, soft=0.10, mask=None):
    """A wrinkle drawn as the Meshy jacket's are: a tapered ink slash, with a soft shade on its bowed side."""
    t, across, taper = stroke(a, b, p0, p1, bend)
    m = 1.0 if mask is None else mask
    c.shade(m * dark * line(across, width * taper + 1e-4) * taper)
    side = 1 if bend >= 0 else -1
    c.shade(m * soft * bump(across + side * width * 3, width * 4) * taper)


def rounded_polygon_sd(u, v, pts, r):
    """Signed distance to a convex polygon with its corners rounded by r (true distance outside, so the rounding is
    round): the polygon shrunk by r (each edge moved in by r, consecutive edges met again), then grown back by r."""
    P = np.asarray(pts, float)
    mid = P.mean(0)
    lines = []
    for i in range(len(P)):
        a, b = P[i], P[(i + 1) % len(P)]
        e = (b - a) / np.linalg.norm(b - a)
        n = np.array([e[1], -e[0]])
        if (mid - a) @ n > 0:
            n = -n                                   # n points out
        lines.append((a - n * r, e, n))
    Q = []
    for i in range(len(lines)):
        (a1, e1, _), (a2, e2, _) = lines[i - 1], lines[i]
        t = np.linalg.solve(np.array([e1, -e2]).T, a2 - a1)
        Q.append(a1 + e1 * t[0])
    Q = np.array(Q)
    inside = np.full(len(u), -np.inf)
    for (a, e, n) in [(Q[i], None, None) for i in range(len(Q))]:
        pass
    # Inside: the largest edge distance (negative); outside: the distance to the nearest edge segment.
    best = np.full(len(u), np.inf)
    hp = np.full(len(u), -np.inf)
    for i in range(len(Q)):
        a, b = Q[i], Q[(i + 1) % len(Q)]
        ab = b - a
        L2 = ab @ ab
        t = np.clip(((u - a[0]) * ab[0] + (v - a[1]) * ab[1]) / L2, 0, 1)
        best = np.minimum(best, np.hypot(u - a[0] - t * ab[0], v - a[1] - t * ab[1]))
        n = np.array([ab[1], -ab[0]]) / np.sqrt(L2)
        if (Q.mean(0) - a) @ n > 0:
            n = -n
        hp = np.maximum(hp, (u - a[0]) * n[0] + (v - a[1]) * n[1])
    return np.where(hp > 0, best, hp) - r
