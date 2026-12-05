"""The tailor: paints a garment's image as a pattern of sewn pieces, from rules on the body rather than per garment by
hand. Seams are found where a real garment's would be (the side and shoulder seams where the trunk's front meets its
back, a set-in sleeve's seam round the shoulder joint, a sleeve's underarm seam, trousers' inseams, outseams and
crotch seam), hems and bands at the garment's own open edges (each named by the loop it was cut on), the fabric's grain
laid along each piece, and details (pockets, plackets, buttons, zips) drawn on top in a chart of the body.

    python3 anim_scripts/tailor/tailor.py <garment.glb> [...] [--out folder] [--size 1024] [--into folder]
        [--design name]

Writes <out>/<name>.png (default Models/unused/tailor/out). --into writes the garment's .glb with the new image into
that folder (swap_image's way: nothing else in the file changes). Each garment's design is its entry in patterns.py; a garment with none (another mod's,
made on M3AT's body) is painted by its openings ('auto': trousers, a top with or without sleeves), or --design names one.
Needs dump_rig.py's npz (Models/unused/tailor/rig.npz): run it again when the rig or loops.json changes.
"""
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

from texels import Garment, Rig, ROOT
from cloth import Frame, Canvas, near_polyline, angle_gap, smooth, line, bump
import fabric


# ------------------------------------------------------------------------------------------------------------ openings
KIND_WORDS = [('neck', 'neck'), ('collar', 'neck'), ('armhole', 'armhole'), ('sleeve', 'sleeve'), ('wrist', 'cuff'),
              ('waist', 'waist'), ('ankle', 'leg'), ('_leg', 'leg'), ('thigh_top', 'leg'), ('stocking_top', 'leg'),
              ('boot_top', 'leg'), ('hem', 'hem'), ('coat_hip', 'hem'), ('_top', 'top'), ('_band', 'hem'),
              ('_bottom', 'hem')]


class Opening:
    def __init__(self, pts, name, kind):
        self.pts, self.name, self.kind = pts, name, kind
        self.centre = pts.mean(0)
        self._d = None

    def __repr__(self):
        return '%s(%s)' % (self.kind, self.name)


def openings(g, rig):
    """The garment's open edges, each named by the nearest loop it was cut on (its file's from_loops), or else by
    where it is: the highest near the neck, those out on the arms, the lowest."""
    names = (g.extras.get('from_loops') or '').split()
    cands = []
    for n in names:
        for k in (n, n + '.L', n + '.R'):
            if k in rig.loops:
                cands.append(k)
    out = []
    zs = [lp[:, 2].mean() for lp in g.open_loops]
    for lp, z in zip(g.open_loops, zs):
        best, bd = None, np.inf
        for k in cands:
            L = rig.loops[k]
            d = np.mean([np.min(np.linalg.norm(L - q, axis=1)) for q in lp[::max(1, len(lp) // 30)]])
            if d < bd:
                best, bd = k, d
        kind = None
        if best is not None and bd < 1.5:
            for w, kd in KIND_WORDS:
                if w in best:
                    kind = kd
                    break
        if kind is None:
            c = lp.mean(0)
            arm = abs(c[0]) > 3.2 and c[2] > 13
            if arm:
                kind = 'sleeve'
            elif z == max(zs) and c[2] > 18:
                kind = 'neck'
            elif z == min(zs):
                kind = 'hem'
            else:
                kind = 'edge'
            best = best if (best is not None and bd < 1.5) else kind
        out.append(Opening(lp, best, kind))
    return out


def opening_distance(f, ops, test, reach=1.5):
    """The distance in from the nearest of the openings passing test, and along it; inf where none is near."""
    d = np.full(len(f.p), np.inf)
    along = np.zeros(len(f.p))
    for o in ops:
        if test(o):
            dd, aa = near_polyline(f.p, f.n, o.pts, reach)
            better = dd < d
            d[better] = dd[better]
            along[better] = aa[better]
    return d, along


# ------------------------------------------------------------------------------------------------- seams as fields
def field_seam(f, value, grad):
    """A seam where value == 0, grad its gradient in 3D (n, 3) or (3,): the distance across the cloth to it (value
    over the gradient's part along the cloth) with its sign, and a distance along it for the stitches' dashes."""
    g = np.broadcast_to(np.asarray(grad, float), f.p.shape)
    gt = g - f.n * (g * f.n).sum(1, keepdims=True)
    gl = np.linalg.norm(gt, axis=1)
    # Where the cloth runs along the seam's surface rather than across it (the inner thighs lying in the middle plane
    # at the crotch), the value hardly changes over the cloth and a seam there would smear into a wide dark patch:
    # those texels are taken as off the seam.
    sd = np.where(gl > 0.35, value / np.maximum(gl, 0.35), np.inf)
    way = np.cross(f.n, gt)
    way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-9)
    # Keep the way pointing up or out, so the dashes run one way along the seam.
    flip = (way[:, 2] + 0.01 * np.abs(way[:, 0])) < 0
    way[flip] *= -1
    along = (f.p * way).sum(1)
    return sd, along


def front_back(f, shift=0.0):
    """The seam where the trunk's front meets its back (the side seams and, over the top, the shoulder seams):
    y = the spine's line + shift. Positive to the back."""
    return field_seam(f, f.p[:, 1] - f.centre_y(f.p[:, 2]) - shift, [0, 1.0, 0])


def centre_line(f):
    """The middle, x == 0 (a centre back seam, the crotch seam, a front opening)."""
    return field_seam(f, f.p[:, 0], [1.0, 0, 0])


def level(f, z):
    return field_seam(f, f.p[:, 2] - z, [0, 0, 1.0])


class Sleeves:
    """Set-in sleeves: each cut off the trunk by a plane through the arm at share `at` of the upper arm, turned from
    across the arm toward straight out sideways by `upright` (0 across the arm, 1 a plane of constant x)."""

    def __init__(self, f, at=0.12, upright=0.45, loop='seam_armhole'):
        self.f = f
        n = len(f.p)
        if loop and loop + '.L' in f.rig.loops:
            self.from_loop(loop)
            return
        self.sd = np.full(n, np.inf)
        self.along = np.zeros(n)
        past = np.zeros(n, bool)
        near = np.zeros(n, bool)
        for s, sx in (('L', 1.0), ('R', -1.0)):
            a, b = f.rig.head('upper_arm.' + s), f.rig.tail('upper_arm.' + s)
            axis = (b - a) / np.linalg.norm(b - a)
            N = (1 - upright) * axis + upright * np.array([sx, 0, 0])
            N /= np.linalg.norm(N)
            c = a + (b - a) * at
            side = f.side == sx
            # The seam only near the shoulder: the plane, tilted down with the arm, crosses the trunk again at the hips.
            close = side & (np.linalg.norm(f.p - c, axis=1) < 3.6) & (f.p[:, 2] > c[2] - 2.4)
            sd, along = field_seam(f, (f.p - c) @ N, N)
            raw = (f.p - c) @ N
            self.sd[close] = sd[close]
            self.along[close] = along[close]
            past |= side & (raw > 0)
            near |= close
        # On a sleeve: past the plane, out from the trunk, and near the shoulder or on the arm's bones.
        self.on = past & (np.abs(f.p[:, 0]) > 2.0) & (near | (f.arm_weight() > 0.5))

    def from_loop(self, loop):
        """The seam where the loop library's loop lies (loop_editor.py moves it); a texel is on the sleeve on the arm's
        side of the plane fitted to the loop."""
        f = self.f
        n = len(f.p)
        self.sd = np.full(n, np.inf)
        self.along = np.zeros(n)
        past = np.zeros(n, bool)
        near = np.zeros(n, bool)
        for s, sx in (('L', 1.0), ('R', -1.0)):
            L = f.rig.loops[loop + '.' + s]
            L = np.vstack([L, L[:1]])
            c = L.mean(0)
            _, _, vt = np.linalg.svd(L - c)
            N = vt[2] * np.sign(vt[2][0] * sx)
            side = f.side == sx
            d, along = near_polyline(f.p, f.n, L, 1.0, gap=0.8)
            raw = (f.p - c) @ N
            sd = np.where(raw > 0, d, -d)
            self.sd[side] = sd[side]
            self.along[side] = along[side]
            past |= side & (raw > 0)
            near |= side & (np.linalg.norm(f.p - c, axis=1) < 3.6) & (f.p[:, 2] > c[2] - 2.4)
        # Past the plane, out from the trunk, and near the shoulder or on the arm's bones (the plane, tilted with the
        # arm, would take in a coat's skirt and a jacket's lower sides).
        self.on = past & (np.abs(f.p[:, 0]) > 2.0) & (near | (f.arm_weight() > 0.5))

    def underarm(self):
        """The seam under each sleeve, slightly toward the back: across distance and along."""
        t, phi, r = self.f.arm()
        gap = angle_gap(phi, -100.0)
        return np.radians(gap) * np.maximum(r, 0.3), t


# ------------------------------------------------------------------------------------------------------- the grain
def grain(f, c, kind, sleeves=None, legs=False, scale=1.0):
    """Lays fabric kind over the canvas: on the trunk u is the height and v the x across its front or back piece; on a
    sleeve u along the arm and v round it from the underarm seam; on trouser legs u along the leg and v round it from
    the inseam."""
    x, y, z = f.p.T
    u, v = z.copy(), x.copy()
    if legs:
        t, phi, r = f.leg()
        u = -t
        v = np.radians((phi + 90.0) % 360.0) * r
    if sleeves is not None:
        t, phi, r = f.arm()
        on = sleeves.on
        u = np.where(on, t, u)
        v = np.where(on, np.radians((phi + 100.0) % 360.0) * r, v)
    c.g *= fabric.FABRICS[kind](u / scale, v / scale, f.p)


# -------------------------------------------------------------------------------------------------------- painting
DESIGN = None   # --design <name>: paint every garment given with that entry of patterns.py
def paint(path, size=1024, rig=None):
    import patterns
    rig = rig or Rig()
    g = Garment(path)
    design = patterns.DESIGNS.get(DESIGN or g.name)
    if design is None:
        print('TAILOR %s: no design of its own in patterns.py: painted by its openings (auto)' % g.name)
        design = patterns.DESIGNS['auto']
    t0 = time.time()
    tx = g.texels(size)
    f = Frame(tx, rig)
    c = Canvas(f)
    ops = openings(g, rig)
    design(f, c, ops)
    img = c.image(size)
    print('TAILOR %s: %d texels (%.3f units each), openings %s, %.1f s' % (g.name, len(tx), tx.unit, ops, time.time() - t0))
    return img


def main():
    a = sys.argv[1:]
    out = os.path.join(ROOT, 'Models', 'unused', 'tailor', 'out')
    size, into, files = 1024, None, []
    i = 0
    while i < len(a):
        if a[i] == '--out':
            out = a[i + 1]; i += 2
        elif a[i] == '--size':
            size = int(a[i + 1]); i += 2
        elif a[i] == '--design':
            global DESIGN
            DESIGN = a[i + 1]; i += 2
        elif a[i] == '--into':
            into = a[i + 1]; i += 2
        else:
            files.append(a[i]); i += 1
    os.makedirs(out, exist_ok=True)
    from PIL import Image
    rig = Rig()
    for path in files:
        img = paint(path, size, rig)
        if img is None:
            continue
        name = os.path.splitext(os.path.basename(path))[0]
        png = os.path.join(out, name + '.png')
        Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8), 'L').convert('RGB').save(png)
        if into:
            import subprocess
            os.makedirs(into, exist_ok=True)
            subprocess.check_call([sys.executable, os.path.join(os.path.dirname(HERE), 'v2_main', 'swap_image.py'),
                                   path, png, os.path.join(into, name + '.glb')])


if __name__ == '__main__':
    main()
