"""A from-scratch anime head generator (Blender), aiming at the look of the studied avatars rather
than at anything in the mod now (dev_notes/anime_faces.md, "Anime heads from scratch").

The head is lofted from design curves, as an artist blocks one out: for each height a
cross-section whose front is flattened (the face plane) and whose back is round (the cranium),
its half width, front and back depth read off curves through a few control points (the front
outline, the side profile). A nose, cheeks and a shallow socket are added as bumps. The eye
openings are cut as holes; a white cup is extruded from each rim (kitsu's build); in it an
iris disc turned out and down as the avatars' are, highlight discs, a modelled lash ribbon with
points, a lower lash and brows. Shaded as toon (two tones) with inverted-hull outlines.

Units: IPD (the distance between the iris centres) = 1; origin the eyes' middle; z up; the
face looks down -Y.

Run: blender -b --factory-startup -P gen_head.py -- <out folder> [json params] [views]
"""
import bpy, bmesh, sys, os, json, math
import numpy as np
from mathutils import Vector, Matrix

# ---------------------------------------------------------------------------------------------
# Parameters (the avatars' medians where they have one)

P = dict(
    # head shape (measured curves, curves.json, scaled)
    crown=1.72,          # top of the head over the eye line
    chin=-1.0,           # chin under it
    width=1.0,           # the measured half widths times this
    jaw_full=0.0,
    chin_round=0.22,     # the chin's last stretch closes round over this height        # + a fuller, rounder jaw; - a narrower, pointier one
    depth=1.0,           # front to back times this
    face_front=-0.92,    # the face plane's depth at the eyes
    flat=1.0,            # the measured curve across the face times this (more: flatter face)
    side_depth=0.48,     # the widest place of each slice this far behind the face
    nose=0.12,           # the nose's height off the face (the avatars' tip: 0.15-0.18 out of the profile)
    nose_z=-0.30,
    cheek_puff=0.03,
    socket=0.04,         # the shallow dip round each eye
    lips=0.03,           # the mouth's groove depth (and its lips)
    # eyes
    eye_x=0.5, eye_z=0.0,
    open_w=0.62, open_h=0.40,   # the opening (bigger than FA's: these are the avatars')
    tilt=3.0,            # degrees, outer corner up
    upper_peak=0.45, lower_peak=0.55, lower_share=0.38,
    upper_full=0.80, lower_full=0.85,   # the lids' curves as sin^this: under 1 fuller (the sources' rounder openings)
    eye_out=13.0, eye_down=4.0,  # the eye's plane, as the avatars'
    iris_w=0.38, iris_h=0.48, iris_up=0.0,
    iris_back=0.08,      # the iris behind the rim's mean depth (tucked under the lids)
    cup=0.38,            # the white bowl's depth below the rim (the avatars': 0.35-0.45)
    patch=(0.36, 0.40, 0.36, 0.30),   # the eye patch's reach round the opening's middle: inner, outer, up, down
    rim_in=0.02,         # the rim (the lid's edge) turned in toward the bowl
    lid_fold=0.03,       # the lid fold just outside the rim stands out this much (less on the lower lid)
    lash=0.07, lash_outer=2.0, wing=0.10, wing_up=0.5, points=3, lash_lean=0.06,
    lower_lash=0.5,
    point_len=0.6,       # the lash points' length (the sources' are short from the front)
    brow_z=0.46, brow_len=0.50, brow_w=0.036, brow_arch=0.06, brow_tilt=-3.0,
    mouth_z=-0.64, mouth_w=0.20, smile=0.25,
    # expression (0..1): lids as skin flaps sliding over the eye from the hole's rim
    blink=0.0, happy=0.0, half=0.0, angry=0.0, sad=0.0, surprise=0.0, gaze_x=0.0, gaze_y=0.0,
    # ears
    ear_z=-0.13, ear_h=0.62, ear_w=0.36, ear_back=0.80, ear_turn=30.0,
    # colours
    skin=(1.0, 0.86, 0.78), iris=(0.22, 0.45, 0.85), lash_col=(0.10, 0.06, 0.08),
    brow_col=(0.30, 0.18, 0.14), mouth_col=(0.65, 0.30, 0.30), blush=0.5,
    # mesh density
    rings=22, around=32,
)

# ---------------------------------------------------------------------------------------------
# Curves

def curve(pts, z):
    """A smooth curve through (z, value) control points (Catmull-Rom through monotone z), clamped."""
    pts = sorted(pts)
    zs = [p[0] for p in pts]; vs = [p[1] for p in pts]
    if z <= zs[0]: return vs[0]
    if z >= zs[-1]: return vs[-1]
    i = max(k for k in range(len(zs) - 1) if zs[k] <= z)
    t = (z - zs[i]) / (zs[i + 1] - zs[i])
    p0 = vs[max(i - 1, 0)]; p1 = vs[i]; p2 = vs[i + 1]; p3 = vs[min(i + 2, len(vs) - 1)]
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)


CURVES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "curves.json")))


def measured(key_src, z, scale=1.0):
    """A measured curve (anime_face/head_curves.py) at height z: the avatars' median over the face,
    kitsu's above it (the avatars' crowns are under their hair)."""
    zs = CURVES["z"]
    med = CURVES["median"].get(key_src); kit = CURVES["kitsu"].get(key_src)
    pts = []
    for i, zz in enumerate(zs):
        v = None
        if med is not None and med[i] is not None and zz <= 1.0: v = med[i]
        elif kit is not None and kit[i] is not None: v = kit[i]
        if v is not None: pts.append((zz, v))
    return curve(pts, z) * scale


def design(p):
    """The head's curves, measured (curves.json), scaled by the parameters: half width, the
    midline's front depth (the nose taken out: it is a bump of its own) and the back's depth."""
    top, chin = p["crown"], p["chin"]
    def half(z):
        if z >= top: return 0.0
        zz = z * (-1.0 / chin) if z < 0 else z * (1.70 / top)  # stretch the measured heights to this head's
        h = measured("half", zz) * p["width"]
        if z < 0:  # the jaw: narrower or fuller toward the chin
            h *= 1 + p["jaw_full"] * math.sin(math.pi * min(-zz, 1)) * 0.5
        zc = chin + p["chin_round"]
        if z < zc:  # the chin closes round, not in a flat cap
            h *= math.sqrt(max(0.0, 1 - ((zc - z) / (zc - chin)) ** 2))
        return max(h, 0.02 if z > chin else 0.0)
    def front(z):
        zz = z * (-1.0 / chin) if z < 0 else z * (1.70 / top)
        if -0.48 < zz < -0.12:  # no nose in the profile
            a, b = measured("front", -0.48), measured("front", -0.12)
            t = (zz + 0.48) / 0.36; v = a + (b - a) * t
        else:
            v = measured("front", zz)
        return v + p["face_front"]
    def back(z):
        zz = z * (-1.0 / chin) if z < 0 else z * (1.70 / top)
        return measured("back", zz) * p["depth"] + p["face_front"]
    # the crown: a dome (an ellipsoid) from DOME_Z up, so the top closes round rather than to a ridge
    z0 = 0.80 * top / 1.70
    h2, f2, b2 = dome(half, front, back, z0, top)
    return h2, f2, (lambda z: max(b2(z), f2(z) + 0.35))


def dome(half, front, back, z0, top):
    W, F, B = half(z0), front(z0), back(z0)
    mid, D = (F + B) / 2, (B - F) / 2
    def k(z): return math.sqrt(max(0.0, 1 - ((z - z0) / (top - z0)) ** 2))
    h2 = lambda z: half(z) if z <= z0 else W * k(z)
    f2 = lambda z: front(z) if z <= z0 else mid - D * k(z)
    b2 = lambda z: back(z) if z <= z0 else mid + D * k(z)
    return h2, f2, b2


def flat_at(p, z):
    """The face's curve across (depth grows as |x / half width| to this power), measured: flat
    over the forehead, rounder over the cheeks, between at the jaw."""
    return curve([(-1.0, 1.6), (-0.7, 1.5), (-0.4, 1.15), (0.0, 1.6), (0.3, 2.3), (2.0, 2.3)], z) * p["flat"]


def ring_point(p, hw, yf, yb, a, z):
    """A cross-section's point at angle a (0 at the front middle, +pi/2 the model's left (+x),
    pi the back). Front half: x = hw sin a, depth from the face plane by |sin a|^flat back to
    the widest place, `side_depth` behind the face (measured 0.35-0.55); back half: an ellipse."""
    yc = yf + p["side_depth"] * curve([(-1.0, 0.75), (-0.4, 0.95), (0.2, 1.15), (0.8, 1.75), (1.6, 2.1)], z)
    yc = min(yc, (yf + yb) / 2)
    if abs(a) <= math.pi / 2:
        s = math.sin(a)
        return Vector((hw * s, yf + (yc - yf) * abs(s) ** flat_at(p, z), 0))
    phi = abs(a) - math.pi / 2          # 0 at the side, pi/2 at the back
    return Vector((hw * math.cos(phi) * math.copysign(1, a), yc + (yb - yc) * math.sin(phi), 0))


def bump(x, z, cx, cz, rx, rz):
    return math.exp(-(((x - cx) / rx) ** 2 + ((z - cz) / rz) ** 2))


def row_heights(p):
    """The rings' heights, placed on the features as a modeller lays edge loops: packed toward
    the crown so it closes round, then the forehead, the brows, the eyes (the eye patches carry
    their own loops), the nose (bridge, tip, underside), the lips and mouth, the jaw and chin."""
    top, chin = p["crown"], p["chin"]
    z0 = 0.80 * top / 1.70
    nz, mz = p["nose_z"], p["mouth_z"]
    dome = [z0 + (top - z0) * math.sin(math.pi / 2 * t) for t in np.linspace(0, 1, 8)[1:-1]][::-1]
    face = [z0 - 0.2, p["brow_z"] + 0.08, p["brow_z"] - 0.04, 0.30, 0.15, 0.0, -0.15,
            nz + 0.24, nz + 0.16, nz + 0.08, nz + 0.03, nz, nz - 0.03, nz - 0.06,
            mz + 0.09, mz + 0.055, mz + 0.03, mz + 0.012, mz, mz - 0.012, mz - 0.035, mz - 0.07, mz - 0.12,
            chin + 0.18, chin + 0.10, chin + 0.05, chin + 0.015]
    zs = sorted(set(round(z, 4) for z in dome + [z0] + face if chin < z < top), reverse=True)
    out = []
    for z in zs:  # no two rings closer than 0.008
        if not out or out[-1] - z > 0.008: out.append(z)
    return out


def column_angles():
    """The columns round each ring (0 the face's middle): dense over the face, where the nose,
    mouth and eyes are, sparse over the back."""
    fr = [0, 0.05, 0.11, 0.18, 0.26, 0.35, 0.45, 0.55, 0.65, 0.75, 0.84, 0.92, 1.0]
    a = [math.asin(f) for f in fr]
    a += [math.pi / 2 + k * math.pi / 10 for k in range(1, 5)]
    full = sorted(set([round(x, 6) for x in a] + [round(-x, 6) for x in a] + [round(math.pi, 6)]))
    return [x for x in full if x > -math.pi + 1e-6]  # -pi and pi are the same column


def nose_mouth(p, x, z):
    """The nose (a wedge: the bridge rising to a pointed tip, a short steep underside) and the
    mouth (a groove, a slight upper and lower lip), as forward (negative) depth offsets."""
    nz = p["nose_z"]
    if nz <= z <= nz + 0.24: prof = (1 - (z - nz) / 0.24) ** 1.4
    elif nz - 0.055 <= z < nz: prof = 1 - (nz - z) / 0.055
    else: prof = 0.0
    w = 0.05 + 0.07 * prof
    dy = -p["nose"] * prof * max(0.0, 1 - (abs(x) / w) ** 2)
    mw = p["mouth_w"] / 2
    u = x / mw
    mx = max(0.0, 1 - u * u) if abs(u) < 1 else 0.0
    zm = p["mouth_z"] - p["smile"] * 0.05 * (1 - min(u * u, 1))
    dy += p["lips"] * (-0.6 * math.exp(-((z - (zm + 0.035)) / 0.03) ** 2) + 1.0 * math.exp(-((z - zm) / 0.011) ** 2)
                       - 0.35 * math.exp(-((z - (zm - 0.045)) / 0.03) ** 2)) * mx
    return dy


def build_skin(p):
    half, front, back = design(p)
    top, chin = p["crown"], p["chin"]
    angs = column_angles(); A = len(angs)
    bm = bmesh.new()
    rows = []
    zs = row_heights(p)
    for z in zs:
        hw, yf, yb = half(z), front(z), back(z)
        row = []
        for a in angs:
            v = ring_point(p, hw, yf, yb, a, z); v.z = z
            fr = max(0.0, math.cos(a))
            dy = nose_mouth(p, v.x, z) * fr
            dy -= p["cheek_puff"] * (bump(v.x, z, 0.62, -0.38, 0.28, 0.22) + bump(v.x, z, -0.62, -0.38, 0.28, 0.22)) * fr
            dy += p["socket"] * (bump(v.x, z, p["eye_x"], p["eye_z"], 0.33, 0.26) + bump(v.x, z, -p["eye_x"], p["eye_z"], 0.33, 0.26)) * fr
            v.y += dy
            row.append(bm.verts.new(v))
        rows.append(row)
    for r in range(len(rows) - 1):
        for k in range(A):
            bm.faces.new((rows[r][k], rows[r][(k + 1) % A], rows[r + 1][(k + 1) % A], rows[r + 1][k]))
    topv = bm.verts.new((0, front(top - 0.02) * 0.2 + back(top - 0.02) * 0.2, top))
    for k in range(A):
        bm.faces.new((rows[0][(k + 1) % A], rows[0][k], topv))
    zc = zs[-1] - 0.04
    botv = bm.verts.new((0, (front(zc) + back(zc)) * 0.5 * 0.6, zc))
    for k in range(A):
        bm.faces.new((rows[-1][k], rows[-1][(k + 1) % A], botv))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return bm


# ---------------------------------------------------------------------------------------------
# The eye

def lid_curves(p):
    w, h = p["open_w"], p["open_h"]
    hu, hl = h * (1 - p["lower_share"]), h * p["lower_share"]
    def bmp(t, peak):
        k = math.log(0.5) / math.log(peak)
        return math.sin(math.pi * min(max(t, 0), 1) ** k)
    up = lambda t: hu * bmp(t, p["upper_peak"]) ** p["upper_full"]
    lo = lambda t: -hl * bmp(t, p["lower_peak"]) ** p["lower_full"]
    return -w / 2, w / 2, up, lo


def lid_edges(p):
    """Where the lids' edges are for the expression: (upper(t), lower(t)) in the eye frame, t 0
    inner corner to 1 outer, before the tilt. Open: the hole's own curves."""
    x0, x1, up, lo = lid_curves(p)
    def bmp(t, peak=0.5):
        k = math.log(0.5) / math.log(peak); return math.sin(math.pi * min(max(t, 0), 1) ** k)
    def U(t):
        u, l = up(t), lo(t)
        shut = l + (u - l) * 0.22                       # a closed lid rests low
        arch = l + (u - l) * (0.25 + 0.55 * bmp(t))     # happy: both lids meet on an arch
        v = u
        v = v + (u - l) * (-0.45 * p["half"])
        v = v - (u - l) * 0.35 * p["angry"] * (1 - t) ** 1.5 - (u - l) * 0.30 * p["sad"] * t ** 1.5
        v = v + (shut - v) * p["blink"]
        v = v + (arch - v) * p["happy"]
        return v
    def Lw(t):
        u, l = up(t), lo(t)
        arch = l + (u - l) * (0.25 + 0.55 * bmp(t))
        shut = l + (u - l) * 0.22
        v = l + (shut - l) * p["blink"]
        v = v + (arch - v) * p["happy"]
        return min(v, U(t))
    return x0, x1, U, Lw


class Eye:
    """The eye's frame: its plane turned out and down as the avatars'; x toward the outer corner."""
    def __init__(self, p, side):
        self.side = side
        o, d = math.radians(p["eye_out"]), math.radians(p["eye_down"])
        f = Vector((side * math.sin(o), -math.cos(o), 0))
        f = (f * math.cos(d) + Vector((0, 0, -1)) * math.sin(d)).normalized()
        ex = Vector((side, 0, 0)); ex = (ex - f * f.dot(ex)).normalized()
        ey = f.cross(ex); ey = ey if ey.z > 0 else -ey
        self.f, self.ex, self.ey = f, ex, ey
        # the eye's middle on the face's surface (from the head's own curves), not inside the head
        half, front, back = design(p)
        z = p["eye_z"]; hw, yf = half(z), front(z)
        sfr = min(p["eye_x"] / hw, 0.99)
        a_ = math.asin(sfr)
        yb = back(z)
        y = ring_point(p, hw, yf, yb, a_, z).y
        y -= p["socket"] * 1.0  # the socket dip at the eye's middle (bump = 1 there)
        self.C = Vector((side * p["eye_x"], y, p["eye_z"]))

    def at(self, x, y, out):
        return self.C + self.ex * x + self.ey * y + self.f * out


def opening_loop(p, n=10):
    x0, x1, up, lo = lid_curves(p)
    a = math.radians(p["tilt"])
    rot = lambda x, y: (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))
    pts = [rot(x0 + (x1 - x0) * t, up(t)) for t in np.linspace(1, 0, n)]
    pts += [rot(x0 + (x1 - x0) * t, lo(t)) for t in np.linspace(0, 1, n)[1:-1]]
    return pts


def surface_depth(obj, eye, x, y):
    """Where the skin is along the eye's f at (x, y) in its frame (a ray from well in front)."""
    o = eye.at(x, y, 3.0); d = -eye.f
    ok, loc, nrm, idx = obj.ray_cast(o, d)
    return (loc - eye.C).dot(eye.f) if ok else 0.0


def outer_shape(p, th):
    """The eye patch's outer edge in the eye frame, round the opening's middle: a superellipse
    reaching EYE_PATCH out (inner, outer, up, down) at angle th."""
    xi, xo, yu, yd = p["patch"]
    c, s_ = math.cos(th), math.sin(th)
    ax = xo if c >= 0 else xi; ay = yu if s_ >= 0 else yd
    n = 2.6
    r = (abs(c / ax) ** n + abs(s_ / ay) ** n) ** (-1 / n)
    return r * c, r * s_


def opening_centre(p):
    x0, x1, up, lo = lid_curves(p)
    a = math.radians(p["tilt"])
    y = (up(0.5) + lo(0.5)) / 2
    return (-y * math.sin(a), y * math.cos(a))


def patch_r(p, e, co):
    """How far a point is out toward the eye patch's edge (1 on it), in the eye frame round the
    opening's middle; and its angle."""
    cx, cy = opening_centre(p)
    d = co - e.C
    x, y = d.dot(e.ex) - cx, d.dot(e.ey) - cy
    th = math.atan2(y, x)
    ox, oy = outer_shape(p, th)
    return math.hypot(x, y) / max(math.hypot(ox, oy), 1e-9), th


def cut_eyes(skin, p):
    """Open the eye patches' holes without a boolean (one lost a band of the face): delete the
    faces whose middle lies inside a patch's edge, then move each vertex left on the hole's edge
    out (or in) along its angle onto that edge, laid back on the skin."""
    bm = bmesh.new(); bm.from_mesh(skin.data)
    ref = skin.copy(); ref.data = skin.data.copy(); bpy.context.scene.collection.objects.link(ref)
    for side in (-1, 1):
        e = Eye(p, side)
        dead = []
        for f in bm.faces:
            c = f.calc_center_median()
            if (c - e.C).dot(e.f) < -0.5 or (c.x * side) < 0.02: continue   # only this eye's side of the face's front
            r, _ = patch_r(p, e, c)
            if r < 1.0: dead.append(f)
        bmesh.ops.delete(bm, geom=dead, context="FACES")
        bm.verts.ensure_lookup_table()
        loose = [v for v in bm.verts if not v.link_faces]
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
        cx, cy = opening_centre(p)
        for v in bm.verts:
            if not v.is_boundary: continue
            if (v.co - e.C).dot(e.f) < -0.5 or v.co.x * side < 0.0: continue
            r, th = patch_r(p, e, v.co)
            if r > 1.6: continue
            ox, oy = outer_shape(p, th)
            x, y = cx + ox, cy + oy
            v.co = e.at(x, y, surface_depth(ref, e, x, y))
    bm.to_mesh(skin.data); bm.free()
    bpy.data.objects.remove(ref)


def opening_ring(p, n_up=13, n_lo=11):
    """The opening as a ring (eye frame, counter-clockwise from the outer corner along the upper lid)."""
    x0, x1, up, lo = lid_curves(p)
    a = math.radians(p["tilt"])
    rot = lambda x, y: (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))
    pts = [rot(x0 + (x1 - x0) * t, up(t)) for t in np.linspace(1, 0, n_up)]
    pts += [rot(x0 + (x1 - x0) * t, lo(t)) for t in np.linspace(0, 1, n_lo + 2)[1:-1]]
    return pts


def zip_loops(A, B, angA, angB):
    """Triangles joining two closed loops of different counts, each listed in rising angle."""
    nA, nB = len(A), len(B)
    ia = int(np.argmin(angA)); ib = int(np.argmin(angB))
    def ang(arr, i0, k):
        n = len(arr); i = (i0 + k) % n
        v = arr[i] + 2 * math.pi * ((i0 + k) // n)
        return v - (2 * math.pi if arr[i] < arr[i0] - 1e-9 and (i0 + k) // n == 0 and False else 0)
    base_a, base_b = angA[ia], angB[ib]
    unwrap = lambda arr, i0, k, base: ((arr[(i0 + k) % len(arr)] - base) % (2 * math.pi)) + (2 * math.pi if k >= len(arr) else 0)
    tris = []; da = db = 0
    while da < nA or db < nB:
        a0, a1 = A[(ia + da) % nA], A[(ia + da + 1) % nA]
        b0, b1 = B[(ib + db) % nB], B[(ib + db + 1) % nB]
        na = unwrap(angA, ia, da + 1, base_a) if da < nA else math.inf
        nb = unwrap(angB, ib, db + 1, base_b) if db < nB else math.inf
        if na <= nb: tris.append((a0, a1, b0)); da += 1
        else: tris.append((a0, b1, b0)); db += 1
    return tris


def build_eye_patches(p, skin, ref):
    """Each eye as the avatars build it: loops round the opening, laid on the skin and stitched
    to the patch's hole; a lid fold just outside the rim; inside it the skin carried on down
    into a lopsided bowl, the white (deepest on the inner and upper side, open toward the outer
    corner). Faces inside the rim take the white material (slot 1). Returns per side the
    opening's ring (positions) and its mean depth."""
    bm = bmesh.new(); bm.from_mesh(skin.data)
    bm.verts.ensure_lookup_table()
    uvl = bm.loops.layers.uv.verify()
    out = {}
    no_line, half_line = [], []
    # the holes the cut left
    bnd = [e for e in bm.edges if e.is_boundary]
    adj = {}
    for ed in bnd:
        a, b = ed.verts
        adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
    seen = set(); loops = []
    for st in list(adj):
        if st in seen: continue
        lp = [st]; seen.add(st); prev = None; cur = st
        while True:
            nx = [v for v in adj[cur] if v is not prev and v not in seen]
            if not nx: break
            prev, cur = cur, nx[0]; lp.append(cur); seen.add(cur)
        loops.append(lp)
    for side in (-1, 1):
        e = Eye(p, side)
        cx, cy = opening_centre(p)
        hole = min((lp for lp in loops if len(lp) > 6), key=lambda lp: (sum((v.co for v in lp), Vector()) / len(lp) - e.C).length)
        O = opening_ring(p); n = len(O)
        th = [math.atan2(y - cy, x - cx) for x, y in O]
        E = [(cx + ox, cy + oy) for ox, oy in (outer_shape(p, t) for t in th)]
        def depth(x, y): return surface_depth(ref, e, x, y)
        rings3 = []
        # lid region: rim, lid fold, two blends, the patch's edge
        for k, sfrac in enumerate((0.0, 0.14, 0.40, 0.70)):   # the hole's own edge is the last ring
            ring = []
            for (ox, oy), (ex_, ey_) in zip(O, E):
                x = ox + (ex_ - ox) * sfrac; y = oy + (ey_ - oy) * sfrac
                d = depth(x, y)
                upper = 1.0 if y > cy else 0.0
                if k == 0: d -= p["rim_in"]
                elif k == 1: d += p["lid_fold"] * upper
                elif k == 2: d += p["lid_fold"] * 0.35 * upper
                ring.append(e.at(x, y, d))
            rings3.append(ring)
        rim_depth = sum((v - e.C).dot(e.f) for v in rings3[0]) / n
        # the bowl: rings shrinking toward a middle a little inward and up, sinking
        bx, by = cx - 0.05, cy + 0.03
        D = p["cup"]
        def lop(x): return 1 - 0.5 * min(max((x - cx) / (p["open_w"] / 2), 0), 1)
        bowl = []
        for sfrac, dd in ((0.80, 0.40), (0.52, 0.76), (0.24, 0.95)):
            ring = []
            for (ox, oy), r3 in zip(O, rings3[0]):
                x = bx + (ox - bx) * sfrac; y = by + (oy - by) * sfrac
                d0 = (r3 - e.C).dot(e.f)
                ring.append(e.at(x, y, d0 - D * dd * lop(x)))
            bowl.append(ring)
        centre = e.at(bx, by, rim_depth - D * lop(bx))
        # into the mesh
        V = [[bm.verts.new(v) for v in ring] for ring in rings3]
        Bv = [[bm.verts.new(v) for v in ring] for ring in bowl]
        Cv = bm.verts.new(centre)
        top_y = max(y for x, y in O); bot_y = min(y for x, y in O)
        def white_uv(v):
            y = (v - e.C).dot(e.ey)
            return (0.5, min(max((top_y - y) / (top_y - bot_y) * 1.8, 0), 1))
        def quad(a, b, c, d, mat):
            f = bm.faces.new((a, b, c, d)); f.material_index = mat
            if mat == 1:
                for l in f.loops: l[uvl].uv = white_uv(l.vert.co)
            return f
        for r in range(3):
            for i in range(n):
                j = (i + 1) % n
                quad(V[r][i], V[r][j], V[r + 1][j], V[r + 1][i], 0)
        chain = [V[0]] + Bv
        for r in range(3):
            for i in range(n):
                j = (i + 1) % n
                quad(chain[r][i], chain[r][j], chain[r + 1][j], chain[r + 1][i], 1)
        for i in range(n):
            f = bm.faces.new((Bv[2][i], Bv[2][(i + 1) % n], Cv)); f.material_index = 1
            for l in f.loops: l[uvl].uv = white_uv(l.vert.co)
        # stitch the patch's edge to the hole, by angle round the opening's middle
        def ang(v):
            d = v.co - e.C
            return math.atan2(d.dot(e.ey) - cy, d.dot(e.ex) - cx) % (2 * math.pi)
        A_ = V[3]; B_ = sorted(hole, key=ang)
        angA = [ang(v) for v in A_]
        oa = sorted(range(n), key=lambda i: angA[i]); A_ = [A_[i] for i in oa]; angA = [angA[i] for i in oa]
        angB = [ang(v) for v in B_]
        for a, b, c in zip_loops(A_, B_, angA, angB):
            try: bm.faces.new((a, b, c))
            except ValueError: pass
        out[side] = (rings3[0], rim_depth)
        no_line.extend(V[0] + V[1] + [v for r in Bv for v in r] + [Cv])
        half_line.extend(V[2])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.verts.index_update()
    zero = {v.index for v in no_line}; half_ = {v.index for v in half_line}
    bm.to_mesh(skin.data); bm.free()
    # the outline (inverted hull) fades out toward each eye's rim: none in the bowl or on the rim
    vg = skin.vertex_groups.new(name="outline")
    for v in skin.data.vertices:
        vg.add([v.index], 0.0 if v.index in zero else 0.5 if v.index in half_ else 1.0, "REPLACE")
    return out


def hole_loops(obj):
    """The skin's open loops near each eye, as ordered vertex index lists."""
    me = obj.data
    bm = bmesh.new(); bm.from_mesh(me)
    edges = [e for e in bm.edges if e.is_boundary]
    adj = {}
    for e in edges:
        a, b = e.verts[0].index, e.verts[1].index
        adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
    seen = set(); loops = []
    for s in adj:
        if s in seen: continue
        loop = [s]; seen.add(s); prev = None; cur = s
        while True:
            nxt = [v for v in adj[cur] if v != prev and v not in seen]
            if not nxt: break
            prev, cur = cur, nxt[0]; loop.append(cur); seen.add(cur)
        loops.append(loop)
    co = [Vector(v.co) for v in bm.verts]
    bm.free()
    return loops, co


def add_mesh(name, verts, faces, mat, uvs=None, parent=None, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if uvs is not None:
        uvl = me.uv_layers.new()
        for poly in me.polygons:
            for li, vi in zip(poly.loop_indices, poly.vertices):
                uvl.data[li].uv = uvs[vi]
    me.materials.append(mat)
    for poly in me.polygons: poly.use_smooth = smooth
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


def build_eye_parts(p, skin, mats, rims):
    for side in (-1, 1):
        e = Eye(p, side)
        ring, rim_depth = rims[side]
        # the iris disc: in the eye's plane, a touch behind the rim's middle depth
        rw, rh = p["iris_w"] / 2 * (1 - 0.2 * p["surprise"]), p["iris_h"] / 2 * (1 - 0.2 * p["surprise"])
        seg = 24
        cy = p["iris_up"] + (lid_curves(p)[2](0.5) + lid_curves(p)[3](0.5)) / 2 + p["gaze_y"] * 0.08
        gx = p["gaze_x"] * 0.10 * side   # screen side, the same for both eyes
        back = rim_depth - p["iris_back"]
        verts = [e.at(gx, cy, back)]; uvs = [(0.5, 0.5)]
        for k in range(seg):
            a = 2 * math.pi * k / seg
            verts.append(e.at(gx + rw * math.cos(a), cy + rh * math.sin(a), back))
            uvs.append((0.5 + 0.5 * math.cos(a) * side, 0.5 + 0.5 * math.sin(a)))
        faces = [(0, 1 + k, 1 + (k + 1) % seg) for k in range(seg)]
        add_mesh(f"iris{side}", verts, faces, mats["iris"], uvs)
        # highlights: a big soft one high on the light's side of the screen, a small one low opposite
        for hx, hy, r, name in ((-0.40, 0.40, 0.33, "hl_big"), (0.36, -0.30, 0.12, "hl_small")):
            cx = gx + hx * rw * side  # screen side the same for both eyes
            verts = [e.at(cx, cy + hy * rh, back + 0.012)]
            for k in range(12):
                a = 2 * math.pi * k / 12
                verts.append(e.at(cx + r * rw * math.cos(a), cy + hy * rh + r * rw * 0.85 * math.sin(a), back + 0.012))
            add_mesh(f"{name}{side}", verts, [(0, 1 + k, 1 + (k + 1) % 12) for k in range(12)], mats["highlight"])
        build_flaps(p, e, skin, mats, rim_depth)
        build_lashes(p, e, skin, mats, rim_depth)


def build_flaps(p, e, skin, mats, rim_depth):
    """The lids: skin strips from the hole's upper (lower) edge down (up) to the lid's edge for
    the expression, a little in front of the iris. Nothing when the eye is open."""
    x0, x1, up, lo = lid_curves(p)
    _, _, U, Lw = lid_edges(p)
    a = math.radians(p["tilt"])
    rot = lambda x, y: (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))
    ts = np.linspace(0, 1, 14)
    for name, rimf, edgef in (("lidU", up, U), ("lidL", lo, Lw)):
        if max(abs(rimf(t) - edgef(t)) for t in ts) < 1e-3: continue
        verts, faces = [], []
        for t in ts:
            x = x0 + (x1 - x0) * t
            for k, y in enumerate((rimf(t), (rimf(t) + edgef(t)) / 2, edgef(t))):
                X, Y = rot(x, y)
                d = surface_depth(skin, e, X, Y) if k == 0 else None
                verts.append((X, Y, k, d))
        out = []
        for i in range(len(ts)):
            rimd = verts[3 * i][3] if verts[3 * i][3] is not None else rim_depth
            for k in range(3):
                X, Y, kk, _ = verts[3 * i + k]
                # the lid's edge rides a ball in front of the eye: rounder in the middle
                bulge = 0.02 * (1 - (2 * ts[i] - 1) ** 2)
                d = rimd + (rim_depth + bulge - rimd) * (kk / 2)
                out.append(e.at(X, Y, d - 0.004 * (kk == 0)))
        for i in range(len(ts) - 1):
            for k in range(2):
                a0 = 3 * i + k
                faces.append((a0, a0 + 3, a0 + 4, a0 + 1))
        add_mesh(f"{name}{e.side}", out, faces, mats["skin"], smooth=True)


def build_lashes(p, e, skin, mats, rim_depth=None):
    """The lashes as the sources model them: the upper lash a ribbon on the upper lid's edge,
    thickening steadily outward and running on past the corner into a flick that rises and
    ends in a point; points off its top edge over the outer half, sweeping outward at falling
    angles and curving as they go; the lower lash thin, on the outer part, tapered both ends."""
    x0, x1, _up, lo = lid_curves(p)
    _, _, up, lo2 = lid_edges(p)
    shut = max(p["blink"], p["happy"]) > 0.8
    a = math.radians(p["tilt"])
    rot = lambda x, y: (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))
    ocx, ocy = opening_centre(p)
    def place(x, y, extra):
        """On the skin, never sunk into the eye's bowl: the frontmost of the skin here and the
        skin a little further out from the opening's middle (the lid's edge)."""
        dx, dy = x - ocx, y - ocy; L = math.hypot(dx, dy) or 1.0
        d = max(surface_depth(skin, e, x, y), surface_depth(skin, e, x + 0.05 * dx / L, y + 0.05 * dy / L))
        if rim_depth is not None and d < rim_depth - 0.06:
            d = rim_depth + 0.02
        return e.at(x, y, d + 0.012 + extra)
    lean = p["lash_lean"]
    m = 18
    ts = np.linspace(0, 1, m)
    foot, topl, lw = [], [], []
    for t in ts:
        th = p["lash"] * (0.35 + (p["lash_outer"] - 0.35) * t ** 1.6) * (0.6 if shut else 1)
        x = x0 + (x1 - x0) * t
        foot.append((x, up(t) - 0.025)); topl.append((x, up(t) + th - 0.01)); lw.append(t)
    if not shut and p["wing"] > 0:
        th1 = p["lash"] * p["lash_outer"]
        y1 = up(1.0)
        for s_ in np.linspace(0, 1, 6)[1:]:
            x = x1 + p["wing"] * s_
            y = y1 + p["wing_up"] * p["wing"] * s_ ** 1.3
            th = th1 * (1 - s_) ** 0.9
            foot.append((x, y - th * 0.15)); topl.append((x, y + th * 0.85)); lw.append(1.0)
    verts, faces = [], []
    for (fx, fy), (tx, ty), l in zip(foot, topl, lw):
        verts.append(place(*rot(fx, fy), 0.0)); verts.append(place(*rot(tx, ty), lean * (0.3 + 0.7 * l)))
    n = len(foot)
    faces = [(2 * k, 2 * k + 2, 2 * k + 3, 2 * k + 1) for k in range(n - 1)]
    # points: off the top edge, sweeping out and curving
    if not shut:
        np_ = int(p["points"])
        for k in range(np_):
            t = 0.50 + 0.42 * (k + 0.5) / max(np_, 1)
            i = min(int(t * (m - 1)), m - 2)
            (ax, ay), (bx, by) = topl[i], topl[i + 1]
            base_w = (bx - ax)
            ang0 = math.radians(78 - 38 * (k + 0.5) / max(np_, 1))     # steep near the middle, flat toward the corner
            L_ = p["lash"] * p["point_len"] * (1.1 + 0.9 * (k + 0.5) / max(np_, 1))
            mx_, my_ = (ax + bx) / 2, (ay + by) / 2
            # two segments, the second turned further out (the curl)
            j1 = (mx_ + 0.55 * L_ * math.cos(ang0), my_ + 0.55 * L_ * math.sin(ang0))
            ang1 = ang0 - math.radians(22)
            tip = (j1[0] + 0.45 * L_ * math.cos(ang1), j1[1] + 0.45 * L_ * math.sin(ang1))
            w1 = base_w * 0.35
            nx_, ny_ = -math.sin(ang0), math.cos(ang0)
            pts2 = [(ax, ay), (bx, by), (j1[0] - nx_ * w1 * 0.5, j1[1] - ny_ * w1 * 0.5), (j1[0] + nx_ * w1 * 0.5, j1[1] + ny_ * w1 * 0.5), tip]
            b0 = len(verts)
            for q, (x, y) in enumerate(pts2):
                verts.append(place(*rot(x, y), lean * (1.0 + 0.4 * (q >= 2) + 0.4 * (q == 4))))
            faces += [(b0, b0 + 1, b0 + 2, b0 + 3), (b0 + 3, b0 + 2, b0 + 4)]
    add_mesh(f"lash{e.side}", verts, faces, mats["lash"])
    # lower lash: thin, the outer part, tapered at both ends
    if p["lower_lash"] > 0 and not shut:
        verts = []
        ts = np.linspace(0.40, 1.0, 10)
        for t in ts:
            x = x0 + (x1 - x0) * t
            taper = math.sin(math.pi * (t - 0.40) / 0.60) ** 0.7
            th = p["lash"] * 0.30 * p["lower_lash"] * taper
            verts.append(place(*rot(x, lo2(t) + 0.003), 0.0)); verts.append(place(*rot(x, lo2(t) - th), 0.0))
        faces = [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(len(ts) - 1)]
        add_mesh(f"lowerlash{e.side}", verts, faces, mats["lash"])
    # the double-lid crease
    verts = []
    ts = np.linspace(0.2, 0.9, 8)
    for t in ts:
        x, y = rot(x0 + (x1 - x0) * t, up(t) + p["lash"] * 1.6 + 0.03)
        verts.append(place(x, y, 0.0)); verts.append(place(x, y + 0.012, 0.0))
    add_mesh(f"crease{e.side}", verts, [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(len(ts) - 1)], mats["crease"])
    # the brow, laid on the skin straight on from the front
    verts = []
    ts = np.linspace(0, 1, 10)
    bt = math.radians(p["brow_tilt"] + 16 * p["angry"] - 18 * p["sad"])
    for t in ts:
        bx = (t - 0.5) * p["brow_len"]
        by = p["brow_arch"] * (1 - (2 * t - 1) ** 2)
        w = p["brow_w"] * (1.0 - 0.65 * t ** 1.5)
        for dy in (-w / 2, w / 2):
            x = e.side * (p["eye_x"] + 0.02 + bx * math.cos(bt) - (by + dy) * math.sin(bt))
            z = p["brow_z"] + 0.08 * p["surprise"] - 0.04 * p["angry"] + bx * math.sin(bt) + (by + dy) * math.cos(bt)
            ok, loc, nrm, idx = skin.ray_cast(Vector((x, -5, z)), Vector((0, 1, 0)))
            verts.append(loc + nrm * 0.01 if ok else Vector((x, -0.9, z)))
    faces = [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(len(ts) - 1)]
    add_mesh(f"brow{e.side}", verts, faces, mats["brow"])


def build_neck_ears(p, mats, skin=None):
    """A neck and two simple ears, so the bald head reads as a head (placeholders)."""
    bpy.ops.mesh.primitive_cylinder_add(vertices=20, radius=0.40, depth=1.1, location=(0, 0.28, -1.1))
    nk = bpy.context.object; nk.name = "neck"; nk.data.materials.append(mats["skin"])
    for poly in nk.data.polygons: poly.use_smooth = True
    half, front, back = design(p)
    for side in (-1, 1):
        build_ear(p, side, mats, half, front, back, skin)
    return nk


def build_ear(p, side, mats, half, front, back, skin=None):
    """An anime ear (measured on Luu: centred 0.13 under the eye line, about 0.8 behind the face,
    0.64 tall, 0.36 front to back): an outline taller than wide, narrowing to the lobe; a raised
    rim (the helix) round its back and top; a hollow bowl inside; the back closed toward the head.
    It faces out and a little forward."""
    zc = p["ear_z"]; H, W = p["ear_h"], p["ear_w"]
    yc = front(zc) + p["ear_back"]
    hw = half(zc)
    # the ear's frame: u along the head front to back (+ back), v up, n out from the head
    n = Vector((side * math.cos(math.radians(p["ear_turn"])), -math.sin(math.radians(p["ear_turn"])), 0)).normalized()
    v_ = Vector((0, 0, 1)); u_ = v_.cross(n) * side
    if u_.y < 0: u_ = -u_
    base = Vector((side * hw * 0.92, yc, zc))
    if skin is not None:  # on the skin's side, where a ray from outside meets it
        ok, loc, nrm, idx = skin.ray_cast(Vector((side * 3.0, yc, zc)), Vector((-side, 0, 0)))
        if ok: base = loc - n * 0.03
    K = 16
    shape = []
    for k in range(K):
        t = 2 * math.pi * k / K
        # an egg: wider at the top, a lobe at the bottom
        r_u = W / 2 * (1.0 if math.sin(t) > 0 else 0.8)
        shape.append((r_u * math.cos(t) * (1 - 0.15 * max(0, -math.sin(t))), H / 2 * math.sin(t)))
    def at(a, b, out): return base + u_ * a + v_ * b + n * out
    rings = []
    for sc, out, shift in ((1.0, 0.20, 0.0), (0.82, 0.25, 0.0), (0.55, 0.13, -0.02), (0.25, 0.07, -0.03)):
        ring = []
        for a, b in shape:
            # the rim raised more round the back and top than at the front (where the ear meets the face)
            back_w = 0.5 + 0.5 * max(0.0, (a / (W / 2)))
            ring.append(at(a * sc + shift, b * sc, out * (back_w if sc > 0.7 else 1.0)))
        rings.append(ring)
    centre = at(-0.03, -0.02, 0.05)
    backr = [at(a * 0.9, b * 0.9, 0.0) for a, b in shape]   # the back, toward the head
    verts = [v for r in rings for v in r] + [centre] + backr
    faces = []
    for r in range(3):
        for k in range(K):
            j = (k + 1) % K
            faces.append((r * K + k, r * K + j, (r + 1) * K + j, (r + 1) * K + k))
    c = 4 * K
    for k in range(K):
        faces.append((3 * K + k, 3 * K + (k + 1) % K, c))
    b0 = 4 * K + 1
    for k in range(K):
        j = (k + 1) % K
        faces.append((b0 + k, b0 + j, j, k))
    ob = add_mesh(f"ear{side}", verts, faces, mats["skin"], smooth=True)
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    out_f = sum((f.normal.dot(n) * f.calc_area() for f in bm.faces if f.index < 3 * K + K), 0.0)
    if out_f < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(ob.data); bm.free()
    outline(ob, 0.010)
    return ob


def build_mouth(p, skin, mats):
    verts = []
    n = 12
    for i in range(n):
        u = -1 + 2 * i / (n - 1)
        x = u * p["mouth_w"] / 2
        z = p["mouth_z"] - p["smile"] * 0.05 * (1 - u * u)
        w = 0.013 * (1 - 0.6 * u * u)
        for dz in (w / 2, -w / 2):
            ok, loc, nrm, idx = skin.ray_cast(Vector((x, -5, z + dz)), Vector((0, 1, 0)))
            verts.append(loc + nrm * 0.006 if ok else Vector((x, -0.8, z + dz)))
    add_mesh("mouth", verts, [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(n - 1)], mats["mouth"])


# ---------------------------------------------------------------------------------------------
# Materials (toon)

def ball_normals(obj, p):
    """The face's normals pointed out from a ball behind it, as two of the sources do (fitted
    centre about 1.2 IPD behind the eyes): the cel shadow then follows a clean ball rather than
    every facet. Full on the face's front, easing to the surface's own normals round the sides."""
    me = obj.data
    c = Vector((0, p["face_front"] + 1.25, -0.15))
    own = [Vector(v.normal) for v in me.vertices]
    out = []
    for v, n in zip(me.vertices, own):
        d = (v.co - c).normalized()
        w = max(0.0, min(1.0, (-d.y - 0.25) / 0.45))       # how frontal
        w *= max(0.0, min(1.0, (v.co.z - p["chin"] + 0.05) / 0.25))  # not under the chin
        m = (n * (1 - w) + d * w).normalized()
        out.append(m)
    if hasattr(me, "use_auto_smooth"): me.use_auto_smooth = True
    me.normals_split_custom_set_from_vertices(out)


def toon(name, rgb, shade=0.78, outline=False, emit=False, image=None, ramp=None, blush=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if image is not None or ramp is not None:
        if image is not None:
            tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = image; tex.interpolation = "Linear"
            col = tex.outputs["Color"]
        else:
            uv = nt.nodes.new("ShaderNodeUVMap"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
            nt.links.new(uv.outputs[0], sep.inputs[0])
            cr = nt.nodes.new("ShaderNodeValToRGB")
            cr.color_ramp.elements[0].position = 0.0; cr.color_ramp.elements[0].color = (*ramp[0], 1)
            cr.color_ramp.elements[1].position = 0.40; cr.color_ramp.elements[1].color = (*ramp[1], 1)
            nt.links.new(sep.outputs[1], cr.inputs[0]); col = cr.outputs[0]
    else:
        rgbn = nt.nodes.new("ShaderNodeRGB"); rgbn.outputs[0].default_value = (*rgb, 1); col = rgbn.outputs[0]
    if emit:
        em = nt.nodes.new("ShaderNodeEmission"); nt.links.new(col, em.inputs[0])
        nt.links.new(em.outputs[0], out.inputs[0])
        return m
    # two tones: a diffuse turned to colour, cut by a constant ramp
    dif = nt.nodes.new("ShaderNodeBsdfDiffuse"); dif.inputs[0].default_value = (1, 1, 1, 1)
    s2r = nt.nodes.new("ShaderNodeShaderToRGB"); nt.links.new(dif.outputs[0], s2r.inputs[0])
    cr = nt.nodes.new("ShaderNodeValToRGB"); cr.color_ramp.interpolation = "CONSTANT"
    cr.color_ramp.elements[0].color = (shade, shade, shade, 1); cr.color_ramp.elements[1].position = 0.35
    cr.color_ramp.elements[1].color = (1, 1, 1, 1)
    nt.links.new(s2r.outputs[0], cr.inputs[0])
    if blush:
        tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ"); nt.links.new(tc.outputs["Object"], sep.inputs[0])
        ab = nt.nodes.new("ShaderNodeMath"); ab.operation = "ABSOLUTE"; nt.links.new(sep.outputs[0], ab.inputs[0])
        comb = nt.nodes.new("ShaderNodeCombineXYZ"); nt.links.new(ab.outputs[0], comb.inputs[0]); nt.links.new(sep.outputs[1], comb.inputs[1]); nt.links.new(sep.outputs[2], comb.inputs[2])
        sub = nt.nodes.new("ShaderNodeVectorMath"); sub.operation = "SUBTRACT"; nt.links.new(comb.outputs[0], sub.inputs[0]); sub.inputs[1].default_value = blush["at"]
        scl = nt.nodes.new("ShaderNodeVectorMath"); scl.operation = "MULTIPLY"; nt.links.new(sub.outputs[0], scl.inputs[0]); scl.inputs[1].default_value = blush["inv"]
        ln = nt.nodes.new("ShaderNodeVectorMath"); ln.operation = "LENGTH"; nt.links.new(scl.outputs[0], ln.inputs[0])
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.interpolation_type = "SMOOTHERSTEP"; nt.links.new(ln.outputs["Value"], mr.inputs[0])
        mr.inputs[1].default_value = 0.25; mr.inputs[2].default_value = 1.0; mr.inputs[3].default_value = blush["k"]; mr.inputs[4].default_value = 0.0
        mb = nt.nodes.new("ShaderNodeMixRGB"); nt.links.new(mr.outputs[0], mb.inputs[0]); nt.links.new(col, mb.inputs[1]); mb.inputs[2].default_value = (*blush["rgb"], 1)
        col = mb.outputs[0]
    mul = nt.nodes.new("ShaderNodeMixRGB"); mul.blend_type = "MULTIPLY"; mul.inputs[0].default_value = 1
    nt.links.new(col, mul.inputs[1]); nt.links.new(cr.outputs[0], mul.inputs[2])
    # a warm tint in the shadow, as anime skin
    em = nt.nodes.new("ShaderNodeEmission"); nt.links.new(mul.outputs[0], em.inputs[0])
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


def iris_image(p, size=256):
    """The avatars' iris recipe (renders/../tex): dark top band, lighter downward, a glow low,
    a darker rim, a tall pupil. Highlights are discs, not painted."""
    g = (np.arange(size) + 0.5) / size * 2 - 1
    X, Y = np.meshgrid(g, -g)
    r = np.sqrt(X ** 2 + Y ** 2)
    base = np.array(p["iris"])
    def sh(c, k):
        import colorsys
        h, l, s = colorsys.rgb_to_hls(*c); return np.array(colorsys.hls_to_rgb(h, max(0, min(1, l * k)), s))
    dark, light, glow, rim = sh(base, 0.35), sh(base, 1.55), sh(base, 1.95), sh(base, 0.2)
    ss = lambda e0, e1, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - e0) / (e1 - e0), 0, 1))
    col = dark * (1 - ss(0.55, -0.25, Y))[..., None] + base * ss(0.55, -0.25, Y)[..., None]
    t = (ss(-0.15, -0.85, Y) * 0.85)[..., None]; col = col * (1 - t) + light * t
    t = (ss(0.40, 0.55, r) * ss(0.92, 0.78, r) * ss(-0.15, -0.55, Y) * 0.9)[..., None]; col = col * (1 - t) + glow * t
    t = (ss(0.05, 0.0, np.abs(r - 0.62)) * 0.25)[..., None]; col = col * (1 - t) + dark * t
    t = ss(0.84, 0.95, r)[..., None]; col = col * (1 - t) + rim * t
    pr = np.sqrt((X / 0.30) ** 2 + ((Y - 0.05) / 0.52) ** 2)
    t = (np.clip((1.04 - pr) / 0.08, 0, 1) * 0.92)[..., None]; col = col * (1 - t) + rim * 0.6 * t
    img = bpy.data.images.new("iris", size, size)
    px = np.ones((size, size, 4), np.float32); px[..., :3] = col[::-1]
    img.pixels.foreach_set(px.ravel())
    img.pack()
    return img


def outline(obj, thick=0.012):
    m = bpy.data.materials.get("outline") or bpy.data.materials.new("outline")
    m.use_nodes = True; m.use_backface_culling = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); em = nt.nodes.new("ShaderNodeEmission")
    em.inputs[0].default_value = (0.18, 0.10, 0.09, 1); nt.links.new(em.outputs[0], out.inputs[0])
    obj.data.materials.append(m)
    sol = obj.modifiers.new("outline", "SOLIDIFY"); sol.thickness = thick; sol.offset = 1
    sol.use_flip_normals = True; sol.material_offset = len(obj.data.materials) - 1
    if obj.vertex_groups.get("outline"):
        sol.vertex_group = "outline"; sol.thickness_vertex_group = 0.0


# ---------------------------------------------------------------------------------------------

def generate(params):
    p = dict(P); p.update(params or {})
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    bm = build_skin(p)
    me = bpy.data.meshes.new("skin"); bm.to_mesh(me); bm.free()
    skin = bpy.data.objects.new("skin", me); bpy.context.scene.collection.objects.link(skin)
    mats = {"skin": toon("skin", p["skin"], 0.80, blush=dict(at=(0.60, -0.95, -0.36), inv=(1 / 0.24, 1 / 0.5, 1 / 0.13), k=0.55 * p["blush"], rgb=(1.0, 0.55, 0.55))), "white": toon("white", (1, 1, 1), emit=True, ramp=((0.72, 0.76, 0.88), (1, 1, 1))),
            "iris": toon("iris", (1, 1, 1), emit=True, image=iris_image(p)), "highlight": toon("hl", (1, 1, 1), emit=True),
            "lash": toon("lash", p["lash_col"], emit=True), "brow": toon("brow", p["brow_col"], emit=True),
            "crease": toon("crease", tuple(np.array(p["skin"]) * 0.62), emit=True), "mouth": toon("mouth", p["mouth_col"], emit=True)}
    me.materials.append(mats["skin"])
    ref = skin.copy(); ref.data = skin.data.copy(); ref.name = "skin_ref"
    bpy.context.scene.collection.objects.link(ref)
    cut_eyes(skin, p)
    skin.data.materials.append(mats["white"])
    rims = build_eye_patches(p, skin, ref)
    for poly in skin.data.polygons: poly.use_smooth = True
    build_eye_parts(p, skin, mats, rims)
    ball_normals(skin, p)
    bpy.data.objects.remove(ref)
    build_mouth(p, skin, mats)
    build_neck_ears(p, mats, skin)
    tris = {o.name: sum(len(pl.vertices) - 2 for pl in o.data.polygons) for o in bpy.data.objects if o.type == "MESH"}
    outline(skin, 0.014)
    return p, tris


def camera_views(out, views, tag, res=420):
    scn = bpy.context.scene
    scn.render.engine = "BLENDER_EEVEE"
    scn.render.resolution_x = scn.render.resolution_y = res
    scn.render.film_transparent = False
    scn.world = scn.world or bpy.data.worlds.new("w"); scn.world.use_nodes = True
    scn.world.node_tree.nodes["Background"].inputs[0].default_value = (0.32, 0.35, 0.40, 1)
    scn.view_settings.view_transform = "Standard"
    sun = bpy.data.lights.new("sun", "SUN"); sun.energy = 3.0; sun.use_shadow = False
    so = bpy.data.objects.new("sun", sun); scn.collection.objects.link(so)
    so.rotation_euler = (math.radians(50), 0, math.radians(-25))
    cam = bpy.data.cameras.new("cam"); cam.type = "ORTHO"; cam.ortho_scale = 3.3
    co = bpy.data.objects.new("cam", cam); scn.collection.objects.link(co); scn.camera = co
    files = []
    for yaw, pitch in views:
        y, pt = math.radians(yaw), math.radians(pitch)
        d = Vector((math.sin(y) * math.cos(pt), -math.cos(y) * math.cos(pt), math.sin(pt)))
        target = Vector((0, 0.1, 0.25))
        co.location = target + d * 10
        co.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        f = os.path.join(out, f"{tag}_{yaw}_{pitch}.png")
        scn.render.filepath = f
        bpy.ops.render.render(write_still=True); files.append(f)
    return files


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:]
    out = argv[0]; os.makedirs(out, exist_ok=True)
    params = json.loads(argv[1]) if len(argv) > 1 and argv[1] else {}
    tag = params.pop("tag", "head")
    views = [(0, 0), (0, 35), (35, 15), (90, 0)]
    p, tris = generate(params)
    print("TRIS", json.dumps(tris))
    bpy.ops.wm.obj_export(filepath=os.path.join(out, f"{tag}.obj"), export_materials=False, apply_modifiers=False,
                          forward_axis="Y", up_axis="Z")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, f"{tag}.blend"))
    camera_views(out, views, tag)
    print("DONE")
