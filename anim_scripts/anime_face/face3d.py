"""A generated 3D anime face, built like the studied avatars (kitsu most of all) on one of our
heads with an eye hole cut each side (cut_eye_holes.py): per eye a lid ring from the head's
hole to the pawn's own opening, a white cup behind it (lopsided, open toward the outer corner),
an iris disc in a per-pawn iris texture, two highlight discs, the upper lash as a ribbon standing
off the skin with its flick and points, a lower lash, the double-lid crease; brows and the mouth
as ribbons laid on the skin. dev_notes/anime_faces.md, "3D faces".

Shapes come from face_art.py's numbers (the same ones fa_params.py measures from FA's covers),
so a pawn's face is those numbers. Expressions (blink, happy, angry...) here rebuild the
geometry; in the game they would be bones (lids, irises, brows, mouth), as a mesh's vertices
can't be changed every frame cheaply (dev_notes/skinning.md).

Units: IPD (the distance between the iris centres) unless said; positions in the head's space.
"""
import json
import numpy as np
from types import SimpleNamespace
import face_art as fa
import holes as hl
import study

INV = "../../previews/anime_faces_2026-12-12/inv/"

# How the eyes sit, for IsoRim's camera from above (the avatars turn the iris 13 out, 8 down;
# here it is tipped up toward the camera instead).
EYE_OUT = 12.0      # degrees the eye's plane turns outward
EYE_UP = 16.0       # degrees it tips up (before the fit)
FIT_KEEP = 0.3      # after fitting the plane to the skin round the opening, this share of the designed turn kept
EYE_UP_EXTRA = 6.0  # and then tipped this much more up, toward the camera
LID_BULGE = 0.025   # the opening's rim stands this far out of the head's surface (a lid's thickness)
CUP_DEPTH = 0.20    # the white's bowl, at its deepest (inner and upper side)
CUP_OPEN = 0.55     # on the outer side the bowl is only this share as deep (open toward the corner)
IRIS_BACK = 0.035   # the iris disc behind the opening's plane
LASH_OFF = 0.012    # the lash ribbon's foot off the skin
LASH_LEAN = 0.035   # its top edge leans out this much more (a visor of lashes)
ON_SKIN = 0.008     # brows, mouth, crease off the skin


# ---------------------------------------------------------------------------------------------
# Geometry helpers

def raycast(co, tri, origins, dirs):
    """First hit of each ray (origins, dirs: N x 3) on the triangles: positions (nan if none)."""
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    e1, e2 = b - a, c - a
    out = np.full(origins.shape, np.nan, np.float64)
    best = np.full(len(origins), np.inf)
    for s in range(0, len(origins), 64):
        O = origins[s:s + 64, None, :]; D = dirs[s:s + 64, None, :]
        p = np.cross(D, e2[None])
        det = (e1[None] * p).sum(-1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
        tv = O - a[None]
        u = (tv * p).sum(-1) * inv
        q = np.cross(tv, e1[None])
        v = (D * q).sum(-1) * inv
        t = (e2[None] * q).sum(-1) * inv
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0)
        t = np.where(hit, t, np.inf)
        j = t.argmin(1); tt = t[np.arange(len(j)), j]
        m = np.isfinite(tt)
        idx = np.arange(s, s + len(j))[m]
        out[idx] = origins[idx] + dirs[idx] * tt[m, None]
        best[idx] = tt[m]
    return out


class Builder:
    """Collects pieces: vertices, triangles, a material each (an index into the atlas) and UVs."""
    def __init__(self):
        self.co, self.tri, self.uv, self.mat, self.tag = [], [], [], [], []
        self.n = 0

    def add(self, verts, tris, uvs, tag):
        """verts: V x 3; tris: T x 3 indices into verts; uvs: V x 2 (per vertex)."""
        verts = np.asarray(verts, np.float64); tris = np.asarray(tris, np.int64)
        self.co.append(verts)
        self.tri.append(tris + self.n)
        self.uv.append(np.asarray(uvs, np.float64)[tris])
        self.tag += [tag] * len(tris)
        self.n += len(verts)

    def mesh(self, atlas_key):
        co = np.concatenate(self.co); tri = np.concatenate(self.tri); uv = np.concatenate(self.uv)
        tag = np.array(self.tag)
        return SimpleNamespace(co=co, tri=tri, uv=uv, mat=np.zeros(len(tri), int), tex=[atlas_key], tag=tag,
                               lit=np.isin(tag, ["head", "lid"]))


def strip(n, closed=False):
    """Triangles joining two rows of n vertices (row A 0..n-1, row B n..2n-1)."""
    out = []
    m = n if closed else n - 1
    for i in range(m):
        j = (i + 1) % n
        out += [(i, j, n + i), (j, n + j, n + i)]
    return out


def zip_loops(A, B, angA, angB):
    """Triangles joining two closed loops of different counts, both in rising angle: walk both,
    always advancing the one whose next point comes sooner in angle."""
    nA, nB = len(A), len(B)
    ia = int(np.argmin(angA)); ib = int(np.argmin(angB))
    tris = []
    da = db = 0
    unwrap = lambda ang, i0, k: ang[(i0 + k) % len(ang)] + 2 * np.pi * ((i0 + k) // len(ang)) - (2 * np.pi if ang[(i0 + k) % len(ang)] < ang[i0] - 1e-9 else 0)
    while da < nA or db < nB:
        a0, a1 = A[(ia + da) % nA], A[(ia + da + 1) % nA]
        b0, b1 = B[(ib + db) % nB], B[(ib + db + 1) % nB]
        na = unwrap(angA, ia, da + 1) if da < nA else np.inf
        nb = unwrap(angB, ib, db + 1) if db < nB else np.inf
        if na <= nb:
            tris.append((a0, a1, b0)); da += 1
        else:
            tris.append((a0, b1, b0)); db += 1
    return tris


# ---------------------------------------------------------------------------------------------
# The atlas: one small texture per pawn

ATLAS = 512
CELLS = ["skin", "lash", "brow", "mouth", "mouth_in", "tongue", "white", "crease", "nose", "teeth"]


def cell_uv(name):
    i = CELLS.index(name)
    x = (i % 8) * 64 + 32; y = 256 + (i // 8) * 64 + 32
    return np.array([x / ATLAS, 1 - y / ATLAS])


def iris_uv(xn, yn):
    """Iris texture place for iris coordinates (-1..1 each way, y up)."""
    return np.stack([(128 + xn * 124) / ATLAS, 1 - (128 - yn * 124) / ATLAS], -1)


def white_uv(depth01):
    """The white's gradient: depth01 0 under the upper lid, 1 well down."""
    return np.stack([np.full_like(depth01, 384 / ATLAS), 1 - (8 + np.clip(depth01, 0, 1) * 240) / ATLAS], -1)


def atlas(p):
    img = np.zeros((ATLAS, ATLAS, 4), np.float32); img[..., 3] = 1
    # the iris: face_art's recipe, without the lids (the geometry clips it)
    g = (np.arange(256) + 0.5) / 256
    X, Y = np.meshgrid(g * 2 - 1, 1 - g * 2)
    X, Y = X * 128 / 124, Y * 128 / 124
    r = np.sqrt(X ** 2 + Y ** 2)
    base = np.asarray(p["iris_rgb"])
    dark = np.asarray(fa.shade(tuple(base), 0.35)); light = np.asarray(fa.shade(tuple(base), 1.55))
    glowc = np.asarray(fa.shade(tuple(base), 1.9)); rim = np.asarray(fa.shade(tuple(base), 0.22))
    col = fa.mix(dark, base, fa.ss(0.55, -0.25, Y)[..., None])
    col = fa.mix(col, light, fa.ss(-0.15, -0.85, Y)[..., None] * 0.85)
    cres = fa.ss(0.40, 0.55, r) * fa.ss(0.92, 0.78, r) * fa.ss(-0.15, -0.55, Y) * p["glow"]
    col = fa.mix(col, glowc, cres[..., None] * 0.9)
    col = fa.mix(col, dark, (fa.ss(0.05, 0.0, np.abs(r - 0.62)) * 0.25)[..., None])
    col = fa.mix(col, rim, fa.ss(0.84, 0.95, r)[..., None])
    pr = np.sqrt((X / p["pupil_w"]) ** 2 + ((Y - 0.05) / p["pupil_h"]) ** 2)
    col = fa.mix(col, rim * 0.6, fa.cover(pr - 1, 0.02)[..., None] * 0.92)
    img[:256, :256, :3] = col
    # the white's gradient (top: the lid's shadow)
    d = np.linspace(0, 1, 256)[:, None]
    sc = fa.mix((0.70, 0.74, 0.86), (1.0, 1.0, 1.0), fa.ss(0.0, 0.45, d)[..., None])
    sc = fa.mix(np.ones(3), sc, p["sclera_shadow"])
    img[:256, 256:, :3] = np.broadcast_to(sc, (256, 256, 3))
    solid = {"skin": p["skin_rgb"], "lash": p["lash_rgb"], "brow": p["brow_rgb"], "mouth": p["mouth_rgb"],
             "mouth_in": (0.55, 0.17, 0.19), "tongue": (0.88, 0.45, 0.45), "white": (1, 1, 1),
             "crease": tuple(fa.mix(p["skin_rgb"], p["lash_rgb"], 0.45)), "nose": fa.shade(tuple(p["skin_rgb"]), 0.78), "teeth": (0.97, 0.97, 0.97)}
    for i, name in enumerate(CELLS):
        x = (i % 8) * 64; y = 256 + (i // 8) * 64
        img[y:y + 64, x:x + 64, :3] = solid[name]
    return img


# ---------------------------------------------------------------------------------------------
# The head and its frame

def load_head(which="rig"):
    """The holed head (cut_eye_holes.py) and the whole one to lay things on."""
    d = np.load(INV + f"holed_{which}.npz")
    meta = json.loads(bytes(d["meta"]))
    import ours
    whole = ours.load("Head" if which == "rig" else "HeadFull_reshaped")
    return SimpleNamespace(co=d["co"].astype(np.float64), tri=d["tri"], frame=meta["frame"], hole=meta["hole"],
                           whole_co=whole.co.astype(np.float64), whole_tri=whole.tri)


class EyeFrame:
    def __init__(self, head, side, out_deg=EYE_OUT, up_deg=EYE_UP):
        F = head.frame; self.ipd = F["ipd"]; self.side = side
        o, u = np.radians(out_deg), np.radians(up_deg)
        f = np.array([side * np.sin(o), -np.cos(o), 0.0])
        f = f * np.cos(u) + np.array([0, 0, 1.0]) * np.sin(u); f /= np.linalg.norm(f)
        ex = np.array([side, 0, 0.0]); ex -= f * (f @ ex); ex /= np.linalg.norm(ex)
        ey = np.cross(f, ex); ey *= np.sign(ey[2])
        start = np.array([[side * self.ipd / 2, head.whole_co[:, 1].min() - self.ipd, F["eye_z"]]])
        self.C = raycast(head.whole_co, head.whole_tri, start, np.array([[0, 1.0, 0]]))[0]
        self.head = head
        self.f, self.ex, self.ey = f, ex, ey
        # fit the plane to the skin round the opening, so the rim lies about on the skin all round
        # (the avatars' eye follows the face there); keep FIT_KEEP of the designed turn
        a = np.linspace(0, 2 * np.pi, 24, endpoint=False)
        ring = self.on_skin(0.30 * np.cos(a), 0.22 * np.sin(a))
        ctr = ring.mean(0)
        nfit = np.linalg.svd(ring - ctr)[2][2]
        if nfit @ f < 0: nfit = -nfit
        f2 = nfit * (1 - FIT_KEEP) + f * FIT_KEEP
        u2 = np.radians(EYE_UP_EXTRA)
        f2 = f2 / np.linalg.norm(f2)
        f2 = f2 * np.cos(u2) + np.array([0, 0, 1.0]) * np.sin(u2); f2 /= np.linalg.norm(f2)
        self.fit_deg = (float(np.degrees(np.arctan2(nfit[0] * side, -nfit[1]))), float(np.degrees(np.arcsin(nfit[2]))))
        f = f2
        ex = np.array([side, 0, 0.0]); ex -= f * (f @ ex); ex /= np.linalg.norm(ex)
        ey = np.cross(f, ex); ey *= np.sign(ey[2])
        # the plane through the ring's middle, moved to the eye's own place across it
        self.C = ctr + (self.C - ctr) - f * ((self.C - ctr) @ f)
        self.f, self.ex, self.ey = f, ex, ey   # f: out of the face; ex: toward the outer corner; ey: up

    def plane(self, x, y, out=0.0):
        """Eye-frame places (IPD) on the eye's plane through C, `out` IPD along f."""
        x, y = np.asarray(x, float), np.asarray(y, float)
        return self.C + self.ipd * (x[..., None] * self.ex + y[..., None] * self.ey + out * self.f)

    def on_skin(self, x, y, off=0.0):
        """Eye-frame places laid on the head's surface along f, then `off` IPD out."""
        P = self.plane(x, y, 2.0).reshape(-1, 3)
        H = raycast(self.head.whole_co, self.head.whole_tri, P, np.broadcast_to(-self.f, P.shape).copy())
        bad = np.isnan(H[:, 0])
        H[bad] = self.plane(np.asarray(x).reshape(-1)[bad], np.asarray(y).reshape(-1)[bad])
        return (H + self.f * off * self.ipd).reshape(np.shape(x) + (3,))

    def proud(self, x, y, off=0.0):
        """The eye's plane, or the skin where the skin stands in front of it: the avatars' eye is
        a flat unit sunk into the head on the inner side and standing proud of it on the outer."""
        A = self.plane(x, y, off); Bs = self.on_skin(x, y, off)
        fa_ = (A - self.C) @ self.f; fb = (Bs - self.C) @ self.f
        return np.where((fb > fa_)[..., None], Bs, A)

    def to2d(self, P):
        d = P - self.C
        return np.stack([d @ self.ex, d @ self.ey], -1) / self.ipd


# ---------------------------------------------------------------------------------------------
# The pieces

N_LID = 9   # points along each lid curve (the opening loop has 2 * N_LID - 2)


def opening(p, tilt_deg):
    """The opening loop in the eye frame (x outward, y up), counter-clockwise from the outer
    corner along the upper lid: (2 N_LID - 2) x 2, and the lid functions."""
    x0, x1, up, lo = fa.eye_shape(p)
    a = np.radians(tilt_deg)
    R = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    tu = np.linspace(1, 0, N_LID); tl = np.linspace(0, 1, N_LID)[1:-1]
    xu = x0 + (x1 - x0) * tu; xl = x0 + (x1 - x0) * tl
    pts = np.concatenate([np.stack([xu, up(tu)], -1), np.stack([xl, lo(tl)], -1)])
    return pts @ R.T, (x0, x1, up, lo, R)


def build_eye(B, E, p):
    side = E.side
    tilt = p["tilt"] * (1 - 0.5 * p["happy_eyes"])
    loop2, (x0, x1, up, lo, R) = opening(p, tilt)
    n = len(loop2)
    shut = p["blink"] > 0.92 or p["happy_eyes"] > 0.85
    # the opening's rim on the skin, standing out a lid's thickness
    rim3 = E.plane(loop2[:, 0], loop2[:, 1], LID_BULGE)   # flat, in the eye's plane
    # closing, the lids come out onto the skin (a shut eye sunk in its plane shows as a dent)
    close = max(p["blink"], p["happy_eyes"])
    if close > 0:
        rim3 = rim3 * (1 - close) + E.proud(loop2[:, 0], loop2[:, 1], LID_BULGE) * close
    # the head's hole rim, in rising angle
    loops = [lp for lp in hl.loops(E.head.tri)]
    hole = min(loops, key=lambda lp: np.linalg.norm(E.head.co[lp].mean(0) - E.C))
    H3 = E.head.co[hole]
    H2 = E.to2d(H3)
    angH = np.arctan2(H2[:, 1], H2[:, 0]) % (2 * np.pi)
    o = np.argsort(angH); H3, H2, angH = H3[o], H2[o], angH[o]
    # a middle ring halfway to the hole, on the skin (a little of the bulge kept)
    angO = np.arctan2(loop2[:, 1], loop2[:, 0]) % (2 * np.pi)
    def hole_at(a):
        aa = np.concatenate([angH - 2 * np.pi, angH, angH + 2 * np.pi]); pp = np.concatenate([H2, H2, H2])
        return np.stack([np.interp(a, aa, pp[:, 0]), np.interp(a, aa, pp[:, 1])], -1)
    mid2 = 0.5 * loop2 + 0.5 * hole_at(angO)
    def hole3_at(a):
        aa = np.concatenate([angH - 2 * np.pi, angH, angH + 2 * np.pi]); pp = np.concatenate([H3, H3, H3])
        return np.stack([np.interp(a, aa, pp[:, k]) for k in range(3)], -1)
    # halfway from the flat rim to the head's hole, eased half toward the skin there
    # (a bevel: eased toward the skin it would stand in front of the rim on the outer side and
    # fold over the opening)
    mid3 = 0.5 * (rim3 + hole3_at(angO))
    sk = E.on_skin(mid2[:, 0], mid2[:, 1], 0.0)
    rimd = (rim3 - E.C) @ E.f; skd = (sk - E.C) @ E.f
    mid3 = np.where((skd < rimd)[:, None], 0.5 * mid3 + 0.5 * sk, mid3)   # only where the skin lies behind the rim
    skin_uv = np.broadcast_to(cell_uv("skin"), (1, 2))
    # lid ring: opening -> middle (quads), middle -> hole (zip)
    V = np.concatenate([rim3, mid3]); B.add(V, strip(n, True), np.repeat(skin_uv, len(V), 0), "lid")
    V = np.concatenate([mid3, H3]); angM = np.arctan2(mid2[:, 1], mid2[:, 0]) % (2 * np.pi)
    om = np.argsort(angM)  # the middle ring in rising angle from its own start
    T = zip_loops(list(om), list(n + np.arange(len(H3))), angM[om], angH)
    B.add(V, T, np.repeat(skin_uv, len(V), 0), "lid")
    if not shut:
        # the white: rings shrinking into a lopsided bowl
        top_y = np.interp(loop2[:, 0], np.sort(loop2[: N_LID, 0]), loop2[: N_LID, 1][np.argsort(loop2[: N_LID, 0])])
        ctr2 = loop2.mean(0)
        rings = [rim3]; uvs = []
        hgt = max(loop2[:, 1].max() - loop2[:, 1].min(), 1e-3)
        def wuv(pts2):
            return white_uv((loop2[:, 1].max() - pts2[:, 1]) / hgt * 2.2)
        uvs.append(wuv(loop2))
        for k, (s, d) in enumerate(((0.72, 0.55), (0.38, 0.88))):
            q2 = ctr2 + (loop2 - ctr2) * s
            lop = 1 - (1 - CUP_OPEN) * np.clip(q2[:, 0] / max(x1, 1e-3), 0, 1)
            P = E.plane(q2[:, 0], q2[:, 1]) - E.f[None] * (CUP_DEPTH * d * lop)[:, None] * E.ipd
            P = P + E.f[None] * LID_BULGE * 0.3 * E.ipd
            rings.append(P); uvs.append(wuv(q2))
        lopc = 1 - (1 - CUP_OPEN) * np.clip(ctr2[0] / max(x1, 1e-3), 0, 1)
        cP = E.plane(ctr2[0], ctr2[1]) - E.f * CUP_DEPTH * lopc * E.ipd
        V = np.concatenate(rings + [cP[None]]); U = np.concatenate(uvs + [wuv(ctr2[None])])
        T = []
        for k in range(2):
            T += [(a + k * n, b + k * n, c + k * n) for a, b, c in strip(n, True)]
        c = 3 * n
        T += [(2 * n + i, 2 * n + (i + 1) % n, c) for i in range(n)]
        T = [(a, c_, b) for a, b, c_ in T]  # face inward-out: the bowl seen from the front
        B.add(V, T, U, "white")
        # the iris: an upright ellipse disc, a little behind the opening's plane
        rw = p["iris_w"] / 2 * (1 - 0.18 * p["surprise"]); rh = p["iris_h"] / 2 * (1 - 0.18 * p["surprise"])
        cy = (up(0.5) + lo(0.5)) / 2 + p["iris_up"] + p["gaze_v"] * rh * 0.5
        cx = (x0 + x1) / 2 + p["gaze_u"] * side * rw * 0.8
        seg = 16
        ang = np.linspace(0, 2 * np.pi, seg, endpoint=False)
        rr = [0.5, 1.0]
        xs = [np.zeros(1)] + [r * np.cos(ang) for r in rr]; ys = [np.zeros(1)] + [r * np.sin(ang) for r in rr]
        xn = np.concatenate(xs); yn = np.concatenate(ys)
        # outward in the eye frame is the texture's mirror for the left eye: keep the art upright
        P = E.plane(cx + xn * rw, cy + yn * rh, LID_BULGE * 0.3 - IRIS_BACK)
        T = [(0, 1 + i, 1 + (i + 1) % seg) for i in range(seg)] + [(1 + a, 1 + b, 1 + c) for a, b, c in strip(seg, True)]
        B.add(P, T, iris_uv(xn * side, yn), "iris")
        # highlights: discs just in front of the iris, both eyes' on the light's side of the screen
        hs = p["highlight_side"]
        for (hx, hy, hr, show) in ((hs * 0.42, 0.42, 0.33, p["highlight"]), (-hs * 0.38, -0.30, 0.12, p["sparkle"])):
            if show <= 0: continue
            k = 10; a2 = np.linspace(0, 2 * np.pi, k, endpoint=False)
            ex_ = cx + (hx * side) * rw; ey_ = cy + hy * rh
            P = np.concatenate([E.plane(ex_, ey_, LID_BULGE * 0.3 - IRIS_BACK + 0.008)[None],
                                E.plane(ex_ + hr * rw * np.cos(a2), ey_ + hr * rw * 0.8 * np.sin(a2), LID_BULGE * 0.3 - IRIS_BACK + 0.008)])
            T = [(0, 1 + i, 1 + (i + 1) % k) for i in range(k)]
            B.add(P, T, np.repeat(cell_uv("white")[None], len(P), 0), "highlight")
    # the upper lash: a ribbon along the upper lid, thickening outward, its foot off the skin and
    # its top edge leaning further out
    m = 14
    t = np.linspace(0, 1, m)
    def lid_pts(tt, yfun, extra=0.0):
        xx = x0 + (x1 - x0) * tt
        return (np.stack([xx, yfun(tt) + extra], -1)) @ R.T
    thick = p["lash_w"] * fa.mix(0.55, p["lash_outer"], fa.ss(0.15, 1.0, t))
    if shut:
        thick = p["lash_w"] * 0.9 * (0.5 + 0.5 * fa.bump(t, 0.5))
    foot = lid_pts(t, up, -0.004)
    topl = lid_pts(t, up) + np.stack([np.zeros(m), thick], -1) @ R.T
    if p["wing"] > 0 and not shut:
        ws = np.linspace(0, 1, 5)[1:]
        wx = x1 + p["wing"] * ws
        wy = up(np.ones(1))[0] + p["wing_up"] * (wx - x1)
        wt = p["lash_w"] * p["lash_outer"] * (1 - ws) ** 1.2
        foot = np.concatenate([foot, np.stack([wx, wy - wt * 0.3], -1) @ R.T])
        topl = np.concatenate([topl, np.stack([wx, wy + wt * 0.7], -1) @ R.T])
    mm = len(foot)
    lean = np.linspace(0.5, 1.0, mm)
    F3 = E.proud(foot[:, 0], foot[:, 1], LID_BULGE + LASH_OFF)
    T3 = E.proud(topl[:, 0], topl[:, 1], LID_BULGE + LASH_OFF) + E.f[None] * (LASH_LEAN * lean * E.ipd)[:, None]
    lash_uv = np.repeat(cell_uv("lash")[None], 2 * mm, 0)
    B.add(np.concatenate([F3, T3]), strip(mm), lash_uv, "lash")
    # lash points off the top edge near the outer end
    if not shut:
        for k in range(int(p["spikes"])):
            tt = 0.62 + 0.13 * k
            if tt > 1.02: break
            i = int(round(tt * (m - 1)))
            base2 = topl[max(i - 1, 0)], topl[min(i + 1, mm - 1)]
            ang_ = np.radians(35 + 18 * k + tilt)
            L = p["lash_w"] * (1.3 + 0.4 * k)
            tip2 = (base2[0] + base2[1]) / 2 + L * np.array([np.cos(ang_), np.sin(ang_)])
            P = np.concatenate([E.proud(np.array([base2[0][0], base2[1][0]]), np.array([base2[0][1], base2[1][1]]), LID_BULGE + LASH_OFF)
                                + E.f * LASH_LEAN * E.ipd,
                                E.proud(np.array([tip2[0]]), np.array([tip2[1]]), LID_BULGE + LASH_OFF) + E.f * LASH_LEAN * 1.4 * E.ipd])
            B.add(P, [(0, 1, 2)], np.repeat(cell_uv("lash")[None], 3, 0), "lash")
    # lower lash, outer part
    if p["lower_lash"] > 0.15 and not shut:
        t = np.linspace(0.4, 0.98, 8)
        a_ = lid_pts(t, lo, 0.002); b_ = lid_pts(t, lo, -p["lash_w"] * 0.35 * p["lower_lash"] - 0.004)
        P = np.concatenate([E.proud(a_[:, 0], a_[:, 1], LID_BULGE + ON_SKIN), E.proud(b_[:, 0], b_[:, 1], LID_BULGE + ON_SKIN)])
        B.add(P, strip(8), np.repeat(cell_uv("lash")[None], 16, 0), "lash")
    # crease
    if p["crease"] > 0.2 and p["blink"] < 0.6 and p["happy_eyes"] < 0.5:
        t = np.linspace(0.25, 0.9, 8)
        yc = p["open_h"] * 0.12 + p["lash_w"] * 1.2
        a_ = lid_pts(t, up, yc); b_ = lid_pts(t, up, yc + p["lash_w"] * 0.3)
        P = np.concatenate([E.proud(a_[:, 0], a_[:, 1], LID_BULGE * 0.5 + ON_SKIN), E.proud(b_[:, 0], b_[:, 1], LID_BULGE * 0.5 + ON_SKIN)])
        B.add(P, strip(8), np.repeat(cell_uv("crease")[None], 16, 0), "crease")


def build_brow(B, E, p):
    tilt = p["brow_tilt"] + 18 * p["angry"] - 24 * p["sad"]
    lift = p["brow_v"] + 0.10 * p["surprise"] - 0.04 * p["angry"] + 0.03 * p["sad"]
    a = np.radians(tilt)
    t = np.linspace(0, 1, 10)
    bx = -p["brow_len"] / 2 + p["brow_len"] * t
    yc = p["brow_arch"] * (1 - (2 * t - 1) ** 2) * (1 - 0.6 * p["angry"]) + p["sad"] * 0.05 * (1 - t) ** 2
    w = p["brow_w"] * fa.mix(1.0, 0.35, fa.ss(0.2, 1.0, t))
    def place(dy):
        x_ = bx - 0.03; y_ = yc + dy
        # brows are laid out in the face frame (the eye's middle as origin), like face_art
        xr = x_ * np.cos(a) - y_ * np.sin(a); yr = x_ * np.sin(a) + y_ * np.cos(a) + lift
        return xr, yr
    xa, ya = place(-w / 2); xb, yb = place(w / 2)
    # in the face frame, then on the skin along the face's forward direction
    P = np.concatenate([face_on_skin(E.head, E.side * (0.5 + xa), ya, ON_SKIN, 10.0), face_on_skin(E.head, E.side * (0.5 + xb), yb, ON_SKIN, 10.0)])
    B.add(P, strip(10), np.repeat(cell_uv("brow")[None], 20, 0), "brow")


def face_on_skin(head, u, v, off=0.0, tip_deg=None):
    """Face-frame places (u to the viewer's right, v up, IPD from the eyes' middle) laid on the
    head along a direction tipped tip_deg up from straight ahead (toward IsoRim's camera)."""
    F = head.frame; ipd = F["ipd"]
    t = np.radians(MOUTH_TIP if tip_deg is None else tip_deg)
    d = np.array([0, np.cos(t), -np.sin(t)])  # into the head, from in front and above
    u, v = np.asarray(u, float), np.asarray(v, float)
    O = np.stack([u * ipd, np.full_like(u, head.whole_co[:, 1].min() - 2 * ipd), F["eye_z"] + v * ipd], -1)
    O = O - d * 0.0
    # start each ray well out along -d, aimed at its place on the frame's plane
    plane_y = head.whole_co[:, 1].min()
    P0 = np.stack([u * ipd, np.full_like(u, plane_y), F["eye_z"] + v * ipd], -1) - d * 3 * ipd
    H = raycast(head.whole_co, head.whole_tri, P0.reshape(-1, 3), np.broadcast_to(d, (P0.size // 3, 3)).copy())
    H = H.reshape(P0.shape)
    bad = np.isnan(H[..., 0])
    if bad.any():  # missed (past the chin's edge): straight on from the front instead
        H[bad] = face_on_skin(head, u[bad], v[bad], 0.0, 0.0) if t != 0 else P0[bad]
    # out along the surface's rough normal (from the head's middle)
    c = (head.whole_co.min(0) + head.whole_co.max(0)) / 2
    nrm = H - c; nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    return H + nrm * off * ipd


def build_mouth(B, head, p):
    mw = p["mouth_w"] * (1 + 0.25 * p["smile"]) * (1 - 0.2 * p["surprise"])
    n = 12
    mx = np.linspace(-1, 1, n)
    curve = -p["smile"] * 0.05 * (1 - mx ** 2) + p["angry"] * 0.03 * (1 - mx ** 2) + p["sad"] * 0.035 * (1 - mx ** 2)
    u = mx * mw / 2; v = p["mouth_v"] + curve
    opn = p["mouth_open"]
    if p["surprise"] > 0.3:
        k = 14; a = np.linspace(0, 2 * np.pi, k, endpoint=False)
        rx, ry = 0.05 + 0.02 * p["surprise"], 0.06 * p["surprise"]
        P = np.concatenate([face_on_skin(head, np.array([0.0]), np.array([p["mouth_v"] - 0.01]), ON_SKIN),
                            face_on_skin(head, rx * np.cos(a), p["mouth_v"] - 0.01 + ry * np.sin(a), ON_SKIN)])
        B.add(P, [(0, 1 + (i + 1) % k, 1 + i) for i in range(k)], np.repeat(cell_uv("mouth_in")[None], len(P), 0), "mouth")
    elif opn > 0.02:
        oh = 0.09 * opn
        bot = v - oh * np.clip(1 - np.abs(mx) ** 2.2, 0, 1)
        P = np.concatenate([face_on_skin(head, u, v, ON_SKIN), face_on_skin(head, u, bot, ON_SKIN)])
        B.add(P, [(a, c, b) for a, b, c in strip(n)], np.repeat(cell_uv("mouth_in")[None], len(P), 0), "mouth")
        tw = 0.6; tu = mx * mw / 2 * tw; tb = bot * 0 + (v - oh * 0.95)
        tt = v - oh * 0.45 * np.clip(1 - mx ** 2, 0, 1)
        P = np.concatenate([face_on_skin(head, tu, np.maximum(tt, tb), ON_SKIN * 1.6), face_on_skin(head, tu, np.minimum(tb, bot * tw + v * (1 - tw)), ON_SKIN * 1.6)])
        B.add(P, [(a, c, b) for a, b, c in strip(n)], np.repeat(cell_uv("tongue")[None], len(P), 0), "mouth")
    else:
        w = 0.012 * (1 - 0.6 * mx ** 2)
        P = np.concatenate([face_on_skin(head, u, v + w / 2, ON_SKIN), face_on_skin(head, u, v - w / 2, ON_SKIN)])
        B.add(P, [(a, c, b) for a, b, c in strip(n)], np.repeat(cell_uv("mouth")[None], len(P), 0), "mouth")
    # the nose: a small dark mark
    k = 6; a = np.linspace(0, 2 * np.pi, k, endpoint=False)
    P = np.concatenate([face_on_skin(head, np.array([0.0]), np.array([p["nose_v"]]), ON_SKIN),
                        face_on_skin(head, 0.018 * np.cos(a), p["nose_v"] + 0.011 * np.sin(a), ON_SKIN)])
    B.add(P, [(0, 1 + (i + 1) % k, 1 + i) for i in range(k)], np.repeat(cell_uv("nose")[None], len(P), 0), "nose")


MOUTH_TIP = 40.0  # the mouth and nose are laid on from this far above straight ahead


CAMERA_TALL = 1.12  # openings and irises drawn this much taller for the view from above


def build(head, params, key="atlas"):
    p = fa.merged(params)
    p["open_h"] *= CAMERA_TALL; p["iris_h"] *= CAMERA_TALL
    B = Builder()
    skin_uv = np.repeat(cell_uv("skin")[None], len(head.co), 0)
    B.add(head.co, head.tri, skin_uv, "head")
    for side in (-1, 1):
        E = EyeFrame(head, side)
        build_eye(B, E, p)
        build_brow(B, E, p)
    build_mouth(B, head, p)
    m = B.mesh(key)
    study._texcache[key] = atlas(p)
    return m


def counts(m):
    tags, n = np.unique(m.tag, return_counts=True)
    return dict(zip(tags, n.tolist()))


# ---------------------------------------------------------------------------------------------
# A head shape key: the anime face. Our chibi head's face curves under the cranium (the eyes'
# skin faces about 20 degrees down); the avatars' faces are a near-vertical mask under the
# forehead. This brings the band from the brows down forward so the eyes' skin faces ahead.

FACE_SLOPE = 0.36   # how far back our face slopes per IPD down at the eyes (tan 20 degrees)

def anime_shape(co, frame, amount=1.0, centre=None):
    co = np.array(co, np.float64)
    ipd = frame["ipd"]; ez = frame["eye_z"]
    if centre is None:
        centre = np.array([0.0, 0.0, ez])
    zz = (co[:, 2] - ez) / ipd
    # forward push in IPD: none above the brows, growing down to just under the eyes, then held
    top, low = 0.6, -0.25
    s = np.clip((top - zz) / (top - low), 0, 1)
    push = FACE_SLOPE * (top - low) * (s * s * (3 - 2 * s)) * amount
    d = co - centre; d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-12
    front = np.clip((-d[:, 1] - 0.15) / 0.55, 0, 1)
    front = front * front * (3 - 2 * front)
    co[:, 1] -= push * front * ipd
    return co


def shaped(head, amount):
    """A copy of a load_head() head with the anime face key at `amount`."""
    c = np.array([0.0, (head.whole_co[:, 1].min() + head.whole_co[:, 1].max()) / 2, head.frame["eye_z"]])
    return SimpleNamespace(co=anime_shape(head.co, head.frame, amount, c), tri=head.tri, frame=head.frame, hole=head.hole,
                           whole_co=anime_shape(head.whole_co, head.frame, amount, c), whole_tri=head.whole_tri)
