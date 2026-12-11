"""The hand-made hair kit, low-poly mass (dev_notes/hair.md, the kit's "Mass" part): a hairstyle as one sheet of strips
flowing from where the art says the hair comes from (a parting line, or a whorl at the crown), joined into one mass
over the head and parting into separate locks only below the notches the art draws, each ending at the art's tip.
Strands and the grooves between locks are drawn by the texture, along the flow. About 1k triangles.

    python3 anim_scripts/hair_kit/mass.py <build folder> <out folder> <style> [...]

Same inputs and outputs as kit.py (it uses kit.py's head, sprites, lock plan, hull walk, tails and writer). The sheet
is single: the game draws hair two-sided (MarusSmooth_Shaders.xml, cullMode None), so no faces are hidden inside.
"""
import json, math, os, sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K

UPPER_ROWS = 5        # rows of a strip from its source down to where it parts from its neighbours
LOWER_ROWS = 3        # rows from there to its tip
ACROSS_WIDE = 0.07    # cells: a lock wider than this gets a middle line more across (3 lines, else 4)
SEEDS = 240           # seeds round the source's outline, to find which one lands where (Source.seed_for)
GROOVE = 0.006        # cells the line between two locks sinks toward the head, a groove the light catches
CURL = 0.3            # a free lock's edges curl toward the head by this share of its half width
PART_FRONT = math.radians(42)   # the parting's front end: this far from straight up, toward the face
PART_BACK = math.radians(30)    # its back end at the crown: this far behind straight up
SEAM_BACK = math.radians(65)    # with a seam down the back (the back sprite parted too): its end
JOIN_GAP = math.radians(30)   # a gap between neighbouring locks' edges up to this is closed
GRAVITY = 0.07        # share a strip's heading turns toward straight down each step of its path round the head
PART_REACH = 0.45     # share of the head's half width either side of its middle a parting is looked for in (bows and
                      # ribbons at the sides draw lines too)
SEAM_RUN = 18         # pixels a line must run down the middle of the back sprite to be a seam down the back
PART_START = 9        # pixels under the top edge a parting's line must start within
PART_BAND = 0.3       # or the share of a band under the top edge with a line at its column
PART_WIDE = 0.8       # share of the head's width the hair's top must span for a parting to be looked for
PART_RUN = 12         # pixels a line must run down for a parting
PART_DIP = 4          # pixels the top edge must dip for a parting (or a mix of the two)
TAIL_LOCKS = 4        # locks round a tail (kit.py's 6)
TAIL_RING_STEP = 0.045   # cells between a tail's rings (kit.py's 0.026)
MIN_UPPER = 0.06      # cells a strip's joined part reaches down from its start at least
CAP_GRID = (6, 24)    # the cap's rows from the crown and columns round
ROUND_ACROSS = 0.9    # how far a strip's normals turn toward its edges (each lock lit as rounded)
ROUND_FROM = 0.35     # share of a strip's rows from the source over which that comes in
CAP_INSET = 0.004     # cells the cap is kept under the mass


# ---- where the hair comes from

def ridge_columns(sp, view, fr):
    """Per column of a sprite (within PART_REACH of the head's middle): how long a thin dark line (a pixel darker than
    both 3 to the sides) runs down from just under the hair's top edge there, followed a pixel or two either way a row
    (a parting drawn as a line), in pixels; and how deep the top edge dips there against 7 columns either side (a
    parting drawn as a notch in the outline)."""
    m = sp.m[view]
    if m is None or sp.rgb[view] is None:
        return None, None
    lum = sp.rgb[view].mean(-1)
    x0, x1, y0, y1, z0, z1 = fr['box']
    top = np.array([np.nonzero(m[:, c])[0][0] if m[:, c].any() else 999 for c in range(256)])
    run = np.zeros(256)
    dip = np.zeros(256)
    band = np.zeros(256)

    def ridge(r, c):
        return (3 <= c < 253 and m[r, c] and m[r, c - 3] and m[r, c + 3]
                and lum[r, c] < min(lum[r, c - 3], lum[r, c + 3]) - 18)

    mid, half = (x0 + x1) / 2, (x1 - x0) / 2
    for c0 in range(int(mid - PART_REACH * half), int(mid + PART_REACH * half) + 1):
        if top[c0] > 200:
            continue
        # Start within PART_START rows under the top edge.
        # The share of a band under the top edge with the line at this column (the line may start in the outline).
        hits = n_ = 0
        for r in range(top[c0] + 7, min(top[c0] + 32, 255)):
            if m[r, c0] and m[r, c0 - 3] and m[r, c0 + 3]:
                n_ += 1
                hits += lum[r, c0] < min(lum[r, c0 - 3], lum[r, c0 + 3]) - 18
        band[c0] = hits / n_ if n_ >= 8 else 0
        start = None
        for r in range(top[c0] + 2, top[c0] + PART_START):
            if ridge(r, c0):
                start = r
                break
        if start is not None:
            c, misses, n = c0, 0, 0
            for r in range(start, min(start + 60, 255)):
                hit = [cc for cc in (c, c - 1, c + 1, c - 2, c + 2) if ridge(r, cc)]
                if hit:
                    c = hit[0]
                    n += 1
                    misses = 0
                else:
                    misses += 1
                    if misses > 2:
                        break
            run[c0] = n
        for w in (5, 9, 14):
            side = [top[c0 - w], top[c0 + w]]
            if max(side) < 900 and abs(side[0] - side[1]) <= 3:
                # A notch: the edge lower here than both sides, and they about level (not a slope or a spike).
                dip[c0] = max(dip[c0], top[c0] - max(side))
    band = np.convolve(band, [1 / 3, 1 / 3, 1 / 3], 'same')
    # A head of hair, not a tuft: the hair's top band at least PART_WIDE of the head's width.
    rows_top = [r for r in range(min(top[x0:x1 + 1]), min(top[x0:x1 + 1]) + 25) if r < 256]
    wide = max((m[r].sum() for r in rows_top), default=0)
    if wide < PART_WIDE * (x1 - x0):
        return np.zeros(256), np.zeros(256)
    return np.maximum(run / PART_RUN, band / PART_BAND) * PART_RUN, dip


class Source:
    """A parting (a line on the scalp from front to back, hair falling to either side of it) or a whorl (a point, hair
    falling all round it), as unit directions from the head's middle."""

    def __init__(self, H, sp, fr):
        self.H = H
        self.kind = 'whorl'
        self.front = self.back = H.pole.copy()
        self.part_x = None
        if sp is None:
            return
        run, dip = ridge_columns(sp, 0, fr)
        if run is None:
            return
        score = run / PART_RUN + np.clip(dip, 0, 8) / PART_DIP
        best = int(np.argmax(score))
        if score[best] < 1:
            return
        x = fr['cx'] - (best - fr['midX']) * fr['sx']
        xn = float(np.clip((x - H.c[0]) / H.r[0], -0.8, 0.8))
        self.kind = 'part'
        self.part_x = x
        self.front = unit([xn * math.cos(PART_FRONT), math.cos(PART_FRONT), math.sin(PART_FRONT)])
        # The back sprite parted down its middle too (a seam down the back): the parting runs on down the back.
        brun, bdip = ridge_columns(sp, 2, fr)
        seam = brun is not None and brun[118:138].max() >= SEAM_RUN
        back = SEAM_BACK if seam else PART_BACK
        self.seam = bool(seam)
        self.back = unit([xn * 0.4 * math.cos(back), math.cos(back), -math.sin(back)])

    def seeds(self, n=SEEDS):
        """(start direction, first direction along the head) round the source's outline, in order: right side front to
        back, round the back end, left side back to front, round the front end (a whorl: a fan all round)."""
        H = self.H
        out = []
        if self.kind == 'whorl':
            p = self.front
            a = unit(np.cross(p, [1.0, 0, 0]))   # forward-ish in the tangent plane
            if a[2] < 0:
                a = -a
            b = unit(np.cross(p, a))
            if b[0] < 0:
                b = -b
            for i in range(n):
                t = 2 * math.pi * i / n
                out.append((p, unit(a * math.cos(t) + b * math.sin(t))))
            return out
        Pf, Pb = self.front, self.back
        ang = math.acos(float(np.clip(Pf @ Pb, -1, 1)))
        def slerp(a):
            if ang < 1e-6:
                return Pf
            return unit((math.sin((1 - a) * ang) * Pf + math.sin(a * ang) * Pb) / math.sin(ang))
        def along(a):
            q, r = slerp(max(a - 0.01, 0)), slerp(min(a + 0.01, 1))
            return unit(r - q)
        def right_of(p, t):
            s = unit(np.cross(t, p))
            return s if s[0] >= 0 else -s
        side = n // 5
        fan = (n - 2 * side) // 2
        for i in range(side):   # right side, front to back
            a = i / max(side - 1, 1)
            p = slerp(a)
            out.append((p, right_of(p, along(a))))
        p, t = Pb, along(1)
        r = right_of(p, t)
        for i in range(1, fan):   # round the back end: right, back, left
            u = math.pi * i / fan
            out.append((p, unit(r * math.cos(u) + t * math.sin(u))))
        for i in range(side):   # left side, back to front
            a = 1 - i / max(side - 1, 1)
            p = slerp(a)
            out.append((p, -right_of(p, along(a))))
        p, t = Pf, along(0)
        r = right_of(p, t)
        for i in range(1, fan):   # round the front end: left, front, right
            u = math.pi * i / fan
            out.append((p, unit(-r * math.cos(u) - t * math.sin(u))))
        return out


def unit(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-12)


def trace(r0, t0, step, most):
    """Directions along a strip's path round the head: it sets off from r0 heading t0 and turns, a share GRAVITY each
    step, toward straight down (as hair leaves a parting sideways and falls), each step along the sphere. (Great
    circles from a parting all meet at the ears, bunching the strips there and leaving the top bare.)"""
    d, t = unit(r0), unit(t0)
    out = [d]
    for _ in range(most):
        d = unit(d + t * step)
        t = t - (t @ d) * d
        down = np.array([0.0, -1.0, 0.0])
        down = down - (down @ d) * d
        if np.linalg.norm(down) > 1e-6:
            t = unit(t) * (1 - GRAVITY) + unit(down) * GRAVITY
        t = unit(t - (t @ d) * d)
        out.append(d)
    return np.array(out)


def landing(H, r0, t0):
    """Where a strip from r0 heading t0 comes down: the horizontal angle round the head (0 the face, + the figure's
    right) at which its great circle passes a little below the head's middle."""
    D = trace(r0, t0, 0.03, 120)
    below = np.nonzero(D[:, 1] <= -0.15)[0]
    best = D[below[0]] if len(below) else D[-1]
    return math.atan2(best[0], best[2])


class SeedMap:
    """Which seed on the source lands at a given angle round the head (Source.seeds, landing), interpolated."""

    def __init__(self, H, src):
        self.seeds = src.seeds()
        ang = np.array([landing(H, r, t) for r, t in self.seeds])
        self.ang = np.unwrap(ang)

    def at(self, phi):
        a = self.ang
        lo, hi = a.min(), a.max()
        # Bring phi into the unwrapped range.
        while phi < lo:
            phi += 2 * math.pi
        while phi > lo + 2 * math.pi:
            phi -= 2 * math.pi
        order = np.argsort(a)
        k = np.interp(phi, a[order], order.astype(float), period=None) if phi <= hi else len(a) - 0.5
        i0 = int(math.floor(k)) % len(self.seeds)
        i1 = (i0 + 1) % len(self.seeds)
        f = k - math.floor(k)
        r = unit(self.seeds[i0][0] * (1 - f) + self.seeds[i1][0] * f)
        t = self.seeds[i0][1] * (1 - f) + self.seeds[i1][1] * f
        t = unit(t - (t @ r) * r)
        return r, t


# ---- walking a strip's line over the hull (kit.Kit.lock_spine, from a seed on the source rather than the pole)

def walk(kit, r0, t0, stop_y):
    """A strip's line from the source down to height stop_y: round the head on its great circle (over the cap, then
    the hull's outer surface), then straight down the hull, carried over holes in it."""
    H = kit.head
    pts = []
    step = K.STEP / np.mean(H.r)
    D = trace(r0, t0, step, int(math.pi * 0.85 / step))
    head = H.depth(H.c, D)
    hair = kit.hair_out(H.c, D, head * 1.6)
    last = None
    for k, d in enumerate(D):
        tp = math.acos(float(np.clip(d @ H.pole, -1, 1)))
        pp = math.atan2(float(d @ H.e1), float(d @ H.e2))
        hd = head[k] if not np.isnan(head[k]) else 0.0
        h = hair[k]
        if not np.isnan(h) and tp >= K.CAP_TO and last is not None and abs(h - K.THICK * 0.5 - last) > 0.06:
            h = np.nan
        if tp < K.CAP_TO:
            rr = kit.cap_radius(tp, pp) + K.THICK * 0.5
        elif np.isnan(h):
            rr = max(last if last else 0, hd + K.CAP_GAP + K.THICK * 0.5)
        else:
            rr = 0.6 * max(h - K.THICK * 0.5, hd + K.CAP_GAP + K.THICK * 0.5) + 0.4 * (last if last else h)
        if tp >= K.CAP_TO and d[1] < -0.05:
            break
        q = H.c + d * rr
        pts.append(q)
        last = rr
        if q[1] < stop_y:
            return pts
    if not pts:
        return pts
    p = pts[-1]
    horiz = np.array([p[0] - H.c[0], 0, p[2] - H.c[2]])
    hn = np.linalg.norm(horiz)
    if hn < 1e-6:
        return pts
    horiz /= hn
    rho = hn
    ys = np.arange(p[1] - K.STEP, stop_y - K.STEP * 0.5, -K.STEP)
    if len(ys) == 0:
        return pts
    O = np.c_[np.full_like(ys, H.c[0]), ys, np.full_like(ys, H.c[2])]
    Dh = np.tile(horiz, (len(ys), 1))
    hits = K.ray_hits(O, Dh, kit.htri)
    headh = K.ray_hits(O, Dh, H.tri)
    for k in range(len(ys)):
        hk = hits[k][np.isfinite(hits[k])]
        cand = hk[(hk > rho - 0.07) & (hk < rho + 0.05 + K.THICK)]
        hd = headh[k][np.isfinite(headh[k])]
        inner = (hd.max() if len(hd) else 0) + K.CAP_GAP + K.THICK * 0.5
        r_new = max(cand.max() - K.THICK * 0.5, inner) if len(cand) else max(rho, inner)
        rho = 0.5 * r_new + 0.5 * rho
        pts.append(O[k] + horiz * rho)
    return pts


def akey(phi):
    """An angle as a key, the same however many turns it is written with."""
    return round(phi % (2 * math.pi), 5) % round(2 * math.pi, 5)


def resample(P, n):
    """n points evenly along polyline P (and its length)."""
    P = np.asarray(P, float)
    if len(P) < 2:
        return np.repeat(P[:1], n, 0), 0.0
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)]
    ss = np.linspace(0, s[-1], n)
    return np.c_[[np.interp(ss, s, P[:, k]) for k in range(3)]].T, float(s[-1])


def cut_at(P, y):
    """Polyline P up to where it first comes down to height y (the point there included)."""
    P = np.asarray(P, float)
    for i in range(1, len(P)):
        if P[i, 1] <= y:
            a, b = P[i - 1], P[i]
            f = (a[1] - y) / max(a[1] - b[1], 1e-9)
            return np.vstack([P[:i], a + (b - a) * f])
    return P


# ---- the mass

class Mass:
    def __init__(self, kit, src):
        self.kit = kit
        self.H = kit.head
        self.src = src
        self.map = SeedMap(self.H, src)
        self.walks = {}

    def line(self, phi, stop_y):
        key = (akey(phi), round(stop_y, 4))
        if key not in self.walks:
            r0, t0 = self.map.at(phi)
            self.walks[key] = walk(self.kit, r0, t0, stop_y)
        return self.walks[key]

    def build(self, plan):
        kit = self.kit
        H = self.H
        F_all = []
        plan = [list(l) for l in sorted(plan, key=lambda l: l[0])]
        # Neighbours share their edge exactly (the plan's runs can leave a sliver between them, or none at all where the
        # views meet), round the back to the first; only a real stretch with no hair (over JOIN_GAP) stays open.
        n = len(plan)
        for j in range(n):
            nxt = plan[(j + 1) % n]
            gap = (nxt[0] - plan[j][1] + math.pi) % (2 * math.pi) - math.pi
            if abs(gap) <= JOIN_GAP and n > 1:
                plan[j][1] += gap / 2
                nxt[0] -= gap / 2
        # The line between two locks is shared: one walk to the height of their notch there.
        bounds = {}
        for j, l in enumerate(plan):
            bounds.setdefault(akey(l[0]), []).append(l[8])
            bounds.setdefault(akey(l[1]), []).append(l[9])
        bound_y = {k: max(v) for k, v in bounds.items()}   # the higher notch, so neither lock's upper part runs short
        for j, l in enumerate(plan):
            got = self.strip(l, j, bound_y)
            if got:
                kit.parts.append(got)

    def strip(self, l, j, bound_y):
        kit, H = self.kit, self.H
        pa, pb, pt, y_tip, y_notch = l[0], l[1], l[2], l[3], l[4]
        ya, yb = bound_y[akey(pa)], bound_y[akey(pb)]
        width = max(l[7], np.linalg.norm(H.r[[0, 2]]) / math.sqrt(2) * (pb - pa))
        n_across = 4 if width > ACROSS_WIDE else 3
        U = []    # per line across: its upper part resampled, its length
        for k in range(n_across):
            f = k / (n_across - 1)
            phi = pa + (pb - pa) * f
            y_end = ya + (yb - ya) * f
            r0, _ = self.map.at(phi)
            start_y = H.c[1] + r0[1] * H.r[1]
            # A notch above where this line starts (low on the back, under a seam) would leave it nothing.
            y_end = min(y_end, start_y - MIN_UPPER)
            P = self.line(phi, y_end)
            if len(P) < 2:
                return None
            P = cut_at(P, y_end)
            R, L = resample(P, UPPER_ROWS + 1)
            if k in (0, n_across - 1):
                # The line between two locks sunk a little: a groove.
                d = R - H.c
                R = R - GROOVE * d / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-12) * np.linspace(0.3, 1, len(R))[:, None]
            U.append((R, L))
        edge = np.array([u[0][-1] for u in U])
        mid = (n_across - 1) / 2
        C0 = (edge[int(math.floor(mid))] + edge[int(math.ceil(mid))]) / 2
        s0 = np.mean([u[1] for u in U])
        # Below the notches: the middle line walked on down to the tip, leaning to where the art draws it, the lines
        # across drawing in to it as a leaf.
        lower = None
        if y_tip < C0[1] - 0.01:
            Pc = self.line((pa + pb) / 2, y_tip)
            Pc = np.asarray(Pc, float)
            below = Pc[Pc[:, 1] < C0[1]]
            path = np.vstack([C0, below]) if len(below) else np.vstack([C0, C0 - [0, C0[1] - y_tip, 0]])
            path, Ll = resample(path, LOWER_ROWS + 1)
            t = np.linspace(0, 1, LOWER_ROWS + 1)
            e = t * t * (3 - 2 * t)
            wh = l[6]
            if wh is not None:
                ax = 0 if wh[0] in (0, 2) else 2
                path[:, ax] += (wh[1] - path[-1, ax]) * e
            pointed = l[5]
            w = np.sqrt(np.clip(1 - t * t, 0, 1)) * (1 - pointed) + (1 - t ** K.PLAN_LEAF) * pointed
            w[-1] = 0.0 if pointed > 0.5 else 0.25
            lower = (path, Ll, w)
        # Vertices: rows down, lines across.
        V, UV = [], []
        var = j % K.VARIANTS
        rows = UPPER_ROWS + 1 + (LOWER_ROWS if lower else 0)
        for r in range(rows):
            for k in range(n_across):
                x = k / (n_across - 1)
                if r <= UPPER_ROWS:
                    R, L = U[k]
                    p = R[r]
                    s = L * r / UPPER_ROWS
                else:
                    path, Ll, w = lower
                    q = r - UPPER_ROWS
                    off = edge[k] - C0
                    p = path[q] + off * w[q]
                    # Free edges curl toward the head.
                    inward = np.array([H.c[0] - p[0], 0, H.c[2] - p[2]])
                    inward = inward / (np.linalg.norm(inward) + 1e-12)
                    p = p + inward * CURL * np.linalg.norm(off) * w[q] * (2 * x - 1) ** 2
                    s = s0 + Ll * q / LOWER_ROWS
                V.append(p)
                UV.append(((var + 0.04 + 0.92 * x) / K.VARIANTS, K.LOCK_V0 + min(s / K.SPAN, 1) * (K.LOCK_V1 - K.LOCK_V0)))
        F = []
        for r in range(rows - 1):
            for k in range(n_across - 1):
                a = r * n_across + k
                b = a + 1
                c = a + n_across + 1
                d = a + n_across
                F += [(a, d, c), (a, c, b)]
        kit.add(np.array(V), strip_normals(np.array(V).reshape(rows, n_across, 3), H, U[0][1] if U else 0.1), np.array(UV), F)
        return {'part': 'strip', 'phi': [round(math.degrees(pa), 1), round(math.degrees(pb), 1)],
                'across': n_across, 'tip_y': round(y_tip, 3), 'free': lower is not None}


def strip_normals(G, H, length):
    """A strip's normals (G: rows x lines across x 3), its own, not shared with its neighbours: the light rounds over
    each lock as over a lock of its own though the sheet is joined. Out from the surface, turned toward the edges
    across it by ROUND_ACROSS (fading in from the source over ROUND_FROM of the way down, where the locks run
    together)."""
    rows, n, _ = G.shape
    drow = np.gradient(G, axis=0)
    dcol = np.gradient(G, axis=1)
    N = np.cross(dcol, drow)
    out = G - np.stack([np.full(G.shape[:2], H.c[0]), np.minimum(G[..., 1], H.c[1]), np.full(G.shape[:2], H.c[2])], -1)
    flip = (N * out).sum(-1) < 0
    N[flip] *= -1
    N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-12
    across = dcol / (np.linalg.norm(dcol, axis=-1, keepdims=True) + 1e-12)
    x = np.linspace(-1, 1, n)[None, :, None]
    fade = np.clip(np.arange(rows) / max(rows - 1, 1) / ROUND_FROM, 0, 1)[:, None, None]
    N = N + across * x * ROUND_ACROSS * fade
    N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-12
    return N.reshape(-1, 3)


def smooth_normals(kit):
    """Normals from the faces, shared by every vertex at the same place (strips meet at seams), pointing away from the
    head's upright line (the game lights by them; hair is two-sided)."""
    V = np.array(kit.verts)
    F = np.array(kit.faces)
    key = np.round(V / 1e-4).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    acc = np.zeros((inv.max() + 1, 3))
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    fn = np.cross(b - a, c - a)
    H = kit.head
    cen = (a + b + c) / 3
    out = cen - np.c_[np.full(len(cen), H.c[0]), np.minimum(cen[:, 1], H.c[1]), np.full(len(cen), H.c[2])]
    fn = np.where(((fn * out).sum(1) < 0)[:, None], -fn, fn)
    for i in range(3):
        np.add.at(acc, inv[F[:, i]], fn)
    N = acc[inv]
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    kit.norms = [tuple(n) for n in N]
    # Wind every face outward, as the game's other hair is.
    kit.faces = [tuple(f) if (fn_i @ np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]])) > 0 else (f[0], f[2], f[1])
                 for f, fn_i in zip(kit.faces, fn)]


def make(src, dst, style, head, tex, fr):
    hull = os.path.join(src, style + '.full.txt')
    if not os.path.exists(hull):
        print('MASS %s: no hull' % style)
        return
    hv, hf, keys = K.read_hair(hull)
    spp = os.path.join(src, 'sprites', style)
    sp = K.Sprites(spp, fr) if os.path.exists(spp + '_south.rgba') else None
    kit = K.Kit(head, hv, hf, sp)
    kit.cap(False)
    plan = sp.lock_plan(head) if sp else []
    if not plan:
        print('MASS %s: no plan from the art, left to kit.py' % style)
        return
    # Tails first, so the strips aren't walked out along them (as kit.make).
    kit.lock_spines()
    found, cen, area, d_head = K.find_pieces(kit)
    if found:
        gone = np.zeros(len(hf), bool)
        for _, piece, _, _ in found:
            gone[piece] = True
        cover = kit.cap_r[3]
        kit.htri = hv[hf[~gone]]
        kit.cap(False, cover)
    source = Source(head, sp, fr)
    mass = Mass(kit, source)
    mass.build(plan)
    kit.htri = hv[hf]
    # A coarse cap tucked under the mass, so no slit between strips shows the scalp.
    saved = kit.cap_r
    kit.cap(True, None, grid=CAP_GRID, inset=CAP_INSET)
    kit.cap_r = saved
    # Tails in fewer, coarser locks, as low as the mass.
    K.TAIL_LOCKS, K.RING_STEP = TAIL_LOCKS, TAIL_RING_STEP
    K.tails(kit, found, cen, area, d_head)
    out = os.path.join(dst, style)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    K.write(out + '.txt', kit, hv, keys, style)
    Image.fromarray(tex, 'RGBA').save(out + '.png')
    json.dump({'style': style, 'source': source.kind, 'part_x': source.part_x, 'seam': getattr(source, 'seam', False),
               'parts': kit.parts}, open(out + '.kit.json', 'w'), indent=1, default=float)
    print('MASS %s: %s, %d strips, %d triangles' % (style, source.kind, sum(1 for p in kit.parts if p['part'] == 'strip'), len(kit.faces)))


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    src, dst, styles = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(dst, exist_ok=True)
    fr = K.read_frame(os.path.join(src, 'frame.txt'))
    head = K.Head(fr)
    tex = K.texture()
    for style in styles:
        try:
            make(src, dst, style, head, tex, fr)
        except Exception as e:
            import traceback
            print('MASS %s failed: %s' % (style, e))
            traceback.print_exc()


if __name__ == '__main__':
    main()
