"""The art's strand direction as a field, and the mass's strips bent to follow it (dev_notes/hair.md, the kit's
"Flow from the art's lines", 2026-12-10). Used by mass2.py (its `flow` switch).

The direction a sprite draws its hair flowing in is in its inner lines: the thin dark strokes along strands and lock
edges. Per view (front, side, back) the strokes are found as dark ridges (the lightness's Hessian across a line, at
RIDGE_SIGMA pixels), away from the outline's ink (EDGE_PX), and each one's direction is spread into a smooth field (an
orientation tensor blurred over FIELD_SIGMA pixels): an orientation (no sign) and a confidence per pixel. Shading is
left out: anime highlights are bands across the strands and would turn the field.

mass.trace (each strip line's path from the source round the head) is replaced by one that turns its heading toward the
art's direction where the views that see a place agree on one, as well as toward straight down (mass.GRAVITY): the
art's direction is lifted from the sprite's plane onto the head's surface. mass.landing uses it too, so which seed on the
source lands under which lock comes from the flowed paths: a swept fringe's locks come from where the art draws them
coming from.

    python3 anim_scripts/hair_kit/flow.py <build folder> <out.png> <style> [...]   # the fields drawn over the sprites
"""
import math, os, sys
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit as K

RIDGE_SIGMA = 1.0     # pixels: the blur the lightness's second derivatives are taken at (the art's strokes are 1-2 px)
RIDGE_LEAST = 4.0     # least ridge strength (lightness levels a pixel squared) counted as a stroke
EDGE_PX = 3           # pixels in from the hair's outline the strokes start (the outline's ink is not a strand)
FIELD_SIGMA = 4.0     # pixels the strokes' directions are spread over
DENSE = 0.08          # stroke weight (blurred) at which the field counts as fully drawn there
FLOW_PULL = float(os.environ.get('FLOW_PULL', 0.35))     # share a strip's heading turns toward the art's direction each step, where it is sure
FLOW_GRAVITY = float(os.environ.get('FLOW_GRAVITY', 0.5))   # share of mass.GRAVITY kept where the art is sure (the art says which way the hair falls)
FLOW_SEES = 0.35      # least share of a place's outward direction toward a view for that view's art to count
FLOW_AGREE = float(os.environ.get('FLOW_AGREE', 0.5))    # the art's direction steers a heading only where it is within acos of this of it (0.5: 60
                      # degrees), fully from FLOW_AGREE_FULL: lines across a heading would send neighbours opposite ways
FLOW_AGREE_FULL = 0.85
FLOW_OUT = 1.08       # the head's radii times this: where a path's place is taken to be, to read the art at

VIEWS = (0, 1, 2, 3)  # south, east, north, west (west is east, as kit.Sprites has it)


def blur(a, s):
    """A Gaussian blur of s pixels (separable, edges held)."""
    r = int(math.ceil(3 * s))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / s) ** 2)
    k /= k.sum()
    p = np.pad(a, r, mode='edge')
    p = np.apply_along_axis(lambda v: np.convolve(v, k, 'valid'), 0, p)
    return np.apply_along_axis(lambda v: np.convolve(v, k, 'valid'), 1, p)


def erode(m, px):
    m = m.copy()
    for _ in range(px):
        e = m.copy()
        e[1:] &= m[:-1]
        e[:-1] &= m[1:]
        e[:, 1:] &= m[:, :-1]
        e[:, :-1] &= m[:, 1:]
        m = e
    return m


def view_field(rgb, m):
    """One sprite's field: per pixel the art's line direction (dx, dy in pixels, y down; no sign) and how sure, 0-1.
    Also the strokes' strength per pixel (for pictures)."""
    lum = rgb.mean(-1)
    inner = erode(m, EDGE_PX)
    # Outside the hair, the lightness held at the hair's (else the outline reads as a huge ridge).
    L = np.where(m, lum, lum[m].mean() if m.any() else 0)
    g = blur(L, RIDGE_SIGMA)
    gy, gx = np.gradient(g)
    gyy, gyx = np.gradient(gy)
    gxy, gxx = np.gradient(gx)
    hxy = (gxy + gyx) / 2
    # Eigenvalues of the Hessian: a dark line is a valley, strongly curved up across it, flat along it.
    tr, det = gxx + gyy, gxx * gyy - hxy * hxy
    disc = np.sqrt(np.maximum(tr * tr / 4 - det, 0))
    l1, l2 = tr / 2 + disc, tr / 2 - disc     # l1 >= l2
    strength = np.maximum(l1 - np.abs(l2), 0) * inner
    strength = np.where(strength >= RIDGE_LEAST, strength, 0)
    # The line runs along l2's eigenvector (across is l1's): (l1 - gyy, hxy) is l1's when hxy is not 0.
    ax, ay = hxy, l1 - gxx       # l1's eigenvector (across the line)
    flat = np.hypot(ax, ay) < 1e-9
    ax = np.where(flat, np.where(gxx >= gyy, 1.0, 0.0), ax)
    ay = np.where(flat, np.where(gxx >= gyy, 0.0, 1.0), ay)
    n = np.hypot(ax, ay) + 1e-12
    vx, vy = -ay / n, ax / n     # along the line
    w = strength / (strength.max() + 1e-9)
    Jxx, Jxy, Jyy = blur(w * vx * vx, FIELD_SIGMA), blur(w * vx * vy, FIELD_SIGMA), blur(w * vy * vy, FIELD_SIGMA)
    dens = Jxx + Jyy
    d = np.sqrt(np.maximum((Jxx - Jyy) ** 2 / 4 + Jxy ** 2, 0))
    e1 = (Jxx + Jyy) / 2 + d
    coh = np.where(dens > 1e-9, 2 * d / (dens + 1e-12), 0)
    ox, oy = Jxy, e1 - Jxx
    small = np.hypot(ox, oy) < 1e-12
    ox = np.where(small, e1 - Jyy, ox)
    oy = np.where(small, Jxy, oy)
    n = np.hypot(ox, oy) + 1e-12
    ox, oy = ox / n, oy / n
    conf = coh * np.clip(dens / DENSE, 0, 1) * m
    return np.stack([ox, oy], -1), conf, strength


class Field:
    """The art's direction per view, read at a place on the head (see the module's notes)."""

    def __init__(self, sp, fr, H):
        self.sp, self.fr, self.H = sp, fr, H
        self.f = [None] * 4
        for v in VIEWS:
            if sp.rgb[v] is None and v == 3 and self.f[1] is not None:
                self.f[3] = self.f[1]
                continue
            if sp.rgb[v] is None or sp.m[v] is None:
                continue
            self.f[v] = view_field(sp.rgb[v], sp.m[v])
        rt = sp.rows
        self.sy = (rt[0] - rt[-1]) / 255.0   # cells a pixel down, roughly (Sprites.row is near linear)

    def pixel(self, view, p):
        f = self.fr
        Y = self.sp.row(p[1])
        if view == 0:
            X = f['midX'] + (f['cx'] - p[0]) / f['sx']
        elif view == 2:
            X = 255 - (f['midX'] + (f['cx'] - p[0]) / f['sx'])   # as kit.Sprites.at with BACK_FIXED
        else:
            X = f['hz0'] + (p[2] - f['back']) / f['sz']
        return X, Y

    def at(self, d, t):
        """At unit direction d from the head's middle, heading t (unit, along the head): the art's direction lifted onto
        the head's surface there, signed to agree with t, and how sure (0 none)."""
        H = self.H
        rad = FLOW_OUT / math.sqrt(float(((d / H.r) ** 2).sum()))
        p = H.c + d * rad
        nrm = d / H.r ** 2
        nrm = nrm / np.linalg.norm(nrm)
        acc = np.zeros(3)
        wsum = 0.0
        for view in VIEWS:
            fv = self.f[view]
            if fv is None:
                continue
            if view == 0:
                see = nrm[2]
            elif view == 2:
                see = -nrm[2]
            elif view == 1:
                see = -nrm[0]
            else:
                see = nrm[0]
            if see < FLOW_SEES:
                continue
            X, Y = self.pixel(view, p)
            xi, yi = int(round(X)), int(round(Y))
            if not (0 <= xi < 256 and 0 <= yi < 256):
                continue
            o, conf, _ = fv
            c = conf[yi, xi]
            if c <= 0.02:
                continue
            ox, oy = o[yi, xi]
            # Pixel direction to the view's plane in cells, then lifted onto the surface (the depth part solved so the
            # direction lies along it).
            if view in (0, 2):
                a = -ox * self.fr['sx'] if view == 0 else ox * self.fr['sx']
                b = -oy * self.sy
                tz = -(nrm[0] * a + nrm[1] * b) / nrm[2]
                v3 = np.array([a, b, tz])
            else:
                a = ox * self.fr['sz']
                b = -oy * self.sy
                tx = -(nrm[2] * a + nrm[1] * b) / nrm[0]
                v3 = np.array([tx, b, a])
            v3 = v3 - (v3 @ d) * d
            nv = np.linalg.norm(v3)
            if nv < 1e-9:
                continue
            v3 /= nv
            if v3 @ t < 0:
                v3 = -v3
            agree = float(np.clip((v3 @ t - FLOW_AGREE) / (FLOW_AGREE_FULL - FLOW_AGREE), 0, 1))
            w = c * agree * (see - FLOW_SEES) / (1 - FLOW_SEES)
            acc += v3 * w
            wsum += w
        if wsum <= 0:
            return None, 0.0
        n = np.linalg.norm(acc)
        if n < 1e-9:
            return None, 0.0
        return acc / n, min(1.0, wsum)


FIELD = None   # the field the trace below reads (set per style by install)


def trace(r0, t0, step, most):
    """mass.trace with the art's direction: each step the heading turns toward straight down (mass.GRAVITY, less
    where the art is sure) and toward the art's direction (FLOW_PULL times how sure)."""
    import mass as M
    d, t = M.unit(r0), M.unit(t0)
    out = [d]
    down0 = np.array([0.0, -1.0, 0.0])
    # The pull per step scaled to the step's length (mass.landing and mass.walk step differently).
    scale = step / 0.04
    pull = 1 - (1 - FLOW_PULL) ** scale
    for _ in range(most):
        d = M.unit(d + t * step)
        t = t - (t @ d) * d
        t = M.unit(t)
        a, w = FIELD.at(d, t) if FIELD is not None else (None, 0.0)
        g = M.GRAVITY * (1 - w * (1 - FLOW_GRAVITY))
        down = down0 - (down0 @ d) * d
        if np.linalg.norm(down) > 1e-6:
            t = t * (1 - g) + M.unit(down) * g
        if a is not None:
            t = M.unit(t) * (1 - pull * w) + a * pull * w
        t = M.unit(t - (t @ d) * d)
        out.append(d)
    return np.array(out)


def install(sp, fr, H):
    """Point mass.trace at the art's field for this style (sp None: the plain trace's behaviour)."""
    import mass as M
    global FIELD
    FIELD = Field(sp, fr, H) if sp is not None else None
    M.trace = trace
    return FIELD


# ---- pictures

def picture(build, out, styles):
    fr = K.read_frame(os.path.join(build, 'frame.txt'))
    H = K.Head(fr)
    rows = []
    Z = 3
    for st in styles:
        sp = K.Sprites(os.path.join(build, 'sprites', st), fr)
        F = Field(sp, fr, H)
        tiles = []
        for v in (0, 1, 2):
            if F.f[v] is None:
                continue
            o, conf, strength = F.f[v]
            px = np.concatenate([sp.rgb[v], sp.m[v][..., None] * 255.0], -1)
            a = px[..., 3:] / 255
            rgb = px[..., :3] * a + np.array([140, 150, 170]) * (1 - a)
            # Strokes found tinted red.
            s = np.clip(strength / (np.percentile(strength[strength > 0], 90) if (strength > 0).any() else 1), 0, 1)[..., None]
            rgb = rgb * (1 - 0.6 * s) + np.array([255, 40, 40]) * 0.6 * s
            img = Image.fromarray(rgb.astype(np.uint8)).resize((256 * Z, 256 * Z), Image.NEAREST)
            dr = ImageDraw.Draw(img)
            for y in range(4, 256, 6):
                for x in range(4, 256, 6):
                    c = conf[y, x]
                    if c < 0.1:
                        continue
                    ox, oy = o[y, x]
                    L = 2.6 * Z * (0.4 + c)
                    col = (int(255 * (1 - c)), int(200 * c + 55), 255)
                    dr.line([(x * Z - ox * L, y * Z - oy * L), (x * Z + ox * L, y * Z + oy * L)], fill=col, width=2)
            dr.text((4, 4), '%s %s' % (st, 'south east north'.split()[v]), fill=(0, 0, 0))
            tiles.append(np.asarray(img))
        rows.append(np.concatenate(tiles, 1))
    w = max(r.shape[1] for r in rows)
    rows = [np.pad(r, ((0, 0), (0, w - r.shape[1]), (0, 0)), constant_values=255) for r in rows]
    Image.fromarray(np.concatenate(rows, 0)).save(out)


if __name__ == '__main__':
    if len(sys.argv) < 4:
        raise SystemExit(__doc__)
    picture(sys.argv[1], sys.argv[2], sys.argv[3:])
