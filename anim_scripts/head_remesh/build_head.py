# Remeshes the v2 body's Head with a face made for it: concentric loops round the face, from the hairline, the cheeks
# and the jaw in to a pole at the nose tip, finer in the middle and coarser at the edge where they meet the old head.
# Everything outside the face (scalp, ears, nape, the underside round the neck) keeps the old vertices, weights and
# shape keys exactly, and no old vertex moves (the faces the cut crosses keep their shape); the new face's vertices are fitted to the sculpt
# (Models/unused/chibifullpoly.blend, lightly smoothed) and take their weights, UVs and shape keys from the old head at
# the same place.
#
#   blender -b Models/v2body.blend --python anim_scripts/head_remesh/build_head.py -- <sculpt.blend> <out.blend> [k=v ...]
#
# Options (k=v): h_in, h_out (target edge lengths, in the rig's units, at the face's middle and at its edge), power
# (how fast the edge length grows outward), relax (passes evening the triangles out), side (degrees the face's sides
# reach further toward the ears), snap (degrees: an old vertex this near the drawn line counts as on it), key_smooth (passes rounding off the gene keys' moves over the new face), plot (a .npz
# of the layout, for plot_layout.py). The old head is kept, hidden, as Head_old.
#
# How: the face is laid out in a domain, each direction from the head's middle C as degrees away from straight ahead
# (-y) in an azimuthal equidistant map (u toward the figure's left, +x; v up). The old head is cut along a drawn line
# (EDGE: above the hairline, in front of the ears, round the jaw and under the chin); old vertices within `snap` of it
# count as on it, the cut points lie on the old edges, and long edges of the cut are split to the face's edge length.
# Inside it, loops shaped like the cut shrink toward the nose tip; the right half is triangulated in the domain
# (constrained Delaunay, the loops as constraints), evened out and mirrored. Points are cast onto the old head (a closed
# shell, so every ray from C meets it once), then onto the sculpt along the same ray.
import bpy, bmesh, sys, math
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

argv = sys.argv[sys.argv.index('--') + 1:]
SCULPT, OUT = argv[0], argv[1]
opt = dict(a.split('=', 1) for a in argv[2:])
H_IN = float(opt.get('h_in', 0.55))
H_OUT = float(opt.get('h_out', 0.9))
POWER = float(opt.get('power', 1.6))
RELAX = int(opt.get('relax', 6))
KEY_SMOOTH = int(opt.get('key_smooth', 2))
PLOT = opt.get('plot')

C = np.array([0.0, 0.2, 24.0])        # the head's middle, world space (the Head object sits 0.141 up)
# The line the face's edge keeps near, right half, from the top of the forehead (on the middle line) round to under
# the chin, in domain degrees: a little above the hairline across the forehead, in front of the ears at the sides
# (they start near u = 78), round the jaw's angle, and under the chin in front of the neck (its opening is near v = -92).
EDGE = [(0, 41), (18, 39.5), (34, 33), (47, 23), (57, 11), (63, -3), (66, -18), (66.5, -33), (63, -48),
        (55, -62), (42, -74), (22, -81.5), (0, -84)]
if 'side' in opt:      # side=<degrees>: the sides pushed toward the ears, most at the cheeks, none at top or bottom
    EDGE = [(u + float(opt['side']) * math.sin(math.pi * k / (len(EDGE) - 1)) ** 2 if u else 0, v)
            for k, (u, v) in enumerate(EDGE)]
SNAP = float(opt.get('snap', 5.0))     # degrees: an old vertex this near the line counts as on it (no sliver beside it)
SCULPT_SMOOTH = 8                      # Taubin passes over the sculpt: takes off its sculpting noise, keeps its size
SCULPT_SNAP = 0.35                     # farthest the sculpt may be from the old head along a ray before the old is used


def to_uv(X):
    d = X - C
    d = d / np.linalg.norm(d, axis=-1, keepdims=True)
    a = np.arccos(np.clip(-d[..., 1], -1, 1))
    b = np.arctan2(d[..., 0], d[..., 2])
    return np.stack([a * np.sin(b), a * np.cos(b)], -1) * 180 / np.pi


def to_dir(U):
    U = np.asarray(U, float) * np.pi / 180
    a = np.linalg.norm(U, axis=-1)
    b = np.arctan2(U[..., 0], U[..., 1])
    return np.stack([np.sin(a) * np.sin(b), -np.cos(a), np.sin(a) * np.cos(b)], -1)


def catmull(points, per):
    """A closed Catmull-Rom curve through points, per samples between each two (sample k * per is point k)."""
    pts = np.array(points, float)
    m = len(pts)
    out = []
    for i in range(m):
        p0, p1, p2, p3 = (pts[(i + j) % m] for j in (-1, 0, 1, 2))
        for k in range(per):
            f = k / per
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f * f
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * f ** 3))
    return np.array(out)


# ---- the old head ----
head = bpy.data.objects['Head']
if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
old = head.copy()
old.data = head.data.copy()
old.name = old.data.name = 'Head_old'
for c in head.users_collection:
    c.objects.link(old)
old.hide_set(True)
old.hide_render = True

mw = np.array(head.matrix_world)
assert np.allclose(mw[:3, :3], np.eye(3)), 'Head is expected to be only moved, not turned or scaled'
OFF = mw[:3, 3]
me = head.data
P = np.array([tuple(v.co) for v in me.vertices]) + OFF                  # world
F = [tuple(p.vertices) for p in me.polygons]
assert all(len(f) == 3 for f in F), 'the old head is expected to be triangles'
keys = me.shape_keys.key_blocks
KEYS = [k.name for k in keys]
KD = {k.name: np.array([tuple(d.co) for d in k.data]) - np.array([tuple(d.co) for d in keys[0].data]) for k in keys}
W = np.zeros((len(P), len(head.vertex_groups)))
for v in me.vertices:
    for g in v.groups:
        W[v.index, g.group] = g.weight
uvl = me.uv_layers.active
LUV = {}                                                                # (face, vertex) -> uv
for p in me.polygons:
    for li in p.loop_indices:
        LUV[(p.index, me.loops[li].vertex_index)] = np.array(tuple(uvl.data[li].uv))
old_tree = BVHTree.FromPolygons([Vector(p) for p in P], F)
# The ears' own vertices (those No_Human_Ears moves far): the face's edge keeps off them, and new vertices take their
# values from the head's faces, not the ear's, which would carry the ear's big moves onto the cheek.
EAR = np.linalg.norm(KD['No_Human_Ears'], axis=1) > 0.2 if 'No_Human_Ears' in KD else np.zeros(len(P), bool)
F_head = [k for k, f in enumerate(F) if not any(EAR[i] for i in f)]
head_tree = BVHTree.FromPolygons([Vector(p) for p in P], [F[k] for k in F_head])
# ShrinkHead is close to a scaling about one point: new vertices take that scaling at their own place plus the
# remainder interpolated, as interpolating a scaling across a chord would be off by the chord's sag times the scale.
A = np.zeros((len(P) * 3, 4))
for i, p in enumerate(P):
    for a in range(3):
        A[i * 3 + a, 0] = p[a]
        A[i * 3 + a, 1 + a] = 1
SHRINK = np.linalg.lstsq(A, KD['ShrinkHead'].reshape(-1), rcond=None)[0] if 'ShrinkHead' in KD else None


def shrink_lin(X):
    return SHRINK[0] * X + SHRINK[1:]


def sample_old(X):
    """The old head (not its ears) where a ray from C through X meets it: (face, barycentric weights)."""
    loc, n, fi, dist = head_tree.ray_cast(Vector(C), Vector(X - C).normalized(), 50.0)
    if fi is None or np.linalg.norm(np.array(loc) - X) > 0.5:
        loc, n, fi, dist = head_tree.find_nearest(Vector(X))           # under an ear: its nearest head face
    fi = F_head[fi]
    a, b, c = (P[i] for i in F[fi])
    q = np.array(loc)
    v0, v1, v2 = b - a, c - a, q - a
    d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
    den = d00 * d11 - d01 * d01
    w1 = (d11 * d20 - d01 * d21) / den
    w2 = (d00 * d21 - d01 * d20) / den
    return fi, np.array([1 - w1 - w2, w1, w2])


# ---- the sculpt, smoothed, as the surface the face is fitted to ----
with bpy.data.libraries.load(SCULPT) as (src, dst):
    dst.objects = ['Object_2']
sc = dst.objects[0]
SV = np.array([(v.co.x, v.co.z, -v.co.y) for v in sc.data.vertices])     # its file's turn into the rig's space
SF = np.array([(p.vertices[0], p.vertices[k], p.vertices[k + 1]) for p in sc.data.polygons
               for k in range(1, len(p.vertices) - 1)])                  # fanned into triangles
keep = SV[:, 2] > 19.0
SF = SF[keep[SF].all(1)]
used = np.unique(SF)
remap = -np.ones(len(SV), int)
remap[used] = np.arange(len(used))
SV, SF = SV[used], remap[SF]
nb = [[] for _ in SV]
edge_count = {}
for f in SF:
    for k in range(3):
        a, b = f[k], f[(k + 1) % 3]
        nb[a].append(b)
        nb[b].append(a)
        e = (min(a, b), max(a, b))
        edge_count[e] = edge_count.get(e, 0) + 1
border = np.zeros(len(SV), bool)
for (a, b), n in edge_count.items():
    if n == 1:
        border[a] = border[b] = True
nb = [np.unique(x) for x in nb]
for it in range(SCULPT_SMOOTH * 2):
    lam = 0.5 if it % 2 == 0 else -0.53
    L = np.array([SV[n].mean(0) for n in nb]) - SV
    L[border] = 0
    SV = SV + lam * L
sculpt_tree = BVHTree.FromPolygons([Vector(p) for p in SV], [tuple(f) for f in SF])
bpy.data.objects.remove(sc)


def surf(U):
    """Domain points to the surface: the old head along the ray, then the sculpt near it along the same ray."""
    out = []
    for d in to_dir(np.atleast_2d(U)):
        dv = Vector(d)
        loc, n, fi, dist = old_tree.ray_cast(Vector(C), dv, 50.0)
        q = np.array(loc)
        hit = sculpt_tree.ray_cast(Vector(q - d * SCULPT_SNAP), dv, 2 * SCULPT_SNAP)
        out.append(np.array(hit[0]) if hit[0] is not None else q)
    return np.array(out, dtype=float)


# ---- the face's edge: the old head cut along the drawn line ----
# Each old vertex's signed distance from the line in the domain (degrees, + inside); one within SNAP of it counts as on
# it. An old edge with its ends either side is cut where that distance, taken linearly along the edge, is 0. The cut
# points lie on the old edges, so the old head outside keeps its shape exactly, and they take their weights, keys and
# UVs from the edge's two ends. What is left of a cut face outside the line is kept, in triangles.
G = catmull([np.array(p, float) for p in EDGE] + [np.array((-p[0], p[1]), float) for p in EDGE[-2:0:-1]], 80)
edge_faces = {}
for fi, f in enumerate(F):
    for k in range(3):
        a, b = f[k], f[(k + 1) % 3]
        edge_faces.setdefault((min(a, b), max(a, b)), []).append(fi)
mirror = np.array([np.linalg.norm(P - p * np.array([-1, 1, 1]), axis=1).argmin() for p in P])
assert np.allclose(P[mirror] * np.array([-1, 1, 1]), P, atol=1e-4), 'the old head isn\'t symmetric'
UVP = to_uv(P)
front = (P - C)[:, 1] < 0.5            # the map wraps round behind the head


def inside(pts, poly):
    x, y = pts[:, 0], pts[:, 1]
    res = np.zeros(len(pts), bool)
    j = len(poly) - 1
    for i in range(len(poly)):
        (xi, yi), (xj, yj) = poly[i], poly[j]
        res ^= ((yi > y) != (yj > y)) & (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi)
        j = i
    return res


sd = np.array([np.linalg.norm(G - uv, axis=1).min() for uv in UVP])
sd = np.where(inside(UVP, G) & front, sd, -sd)
sd = (sd + sd[mirror]) / 2                      # exactly symmetric
sd[np.abs(sd) < SNAP] = 0.0
assert not (EAR & (sd >= 0)).any(), 'the drawn line reaches an ear'
pos_of = {}            # vertex id -> world point; ids: ('o', old), ('c', old edge) cut, ('m', face) middle, ('s', ...)
combo = {}             # vertex id -> [(old vertex, share)]: its values are the old vertices' by these shares


def old_id(i):
    pos_of[('o', i)] = P[i]
    combo[('o', i)] = [(i, 1.0)]
    return ('o', i)


def cut_id(a, b):
    e = (min(a, b), max(a, b))
    vid = ('c', e)
    if vid not in pos_of:
        t = sd[e[0]] / (sd[e[0]] - sd[e[1]])
        pos_of[vid] = P[e[0]] + t * (P[e[1]] - P[e[0]])
        combo[vid] = [(e[0], 1 - t), (e[1], t)]
    return vid


def mirror_edge(e):
    return (min(mirror[e[0]], mirror[e[1]]), max(mirror[e[0]], mirror[e[1]]))


def fan(poly, at=None):
    """A small polygon (in winding order) in triangles: from `at` if given, else a quad by its shorter diagonal."""
    if at is not None:
        k = poly.index(at)
        poly = poly[k:] + poly[:k]
        return [[poly[0], poly[j], poly[j + 1]] for j in range(1, len(poly) - 1)]
    if len(poly) == 3:
        return [poly]
    assert len(poly) == 4, 'a cut face came out with %d corners' % len(poly)
    d02 = np.linalg.norm(pos_of[poly[0]] - pos_of[poly[2]])
    d13 = np.linalg.norm(pos_of[poly[1]] - pos_of[poly[3]])
    return [[poly[0], poly[1], poly[2]], [poly[0], poly[2], poly[3]]] if d02 <= d13 else \
        [[poly[1], poly[2], poly[3]], [poly[1], poly[3], poly[0]]]


kept = {}              # old face -> its old corners, kept whole
pieces = []            # (old face it came from, [ids] in winding order)
gone = set()           # old faces taken out (wholly inside, or cut)
for fi, f in enumerate(F):
    s3 = sd[list(f)]
    if (s3 <= 0).all() and not (s3 == 0).all():
        kept[fi] = [old_id(i) for i in f]
        continue
    gone.add(fi)
    if (s3 >= 0).all():
        continue
    poly = []
    for k in range(3):
        a, b = f[k], f[(k + 1) % 3]
        if sd[a] <= 0:
            poly.append(old_id(a))
        if sd[a] * sd[b] < 0:
            poly.append(cut_id(a, b))
    # Where the line crosses the middle line inside this face, its two cut points mirror each other: a point between
    # them on the middle line, so the loop has one there (the face's right half is built and mirrored).
    at = None
    for k in range(len(poly)):
        x, y = poly[k], poly[(k + 1) % len(poly)]
        if x[0] == 'c' and y[0] == 'c' and mirror_edge(x[1]) == y[1]:
            at = ('m', fi)
            pos_of[at] = (pos_of[x] + pos_of[y]) / 2
            pos_of[at][0] = 0.0
            combo[at] = [(i, w / 2) for i, w in combo[x] + combo[y]]
            poly.insert(k + 1, at)
            break
    for tri in fan(poly, at):
        pieces.append((fi, tri))
inner = [i for i in range(len(P)) if sd[i] > 0]
print('HEAD the line cuts %d old faces; %d old faces and %d old vertices inside go'
      % (sum(1 for fi in gone if (sd[list(F[fi])] < 0).any()), len(gone), len(inner)))

# The loop: the edges of what is kept with one face (the old head is closed, so only the face's hole has any).
faces_now = [(fi, ids) for fi, ids in kept.items()] + pieces
nxt = {}
count = {}
for fi, ids in faces_now:
    for k in range(3):
        e = (ids[k], ids[(k + 1) % 3])
        count[frozenset(e)] = count.get(frozenset(e), 0) + 1
for fi, ids in faces_now:
    for k in range(3):
        u, v = ids[k], ids[(k + 1) % 3]
        if count[frozenset((u, v))] == 1:
            nxt[v] = u            # the hole runs against the kept faces' winding
loop = [next(iter(nxt))]
while nxt[loop[-1]] != loop[0]:
    loop.append(nxt[loop[-1]])
assert len(loop) == len(nxt), 'the face\'s hole has more than one edge loop'

# Long loop edges split to about the face's edge length, the kept face on each in a fan from its far corner.
face_of_edge = {}
for n, (fi, ids) in enumerate(faces_now):
    for k in range(3):
        face_of_edge[frozenset((ids[k], ids[(k + 1) % 3]))] = n
split_loop = []
replaced = {}          # index into faces_now -> pieces in its place
for k in range(len(loop)):
    u, v = loop[k], loop[(k + 1) % len(loop)]
    split_loop.append(u)
    n = int(round(np.linalg.norm(pos_of[u] - pos_of[v]) / H_OUT))
    if n < 2:
        continue
    fidx = face_of_edge[frozenset((u, v))]
    fi, ids = faces_now[fidx]
    assert fidx not in replaced, 'two long loop edges on one kept face'
    j = ids.index(u)
    ids = ids[j:] + ids[:j]
    if ids[1] != v:                                         # the face runs u -> ? -> v: turn so it runs u -> v
        ids = [ids[0], ids[2], ids[1]]
        flip = True
    else:
        flip = False
    chain = [u]
    for m in range(1, n):
        sid = ('s', u, v, m)
        t = m / n
        pos_of[sid] = pos_of[u] + t * (pos_of[v] - pos_of[u])
        combo[sid] = [(i, w * (1 - t)) for i, w in combo[u]] + [(i, w * t) for i, w in combo[v]]
        chain.append(sid)
        split_loop.append(sid)
    chain.append(v)
    o = ids[2]
    tris_here = [[chain[m], chain[m + 1], o] for m in range(n)]
    if flip:
        tris_here = [t[::-1] for t in tris_here]
    replaced[fidx] = [(fi, t) for t in tris_here]
loop = split_loop
faces_now = [x for n, x in enumerate(faces_now) if n not in replaced] + [p for ps in replaced.values() for p in ps]
# Start at the top of the middle line and go round the right half (+x) first, to the bottom of the middle line.
mids = [k for k, vid in enumerate(loop) if abs(pos_of[vid][0]) < 1e-6]
assert len(mids) == 2, 'the loop should meet the middle line twice, not %d times' % len(mids)
top_k = max(mids, key=lambda k: pos_of[loop[k]][2])
loop = loop[top_k:] + loop[:top_k]
if pos_of[loop[1]][0] < 0:
    loop = [loop[0]] + loop[1:][::-1]
bottom_k = [k for k, vid in enumerate(loop) if k > 0 and abs(pos_of[vid][0]) < 1e-6][0]
half = loop[:bottom_k + 1]
nb_half = len(half) - 1
n_loop = len(loop)
assert n_loop == 2 * nb_half, 'the loop isn\'t symmetric (%d round, %d a half)' % (n_loop, nb_half)
for k in range(1, nb_half):
    assert np.allclose(pos_of[loop[n_loop - k]], pos_of[loop[k]] * np.array([-1, 1, 1]), atol=1e-4), 'the loop isn\'t symmetric'
seglen = [np.linalg.norm(pos_of[loop[k]] - pos_of[loop[(k + 1) % n_loop]]) for k in range(n_loop)]
print('HEAD loop edges %.3f to %.3f long' % (min(seglen), max(seglen)))
UVh = [to_uv(pos_of[vid]) for vid in half]
UVh[0][0] = UVh[-1][0] = 0.0
loop_uv = UVh + [u * np.array([-1, 1]) for u in UVh[-2:0:-1]]
print('HEAD the loop: %d round, %d a side between the middle line\'s two (%d old vertices, %d cut, %d split)'
      % (n_loop, nb_half - 1, sum(v[0] == 'o' for v in half), sum(v[0] in 'cm' for v in half), sum(v[0] == 's' for v in half)))

# ---- the loops inside ----
# Nose tip: on the middle line between the eyes and the mouth, the point standing furthest out of the line between
# the window's ends (the brow juts further forward than the nose, so plain "furthest forward" finds the brow).
cands = np.array([(0, v) for v in np.linspace(-42, -12, 121)])
pts = surf(cands)
yz = pts[:, 1:]
chord = yz[-1] - yz[0]
nrm = np.array([chord[1], -chord[0]]) / np.linalg.norm(chord)
if nrm[0] > 0:
    nrm = -nrm                     # pointing forward (-y)
bump = (yz - yz[0]) @ nrm
O = cands[bump.argmax()]
print('HEAD pole (nose tip) at v = %.1f, %s, standing %.3f out' % (O[1], np.round(pts[bump.argmax()], 3), bump.max()))
PER = 30
Gh = catmull(loop_uv, PER)[:nb_half * PER + 1]   # the loop smoothed, right half, top to bottom
Gh[0, 0] = Gh[-1, 0] = 0.0


def ring_pts(t):
    return O + t * (Gh - O)


def h_at(t):
    return H_IN + (H_OUT - H_IN) * t ** POWER


rings = []
t = 1.0
while True:
    a = surf(ring_pts(t)[::6])
    b = surf(ring_pts(t - 0.01)[::6])
    D = np.linalg.norm(a - b, axis=1).mean() / 0.01        # 3D distance per unit of t
    t = t - h_at(t) * 0.87 / D
    if t <= 0:
        break
    U = ring_pts(t)
    R = surf(U)
    Ls = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(R, axis=0), axis=1))])
    n = int(round(Ls[-1] / h_at(t)))
    if n < 2:
        break
    want = np.linspace(0, Ls[-1], n + 1)
    idx = np.clip(np.searchsorted(Ls, want, side='right') - 1, 0, len(Ls) - 2)
    f = (want - Ls[idx]) / np.maximum(Ls[idx + 1] - Ls[idx], 1e-12)
    ru = U[idx] * (1 - f)[:, None] + U[idx + 1] * f[:, None]
    ru[0, 0] = ru[-1, 0] = 0.0
    rings.append(ru)
    print('HEAD ring t %.3f: %d edges a side, edge %.3f' % (t, n, Ls[-1] / n))

# ---- triangulate the right half in the domain ----
verts2 = []
tags = []            # ('loop', k) / ('ring', r, j) / ('pole',)
for k in range(nb_half + 1):
    verts2.append(UVh[k])
    tags.append(('loop', k))
for r, ru in enumerate(rings):
    for j, p in enumerate(ru):
        verts2.append(p)
        tags.append(('ring', r, j))
verts2.append(O)
tags.append(('pole',))
idx_of = {t: i for i, t in enumerate(tags)}
edges = [(idx_of[('loop', k)], idx_of[('loop', k + 1)]) for k in range(nb_half)]
for r, ru in enumerate(rings):
    edges += [(idx_of[('ring', r, j)], idx_of[('ring', r, j + 1)]) for j in range(len(ru) - 1)]
mid = [idx_of[('loop', 0)]] + [idx_of[('ring', r, 0)] for r in range(len(rings))] + [idx_of[('pole',)]] \
    + [idx_of[('ring', r, len(ru) - 1)] for r, ru in reversed(list(enumerate(rings)))] + [idx_of[('loop', nb_half)]]
edges += [(mid[k], mid[k + 1]) for k in range(len(mid) - 1)]
poly = [idx_of[('loop', k)] for k in range(nb_half + 1)] + mid[::-1][1:-1]
cdt_v, cdt_e, cdt_f, orig_v, orig_e, orig_f = delaunay_2d_cdt([Vector(p) for p in verts2], edges, [poly], 2, 1e-6, True)
assert len(cdt_v) == len(verts2), 'the triangulation added or merged vertices (%d to %d)' % (len(verts2), len(cdt_v))
tris = [[orig_v[i][0] for i in f] for f in cdt_f]
assert all(len(t) == 3 for t in tris)

# ---- even the face out: passes moving each new vertex toward its neighbours' middle, laid back on the surface along
# its ray. The loop and the pole (nose tip) stay; the middle line's vertices stay on it. ----
pos = {n: surf(verts2[n])[0] for n in range(len(verts2))}
for n, t in enumerate(tags):
    if t[0] == 'loop':
        pos[n] = pos_of[half[t[1]]]
fixed = {n for n, t in enumerate(tags) if t[0] in ('loop', 'pole')}
nbrs = {n: set() for n in range(len(verts2))}
for tri in tris:
    for a in tri:
        nbrs[a] |= set(tri) - {a}
on_mid = {n for n in range(len(verts2)) if abs(verts2[n][0]) < 1e-9}


def quality(pos):
    angs = []
    for tri in tris:
        p = [pos[i] for i in tri]
        for k in range(3):
            a, b = p[(k + 1) % 3] - p[k], p[(k + 2) % 3] - p[k]
            angs.append(math.degrees(math.acos(np.clip(a @ b / np.linalg.norm(a) / np.linalg.norm(b), -1, 1))))
    angs = np.array(angs).reshape(-1, 3).min(1)
    return 'least angle: min %.1f, 10%% under %.1f, median %.1f' % (angs.min(), np.percentile(angs, 10), np.median(angs))


print('HEAD before evening: ' + quality(pos))
for it in range(RELAX):
    new_pos = {}
    for n in range(len(verts2)):
        if n in fixed:
            continue
        ns = [pos[m] for m in nbrs[n]]
        if n in on_mid:
            ns += [pos[m] * np.array([-1, 1, 1]) for m in nbrs[n] if m not in on_mid]
        uv = to_uv(pos[n] + 0.5 * (np.mean(ns, 0) - pos[n]))
        if n in on_mid:
            uv[0] = 0.0
        new_pos[n] = surf(uv)[0]
    pos.update(new_pos)
print('HEAD after evening:  ' + quality(pos))

# ---- build the new mesh ----
bm = bmesh.new()
bm.from_mesh(me)
bm.verts.ensure_lookup_table()
bm.faces.ensure_lookup_table()
shape_layers = {k: bm.verts.layers.shape[k] for k in KEYS}
deform = bm.verts.layers.deform.verify()
uv_layer = bm.loops.layers.uv.active
sampled = {}         # new bm vert -> (old face, barycentric)


def add_vert(X):
    fi, bc = sample_old(X)
    tri = F[fi]
    local = X - OFF
    v = bm.verts.new(Vector(local))
    for k in KEYS[1:]:
        dlt = sum(bc[j] * KD[k][tri[j]] for j in range(3))
        if k == 'ShrinkHead' and SHRINK is not None:
            dlt = shrink_lin(X) + sum(bc[j] * (KD[k][tri[j]] - shrink_lin(P[tri[j]])) for j in range(3))
        v[shape_layers[k]] = Vector(local + dlt)
    w = sum(bc[j] * W[tri[j]] for j in range(3))
    w = np.where(w > 1e-4, w, 0)
    w = w / w.sum()
    for g, x in enumerate(w):
        if x > 0:
            v[deform][g] = float(x)
    sampled[v] = (fi, bc)
    return v


def uv_of(v, face=None):
    """A loop's UV: an old vertex keeps its own (from a kept face round it), a new one is placed in its old face."""
    if v in sampled:
        fi, bc = sampled[v]
        return Vector(sum(bc[j] * LUV[(fi, F[fi][j])] for j in range(3)))
    for l in v.link_loops:
        if l.face is not face:
            return l[uv_layer].uv.copy()
    raise ValueError('an old vertex with no face left round it')


old_faces = list(bm.faces)
old_verts = list(bm.verts)
idv = {}             # vertex id -> bm vert


def vert_of(vid):
    """The bm vertex of an id: an old one, or one made with its old vertices' values by their shares."""
    if vid[0] == 'o':
        return old_verts[vid[1]]
    if vid not in idv:
        X = pos_of[vid]
        local = X - OFF
        v = bm.verts.new(Vector(local))
        for k in KEYS[1:]:
            v[shape_layers[k]] = Vector(local + sum(w * KD[k][i] for i, w in combo[vid]))
        wts = sum(w * W[i] for i, w in combo[vid])
        for g, x in enumerate(wts):
            if x > 1e-6:
                v[deform][g] = float(x)
        idv[vid] = v
    return idv[vid]


# The kept faces that changed: the cut faces' pieces outside the line, and faces fanned round split loop edges.
for fi, ids in faces_now:
    if fi in kept and ids == kept[fi]:
        continue
    nf = bm.faces.new([vert_of(x) for x in ids])
    for l, x in zip(nf.loops, ids):
        l[uv_layer].uv = Vector(sum(w * LUV[(fi, i)] for i, w in combo[x]))
changed = {fi for fi, ids in faces_now if not (fi in kept and ids == kept[fi])}
bmesh.ops.delete(bm, geom=[old_faces[fi] for fi in range(len(F)) if fi in gone or fi in changed], context='FACES_ONLY')
bmesh.ops.delete(bm, geom=[old_verts[i] for i in inner], context='VERTS')
bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')


def loop_vert(k):
    return vert_of(loop[k % n_loop])


right, left = {}, {}
for n, t in enumerate(tags):
    if t[0] == 'loop':
        right[n] = loop_vert(t[1])
        left[n] = loop_vert((n_loop - t[1]) % n_loop)
    else:
        right[n] = add_vert(pos[n])
        left[n] = right[n] if n in on_mid else add_vert(pos[n] * np.array([-1, 1, 1]))
new_faces = []
for tri in tris:
    for vm in (right, left):
        vs = [vm[i] for i in tri]
        p = [np.array(v.co) for v in vs]
        if np.cross(p[1] - p[0], p[2] - p[0]) @ (np.mean(p, 0) + OFF - C) < 0:
            vs = vs[::-1]
        f = bm.faces.new(vs)
        for l in f.loops:
            l[uv_layer].uv = uv_of(l.vert, f)
        new_faces.append(f)

# Round off the small gene keys over the new face: interpolated, an old key's few moved vertices come out as the old
# facets drawn finer. A few passes round them; each key is then scaled back to its old greatest move. The loop and
# everything outside keep theirs.
face_verts = {v for f in new_faces for v in f.verts} - {loop_vert(k) for k in range(n_loop)}
for k in KEYS[1:]:
    if k == 'ShrinkHead' or KEY_SMOOTH == 0:
        continue
    lay = shape_layers[k]
    before = max(np.linalg.norm(np.array(v[lay]) - np.array(v.co)) for v in face_verts)
    if before < 1e-6:
        continue
    for it in range(KEY_SMOOTH):
        d = {v: np.array(v[lay]) - np.array(v.co) for v in bm.verts}
        for v in face_verts:
            avg = np.mean([d[e.other_vert(v)] for e in v.link_edges], 0)
            v[lay] = Vector(np.array(v.co) + 0.5 * d[v] + 0.5 * avg)
    after = max(np.linalg.norm(np.array(v[lay]) - np.array(v.co)) for v in face_verts)
    scale = min(before / after, 1.5)
    for v in face_verts:
        v[lay] = Vector(np.array(v.co) + scale * (np.array(v[lay]) - np.array(v.co)))
for v in bm.verts:                             # the Basis layer is the mesh itself
    v[shape_layers[KEYS[0]]] = v.co.copy()

bm.normal_update()
bm.to_mesh(me)
bm.free()
me.update()
print('HEAD new head: %d vertices, %d triangles (old %d, %d); the face %d triangles'
      % (len(me.vertices), len(me.polygons), len(P), len(F), len(new_faces)))

# ---- the hairline laid back on the new head ----
hl = bpy.data.objects.get('Hairline')
if hl is not None and hl.type == 'MESH':
    hm = np.array(hl.matrix_world)
    hinv = np.linalg.inv(hm)
    tree = BVHTree.FromPolygons([Vector(np.array(v.co) + OFF) for v in me.vertices], [tuple(p.vertices) for p in me.polygons])
    moved_most = 0.0
    for v in hl.data.vertices:
        X = hm[:3, :3] @ np.array(v.co) + hm[:3, 3]
        loc, n, fi, dist = tree.find_nearest(Vector(X))
        moved_most = max(moved_most, dist)
        v.co = Vector(hinv[:3, :3] @ np.array(loc) + hinv[:3, 3])
    print('HEAD hairline laid back on the new head (moved %.3f at most)' % moved_most)

if PLOT:
    np.savez(PLOT, verts=np.array(verts2), tris=np.array(tris), G=G, Gh=Gh, O=O)
bpy.ops.wm.save_as_mainfile(filepath=OUT, copy=True)
print('HEAD saved %s' % OUT)
