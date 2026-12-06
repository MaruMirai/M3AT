"""IsoRim weapon models as solid parts, for the model grip detector (model_detect.py).

IsoRim's weapon models are built from convex primitives (boxes, tapered boxes, cylinders, wedges), each written as its
own faces. Many leave a face off: a box made to lie on the floor has no underside (model -y; once fitted into the art
it can be any side, the axe's is its top). So a ray from below a handguard would go straight in and find the top, and
anything that tells inside from outside by counting crossings is wrong. Each part is rebuilt here as a solid instead:
the faces are grouped into parts (corners that touch), and a part is the intersection of its faces' planes (outward)
and its bounding box's six planes. The missing face of a primitive is always square to the model's axes, so the box's
plane in its place puts it back exactly. A part that isn't convex (two primitives sharing a corner, say) is kept as
its bounding box's solid only where the planes would cut away its own corners.

Input: a grip_review.json entry (anim_scripts/grip_review.py): 'tris' (x, y the art square -0.5..0.5, y up; z out
of the art's face), 'cols' (each face's r, g, b). Everything here stays in those units; model_detect.py scales.
"""
import numpy as np


def soup_of(entry):
    t = np.asarray(entry.get('tris') or [], float).reshape(-1, 3, 3)
    c = np.asarray(entry.get('cols') or [], float).reshape(-1, 3)
    if len(c) != len(t):
        c = np.full((len(t), 3), 128.0)
    return t, c


def groups(T, eps=2e-4):
    """Faces joined by shared corners (within eps), as lists of face indices."""
    parent = list(range(len(T)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner = {}
    for i in range(len(T)):
        for p in T[i]:
            k = tuple(int(round(v / eps)) for v in p)
            j = owner.get(k)
            if j is None:
                owner[k] = i
            else:
                a, b = root(i), root(j)
                if a != b:
                    parent[a] = b
    out = {}
    for i in range(len(T)):
        out.setdefault(root(i), []).append(i)
    return list(out.values())


class Part:
    """One convex part: planes (n, d) with n.p + d <= 0 inside, its box, colour (area-weighted) and faces."""

    def __init__(self, T, C, idx):
        tri = T[idx]
        P = tri.reshape(-1, 3)
        self.faces = idx
        self.pts = P
        self.lo, self.hi = P.min(0), P.max(0)
        cen = P.mean(0)
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        area = np.linalg.norm(n, axis=1)
        ok = area > 1e-10
        n = n[ok] / area[ok][:, None]
        d = -(n * tri[ok, 0]).sum(1)
        s = np.where(n @ cen + d > 0, -1.0, 1.0)   # outward: the middle is inside
        n, d = n * s[:, None], d * s
        box_n = np.vstack([np.eye(3), -np.eye(3)])
        box_d = np.concatenate([-self.hi, self.lo])
        n, d = np.vstack([n, box_n]), np.concatenate([d, box_d])
        # one plane each (faces of a quad repeat theirs)
        keep, seen = [], set()
        for k in range(len(n)):
            key = tuple(np.round(n[k], 3)) + (round(float(d[k]), 4),)
            if key not in seen:
                seen.add(key)
                keep.append(k)
        self.n, self.d = n[keep], d[keep]
        self.convex = bool((P @ self.n.T + self.d).max() < 1e-3)
        if not self.convex:
            self.n, self.d = box_n, box_d
        w = area / max(area.sum(), 1e-12)
        self.col = (C[idx] * w[:, None]).sum(0) if len(idx) else np.array([128.0] * 3)
        self.area = float(area.sum()) * 0.5

    def z_span(self, x, y):
        """Where a ray along z at (x, y) (arrays) is inside: (z0, z1), z0 > z1 where it misses."""
        x = np.asarray(x, float)[..., None]
        y = np.asarray(y, float)[..., None]
        nx, ny, nz, d = self.n[:, 0], self.n[:, 1], self.n[:, 2], self.d
        rhs = -(nx * x + ny * y + d)          # nz * z <= rhs
        big = 1e9
        with np.errstate(divide='ignore', invalid='ignore'):
            lim = rhs / nz
        up = np.where(nz > 1e-9, lim, big).min(-1)
        down = np.where(nz < -1e-9, lim, -big).max(-1)
        flat = np.where(np.abs(nz) <= 1e-9, rhs < -1e-9, False).any(-1)
        z0 = np.where(flat, big, down)
        z1 = np.where(flat, -big, up)
        return z0, z1

    def line_span(self, P, f):
        """Where the line P + mu f (P, f 3-vectors) is inside: (mu0, mu1), mu0 > mu1 where it misses."""
        a = self.n @ np.asarray(f, float)
        b = -(self.n @ np.asarray(P, float) + self.d)
        lo, hi = -1e9, 1e9
        for ak, bk in zip(a, b):
            if ak > 1e-12:
                hi = min(hi, bk / ak)
            elif ak < -1e-12:
                lo = max(lo, bk / ak)
            elif bk < -1e-9:
                return 1e9, -1e9
        return lo, hi

    def contains(self, p):
        p = np.asarray(p, float)
        return (p @ self.n.T + self.d).max(-1) <= 1e-6


def planar(T, idx, eps=1e-4):
    """All the faces in one plane: a sheet with no inside (IsoRim's outline shell is made of these, each face of each
    box pushed out on its own; so are flat decals)."""
    tri = T[idx]
    n = np.cross(tri[0, 1] - tri[0, 0], tri[0, 2] - tri[0, 0])
    n = n / (np.linalg.norm(n) + 1e-12)
    return bool(np.abs((tri.reshape(-1, 3) - tri[0, 0]) @ n).max() < eps)


def parts_of(entry):
    """The model's solid parts (sheets left out)."""
    T, C = soup_of(entry)
    if len(T) == 0:
        return []
    return [Part(T, C, np.array(g)) for g in groups(T) if not planar(T, g)]


def raster(parts, n=128):
    """The parts seen along z over the art square, n x n, row j = v up: (z0, z1) the nearest and furthest of all parts
    over each pixel (z0 > z1 where none), and which part is frontmost (-1 none). Pixel centres at (i + 0.5) / n."""
    c = (np.arange(n) + 0.5) / n - 0.5
    X, Y = np.meshgrid(c, c)
    lo = np.full((n, n), 1e9)
    hi = np.full((n, n), -1e9)
    top = np.full((n, n), -1)
    for k, p in enumerate(parts):
        z0, z1 = p.z_span(X, Y)
        hit = z0 <= z1
        lo = np.where(hit, np.minimum(lo, z0), lo)
        front = hit & (z1 > hi)
        top = np.where(front, k, top)
        hi = np.where(hit, np.maximum(hi, z1), hi)
    return lo, hi, top


def surface_along(parts, P, f, slack=1e-6):
    """The model's surface met coming along the line P + mu f from the -f side, near P: the mu where the run of solid
    the line is in at P begins (the parts' spans joined where they touch); for P outside the model, the nearest run's
    start (the nearest along either way). None where the line misses the model. P, f in the parts' own space (the art's
    square and the slab's z); mu in f's units."""
    spans = sorted((a, b) for a, b in (p.line_span(P, f) for p in parts) if a <= b)
    if not spans:
        return None
    runs = []
    for a, b in spans:
        if runs and a <= runs[-1][1] + slack:
            runs[-1][1] = max(runs[-1][1], b)
        else:
            runs.append([a, b])
    for a, b in runs:
        if a - slack <= 0.0 <= b + slack:
            return a
    return min(runs, key=lambda r: min(abs(r[0]), abs(r[1])))[0]
