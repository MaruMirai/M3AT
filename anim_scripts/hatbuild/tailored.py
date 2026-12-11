"""SUPERSEDED (2026-12-10): the game paints with Source/HatPaint.cs, which went on past this (bands by shade, material
from the def, crown profiles from banded views only, no sprite lines on brimmed hats, outer-shell meshes). Kept as the
prototype it was; change HatPaint.cs, not this.

A built hat painted the tailor's way instead of with its sprites (2026-12-10 prototype, Maru: could the tailor's
procedural painting do better than the projected sprites on the hats built from their pictures?).

    python3 anim_scripts/hatbuild/tailored.py <built folder> <sprite folder> <out folder> [name ...]
        [--size 1024] [--material name=felt|cloth|straw|leather|metal ...]

Reads run.sh's output (<name>.obj, its sprite atlas <name>.png) and the hat's sprites (<name>_<view>.rgba), and writes
<out>/<name>.obj (the same mesh with its own unwrap) and <out>/<name>.png (the painted image), for render.py.

The sprites are read for what they mean rather than projected as they are drawn:
- each sprite is cut into the art's own regions (pixels joined where the colour changes gently, so the drawn light and
  shade stay one region and a band's crisp edge parts it), small ones merged into their neighbours, and the regions of
  all the views grouped by colour into a few labels, each with one flat colour (its median): the game lights the model,
  so the sprite's drawn light is left out;
- the ink drawn inside the outline (seams, a visor's slit, buttons, a badge's lines) is kept as a mask; the outline
  round the sprite is left out, as the model's own edges are inked instead.
Then the model gets an unwrap of its own (charts by the way its faces face, packed on shelves), and every texel knows
its place on the model. The labels are carried there by the sprite each triangle was textured from before, and
smoothed in 3D (so a label's edge runs smooth across the triangles instead of stepping with the sprite's pixels); a
brimmed hat's crown bands are made level round it. The painting is then the tailor's: flat colours with a material's
grain, ink where two labels meet, the sprite's inner lines redrawn crisp at the texel's size, ink round the mesh's
open edges, the brim's rim and its join with the crown, and a soft shadow under the crown on the brim.

Everything is plain arrays, so it ports to C# (HatBuilder) as it is.
"""
import math
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tailor'))
from cloth import noise3  # noqa: E402

S = 256                       # sprite size (HairBuilder.Size)
VIEWS = ['south', 'east', 'north', 'west']
VIEW_WAY = np.array([[0, 0, 1], [1, 0, 0], [0, 0, -1], [-1, 0, 0]], float)

# Sprite reading.
JOIN = 0.075                  # colour step (0..1 per channel, weighted) under which two neighbouring pixels are one region
SMALL = 14                    # pixels: smaller regions are merged into the neighbour nearest in colour
SAME = 0.10                   # regions of all views with colours this close share a label
INK_DARK = 0.42               # a pixel this much darker than its region's median (or under INK_ABS) is ink
INK_ABS = 0.16
OUTLINE_REACH = 4             # pixels from the clear outside that count as the sprite's outline, not inner ink

# Painting (cells).
SMOOTH_CELL = 0.004           # the 3D grid labels are smoothed on
SMOOTH_PASSES = 3             # box blurs of radius 1 (about a Gaussian of SMOOTH_CELL * 1.4)
EDGE_INK = 0.0045             # half width of the ink where two labels meet
RIM_INK = 0.006               # half width of the ink round open edges and the brim's rim
CREASE_DEG = 55.0             # folds sharper than this are inked lightly
INK_TONE = 0.22               # ink is the colour under it times this
TONE_CHROMA = 0.07            # labels this close in colour (not value) can be one material's tone steps
TONE_RATIO = 0.45             # and their values no further apart than this ratio
TEXEL_FILL = 0.62             # share of the image the charts are packed to fill (first try)


# ------------------------------------------------------------------------------------------------------- reading
def read_obj(path):
    V, VT, F, FT = [], [], [], []
    for line in open(path):
        t = line.split()
        if not t:
            continue
        if t[0] == 'v':
            V.append([float(x) for x in t[1:4]])
        elif t[0] == 'vt':
            VT.append([float(x) for x in t[1:3]])
        elif t[0] == 'f':
            a = [s.split('/') for s in t[1:4]]
            F.append([int(x[0]) - 1 for x in a])
            FT.append([int(x[1]) - 1 for x in a] if len(a[0]) > 1 and a[0][1] else [0, 0, 0])
    return np.array(V), np.array(VT), np.array(F), np.array(FT)


def read_sprite(folder, name, v):
    path = os.path.join(folder, '%s_%s.rgba' % (name, VIEWS[v]))
    if not os.path.exists(path):
        return None
    return np.fromfile(path, np.uint8).reshape(S, S, 4).astype(float) / 255.0


# --------------------------------------------------------------------------------------------- the sprites' meaning
class Find:
    def __init__(self, n):
        self.p = np.arange(n)

    def root(self, i):
        p = self.p
        r = i
        while p[r] != r:
            r = p[r]
        while p[i] != r:
            p[i], i = r, p[i]
        return r

    def join(self, a, b):
        ra, rb = self.root(a), self.root(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def colour_key(rgb):
    """A space where steps read as the eye reads them roughly: value, and two colour axes weighted up (a red band on
    cream differs mostly in colour; drawn shade mostly in value)."""
    L = rgb @ np.array([0.299, 0.587, 0.114])
    a = (rgb[..., 0] - rgb[..., 1])
    b = (rgb[..., 0] + rgb[..., 1]) * 0.5 - rgb[..., 2]
    return np.stack([L, 1.6 * a, 1.6 * b], -1)


def box(a, r):
    """Mean over a (2r+1) square, edges clamped."""
    out = np.zeros_like(a)
    pad = np.pad(a, r, mode='edge')
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            out += pad[dy:dy + a.shape[0], dx:dx + a.shape[1]]
    return out / (2 * r + 1) ** 2


def shift_max(a, r):
    out = a.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out = np.maximum(out, np.roll(np.roll(a, dy, 0), dx, 1))
    return out


def shift_min(a, r):
    return -shift_max(-a, r)


def distance_out(mask, reach):
    """Pixels' distance (steps of 1, up to reach) to the nearest pixel outside mask."""
    d = np.where(mask, reach, 0).astype(int)
    cur = ~mask
    for k in range(1, reach):
        grown = cur.copy()
        grown[1:] |= cur[:-1]
        grown[:-1] |= cur[1:]
        grown[:, 1:] |= cur[:, :-1]
        grown[:, :-1] |= cur[:, 1:]
        d[grown & (d == reach)] = k
        cur = grown
    return d


class SpriteMeaning:
    """Per view: a label per pixel (-1 none), an inner-ink mask; and the labels' flat colours."""

    def __init__(self, sprites):
        self.labels = [None] * 4
        self.ink = [None] * 4
        self.allink = [None] * 4
        regions = []          # (view, pixel indices, colour key median, rgb median)
        for v, px in enumerate(sprites):
            if px is None:
                continue
            solid = px[..., 3] >= 0.5
            rgb = px[..., :3]
            key = colour_key(rgb)
            L = key[..., 0]
            # Ink: thin dark strokes (a black top-hat: the image closed by a 5 px square, minus the image, is large
            # only on dark lines narrower than the square, not on drawn shade), and anything nearly black.
            Ls = np.where(solid, L, 1.0)
            closed = shift_min(shift_max(Ls, 2), 2)
            hat = np.where(solid, closed - Ls, 0.0)
            strength = np.clip((hat - 0.07) / 0.18, 0, 1)
            strength = np.maximum(strength, solid * np.clip((INK_ABS + 0.06 - L) / 0.12, 0, 1))
            ink = strength > 0.35
            out = distance_out(solid, OUTLINE_REACH + 3)
            # The outline: ink joined to the outside. Grow it from the clear edge through ink pixels.
            outline = ink & (out <= 1)
            for _ in range(OUTLINE_REACH + 2):
                g = outline.copy()
                g[1:] |= outline[:-1]
                g[:-1] |= outline[1:]
                g[:, 1:] |= outline[:, :-1]
                g[:, :-1] |= outline[:, 1:]
                outline = g & ink & (out <= OUTLINE_REACH + 2)
            self.ink[v] = strength * ~outline
            self.allink[v] = ink
            paint = solid & ~ink
            # Regions: union of neighbours whose colour step is small.
            idx = np.arange(S * S).reshape(S, S)
            fd = Find(S * S)
            for (sy, sx) in ((0, 1), (1, 0), (1, 1), (1, -1)):
                a = idx[:S - sy, max(0, -sx):S - max(0, sx)]
                b = idx[sy:, max(0, sx):S - max(0, -sx)]
                ka = key.reshape(-1, 3)[a.ravel()]
                kb = key.reshape(-1, 3)[b.ravel()]
                ok = paint.ravel()[a.ravel()] & paint.ravel()[b.ravel()] & (np.linalg.norm(ka - kb, axis=1) < JOIN)
                for i, j in zip(a.ravel()[ok], b.ravel()[ok]):
                    fd.join(i, j)
            roots = np.array([fd.root(i) for i in range(S * S)])
            roots[~paint.ravel()] = -1
            lab = roots.reshape(S, S)
            # Small regions into the neighbour nearest in colour (repeat a few times as merges grow them).
            for _ in range(4):
                ids, counts = np.unique(lab[lab >= 0], return_counts=True)
                small = set(ids[counts < SMALL])
                if not small:
                    break
                med = {i: np.median(key[lab == i], 0) for i in ids}
                changed = False
                for i in small:
                    m = lab == i
                    g = m.copy()
                    g[1:] |= m[:-1]; g[:-1] |= m[1:]; g[:, 1:] |= m[:, :-1]; g[:, :-1] |= m[:, 1:]
                    for _k in range(2):
                        h = g.copy()
                        h[1:] |= g[:-1]; h[:-1] |= g[1:]; h[:, 1:] |= g[:, :-1]; h[:, :-1] |= g[:, 1:]
                        g = h
                    near = set(np.unique(lab[g & ~m])) - {-1, i}
                    if not near:
                        continue
                    best = min(near, key=lambda j: np.linalg.norm(med[j] - med[i]))
                    lab[m] = best
                    changed = True
                if not changed:
                    break
            for i in np.unique(lab[lab >= 0]):
                m = lab == i
                regions.append((v, m, np.median(key[m], 0), np.median(rgb[m], 0), m.sum()))
            self.labels[v] = lab
        # Group the regions of every view by colour (biggest first), each group a label.
        order = sorted(range(len(regions)), key=lambda k: -regions[k][4])
        centres, colours, weights = [], [], []
        which = {}
        for k in order:
            _, _, key, rgb, n = regions[k]
            best, bd = -1, SAME
            for j, c in enumerate(centres):
                d = np.linalg.norm(c - key)
                if d < bd:
                    best, bd = j, d
            if best < 0:
                centres.append(key.copy()); colours.append(rgb * n); weights.append(n)
                best = len(centres) - 1
            else:
                colours[best] += rgb * n
                weights[best] += n
                centres[best] = (centres[best] * (weights[best] - n) + key * n) / weights[best]
            which[k] = best
        self.colours = np.array([c / w for c, w in zip(colours, weights)])
        self.count = np.array(weights)
        for v in range(4):
            if self.labels[v] is None:
                continue
            out = np.full((S, S), -1)
            for k, (rv, m, _, _, _) in enumerate(regions):
                if rv == v:
                    out[m] = which[k]
            self.labels[v] = out
        print('  %d labels: %s' % (len(self.colours), ' '.join('%02x%02x%02x/%d' % (*(255 * c).astype(int), n)
                                                              for c, n in zip(self.colours, self.count))))


# ---------------------------------------------------------------------------------------------------- the unwrap
def weld(V, eps=1e-5):
    key = np.round(V / eps).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return inv.ravel()


def unwrap(V, F, size):
    """Charts: triangles grouped by the axis their (neighbour-smoothed) normal is nearest, split into connected
    pieces, each projected flat on its axis's plane; packed on shelves. Returns per-corner UVs (F's shape + 2) in
    0..1 and the texels per cell."""
    W = weld(V)
    A, B, C = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    fn = np.cross(B - A, C - A)
    area = 0.5 * np.linalg.norm(fn, axis=1)
    fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
    # Neighbours by shared welded edge.
    edges = {}
    for f, t in enumerate(W[F]):
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            edges.setdefault((min(a, b), max(a, b)), []).append(f)
    nb = [[] for _ in F]
    for fs in edges.values():
        for i in fs:
            for j in fs:
                if i != j:
                    nb[i].append(j)
    sn = fn.copy()
    for _ in range(2):
        sn = np.array([sn[i] + sum(sn[j] for j in nb[i]) * 0.5 for i in range(len(F))])
        sn /= np.maximum(np.linalg.norm(sn, axis=1, keepdims=True), 1e-12)
    axes = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)
    ax = np.argmax(sn @ axes.T, 1)
    # Connected pieces with one axis.
    fd = Find(len(F))
    for fs in edges.values():
        for i in fs:
            for j in fs:
                if i < j and ax[i] == ax[j]:
                    fd.join(i, j)
    root = np.array([fd.root(i) for i in range(len(F))])
    charts = []
    for r in np.unique(root):
        fs = np.nonzero(root == r)[0]
        k = ax[fs[0]] // 2
        u_ax, v_ax = [(2, 1), (0, 2), (0, 1)][k]   # painting is all from 3D places, so a mirrored chart is no matter
        P = V[F[fs]].reshape(-1, 3)
        uv = np.stack([P[:, u_ax], P[:, v_ax]], 1)
        lo = uv.min(0)
        charts.append((fs, uv - lo, uv.max(0) - lo))
    total = sum(area)
    scale = math.sqrt(TEXEL_FILL * size * size / total)
    pad = 4
    while True:
        place = {}
        x = y = row_h = 0
        ok = True
        for ci in sorted(range(len(charts)), key=lambda c: -charts[c][2][1]):
            w, h = (charts[ci][2] * scale).astype(int) + 1 + 2 * pad
            if x + w > size:
                x, y, row_h = 0, y + row_h, 0
            if y + h > size or w > size:
                ok = False
                break
            place[ci] = (x + pad, y + pad)
            x += w
            row_h = max(row_h, h)
        if ok:
            break
        scale *= 0.95
    UV = np.zeros((len(F), 3, 2))
    for ci, (fs, uv, _) in enumerate(charts):
        ox, oy = place[ci]
        UV[fs] = ((uv * scale + [ox, oy]) / size).reshape(-1, 3, 2)
    print('  unwrap: %d charts, %.0f texels a cell' % (len(charts), scale))
    return UV, scale, fn, W


def rasterise(UV, size):
    """Every texel inside a triangle: its triangle and barycentric weights (and texels just outside, given the
    nearest triangle's clamped weights, for the gutter)."""
    tri = np.full(size * size, -1)
    bary = np.zeros((size * size, 3))
    best = np.full(size * size, np.inf)
    for f in range(len(UV)):
        p = UV[f] * size
        lo = np.floor(p.min(0) - 2).astype(int).clip(0, size - 1)
        hi = np.ceil(p.max(0) + 2).astype(int).clip(0, size - 1)
        xs, ys = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
        q = np.stack([xs.ravel() + 0.5, ys.ravel() + 0.5], 1)
        a, b, c = p
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-9:
            continue
        w0 = ((b[1] - c[1]) * (q[:, 0] - c[0]) + (c[0] - b[0]) * (q[:, 1] - c[1])) / d
        w1 = ((c[1] - a[1]) * (q[:, 0] - c[0]) + (a[0] - c[0]) * (q[:, 1] - c[1])) / d
        w2 = 1 - w0 - w1
        W = np.stack([w0, w1, w2], 1)
        outside = np.maximum(0, -W.min(1)) * np.abs(d) ** 0.5   # roughly texels outside
        idx = ys.ravel() * size + xs.ravel()
        take = outside < np.minimum(best[idx], 2.5)
        Wc = np.clip(W, 0, None)
        Wc /= Wc.sum(1, keepdims=True)
        tri[idx[take]] = f
        bary[idx[take]] = Wc[take]
        best[idx[take]] = outside[take]
    return tri, bary, best


# --------------------------------------------------------------------------------------------------- 3D smoothing
class Grid:
    """Values splatted on a 3D grid split by the way each place faces (six ways), blurred, read back: so a brim's
    top and the crown's wall just above it don't bleed into each other."""

    def __init__(self, P, N, cell):
        self.lo = P.min(0) - 3 * cell
        self.cell = cell
        self.shape = tuple((np.ceil((P.max(0) - self.lo) / cell) + 4).astype(int))
        self.ijk = np.floor((P - self.lo) / cell).astype(int)
        axes = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)
        self.way = np.argmax(N @ axes.T, 1)

    def smooth(self, values, passes=SMOOTH_PASSES):
        """values (n, k): splatted, blurred within each way and a little between neighbouring ways, read back."""
        n, k = values.shape
        out = np.zeros_like(values)
        for w in range(6):
            on = self.way == w
            if not on.any():
                continue
            g = np.zeros(self.shape + (k,))
            cnt = np.zeros(self.shape)
            i, j, l = self.ijk[on].T
            np.add.at(g, (i, j, l), values[on])
            np.add.at(cnt, (i, j, l), 1)
            for _ in range(passes):
                for axis in range(3):
                    g = (np.roll(g, 1, axis) + g + np.roll(g, -1, axis)) / 3
                    cnt = (np.roll(cnt, 1, axis) + cnt + np.roll(cnt, -1, axis)) / 3
            out[on] = g[i, j, l] / np.maximum(cnt[i, j, l], 1e-9)[:, None]
        return out


def crown_profile(meaning, sprites, group, NB):
    """A brimmed hat's crown read straight from its sprites: down the middle column from the top, each row's colour
    group (ink rows skipped), cut into runs; the last run is the brim's front below the crown, so the crown is the
    runs above it (a band is the run just above). The views' profiles resampled to NB rows bottom up and added.
    None if no view gives one."""
    G = group.max() + 1
    total = np.zeros((NB, G))
    for v, px in enumerate(sprites):
        lab = meaning.labels[v]
        if px is None or lab is None or v == 3:
            continue
        solid = px[..., 3] >= 0.5
        rows = np.nonzero(solid.any(1))[0]
        if not len(rows):
            continue
        cols = np.nonzero(solid[rows[0]:rows[0] + 6].any(0))[0]
        mid = int(round(0.5 * (cols[0] + cols[-1])))
        seq = []
        for r in range(rows[0], rows[-1] + 1):
            seg = lab[r, mid - 2:mid + 3]
            seg = seg[seg >= 0]
            if len(seg):
                seq.append((r, group[np.bincount(seg).argmax()]))
        runs = []
        for r, g in seq:
            if runs and runs[-1][0] == g:
                runs[-1][2] = r
            else:
                runs.append([g, r, r])
        runs = [x for x in runs if x[2] - x[1] >= 1] or runs
        merged = []
        for x in runs:
            if merged and merged[-1][0] == x[0]:
                merged[-1][2] = x[2]
            else:
                merged.append(list(x))
        if len(merged) >= 2:
            merged = merged[:-1]
        top, bottom = merged[0][1], merged[-1][2]
        n = bottom - top + 1
        prof = np.full(n, merged[0][0])
        for g, r0, r1 in merged:
            prof[r0 - top:r1 - top + 1] = g
        prof = prof[::-1]
        for i in range(NB):
            total[i, prof[min(n - 1, int((i + 0.5) / NB * n))]] += 1
        print('  crown profile %s: rows %d-%d, runs %s' % (VIEWS[v], top, bottom, ' '.join('%d:%d-%d' % tuple(x) for x in merged)))
    return total if total.sum() > 0 else None


def fill_votes(P, N, votes):
    """Labels' shares at every texel, smoothed in 3D; where no sprite pixel nearby says (ink, or past the sprite's
    edge), from further and further out until something does."""
    out = Grid(P, N, SMOOTH_CELL).smooth(votes + 0.0)
    cell = SMOOTH_CELL
    for _ in range(6):
        empty = out.sum(1) < 0.05
        if not empty.any():
            break
        cell *= 2
        wider = Grid(P, N, cell).smooth(votes + 0.0)
        out[empty] = wider[empty]
    empty = out.sum(1) < 1e-6
    out[empty, np.argmax(votes.sum(0))] = 1
    return out / np.maximum(out.sum(1, keepdims=True), 1e-9)


# ---------------------------------------------------------------------------------------------------- materials
def material_grain(kind, P, N):
    if kind == 'metal':
        up = N[:, 1]
        sheen = 0.10 * np.exp(-((up - 0.5) / 0.25) ** 2)
        return 1 + sheen + 0.04 * (noise3(P, 0.08) - 0.5) - 0.05 * np.clip(noise3(P + 3, 0.05) - 0.75, 0, 1) / 0.25
    if kind == 'straw':
        # Plaited rows round the crown and the brim: rows by height on walls, by radius on the brim.
        r = np.hypot(P[:, 0], P[:, 2])
        az = np.arctan2(P[:, 0], P[:, 2])
        flat = np.abs(N[:, 1]) > 0.7
        s = np.where(flat, r, P[:, 1])
        t = az * np.maximum(r, 0.05)
        row = 0.018
        k = np.mod(s / row, 1.0)
        phase = np.mod(t / 0.012 + np.abs(k - 0.5) * 1.4 * np.sign(np.mod(np.floor(s / row), 2) - 0.5), 1.0)
        strand = np.abs(phase - 0.5) * 2
        g = 1 - 0.16 * np.clip((strand - 0.7) / 0.15, 0, 1) - 0.18 * np.exp(-(np.minimum(k, 1 - k) / 0.08) ** 2)
        return g + 0.05 * (noise3(P, 0.03) - 0.5)
    if kind == 'leather':
        return 1 + 0.06 * (noise3(P, 0.05) - 0.5) - 0.06 * np.clip(noise3(P + 7, 0.012) - 0.7, 0, 1) / 0.3
    if kind == 'cloth':
        az = np.arctan2(P[:, 0], P[:, 2]) * 0.25
        tw = 0.5 + 0.5 * np.cos((P[:, 1] + az) / 0.009 * 2 * math.pi)
        return 1 - 0.035 * tw + 0.05 * (noise3(P, 0.04) - 0.5)
    # felt
    return 1 + 0.06 * (noise3(P, 0.06) - 0.5) + 0.03 * (noise3(P + 11, 0.012) - 0.5)


def guess_material(name):
    n = name.lower()
    if 'straw' in n or 'sunhat' in n:
        return 'straw'
    if any(w in n for w in ('helmet', 'hardhat', 'helm')):
        return 'metal'
    if any(w in n for w in ('cowboy', 'fedora', 'beret', 'ushanka')):
        return 'felt'
    return 'cloth'


# ------------------------------------------------------------------------------------------------------ painting
def seg_distance(P, A, B, reach=0.04):
    """Distance from points P to the nearest of segments A-B, inf beyond reach: each segment looks only at the
    points in the grid cells its box (grown by reach) covers."""
    d = np.full(len(P), np.inf)
    if not len(A):
        return d
    cell = reach
    lo = P.min(0) - reach
    ijk = np.floor((P - lo) / cell).astype(np.int64)
    dims = ijk.max(0) + 2
    key = (ijk[:, 0] * dims[1] + ijk[:, 1]) * dims[2] + ijk[:, 2]
    order = np.argsort(key)
    sk = key[order]
    for a, b in zip(A, B):
        i0 = np.floor((np.minimum(a, b) - reach - lo) / cell).astype(int)
        i1 = np.floor((np.maximum(a, b) + reach - lo) / cell).astype(int)
        idx = []
        for i in range(max(i0[0], 0), i1[0] + 1):
            for j in range(max(i0[1], 0), i1[1] + 1):
                k0 = (i * dims[1] + j) * dims[2]
                s0 = np.searchsorted(sk, k0 + max(i0[2], 0))
                s1 = np.searchsorted(sk, k0 + i1[2] + 1)
                if s1 > s0:
                    idx.append(order[s0:s1])
        if not idx:
            continue
        idx = np.concatenate(idx)
        ab = b - a
        L2 = max(ab @ ab, 1e-12)
        t = np.clip((P[idx] - a) @ ab / L2, 0, 1)
        dd = np.linalg.norm(P[idx] - (a + np.outer(t, ab)), axis=1)
        d[idx] = np.minimum(d[idx], dd)
    d[d > reach] = np.inf
    return d


def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def paint(name, built, sprites_dir, out, size, material):
    V, VT, F, FT = read_obj(os.path.join(built, name + '.obj'))
    old = np.asarray(Image.open(os.path.join(built, name + '.png')).convert('RGB'))
    panels = old.shape[1] // S
    brimmed = panels == 8
    sprites = [read_sprite(sprites_dir, name, v) for v in range(4)]
    print('%s: %d triangles, %s, %s' % (name, len(F), 'brimmed' if brimmed else 'no brim', material))
    meaning = SpriteMeaning(sprites)
    # Each triangle's view and part, from its old UVs.
    ou = VT[FT]                                       # (f, 3, 2)
    panel = np.clip(np.floor(ou[:, :, 0].mean(1) * panels).astype(int), 0, panels - 1)
    view = panel % 4
    on_brim = brimmed & (panel < 4)
    UV, scale, fn, W = unwrap(V, F, size)
    tri, bary, gap = rasterise(UV, size)
    has = tri >= 0
    T = tri[has]
    Bc = bary[has]
    P = (V[F[T]] * Bc[:, :, None]).sum(1)
    N = fn[T]
    # Smooth normals for the material's look.
    vn = np.zeros((W.max() + 1, 3))
    for c in range(3):
        np.add.at(vn, W[F[:, c]], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    SN = (vn[W[F[T]]] * Bc[:, :, None]).sum(1)
    SN /= np.maximum(np.linalg.norm(SN, axis=1, keepdims=True), 1e-12)
    # The old sprite place of each texel.
    q = (ou[T] * Bc[:, :, None]).sum(1)
    pv = view[T]
    col = (q[:, 0] * panels - panel[T]) * S
    row = (1 - q[:, 1]) * S
    ci = np.clip(col.astype(int), 0, S - 1)
    ri = np.clip(row.astype(int), 0, S - 1)
    K = len(meaning.colours)
    votes = np.zeros((len(T), K + 1))                 # the last: ink inside
    for v in range(4):
        lab = meaning.labels[v]
        if lab is None:
            continue
        on = pv == v
        l = lab[ri[on], ci[on]]
        good = l >= 0
        idx = np.nonzero(on)[0]
        votes[idx[good], l[good]] = 1
        # Ink, bilinear so it can be cut crisp at the texel's size.
        ink = meaning.ink[v]
        x, y = col[on] - 0.5, row[on] - 0.5
        x0, y0 = np.clip(np.floor(x).astype(int), 0, S - 2), np.clip(np.floor(y).astype(int), 0, S - 2)
        fx, fy = np.clip(x - x0, 0, 1), np.clip(y - y0, 0, 1)
        votes[idx, K] = (ink[y0, x0] * (1 - fx) * (1 - fy) + ink[y0, x0 + 1] * fx * (1 - fy)
                         + ink[y0 + 1, x0] * (1 - fx) * fy + ink[y0 + 1, x0 + 1] * fx * fy)
    K_raw = K
    grid = Grid(P, N, SMOOTH_CELL)
    sm = fill_votes(P, N, votes[:, :K])
    inner = grid.smooth(votes[:, K:K + 1], 1)[:, 0]
    # Tone steps: labels of one colour meeting on the model without a drawn line between them are one material
    # shaded differently in the art (the cowboy hat's brim drawn darker in front than at the side): one group.
    lab = np.argmax(sm, 1)
    tid = np.full(size * size, -1)
    tid[np.nonzero(has)[0]] = np.arange(len(T))
    tid = tid.reshape(size, size)
    pairs = {}
    for a, b in ((tid[:, :-1], tid[:, 1:]), (tid[:-1, :], tid[1:, :])):
        a, b = a.ravel(), b.ravel()
        ok = (a >= 0) & (b >= 0)
        a, b = a[ok], b[ok]
        diff = lab[a] != lab[b]
        a, b = a[diff], b[diff]
        inked = np.maximum(inner[a], inner[b]) > 0.25
        for i, j, k in zip(lab[a], lab[b], inked):
            key = (min(i, j), max(i, j))
            t = pairs.setdefault(key, [0, 0])
            t[0] += 1
            t[1] += int(k)
    keys = colour_key(meaning.colours)
    fd = Find(K)
    for (i, j), (n, k) in sorted(pairs.items(), key=lambda kv: -kv[1][0]):
        chroma = np.linalg.norm(keys[i, 1:] - keys[j, 1:])
        ratio = min(keys[i, 0], keys[j, 0]) / max(keys[i, 0], keys[j, 0], 1e-6)
        if n >= 20 and k / n < 0.35 and chroma < TONE_CHROMA and ratio > TONE_RATIO:
            fd.join(i, j)
            print('  tone step: %d and %d one (%d texels of edge, %.0f%% inked, chroma %.3f, ratio %.2f)'
                  % (i, j, n, 100.0 * k / n, chroma, ratio))
    group = np.array([fd.root(i) for i in range(K)])
    uniq, group = np.unique(group, return_inverse=True)
    G = len(uniq)
    area = np.bincount(lab, minlength=K).astype(float)
    colours = np.zeros((G, 3))
    for gi in range(G):
        m = group == gi
        w = area[m] + 1e-6
        colours[gi] = (meaning.colours[m] * w[:, None]).sum(0) / w.sum()
    smg = np.zeros((len(T), G))
    for k in range(K):
        smg[:, group[k]] += sm[:, k]
    sm = smg
    big = np.argmax(np.bincount(np.argmax(sm, 1), minlength=G))
    K = G
    # A brimmed hat is painted by its parts, as the tailor paints a hat: the brim one colour (the sprites draw the
    # crown and its band over the brim's middle, so what lies under them there is a guess), the crown in level
    # bands by height (each height's colour the one most of the crown has there), its top as the top of it.
    if brimmed:
        bt = on_brim[T]
        crown = ~bt
        brim_lab = np.argmax(sm[bt].sum(0))
        sm[bt] = 0
        sm[bt, brim_lab] = 1
        y = P[:, 1]
        # From the brim up (the skull cap under the brim is part of the crown, out of sight).
        lo, hi = np.median(y[bt]), y[crown].max()
        NB = 48
        bins = np.clip(((y - lo) / max(hi - lo, 1e-6) * NB).astype(int), 0, NB - 1)
        side = crown & (np.abs(SN[:, 1]) < 0.75) & (y > lo)
        prof = crown_profile(meaning, sprites, group, NB)
        if prof is None:
            prof = np.zeros((NB, K))
            np.add.at(prof, bins[side], sm[side])
        have = prof.sum(1) > 0
        best = np.argmax(prof, 1)
        # Fill rows with no side texels from below, and drop runs shorter than 2 rows.
        for i in range(NB):
            if not have[i]:
                best[i] = best[i - 1] if i else best[np.argmax(have)]
        for _ in range(2):
            for i in range(1, NB - 1):
                if best[i] != best[i - 1] and best[i] != best[i + 1]:
                    best[i] = best[i - 1]
        runs = []
        for i in range(NB):
            if not runs or runs[-1][0] != best[i]:
                runs.append([best[i], i, i])
            else:
                runs[-1][2] = i
        print('  crown bands (bottom up): ' + ', '.join('%d:%d-%d' % tuple(r) for r in runs))
        top = crown & (SN[:, 1] >= 0.75)
        top_lab = np.argmax(sm[top].sum(0)) if top.any() else best[-1]
        sm[side | (crown & (SN[:, 1] <= -0.75))] = 0
        put = np.nonzero(side | (crown & (SN[:, 1] <= -0.75)))[0]
        sm[put, best[bins[put]]] = 1
        sm[top] = 0
        sm[top, top_lab] = 1
        sm = grid.smooth(sm, 1)
        inner = np.zeros_like(inner)     # the sprite's lines on a brimmed hat are mostly the crown's over the brim
        # Its lines up the crown above the band (a cowboy hat's pinches) are kept.
        raw_keep = crown & (y > lo + 0.35 * (hi - lo))
    lab = np.argmax(sm, 1)
    srt = np.sort(sm, 1) if K > 1 else np.concatenate([np.zeros((len(T), 1)), sm], 1)
    margin = srt[:, -1] - srt[:, -2]                  # small where two labels meet
    # Colour.
    rgb = colours[lab].copy()
    g = material_grain(material, P, SN)
    rgb *= g[:, None]
    shade = np.ones(len(T))
    # Brim: a soft shadow under the crown on its top, its underside a touch darker.
    if brimmed:
        bt = on_brim[T]
        A_ = V[F[:, 0]]; B_ = V[F[:, 1]]; C_ = V[F[:, 2]]
        # The join: edges shared by a brim and a crown triangle.
        edges = {}
        for f, t in enumerate(W[F]):
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                edges.setdefault((min(a, b), max(a, b)), []).append(f)
        pos = np.zeros((W.max() + 1, 3)); pos[W] = V
        J = [e for e, fs in edges.items() if len(fs) == 2 and on_brim[fs[0]] != on_brim[fs[1]]]
        dj = seg_distance(P, pos[[e[0] for e in J]], pos[[e[1] for e in J]]) if J else np.full(len(P), np.inf)
        shade *= 1 - 0.35 * (bt & (SN[:, 1] > 0)) * np.exp(-(dj / 0.03) ** 2)
        shade *= np.where(bt & (SN[:, 1] < -0.3), 0.85, 1.0)
    # The inside (faces turned toward the head's middle and down): darker.
    shade *= np.where((SN[:, 1] < -0.5) & ~(on_brim[T] if brimmed else np.zeros(len(T), bool)), 0.8, 1.0)
    rgb *= shade[:, None]
    # Ink: where labels meet; the sprite's inner lines; open edges; the brim's rim and join; sharp folds.
    inkmask = np.zeros(len(T))
    ratio = EDGE_INK / SMOOTH_CELL
    inkmask = np.maximum(inkmask, smoothstep((0.32 - margin) / 0.12))
    # The sprite's inner lines straight from its pixels at each texel (bilinear), not blurred: thin lines stay whole.
    raw = votes[:, K_raw]
    if brimmed:
        raw = np.where(raw_keep, raw, 0.0)
    inkmask = np.maximum(inkmask, 0.9 * smoothstep((raw - 0.3) / 0.12 + 0.5))
    pos = np.zeros((W.max() + 1, 3)); pos[W] = V
    edges = {}
    for f, t in enumerate(W[F]):
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            edges.setdefault((min(a, b), max(a, b)), []).append(f)
    open_e = [e for e, fs in edges.items() if len(fs) == 1]
    d_open = seg_distance(P, pos[[e[0] for e in open_e]], pos[[e[1] for e in open_e]]) if open_e else np.full(len(P), np.inf)
    if brimmed:
        d_open[on_brim[T]] = np.inf      # the brim's ring may not be closed where it was laid in; its rim is inked below
    inkmask = np.maximum(inkmask, smoothstep((RIM_INK - d_open) / 0.002 + 0.5))
    sharp = [e for e, fs in edges.items() if len(fs) == 2 and
             np.degrees(np.arccos(np.clip(fn[fs[0]] @ fn[fs[1]], -1, 1))) > CREASE_DEG]
    if sharp:
        d_sharp = seg_distance(P, pos[[e[0] for e in sharp]], pos[[e[1] for e in sharp]])
        if brimmed:
            d_sharp[on_brim[T]] = np.inf
        inkmask = np.maximum(inkmask, 0.5 * smoothstep((0.003 - d_sharp) / 0.002 + 0.5))
    if brimmed:
        inkmask = np.maximum(inkmask, smoothstep((0.004 - dj) / 0.002 + 0.5))
        # The brim's rim: within RIM_INK of the furthest the brim reaches at that angle round the crown.
        bt = on_brim[T]
        c0 = np.median(P[~bt], 0)
        rr = np.hypot(P[:, 0] - c0[0], P[:, 2] - c0[2])
        az = np.arctan2(P[:, 0] - c0[0], P[:, 2] - c0[2])
        nb = 180
        ab = np.clip(((az + math.pi) / (2 * math.pi) * nb).astype(int), 0, nb - 1)
        rmax = np.zeros(nb)
        np.maximum.at(rmax, ab[bt], rr[bt])
        rmax = np.maximum(rmax, np.maximum(np.roll(rmax, 1), np.roll(rmax, -1)) * 0.995)
        rmax = (np.roll(rmax, 1) + 2 * rmax + np.roll(rmax, -1)) / 4
        rim = rmax[ab] - rr
        inkmask = np.maximum(inkmask, bt * smoothstep((RIM_INK - rim) / 0.002 + 0.5))
    rgb = rgb * (1 - inkmask[:, None] * (1 - INK_TONE))
    img = np.zeros((size * size, 3))
    img[has] = np.clip(rgb, 0, 1)
    # Gutter: grow the painted texels outward a few times so filtering at chart edges reads painted colour.
    im = img.reshape(size, size, 3)
    filled = has.reshape(size, size)
    for _ in range(6):
        acc = np.zeros_like(im); cnt = np.zeros((size, size))
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            sh = np.roll(np.roll(im * filled[..., None], dy, 0), dx, 1)
            sc = np.roll(np.roll(filled, dy, 0), dx, 1)
            acc += sh; cnt += sc
        grow = (~filled) & (cnt > 0)
        im[grow] = acc[grow] / cnt[grow][:, None]
        filled = filled | grow
    os.makedirs(out, exist_ok=True)
    # Rows: image row 0 at the top is v = 1 (OBJ's v up).
    Image.fromarray((np.flipud(im) * 255).astype(np.uint8)).save(os.path.join(out, name + '.png'))
    with open(os.path.join(out, name + '.obj'), 'w') as fo:
        fo.write('# image %s.png\n' % name)
        for p in V:
            fo.write('v %.6f %.6f %.6f\n' % tuple(p))
        for f in range(len(F)):
            for c in range(3):
                fo.write('vt %.6f %.6f\n' % tuple(UV[f, c]))
        for f in range(len(F)):
            fo.write('f %d/%d %d/%d %d/%d\n' % (F[f, 0] + 1, 3 * f + 1, F[f, 1] + 1, 3 * f + 2, F[f, 2] + 1, 3 * f + 3))
    # Also a picture of the labels per view, to check the reading.
    strip = np.zeros((S, S * 4, 3))
    pal = np.random.default_rng(3).random((K + 1, 3)) * 0.8 + 0.2
    for v in range(4):
        if meaning.labels[v] is None:
            continue
        l = meaning.labels[v]
        s = np.where(l[..., None] >= 0, meaning.colours[np.maximum(l, 0)], 0.15)
        s[meaning.ink[v] > 0.4] = [1, 0, 0]
        strip[:, v * S:(v + 1) * S] = s
    Image.fromarray((strip * 255).astype(np.uint8)).save(os.path.join(out, name + '_labels.png'))


def main():
    a = sys.argv[1:]
    size, mats, names, pos = 1024, {}, [], []
    i = 0
    while i < len(a):
        if a[i] == '--size':
            size = int(a[i + 1]); i += 2
        elif a[i] == '--material':
            k, v = a[i + 1].split('='); mats[k] = v; i += 2
        else:
            pos.append(a[i]); i += 1
    built, sprites, out = pos[:3]
    names = pos[3:] or sorted(f[:-4] for f in os.listdir(built) if f.endswith('.obj') and f != 'body.obj')
    if os.path.exists(os.path.join(built, 'body.obj')):
        os.makedirs(out, exist_ok=True)
        dst = os.path.join(out, 'body.obj')
        if not os.path.exists(dst):
            os.symlink(os.path.abspath(os.path.join(built, 'body.obj')), dst)
    for n in names:
        paint(n, built, sprites, out, size, mats.get(n, guess_material(n)))


if __name__ == '__main__':
    main()
