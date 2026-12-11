"""The hand-made hair kit, first prototype (dev_notes/hair.md, "Making it look hand-made", 3): a hairstyle re-made as
parts a hand modeller would make, a smooth cap over the scalp and a ring of tapered locks hanging from it, each lock
ending in a clean point, fitted to the hull HairBuilder.cs builds from the style's sprites (so every installed style
gets one, with no art copied: the shapes are our own, the sprites only say where hair is).

    python3 anim_scripts/hair_kit/kit.py <build folder> <out folder> <style> [...]

<build folder> is anim_scripts/hairbuild/run.sh's output with M3AT_FRAME=1 set (frame.txt: the sprites' map onto the
chibi and its head; <style>.full.txt: the hull, uncut). Writes <out>/<style>.txt and .png in the game's hair format
(SkinnedFigure.LoadHair; as a M3AThair/ style), and <style>.kit.json (the parts and their numbers, for review).

Space: game model space, cells, +x the figure's right, +y up, +z the way it faces. The head is taken as an ellipsoid
(fitted to its vertices above the eyes) for directions; every distance out is measured on the real head and hull by
casting rays.
"""
import json, math, os, sys
import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- parts' numbers (cells unless said)
LOCKS = 24            # locks round the head
LOCK_VARY = 0.3       # share by which locks' widths and thicknesses differ, either way
LOCK_OVERLAP = 1.8    # each lock's width over its share of the ring round, so neighbours overlap and no gap shows
THICK = 0.022         # a lock's thickness (out from the head) at its widest
CAP_GAP = 0.006       # the cap kept this far off the head at least
POLE_TILT = math.radians(22)   # the crown (where the locks part from) tilted back from straight up
ROOT_AT = math.radians(2)      # locks start this far from the crown pole
CAP_TO = math.radians(62)      # the cap reaches this far from the pole (under the locks' upper parts)
STEP = 0.008          # the locks' spine is walked in steps this long
TIP_SHARE = 0.35 
ROUND_TIP = 0.12      # the share a rounded tip narrows over     # the last share of a lock's length over which it narrows to its point
CRESCENT = 0.35       # how far a lock's edges curl in toward the head, as a share of its half width
RING_AT = 0.11        # cells down a lock from its root where the highlight ring is
TEX = 512             # the texture's size
VARIANTS = 8          # lock pattern variants side by side across it
RING_STEP = 0.026     # cells between a lock's rings
FRONT_DENSE = 0.3     # locks closer together at the front (the fringe) by this share, wider apart at the back
ROOT_SINK = 0.05      # cells of a lock's length over which its root rises out of the cap (so no ring of root ends shows)
SECTION = [(-1, 1), (-0.4, 1), (0.4, 1), (1, 1), (0, -1)]   # a lock's cross-section: (across, out 1 / in -1)
SPRITE_SLACK = 1      # pixels round a place within which a sprite's hair counts
SEES = 0.5            # least share of a place's outward direction towards a sprite for that sprite to have a say
POINT_LEAST = 0.3     # the least pointedness: even a smooth cut's locks taper a little, as toon hair's do
JAG_FULL = 3.0        # pixels of jag in a sprite's lower edge at which the locks end fully pointed
GAP_STEPS = 10        # steps a lock is carried over a hole in the hull while the sprites have hair there
PLAN_FRONT = 50       # degrees either side of the face (and the back) the front (back) sprite plans the locks
PLAN_OUT = 1.15       # the head's radii times this: where the art's columns are taken to lie round the head
PLAN_PROM = 4         # pixels a tip must stand below the notches either side of it
PLAN_NARROWEST = 8    # degrees: a narrower lock is joined to a neighbour
PLAN_WIDEST = 25      # degrees: a lock no wider (wider stretches with no tip are split)
PLAN_SHARP = 14       # pixels from its notches to its tip at which a lock is fully pointed
PLAN_LEAF = 1.6       # the power of a pointed lock's taper from its notches (1 straight, higher fuller)
PLAN_OVERLAP = 1.3    # a planned lock's width over its notch-to-notch span, so neighbours overlap
BACK_FIXED = os.environ.get('KIT_BACK_FIXED') is not None   # the back sprite read as HairBuilder reads it (its column
                      # 255 less the front's); off, the old read, mirrored the other way (asymmetric styles' backs swapped
                      # sides). mass2.py turns it on; kit.py and mass.py keep the old read so their output is as it was.
PLANNED = os.environ.get('KIT_UNPLANNED') is None   # locks planned from the art's tips (else LOCKS even ones)
SPAN = 1.0            # cells of lock length the texture's height covers (v = distance from the root / SPAN)


def back_x(f, c):
    """The x a column of the back sprite stands for (see BACK_FIXED)."""
    if BACK_FIXED:
        return f['cx'] - ((255 - c) - f['midX']) * f['sx']
    return f['cx'] + ((255 - c) - f['midX']) * f['sx']


# ---- reading

def read_frame(path):
    f = {}
    verts, faces = [], []
    for line in open(path):
        s = line.split()
        if not s:
            continue
        if s[0] == 'frame':
            k = ['cx', 'midX', 'sx', 'back', 'hz0', 'sz', 'top', 'chin', 'front', 'half']
            f.update(dict(zip(k, map(float, s[1:]))))
        elif s[0] == 'headbox':
            f['box'] = list(map(int, s[1:]))
        elif s[0] == 'rows':
            f['rows'] = np.array(list(map(float, s[1:])))
        elif s[0] == 'v':
            verts.append(list(map(float, s[1:5])))
        elif s[0] == 'f':
            faces.append(list(map(int, s[1:4])))
    v = np.array(verts)
    f['head_v'] = v[:, :3]
    f['below_hairline'] = v[:, 3]
    f['head_f'] = np.array(faces)
    return f


def read_hair(path):
    """The hull: vertices, triangles before the builder's walls, and its keys (name -> {vertex: offset})."""
    v, f, keys = [], [], {}
    walls = None
    key = None
    for line in open(path):
        s = line.split()
        if not s:
            continue
        if s[0] == 'v':
            v.append(tuple(map(float, s[1:4])))
        elif s[0] == 'f':
            f.append(tuple(map(int, s[1:4])))
        elif s[0] == 'walls':
            walls = int(s[1])
        elif s[0] == 'key':
            key = s[1]
            keys[key] = {}
        elif s[0] == 'd' and key is not None:
            keys[key][int(s[1])] = tuple(map(float, s[2:5]))
    f = np.array(f)
    if walls is not None:
        f = f[:walls]
    return np.array(v), f, keys


# ---- rays

def ray_hits(orig, dirs, tri):
    """For each ray (orig and dirs: R x 3) every hit distance along it with triangles tri (T x 3 x 3): R x T, inf where
    it misses. Moller-Trumbore, both faces."""
    out = np.full((len(dirs), len(tri)), np.inf, np.float32)
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    e1, e2 = (b - a).astype(np.float32), (c - a).astype(np.float32)
    for s in range(0, len(dirs), 256):
        d = dirs[s:s + 256].astype(np.float32)
        o = orig[s:s + 256].astype(np.float32) if orig.ndim == 2 else np.broadcast_to(orig.astype(np.float32), d.shape)
        p = np.cross(d[:, None, :], e2[None])
        det = np.einsum('tk,rtk->rt', e1, p)
        ok = np.abs(det) > 1e-9
        inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
        tv = o[:, None, :] - a[None].astype(np.float32)
        u = np.einsum('rtk,rtk->rt', tv, p) * inv
        q = np.cross(tv, e1[None])
        w = np.einsum('rk,rtk->rt', d, q) * inv
        t = np.einsum('tk,rtk->rt', e2, q) * inv
        hit = ok & (u >= 0) & (w >= 0) & (u + w <= 1) & (t > 1e-5)
        out[s:s + 256] = np.where(hit, t, np.inf)
    return out


def farthest(h, most):
    """Per ray, the farthest hit no further than most (array or scalar), or nan."""
    h = np.where(h <= np.broadcast_to(np.asarray(most, np.float32).reshape(-1, 1) if np.ndim(most) else most, h.shape), h, np.inf)
    hm = np.where(np.isinf(h), -np.inf, h)
    r = hm.max(1)
    return np.where(np.isinf(r), np.nan, r)


def nearest(h):
    r = h.min(1)
    return np.where(np.isinf(r), np.nan, r)


# ---- the head

class Head:
    def __init__(self, fr):
        v = fr['head_v']
        self.v, self.f = v, fr['head_f']
        self.tri = v[self.f]
        self.top, self.chin = fr['top'], fr['chin']
        h = self.top - self.chin
        up = v[v[:, 1] > self.chin + 0.45 * h]   # the cranium, above about the eyes
        # Centre: x by the frame, y and z and radii by a least-squares axis-aligned ellipsoid.
        A = np.c_[up[:, 0] ** 2, up[:, 1] ** 2, up[:, 2] ** 2, up[:, 0], up[:, 1], up[:, 2]]
        sol, *_ = np.linalg.lstsq(A, np.ones(len(up)), rcond=None)
        a, b, c, d, e, g = sol
        cen = np.array([-d / (2 * a), -e / (2 * b), -g / (2 * c)])
        k = 1 + a * cen[0] ** 2 + b * cen[1] ** 2 + c * cen[2] ** 2
        self.c = cen
        self.r = np.sqrt(k / np.array([a, b, c]))
        self.c[0] = fr['cx']
        # The crown pole: up, tilted back.
        self.pole = np.array([0.0, math.cos(POLE_TILT), -math.sin(POLE_TILT)])
        side = np.array([1.0, 0, 0])
        self.e1 = side
        self.e2 = np.cross(self.pole, side)   # forward-ish (towards the face): pole x right
        if self.e2[2] < 0:
            self.e2 = -self.e2

    def dir(self, theta, phi):
        """The direction theta from the crown pole, phi round it (0 the face, pi/2 the figure's right)."""
        st = np.sin(theta)
        return (np.cos(theta)[..., None] * self.pole + (st * np.cos(phi))[..., None] * self.e2
                + (st * np.sin(phi))[..., None] * self.e1)

    def depth(self, orig, dirs):
        return farthest(ray_hits(orig, dirs, self.tri), 1.0)


def tip_profile(u, point):
    """A lock's width along it (u 0 root to 1 tip) as a share of its full width near the end: a quarter ellipse over a
    short end where point is 0 (a rounded tip, for art with smooth cut edges), a long taper to a point where it is 1."""
    share = ROUND_TIP + (TIP_SHARE - ROUND_TIP) * point
    t = np.clip((u - (1 - share)) / share, 0, 1)
    pointed = (1 - t) ** 0.85
    rounded = np.sqrt(np.clip(1 - t * t, 0, 1))
    return rounded + (pointed - rounded) * point


# ---- the sprites: where the art has hair, as HairBuilder's ToSprite maps a place to each view

class Sprites:
    SOLID = 128   # HairBuilder.Solid

    def __init__(self, prefix, fr):
        self.fr = fr
        self.m = []
        self.rgb = []   # the art's colours, for its inner lines (mass.py's parting)
        for v in ('south', 'east', 'north', 'west'):
            path = prefix + '_' + v + '.rgba'
            if os.path.exists(path):
                px = np.frombuffer(open(path, 'rb').read(), np.uint8).reshape(256, 256, 4)
                self.m.append(px[..., 3] >= self.SOLID)
                self.rgb.append(px[..., :3].astype(float))
            else:
                self.m.append(None)
                self.rgb.append(None)
        if self.m[3] is None and self.m[1] is not None:
            self.m[3] = self.m[1]
        rt = fr['rows']
        self.rows = rt

    def row(self, y):
        rt = self.rows
        slope = 255.0 / (rt[0] - rt[-1])
        if y > rt[0]:
            return (rt[0] - y) * slope
        if y < rt[-1]:
            return 255 + (rt[-1] - y) * slope
        return float(np.interp(-y, -rt, np.arange(256.0)))

    def at(self, view, p, slack=SPRITE_SLACK):
        """Whether view (0 south, 1 east, 2 north, 3 west) has hair at place p, within slack pixels."""
        f = self.fr
        m = self.m[view]
        if m is None:
            return True
        Y = self.row(p[1])
        if view == 0:
            X = f['midX'] + (f['cx'] - p[0]) / f['sx']
        elif view == 2:
            if BACK_FIXED:
                X = 255 - (f['midX'] + (f['cx'] - p[0]) / f['sx'])   # HairBuilder: the back's column is 255 less the front's
            else:
                X = 255 - (f['midX'] + (p[0] - f['cx']) / f['sx'])   # (the old read, mirrored the wrong way)
        else:
            X = f['hz0'] + (p[2] - f['back']) / f['sz']
        xi, yi = int(round(X)), int(round(Y))
        y0, y1 = max(0, yi - slack), min(256, yi + slack + 1)
        x0, x1 = max(0, xi - slack), min(256, xi + slack + 1)
        if y0 >= y1 or x0 >= x1:
            return False
        return bool(m[y0:y1, x0:x1].any())

    def pointed(self):
        """How jagged the art's lower edges are, 0 (a smooth cut) to 1 (spiky): the front and back sprites' bottom
        hair edge per column against itself smoothed, in pixels, over JAG_FULL."""
        jags = []
        for m in (self.m[0], self.m[2]):
            if m is None:
                continue
            cols = np.nonzero(m.any(0))[0]
            if len(cols) < 20:
                continue
            h = np.array([np.nonzero(m[:, c])[0].max() for c in cols], float)
            # Fine jags only: against a short running median, deviations capped (a step between a fringe and
            # side locks is shape, not jag).
            k = 5
            pad = np.r_[np.full(k, h[0]), h, np.full(k, h[-1])]
            sm = np.array([np.median(pad[i:i + 2 * k + 1]) for i in range(len(h))])
            jags.append(np.mean(np.minimum(np.abs(h - sm), 8)))
        return POINT_LEAST + (1 - POINT_LEAST) * float(np.clip((max(jags) if jags else 0) / JAG_FULL, 0, 1))

    def hem(self, view):
        """Per column of a sprite, the row its hair's top run ends at (the art's lower edge seen from that side, the
        first gap going down from the top), or -1 where the column has no hair."""
        m = self.m[view]
        out = np.full(256, -1)
        if m is None:
            return out
        for c in range(256):
            rows = np.nonzero(m[:, c])[0]
            if len(rows) == 0:
                continue
            r = rows[0]
            while r + 1 < 256 and (m[r + 1, c] or (r + 2 < 256 and m[r + 2, c])):   # a one-pixel gap is a line, not the end
                r += 1
            out[c] = r
        return out

    def lock_plan(self, H):
        """The locks the art draws, round the head: the art's lower edge as seen from each side (the front sprite
        within PLAN_FRONT of the face, the back one within it of the back, the side ones between), its tips (lowest
        points standing PLAN_PROM pixels or more below the notches either side) and the notches between them. One lock a
        tip, from notch to notch: [phi from, phi to, phi of its tip, y of its tip, y of its notches, how pointed], phi
        round the crown pole as Head.dir has it, in radians. A stretch with no tip wider than PLAN_WIDEST is split."""
        f = self.fr
        Rx, Rz = H.r[0] * PLAN_OUT, H.r[2] * PLAN_OUT
        samples = []
        lim = math.radians(PLAN_FRONT)
        for view in (0, 2, 1, 3):
            h = self.hem(view)
            for c in range(256):
                if view == 0:
                    a = (f['cx'] - (c - f['midX']) * f['sx'] - H.c[0]) / Rx
                    if abs(a) >= 1:
                        continue
                    phi = math.asin(a)
                    ok = abs(phi) <= lim + 0.04
                elif view == 2:
                    a = (back_x(f, c) - H.c[0]) / Rx   # read mirrored, as Sprites.at
                    if abs(a) >= 1:
                        continue
                    phi = math.pi - math.asin(a)
                    phi = (phi + math.pi) % (2 * math.pi) - math.pi
                    ok = abs(phi) >= math.pi - lim - 0.04
                else:
                    a = (f['back'] + (c - f['hz0']) * f['sz'] - H.c[2]) / Rz
                    if abs(a) >= 1:
                        continue
                    phi = math.acos(a) * (-1 if view == 1 else 1)
                    ok = lim < abs(phi) < math.pi - lim
                if ok:
                    if view == 0:
                        coord = f['cx'] - (c - f['midX']) * f['sx']
                    elif view == 2:
                        coord = back_x(f, c)
                    else:
                        coord = f['back'] + (c - f['hz0']) * f['sz']
                    samples.append((phi, h[c], view, coord))
        if not samples:
            return []
        samples.sort()
        ph = np.array([s_[0] for s_ in samples])
        hh = np.array([s_[1] for s_ in samples], float)
        # On a one-degree ring: the lowest edge among the columns that fall in each degree, -1 for none.
        ring = np.full(360, -1.0)
        self.where = [None] * 360   # per degree, (view, x or z) of its lowest edge's column
        idx = ((np.degrees(ph) + 180) % 360).astype(int)
        for i, v, smp in zip(idx, hh, samples):
            if v > ring[i]:
                ring[i] = v
                self.where[i] = (smp[2], smp[3])
        have = ring >= 0
        if have.sum() < 10:
            return []
        # Fill single missing degrees (where the views meet) from their neighbours.
        for i in np.nonzero(~have)[0]:
            a_, b_ = ring[(i - 1) % 360], ring[(i + 1) % 360]
            if a_ >= 0 and b_ >= 0:
                ring[i] = (a_ + b_) / 2
        if getattr(self, 'ring_bound', None) is not None:
            ring = self.ring_bound(ring, H)   # mass2.py's plan2 (off by default: kit.py and mass.py unchanged)
        have = ring >= 0
        sm = ring.copy()
        for i in range(360):
            if have[i]:
                w = [ring[(i + k) % 360] for k in (-1, 0, 1) if ring[(i + k) % 360] >= 0]
                sm[i] = sum(w) / len(w)
        # Start the ring at a degree with no hair or the highest edge, so no lock wraps round the start.
        start = int(np.nonzero(~have)[0][0]) if (~have).any() else int(np.argmin(sm))
        order = [(start + k) % 360 for k in range(360)]
        locks = []
        # Each run of degrees with hair on its own.
        run = []
        for i in order + [None]:
            if i is not None and have[i]:
                run.append(i)
                continue
            if len(run) >= 3:
                locks += self.plan_run(run, sm)
            run = []
        return locks

    def plan_run(self, run, sm):
        """The locks along a run of degrees with hair (see lock_plan)."""
        v = np.array([sm[i] for i in run])
        n = len(v)
        tips = []
        for k in range(n):
            lo, hi = max(0, k - 2), min(n, k + 3)
            if v[k] < v[lo:hi].max():
                continue
            if tips and k - tips[-1] <= 2 and v[tips[-1]] == v[k]:
                continue
            # Prominence: how far it stands below the highest edge before a lower one either way.
            left = v[:k + 1][::-1]
            right = v[k:]
            def drop(side):
                low = side[0]
                for x in side[1:]:
                    if x > side[0]:
                        break
                    low = min(low, x)
                return side[0] - low
            prom = min(drop(left), drop(right)) if 0 < k < n - 1 else max(drop(left), drop(right))
            if prom >= PLAN_PROM:
                tips.append(k)
        if not tips:
            tips = [int(np.argmax(v))]
        notches = [0] + [tips[j] + int(np.argmin(v[tips[j]:tips[j + 1] + 1])) for j in range(len(tips) - 1)] + [n - 1]
        rows = self.rows
        out = []
        for j, t in enumerate(tips):
            a, b = notches[j], notches[j + 1]
            # Too wide a lock (a straight cut with no tips): split, each with its tip below its middle.
            parts = max(1, int(math.ceil((b - a) / PLAN_WIDEST)))
            for q in range(parts):
                aa = a + (b - a) * q / parts
                bb = a + (b - a) * (q + 1) / parts
                if parts == 1:
                    tt = t
                else:
                    lo_, hi_ = int(aa), min(int(math.ceil(bb)), n - 1)
                    tt = lo_ + int(np.argmax(v[lo_:hi_ + 1]))
                tt = min(max(tt, 0), n - 1)
                notch_row = min((v[int(aa)] + v[min(int(bb), n - 1)]) / 2, v[tt])
                prom = v[tt] - notch_row
                def where_near(k):
                    for off in (0, 1, -1, 2, -2, 3, -3):   # a filled-in degree has none: the nearest that has
                        kk = int(round(k)) + off
                        if 0 <= kk < n and self.where[run[kk]] is not None:
                            return self.where[run[kk]]
                    return None
                wh = where_near(tt)
                # Its width as drawn, in cells: the notches' columns apart, where one view drew both.
                wa, wb = where_near(aa), where_near(min(bb, n - 1))
                drawn = abs(wa[1] - wb[1]) if wa and wb and wa[0] == wb[0] else 0.0
                out.append([self.phi_of(run, aa), self.phi_of(run, bb), self.phi_of(run, tt),
                            float(rows[min(int(v[tt]), 255)]), float(rows[min(int(notch_row), 255)]),
                            float(np.clip(prom / PLAN_SHARP, POINT_LEAST, 1)), wh, drawn,
                            float(rows[min(int(min(v[int(aa)], v[tt])), 255)]), float(rows[min(int(min(v[min(int(bb), n - 1)], v[tt])), 255)])])
        # Slivers (a tip on a flat stretch) joined to the neighbour whose tip is nearer their own in height.
        merged = True
        while merged and len(out) > 1:
            merged = False
            for j, l in enumerate(out):
                if l[1] - l[0] >= math.radians(PLAN_NARROWEST):
                    continue
                k = j - 1 if j == len(out) - 1 or (j > 0 and abs(out[j - 1][3] - l[3]) < abs(out[j + 1][3] - l[3])) else j + 1
                o = out[k]
                keep = o if o[3] <= l[3] else l   # the longer one's tip (lower y) stands
                first, last = (o, l) if o[0] <= l[0] else (l, o)
                out[k] = [min(o[0], l[0]), max(o[1], l[1]), keep[2], keep[3], max(o[4], l[4]), keep[5], keep[6], o[7] + l[7], first[8], last[9]]
                del out[j]
                merged = True
                break
        return out

    @staticmethod
    def phi_of(run, k):
        """The angle of position k (fractional) along a run of ring degrees, unwrapped from the run's start."""
        d0 = run[0]
        return math.radians(d0 + k - 180)

    def hair(self, p, out):
        """Whether every view that sees place p (facing out) has hair there, as HairBuilder.Textured keeps a triangle."""
        n = out / (np.linalg.norm(out) + 1e-12)
        if n[2] > SEES and not self.at(0, p):
            return False
        if n[2] < -SEES and not self.at(2, p):
            return False
        if abs(n[0]) > SEES and not self.at(1 if n[0] < 0 else 3, p):
            return False
        return True


# ---- the parts

def smooth_grid(g, mask, passes, wrap_axis=1):
    """Smooth values over a theta x phi grid (phi wrapping) where mask, nan elsewhere left as is."""
    g = g.copy()
    for _ in range(passes):
        p = np.where(mask, g, np.nan)
        acc = np.zeros_like(g)
        cnt = np.zeros_like(g)
        for dy, dx in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            s = np.roll(p, dx, axis=1)
            if dy:
                s = np.roll(s, dy, axis=0)
                if dy > 0:
                    s[0] = np.nan
                else:
                    s[-1] = np.nan
            ok = ~np.isnan(s)
            acc += np.where(ok, s, 0)
            cnt += ok
        g = np.where(mask & (cnt > 0), acc / np.maximum(cnt, 1), g)
    return g


class Kit:
    def __init__(self, head, hull_v, hull_f, sprites=None):
        self.head = head
        self.sprites = sprites
        self.point = sprites.pointed() if sprites else 1.0
        self.hv, self.hf = hull_v, hull_f
        self.htri = hull_v[hull_f]
        self.verts, self.norms, self.uvs, self.faces = [], [], [], []
        self.parts = []

    def hair_out(self, orig, dirs, most):
        return farthest(ray_hits(orig, dirs, self.htri), most)

    def add(self, v, n, uv, f):
        base = len(self.verts)
        self.verts += list(map(tuple, v))
        self.norms += list(map(tuple, n))
        self.uvs += list(map(tuple, uv))
        self.faces += [tuple(int(i) + base for i in t) for t in f]

    # The cap: a theta x phi grid from the pole to CAP_TO, its radius the hull's out to where it is puffed (smoothed
    # hard), never nearer the head than CAP_GAP. Directions with no hair in the hull are left out.
    def cap(self, add=True, cover=None, grid=(10, 36), inset=0.0):
        H = self.head
        nt, nphi = grid
        th = np.linspace(0, CAP_TO, nt)
        ph = np.linspace(0, 2 * np.pi, nphi, endpoint=False)
        T, P = np.meshgrid(th, ph, indexing='ij')
        D = H.dir(T, P).reshape(-1, 3)
        reach = np.linalg.norm(H.r) * 1.0
        head = H.depth(H.c, D)
        hair = self.hair_out(H.c, D, head * 1.45)
        has = ~np.isnan(hair)
        r = np.where(has, np.maximum(hair - THICK * 0.6, head + CAP_GAP), np.nan)
        r = r.reshape(nt, nphi)
        has = has.reshape(nt, nphi)
        # A direction counts as covered if most of its neighbourhood is: one ragged edge, not holes.
        cov = smooth_grid(has.astype(float), np.ones_like(has), 2) > 0.5
        if cover is not None:
            cov = cover   # where the whole hull has hair (the tails taken out of it for the radius only)
        head2 = head.reshape(nt, nphi)
        r = np.where(np.isnan(r), head2 + CAP_GAP, r)
        r = smooth_grid(r, np.ones_like(cov), 6)
        r = np.maximum(r, head2 + CAP_GAP)
        self.cap_r = (th, ph, r, cov)
        P3 = H.c + D.reshape(nt, nphi, 3) * np.maximum(r - inset, head2 + CAP_GAP * 0.5)[..., None]
        # Normals from the grid.
        dt = np.gradient(P3, axis=0)
        dp = np.roll(P3, -1, axis=1) - np.roll(P3, 1, axis=1)
        N = np.cross(dp, dt)
        N[0] = H.pole
        N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-12
        flip = (N * D.reshape(nt, nphi, 3)).sum(-1) < 0
        N[flip] *= -1
        idx = np.arange(nt * nphi).reshape(nt, nphi)
        f = []
        for i in range(nt - 1):
            for j in range(nphi):
                j2 = (j + 1) % nphi
                if cov[i, j] or cov[i + 1, j] or cov[i, j2] or cov[i + 1, j2]:
                    a, b, c, d = idx[i, j], idx[i + 1, j], idx[i + 1, j2], idx[i, j2]
                    f += [(a, b, c), (a, c, d)]
        # Texture: the cap panel (the right-most variant strip's ... no: its own band at the bottom of the texture).
        u = (P / (2 * np.pi)) * 4 % 1.0
        v = T / CAP_TO
        uv = np.c_[u.ravel() * 0.999, CAP_V0 + v.ravel() * (CAP_V1 - CAP_V0)]
        if add:
            self.add(P3.reshape(-1, 3), N.reshape(-1, 3), uv, f)
            self.parts.append({'part': 'cap', 'covered': round(float(cov.mean()), 3)})

    def cap_radius(self, theta, phi):
        th, ph, r, cov = self.cap_r
        i = np.interp(theta, th, np.arange(len(th)))
        j = (phi % (2 * np.pi)) / (2 * np.pi) * len(ph)
        i0, j0 = int(min(math.floor(i), len(th) - 2)), int(math.floor(j)) % len(ph)
        fi, fj = i - i0, j - math.floor(j)
        j1 = (j0 + 1) % len(ph)
        return ((1 - fi) * (1 - fj) * r[i0, j0] + fi * (1 - fj) * r[i0 + 1, j0]
                + (1 - fi) * fj * r[i0, j1] + fi * fj * r[i0 + 1, j1])

    # One lock at phi: its spine walked down from ROOT_AT on the cap, first round the head (rays from its middle, theta
    # growing) to the head's widest, then straight down (rays out from the upright axis), each step at the hull's outer
    # surface less half a thickness and never inside the head; it ends where the hull has no hair near the last step.
    def lock_spine(self, phi, stop_y=None):
        """A lock's spine at phi. With stop_y (a planned lock's tip) it ends there, carried over holes in the hull,
        and the sprites aren't asked (the plan already has the art's say)."""
        H = self.head
        planned = stop_y is not None
        pts = []
        # Round the head.
        thetas = np.arange(ROOT_AT, math.radians(150), STEP / np.mean(H.r))
        D = H.dir(thetas, np.full_like(thetas, phi))
        head = H.depth(H.c, D)
        hair = self.hair_out(H.c, D, head * 1.6)
        last = None
        gap = 0
        for k, t in enumerate(thetas):
            d = D[k]
            hd = head[k] if not np.isnan(head[k]) else 0.0
            # No hull here (under a tail's root the hull is the tail, taken out for this walk; or a hole in it):
            # carried on just off the head while the art has hair, for GAP_STEPS steps.
            if not np.isnan(hair[k]) and t >= CAP_TO and last is not None and abs(hair[k] - THICK * 0.5 - last) > 0.06 and planned:
                hair[k] = np.nan   # not this lock's surface: a gap
            if np.isnan(hair[k]):
                gap += 1
                if k > 0 and not planned and (not self.sprites or gap > GAP_STEPS):
                    return pts if t < CAP_TO else pts
                rr = (self.cap_radius(t, phi) + THICK * 0.5) if t < CAP_TO else max(last if last else 0, hd + CAP_GAP + THICK * 0.5)
            elif t < CAP_TO:
                gap = 0
                rr = self.cap_radius(t, phi) + THICK * 0.5
            else:
                gap = 0
                if abs(hair[k] - THICK * 0.5 - last) > 0.06:
                    break
                rr = max(hair[k] - THICK * 0.5, hd + CAP_GAP + THICK * 0.5)
                rr = 0.6 * rr + 0.4 * last
            if t >= CAP_TO and d[1] < -0.05:
                # Past the widest going down: switch to straight down from here.
                break
            q = H.c + d * rr
            if planned and q[1] < stop_y:
                return pts + [q]
            if not planned and self.sprites and k > 0 and not self.sprites.hair(q, d):
                return pts
            pts.append(q)
            last = rr
        if not pts:
            return pts
        # Straight down: horizontal rays at each height from the axis through the head's middle.
        p = pts[-1]
        horiz = np.array([p[0] - H.c[0], 0, p[2] - H.c[2]])
        hn = np.linalg.norm(horiz)
        if hn < 1e-6:
            return pts
        horiz /= hn
        rho = hn
        ys = np.arange(p[1] - STEP, (stop_y - STEP * 0.5) if planned else p[1] - 1.2, -STEP)
        if len(ys) == 0:
            return pts
        O = np.c_[np.full_like(ys, H.c[0]), ys, np.full_like(ys, H.c[2])]
        Dh = np.tile(horiz, (len(ys), 1))
        hits = ray_hits(O, Dh, self.htri)
        headh = ray_hits(O, Dh, H.tri)
        gap = 0
        for k, y in enumerate(ys):
            hk = hits[k][np.isfinite(hits[k])]
            # The outer surface nearest the lock's last place (continuity), not a tail further out.
            cand = hk[(hk > rho - 0.07) & (hk < rho + 0.05 + THICK)]
            hd = headh[k][np.isfinite(headh[k])]
            inner = (hd.max() if len(hd) else 0) + CAP_GAP + THICK * 0.5
            if len(cand) == 0:
                # A hole in the hull (its cut leaves them): carried on straight down while the art has hair there.
                gap += 1
                if not planned and (gap > GAP_STEPS or not self.sprites):
                    break
                r_new = max(rho, inner)
            else:
                gap = 0
                r_new = max(cand.max() - THICK * 0.5, inner)
            rho = 0.5 * r_new + 0.5 * rho
            q = O[k] + horiz * rho
            if not planned and self.sprites and not self.sprites.hair(q, horiz):
                break
            pts.append(q)
        return pts

    def lock(self, P, idx, dphi, phi, plan=None):
        """A lock's geometry along spine P (walked points, root first); plan (lock_plan's) sets its width, where it
        parts from its neighbours and where its tip leans."""
        if len(P) < 3:
            return None
        P = np.array(P, float)
        # Smooth the spine a little.
        for _ in range(3):
            P[1:-1] = 0.25 * P[:-2] + 0.5 * P[1:-1] + 0.25 * P[2:]
        seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
        s = np.r_[0, np.cumsum(seg)]
        L = s[-1]
        if L < 0.02:
            return None
        # Resample evenly.
        m = max(6, int(L / RING_STEP))
        ss = np.linspace(0, L, m)
        P = np.c_[[np.interp(ss, s, P[:, k]) for k in range(3)]].T
        H = self.head
        u = ss / L
        u_part = 1 - TIP_SHARE
        if plan is not None:
            # Where it parts from its neighbours: the spine's first place below the notches' height.
            below = np.nonzero(P[:, 1] <= plan[4])[0]
            u_part = float(np.clip(u[below[0]] if len(below) else 0.7, 0.25, 0.95))
            # The tip leaning to where the art draws it: the spine moved round the head toward the tip's angle,
            # eased in from where the lock parts.
            def hdir(a):
                d = H.dir(np.array(math.pi / 2), np.array(a))
                d = np.array([d[0], 0.0, d[2]])
                return d / (np.linalg.norm(d) + 1e-12)
            e = np.clip((u - u_part * 0.6) / (1 - u_part * 0.6), 0, 1)
            e = e * e * (3 - 2 * e)
            wh = plan[6]
            if wh is not None:
                # The tip where the art draws it: its x seen from the front or back, its depth seen from the side.
                axis = 0 if wh[0] in (0, 2) else 2
                P[:, axis] += (wh[1] - P[-1, axis]) * e
            else:
                lean = hdir(plan[2]) - hdir(phi)
                rho_h = np.linalg.norm((P - H.c)[:, [0, 2]], axis=1)
                P = P + lean[None, :] * (rho_h * e)[:, None]
        T = np.gradient(P, axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-12
        out = P - np.c_[np.full(m, H.c[0]), np.minimum(P[:, 1], H.c[1]), np.full(m, H.c[2])]
        N = out - (out * T).sum(1, keepdims=True) * T
        N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
        B = np.cross(T, N)
        # Width: the lock's share of the way round the crown's axis where it is (wide over the fringe and sides,
        # narrow near the crown), so neighbours overlap everywhere.
        rel = P - H.c
        rho = np.linalg.norm(rel - (rel @ H.pole)[:, None] * H.pole, axis=1)
        rho = np.maximum(rho, 0.06)
        # Profile: a little narrower at the root, full by a fifth, then to a point over the tip share.
        grow = np.clip(0.75 + u / 0.2 * 0.25, 0, 1)
        # Each lock a little different (seeded by its place round the head, so a style is the same each build):
        # wider or narrower, thicker or thinner, so the ring of locks doesn't read as pleats.
        rng = np.random.default_rng(int(abs(phi) * 1000) + 7)
        wide, deep = rng.uniform(1 - LOCK_VARY, 1 + LOCK_VARY), rng.uniform(1 - LOCK_VARY, 1 + LOCK_VARY)
        if plan is not None:
            # As drawn: its span notch to notch, narrowing from where it parts to its tip, as pointed as the art's.
            t = np.clip((u - u_part) / (1 - u_part), 0, 1)
            pt = plan[5]
            # A leaf: near its full width most of the way, then in to the point (a straight taper from the notches
            # left long side locks as strings).
            shape = np.sqrt(np.clip(1 - t * t, 0, 1)) * (1 - pt) + (1 - t ** PLAN_LEAF) * pt
            full = np.maximum(rho * dphi, plan[7])   # round the head by its angle, or as wide as the art draws it
            hw = full * PLAN_OVERLAP * 0.5 * grow * shape * (1 + (wide - 1) * 0.3)
        else:
            hw = rho * dphi * LOCK_OVERLAP * 0.5 * grow * tip_profile(u, self.point) * wide
        th = THICK * deep * (0.4 + 0.6 * np.clip((1 - u) / 0.6, 0, 1))
        sink = THICK * 1.1 * np.clip(1 - ss / ROOT_SINK, 0, 1) ** 2
        # Cross-section: a lens, its edges curled toward the head: four across the outside, one in the middle of the
        # inside (rarely seen).
        V, NN, UV = [], [], []
        var = idx % VARIANTS
        for k in range(m):
            for x, sign in SECTION:
                bulge = math.sqrt(max(0.0, 1 - x * x))
                off = sign * 0.5 * th[k] * bulge - CRESCENT * hw[k] * x * x - sink[k]
                V.append(P[k] + B[k] * hw[k] * x + N[k] * off)
                nrm = N[k] * (bulge + 0.25) + B[k] * x * 0.8 if sign > 0 else -N[k]
                NN.append(nrm / (np.linalg.norm(nrm) + 1e-12))
                UV.append(((var + 0.5 + 0.48 * x) / VARIANTS, LOCK_V0 + min(ss[k] / SPAN, 1) * (LOCK_V1 - LOCK_V0)))
        ring_n = len(SECTION)
        F = []
        for k in range(m - 1):
            for j in range(ring_n):
                a = k * ring_n + j
                b = k * ring_n + (j + 1) % ring_n
                c = (k + 1) * ring_n + (j + 1) % ring_n
                d = (k + 1) * ring_n + j
                F += [(a, d, c), (a, c, b)]
        self.add(np.array(V), np.array(NN), np.array(UV), F)
        return {'part': 'lock', 'phi': round(math.degrees(phi), 1), 'length': round(float(L), 3),
                'tip': [round(float(x), 3) for x in P[-1]]}

    def lock_spines(self, n=LOCKS):
        """Each lock's (phi, its share of the way round, spine points), walked over the hull."""
        self.spines = []
        plan = self.sprites.lock_plan(self.head) if self.sprites and PLANNED else []
        if plan:
            for l in plan:
                phi = (l[0] + l[1]) / 2
                self.spines.append([phi, l[1] - l[0], self.lock_spine(phi, l[3]), l])
            return
        for i in range(n):
            t = 2 * np.pi * i / n
            phi = t - FRONT_DENSE * np.sin(t)
            self.spines.append([phi, 2 * np.pi / n * (1 - FRONT_DENSE * np.cos(t)), self.lock_spine(phi), None])

    def locks(self):
        for i, (phi, dphi, pts, plan) in enumerate(self.spines):
            got = self.lock(pts, i, dphi, phi, plan)
            if got:
                self.parts.append(got)


# ---- tails and buns: the hull's hair the cap and locks leave uncovered, away from the head, in connected pieces.

UNCOVERED = 0.03      # cells from the kit's surface past which a hull triangle is left uncovered
OFF_HEAD = 0.035      # and at least this far off the head
PIECE_LEAST = 0.015   # least share of the hull's area a piece needs to be made a part
TAIL_WIDEST = 0.075   # cells: a tail's half width at most
TAIL_LOCKS = 6        # locks round a tail
BUN_LONG = 1.7        # a piece shorter than this many times its width is a bun, else a tail


def tri_adjacency(f):
    """For each triangle the triangles it shares a vertex with."""
    by_v = {}
    for t, tri in enumerate(f):
        for v in tri:
            by_v.setdefault(int(v), []).append(t)
    adj = [set() for _ in range(len(f))]
    for ts in by_v.values():
        for a in ts:
            adj[a].update(ts)
    return adj


def min_dist(pts, to, chunk=512):
    out = np.empty(len(pts))
    for s in range(0, len(pts), chunk):
        d = ((pts[s:s + chunk, None, :] - to[None]) ** 2).sum(-1)
        out[s:s + chunk] = np.sqrt(d.min(1))
    return out


def tube(spine, rx, ry, frame_x, n_round, uv_strip, v_of):
    """A closed tube round spine (m x 3) with elliptical radii rx, ry along frame_x and its cross: verts, normals, uvs,
    faces."""
    m = len(spine)
    T = np.gradient(spine, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-12
    X = frame_x - (frame_x * T).sum(1, keepdims=True) * T
    X /= np.linalg.norm(X, axis=1, keepdims=True) + 1e-12
    Y = np.cross(T, X)
    V, N, UV = [], [], []
    for k in range(m):
        for j in range(n_round):
            a = 2 * np.pi * j / n_round
            c, s_ = math.cos(a), math.sin(a)
            V.append(spine[k] + X[k] * rx[k] * c + Y[k] * ry[k] * s_)
            nn = X[k] * c * ry[k] + Y[k] * s_ * rx[k]
            N.append(nn / (np.linalg.norm(nn) + 1e-12))
            UV.append((uv_strip(j / n_round), v_of(k)))
    F = []
    for k in range(m - 1):
        for j in range(n_round):
            a = k * n_round + j
            b = k * n_round + (j + 1) % n_round
            c = (k + 1) * n_round + (j + 1) % n_round
            d = (k + 1) * n_round + j
            F += [(a, d, c), (a, c, b)]
    return np.array(V), np.array(N), np.array(UV), F


def head_points(H):
    """The head's surface, sampled densely enough to measure distances from it (vertices, edge middles, centres)."""
    t = H.tri
    return np.r_[H.v, t.mean(1), (t[:, 0] + t[:, 1]) / 2, (t[:, 1] + t[:, 2]) / 2, (t[:, 2] + t[:, 0]) / 2]


JOIN = 0.03          # cells: far hull triangles this near each other are one piece
TAIL_OFF = 0.06       # cells off the head from which hull is a candidate for a tail or bun
FACE_AHEAD = 0.45     # head radii ahead of its middle past which a piece is the fringe's, never a tail
TAIL_MOST = 0.25      # share of the hair's area past which a piece is volume, never a tail
TAIL_REACH = 1.6      # head radii out round the head past which a far piece is a tail whatever the locks cover
LOCK_COVERS = 0.5     # share of a far piece the locks already run over, from which it is left to them (long hair)


def find_pieces(kit):
    """Pieces of the hull far off the head that the locks (walked: lock_spines) don't run over: tails and buns to be.
    Each (its triangles grown back to the head, the far ones, the share the locks covered)."""
    found = []
    H = kit.head
    hf = kit.hf
    tri = kit.htri
    cen = tri.mean(1)
    area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    d_head = min_dist(cen, head_points(H))
    far = d_head > TAIL_OFF
    adj = tri_adjacency(hf)
    spine_pts = np.concatenate([np.array(p) for _, _, p, _ in kit.spines if len(p)]) if kit.spines else np.zeros((0, 3))
    # Pieces: far triangles joined by nearness, not by the mesh, as the hull's cut leaves holes through a tail.
    fi = np.nonzero(far)[0]
    fc = cen[fi]
    dd = np.sqrt(((fc[:, None] - fc[None]) ** 2).sum(-1)) if len(fi) else np.zeros((0, 0))
    label = -np.ones(len(fi), int)
    groups = []
    for i0 in range(len(fi)):
        if label[i0] >= 0:
            continue
        label[i0] = len(groups)
        stack, members = [i0], []
        while stack:
            i = stack.pop()
            members.append(i)
            for j in np.nonzero((dd[i] < JOIN) & (label < 0))[0]:
                label[j] = label[i0]
                stack.append(j)
        groups.append(fi[members])
    for piece in groups:
        piece = np.array(piece)
        if area[piece].sum() < PIECE_LEAST * area.sum():
            continue
        near_lock = min_dist(cen[piece], spine_pts) < UNCOVERED + THICK if len(spine_pts) else np.zeros(len(piece), bool)
        covered = area[piece][near_lock].sum() / area[piece].sum()
        # How far out round the head it reaches (a tail standing off the sides or back), over the head's radius.
        off = cen[piece][:, [0, 2]] - H.c[[0, 2]]
        reach = np.percentile(np.linalg.norm(off, axis=1), 90) / max(H.r[0], H.r[2])
        # Never a tail: hair in front of the face (a fringe swept out) or a big share of all the hair (puffed-out
        # volume, which the locks and cap stand for: taken out of the hull, the head under it went bald).
        mid = (cen[piece] * area[piece, None]).sum(0) / area[piece].sum()
        ahead = mid[2] > H.c[2] + FACE_AHEAD * H.r[2]
        big = area[piece].sum() > TAIL_MOST * area.sum()
        if ahead or big or (covered >= LOCK_COVERS and reach < TAIL_REACH):
            kit.parts.append({'part': 'left to the locks', 'area': round(float(area[piece].sum()), 4), 'covered': round(float(covered), 2), 'reach': round(float(reach), 2), 'ahead': bool(ahead), 'big': bool(big)})
            continue
        # Grow the piece back toward the head over the hull, so a tail reaches its root.
        grown = set(piece.tolist())
        frontier = list(piece)
        for _ in range(4):
            nxt = []
            for t in frontier:
                for u in adj[t]:
                    if u not in grown and d_head[u] > 0.015:
                        grown.add(u)
                        nxt.append(u)
            frontier = nxt
        found.append((np.array(sorted(grown)), piece, covered, reach))
    return found, cen, area, d_head


def tails(kit, found, cen, area, d_head):
    """Each piece found made a tail or bun; the locks cut where they still run into one."""
    H = kit.head
    hp = head_points(H)
    for g, piece, covered, reach in found:
        part = fit_piece(kit, cen[g], area[g], d_head[g], len(kit.parts))
        if not part:
            continue
        part['covered'] = round(float(covered), 2)
        part['reach'] = round(float(reach), 2)
        kit.parts.append(part)
        region = cen[piece]
        for sp in kit.spines:
            pts = sp[2]
            if not pts:
                continue
            P = np.array(pts)
            inside = min_dist(P, region) < 0.03
            dh = min_dist(P, hp)
            hit = np.nonzero(inside & (dh > TAIL_OFF * 0.7))[0]
            if len(hit):
                sp[2] = pts[:max(0, hit[0] - 1)]


def fit_piece(kit, P, A, Dh, idx):
    H = kit.head
    # The root: the piece's points nearest the head.
    near = Dh <= np.percentile(Dh, 8)
    root = (P[near] * A[near, None]).sum(0) / A[near].sum()
    # Distance from the root over a graph of the points (each joined to its few nearest), as a tail may bend.
    n = len(P)
    D = np.sqrt(((P[:, None] - P[None]) ** 2).sum(-1))
    k = min(8, n - 1)
    nb = np.argsort(D, 1)[:, 1:k + 1]
    import heapq
    dist = np.full(n, np.inf)
    h = []
    for i in np.nonzero(near)[0]:
        dist[i] = 0
        h.append((0.0, int(i)))
    heapq.heapify(h)
    while h:
        d, i = heapq.heappop(h)
        if d > dist[i]:
            continue
        for j in nb[i]:
            nd = d + D[i, j]
            if nd < dist[j]:
                dist[j] = nd
                heapq.heappush(h, (nd, int(j)))
    dist[np.isinf(dist)] = np.nanmax(dist[np.isfinite(dist)]) if np.isfinite(dist).any() else 0
    L = dist.max()
    # Width: the piece's spread across its main axis.
    c = (P * A[:, None]).sum(0) / A.sum()
    w, vecs = np.linalg.eigh(np.cov((P - c).T, aweights=A))
    spread = np.sqrt(np.maximum(w, 1e-9)) * 2   # about the full width per axis (2 sd)
    if L < BUN_LONG * spread[1] or L < 0.06:
        return bun(kit, P, A, c, vecs, spread, idx)
    # Stations along the tail by distance from the root: each a slab's centre and its spread across.
    ns = max(5, int(L / 0.03))
    edges = np.linspace(0, L, ns + 1)
    spine, rx, ry, ax = [root], [], [], []
    for i in range(ns):
        sel = (dist >= edges[i]) & (dist <= edges[i + 1] + 1e-9)
        if sel.sum() < 3:
            continue
        q = P[sel]
        cc = q.mean(0)
        spine.append(cc)
    spine = np.array(spine)
    if len(spine) < 3:
        return None
    for _ in range(2):
        spine[1:-1] = 0.25 * spine[:-2] + 0.5 * spine[1:-1] + 0.25 * spine[2:]
    seg = np.linalg.norm(np.diff(spine, axis=0), axis=1)
    sl = np.r_[0, np.cumsum(seg)]
    m = max(6, int(sl[-1] / RING_STEP))
    ss = np.linspace(0, sl[-1], m)
    S = np.c_[[np.interp(ss, sl, spine[:, j]) for j in range(3)]].T
    T = np.gradient(S, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-12
    # The section at each ring: the hull points near it, spread in its plane (two axes).
    rxs, rys, xs = [], [], []
    for k_ in range(m):
        d = P - S[k_]
        along = d @ T[k_]
        sel = np.abs(along) < 0.03
        if sel.sum() < 4:
            rxs.append(np.nan); rys.append(np.nan); xs.append(np.array([1.0, 0, 0]))
            continue
        q = d[sel] - along[sel, None] * T[k_]
        cv = np.cov(q.T) + np.eye(3) * 1e-9
        ww, vv = np.linalg.eigh(cv)
        rxs.append(math.sqrt(max(ww[2], 1e-8)) * 1.5)
        rys.append(math.sqrt(max(ww[1], 1e-8)) * 1.5)
        xs.append(vv[:, 2])
    rxs, rys = np.array(rxs), np.array(rys)
    ok = ~np.isnan(rxs)
    if ok.sum() < 2:
        return None
    rxs = np.interp(np.arange(m), np.nonzero(ok)[0], rxs[ok])
    rys = np.interp(np.arange(m), np.nonzero(ok)[0], rys[ok])
    rxs = np.minimum(rxs, TAIL_WIDEST)   # the hull of a tail seen from two sides is a slab, wider than the tail
    rys = np.minimum(np.maximum(rys, 0.45 * rxs), TAIL_WIDEST)   # not a flat sheet: a tail is round-ish
    for _ in range(3):
        rxs[1:-1] = (rxs[:-2] + rxs[1:-1] + rxs[2:]) / 3
        rys[1:-1] = (rys[:-2] + rys[1:-1] + rys[2:]) / 3
    # A gathered root: narrow at the tie, then out to its body.
    u = ss / ss[-1]
    gather = 0.45 + 0.55 * np.clip(u / 0.15, 0, 1)
    rxs *= gather
    rys *= gather
    # Keep the frame from flipping.
    X = [xs[0]]
    for x in xs[1:]:
        X.append(x if x @ X[-1] >= 0 else -x)
    X = np.array(X)
    for _ in range(4):
        X[1:-1] = (X[:-2] + X[1:-1] + X[2:]) / 3
    # A bundle of locks round the spine, each tapering to a point, their lengths staggered.
    Y = np.cross(T, X)
    nl = TAIL_LOCKS
    for j in range(nl):
        a = 2 * np.pi * (j + 0.5) / nl
        length = 1.0 - 0.18 * ((j * 37) % 5) / 4
        mm = max(4, int(m * length))
        off = (X[:mm] * (rxs[:mm, None] * 0.55 * math.cos(a)) + Y[:mm] * (rys[:mm, None] * 0.55 * math.sin(a)))
        spine_j = S[:mm] + off
        uu = np.arange(mm) / (mm - 1)
        circ = 2 * np.pi * np.sqrt((rxs[:mm] ** 2 + rys[:mm] ** 2) / 2)
        hw = circ / nl * 0.75 * tip_profile(uu, kit.point)
        thick = np.maximum(np.sqrt((rxs[:mm] ** 2 + rys[:mm] ** 2) / 2) * 0.9, THICK) * (0.4 + 0.6 * np.clip((1 - uu) / 0.6, 0, 1))
        outdir = off / (np.linalg.norm(off, axis=1, keepdims=True) + 1e-12)
        side = np.cross(T[:mm], outdir)
        var = (idx * 3 + j) % VARIANTS
        V, NN, UV = [], [], []
        ring = SECTION
        for k_ in range(mm):
            for x, sign in ring:
                bulge = math.sqrt(max(0, 1 - x * x))
                o = sign * 0.5 * thick[k_] * bulge - CRESCENT * hw[k_] * x * x
                V.append(spine_j[k_] + side[k_] * hw[k_] * x + outdir[k_] * o)
                nn = outdir[k_] * (bulge + 0.25) + side[k_] * x * 0.8 if sign > 0 else -outdir[k_]
                NN.append(nn / (np.linalg.norm(nn) + 1e-12))
                UV.append(((var + 0.5 + 0.48 * x) / VARIANTS, LOCK_V0 + min((0.1 + ss[k_]) / SPAN, 1) * (LOCK_V1 - LOCK_V0)))
        rn = len(ring)
        F = []
        for k_ in range(mm - 1):
            for q in range(rn):
                a0 = k_ * rn + q
                b0 = k_ * rn + (q + 1) % rn
                c0 = (k_ + 1) * rn + (q + 1) % rn
                d0 = (k_ + 1) * rn + q
                F += [(a0, d0, c0), (a0, c0, b0)]
        kit.add(np.array(V), np.array(NN), np.array(UV), F)
    # A core tube so no gap shows between the locks, and the tie round the root.
    core_m = max(4, int(m * 0.8))
    cu = np.arange(core_m) / (core_m - 1)
    taper = np.clip((1 - cu) / 0.5, 0.05, 1)
    V, NN, UV, F = tube(S[:core_m], rxs[:core_m] * 0.62 * taper, rys[:core_m] * 0.62 * taper, X[:core_m], 8,
                        lambda f: (0.5 + 0.4 * math.cos(2 * np.pi * f)) / VARIANTS, lambda k_: LOCK_V0 + 0.3 * (LOCK_V1 - LOCK_V0))
    kit.add(V, NN, UV, F)
    tk = max(1, int(0.08 * m))
    tie = S[:tk + 2]
    V, NN, UV, F = tube(tie, rxs[:tk + 2] * 0.0 + rxs[tk] * 0.75, rys[:tk + 2] * 0.0 + rys[tk] * 0.75, X[:tk + 2], 10,
                        lambda f: TIE_U, lambda k_: TIE_V)
    kit.add(V, NN, UV, F)
    return {'part': 'tail', 'length': round(float(ss[-1]), 3), 'root': [round(float(x), 3) for x in S[0]],
            'tip': [round(float(x), 3) for x in S[-1]], 'width': round(float(2 * rxs.max()), 3)}


def bun(kit, P, A, c, vecs, spread, idx):
    """A bun: an ellipsoid at the piece's middle, its radii the piece's spread, wrapped in locks that spiral round it."""
    r = np.maximum(spread * 0.75, 0.02)
    nu, nv = 16, 10
    V, NN, UV = [], [], []
    for i in range(nv + 1):
        th = np.pi * i / nv
        for j in range(nu):
            ph = 2 * np.pi * j / nu
            d = np.array([math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th)])
            p = c + vecs @ (d * r[::-1][[2, 1, 0]] if False else d * r)
            V.append(p)
            nn = vecs @ (d / np.maximum(r, 1e-6))
            NN.append(nn / np.linalg.norm(nn))
            # Lock texture wound round it: u by the angle round the long axis plus a twist, v down from the top.
            var = (idx + j // 4) % VARIANTS
            UV.append(((var + 0.5 + 0.48 * math.cos(2 * np.pi * ((j % 4) / 4.0))) / VARIANTS, LOCK_V0 + (0.06 + 0.25 * i / nv) * (LOCK_V1 - LOCK_V0)))
    F = []
    for i in range(nv):
        for j in range(nu):
            a = i * nu + j
            b = i * nu + (j + 1) % nu
            c_ = (i + 1) * nu + (j + 1) % nu
            d = (i + 1) * nu + j
            F += [(a, d, c_), (a, c_, b)]
    kit.add(np.array(V), np.array(NN), np.array(UV), F)
    return {'part': 'bun', 'centre': [round(float(x), 3) for x in c], 'radii': [round(float(x), 3) for x in r]}


# ---- the texture: lock variants in the top band, the cap's band at the bottom. Multiplied by the hair colour in the
# game (MarusSmoothTex), so grey levels; white is 1.

LOCK_V0, LOCK_V1 = 0.25, 1.0    # texture v for the locks (v grows up the image's... rows bottom first in the game)
CAP_V0, CAP_V1 = 0.04, 0.23
TIE_U, TIE_V = 0.5, 0.012   # the tie's flat colour (a darker band at the bottom of the texture)


def texture(seed=1):
    rng = np.random.default_rng(seed)
    img = np.ones((TEX, TEX, 4))
    # v up the image (row 0 at the bottom, as the game's textures).
    vv = (np.arange(TEX) + 0.5) / TEX
    uu = (np.arange(TEX) + 0.5) / TEX
    U, V = np.meshgrid(uu, vv)
    g = np.full((TEX, TEX), 0.86)
    # Locks: each variant strip; edges darker (the clump's sides turn away), fine strands along v, a ring.
    lock = (V >= LOCK_V0)
    sv = (V - LOCK_V0) / (LOCK_V1 - LOCK_V0) * SPAN   # cells from the root
    strip = (U * VARIANTS) % 1.0
    x = (strip - 0.5) / 0.48   # -1..1 across the lock
    strands = np.zeros_like(g)
    for k in range(VARIANTS):
        cols = rng.normal(0, 1, 40)
        f = np.interp(strip * 39, np.arange(40), cols)
        strands = np.where((U * VARIANTS).astype(int) == k, f, strands)
    # The groove at a lock's edges, fading out toward its root (locks run together at the parting or crown).
    edge = np.clip(np.abs(x), 0, 1) ** 3 * np.clip(sv / 0.12, 0, 1)
    gl = 0.8 - 0.14 * edge + 0.035 * strands
    # Highlight ring: a band some way down from the root, jagged by the strands, brightest in the lock's middle.
    ring_c = RING_AT + 0.008 * strands
    ring = np.exp(-((sv - ring_c) / 0.02) ** 2) * (1 - edge) * 0.35
    gl += ring
    g = np.where(lock, gl, g)
    # Cap band: strands round it, a little darker than the locks (it is under them).
    cap = (V >= CAP_V0) & (V < CAP_V1)
    cn = np.interp((U * 160) % 160, np.arange(160), rng.normal(0, 1, 160))
    g = np.where(cap, 0.78 + 0.02 * cn, g)
    g = np.where(V < 0.03, 0.45, g)   # the tie
    img[..., 0] = img[..., 1] = img[..., 2] = np.clip(g, 0, 1)
    return (img * 255).astype(np.uint8)[::-1]   # rows top first for PIL


# ---- writing

def write(path, kit, hull_v, keys, style):
    V = np.array(kit.verts)
    N = np.array(kit.norms)
    UV = np.array(kit.uvs)
    # Keys from the hull: each vertex takes the nearest hull vertex's offsets.
    d2 = ((V[:, None, :] - hull_v[None, :, :]) ** 2).sum(-1) if len(V) * len(hull_v) < 3e7 else None
    if d2 is None:
        near = np.array([np.argmin(((hull_v - p) ** 2).sum(1)) for p in V])
    else:
        near = d2.argmin(1)
    out = ['# M3AT: hair "%s", the hand-made kit (anim_scripts/hair_kit/kit.py), fitted to the hull built from its sprites.' % style,
           '# The rest pose in game model space (cells), as skin.txt. It rides the head bone.']
    out += ['v %.5f %.5f %.5f' % tuple(p) for p in V]
    out += ['n %.4f %.4f %.4f' % tuple(n) for n in N]
    out += ['t %.5f %.5f' % tuple(t) for t in UV]
    out += ['f %d %d %d' % f for f in kit.faces]
    out.append('# key name: then d i x y z (vertex i moves), cells: taken from the nearest vertex of the hull.')
    for name, d in keys.items():
        out.append('key ' + name)
        for i in range(len(V)):
            o = d.get(int(near[i]))
            if o is not None:
                out.append('d %d %.5f %.5f %.5f' % (i, *o))
    open(path, 'w').write('\n'.join(out) + '\n')


def main():
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    src, dst, styles = sys.argv[1], sys.argv[2], sys.argv[3:]
    os.makedirs(dst, exist_ok=True)
    fr = read_frame(os.path.join(src, 'frame.txt'))
    head = Head(fr)
    tex = texture()
    for style in styles:
        try:
            make(src, dst, style, head, tex, fr)
        except Exception as e:
            import traceback
            print('KIT %s failed: %s' % (style, e))
            traceback.print_exc()


def make(src, dst, style, head, tex, fr):
    """One style's kit: the cap, the locks walked over the hull, tails and buns, written as the game's hair files."""
    hull = os.path.join(src, style + '.full.txt')
    if not os.path.exists(hull):
        print('KIT %s: no hull (%s)' % (style, hull))
        return
    hv, hf, keys = read_hair(hull)
    sp = os.path.join(src, 'sprites', style)
    kit = Kit(head, hv, hf, Sprites(sp, fr) if os.path.exists(sp + '_south.rgba') else None)
    kit.cap(False)
    kit.lock_spines()
    found, cen, area, d_head = find_pieces(kit)
    if found:
        # Walk the locks again over the hull without the tails, so they cover the head under a tail's root
        # rather than stopping where they ran into it.
        gone = np.zeros(len(hf), bool)
        for _, piece, _, _ in found:
            gone[piece] = True
        cover = kit.cap_r[3]
        kit.htri = hv[hf[~gone]]
        kit.cap(False, cover)
        kit.lock_spines()
    kit.cap(True, kit.cap_r[3])
    kit.htri = hv[hf]
    tails(kit, found, cen, area, d_head)
    kit.locks()
    out = os.path.join(dst, style)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    write(out + '.txt', kit, hv, keys, style)
    Image.fromarray(tex, 'RGBA').save(out + '.png')
    json.dump({'style': style, 'head': {'centre': head.c.round(4).tolist(), 'radii': head.r.round(4).tolist()},
               'parts': kit.parts}, open(out + '.kit.json', 'w'), indent=1)
    print('KIT %s: %d parts, %d triangles' % (style, len(kit.parts), len(kit.faces)))


if __name__ == '__main__':
    main()
