"""Blender: split the hip ring (left 348-356, right 148-156: where each leg meets the trunk) into two rings, one either
side of where it was, so the hips can be shaped and rounded (Maru, 2026-12-03).

blender -b <in.blend> --python anim_scripts/thigh_ring/split_hip_ring.py -- <out.blend> [up] [down] [--drop-old] [--curve] [--round] [--pull]

up:   how far the upper ring goes towards the trunk, as a share of the way from the old ring to the surface point
      above it in the same column (about 1.3-1.5 cells up), default 0.35
down: how far the lower ring goes towards the mid-thigh ring (357-365, about 3 cells down), default 0.2

Topology: the old ring's vertices (keeping their numbers) become the upper ring, still joined to the trunk above;
new vertices (appended, the left's first) make the lower ring, which takes over the band down to the mid-thigh ring;
a strip of 18 triangles a side joins the two, each column's diagonal the same way round as the band below's.

Places (default, since Maru found the column curves left the upper ring a little inset in places): each new vertex
starts at its flat place on the old surface (upper: on the trunk face the column runs into, UP of the way to its far
edge; lower: on the edge down to the mid-thigh ring, DOWN of the way) and is lifted onto that face's point-normal
(PN) triangle: the cubic patch through the face's corners that meets each corner's smooth-shading normal, i.e. the
surface the shading draws. So the rings follow the body's curve round the leg as well as down it. It is worked out
for every shape key from that key's own positions and angle-weighted normals, so each body shape gets its own curve
(mirror-exact where the key is).
--pull (proposed 2026-12-03 for the dip Maru found at 264): the upper ring is pulled in, along its normal and never out, onto the centripetal
Catmull-Rom curve down its column (two trunk vertices above, the lower ring, the mid-thigh ring) wherever it lies
outside it. Only the outer columns move: there the ring stood out past the line from the waist, leaving the trunk
vertex above it (264, right 64) a dip in the hip's side line.
--round (tried 2026-12-03; Maru: the inner changes can roll back): the upper ring is pushed out, along its normal and never in, onto the centripetal
Catmull-Rom curve down its column (two trunk vertices above, the lower ring, the mid-thigh ring) wherever it lies
inside it: the old ring sat in the groin crease at the front and the buttock fold at the back, and moving it up
had carried part of those folds onto the lower belly and the buttock (Maru: "slightly too inset in some places").
The lower ring keeps the folds. Done for each key on its own positions.
--curve, the first placing: each column is a curve through P (the surface point above: the upward line, the column's own direction
continued, run across the face of the trunk it enters, to that face's far edge), R (the old ring), L (the mid-thigh
ring) and B (the mean of L's neighbours on the ring below), parameterised by length at rest. The upper ring sits on
the parabola through P, R and L; the lower on the cubic Hermite from R to L (three-point tangents). So both stay on a
smooth line through the hip and its widest line is kept, not chamfered as sliding along the faces would. Every
place is a fixed weighted sum of mesh vertices worked out once on the rest shape, and every shape key takes the
same sum of its own points, so keys stay consistent with each other and mirror-exact.
Weights: the plain lerp along the column (no curve, so none go below zero): upper R to P, lower R to L. Mask groups
(-Pants, bodyselectnohands...) only where every vertex it is made from has them.
UVs are left as copies; run unwrap_pawn.py --save after, as after any remesh. Body is put in Object Mode first."""
import bpy, bmesh, sys, os
import numpy as np
from mathutils import Vector, kdtree

args = sys.argv[sys.argv.index('--') + 1:]
out = os.path.abspath(args[0]); nums = [float(a) for a in args[1:] if not a.startswith('--')]
UP, DOWN = (nums + [0.35, 0.2][len(nums):])[:2]
CURVE = '--curve' in args; ROUND = '--round' in args; PULL = '--pull' in args
assert out != os.path.abspath(bpy.data.filepath), 'never over the file it opened'
body = bpy.data.objects['Body']; me = body.data; rig = bpy.data.objects['metarig']
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
if '--drop-old' in args:
    for n in ('Male_old', 'Female_old'):
        kb = me.shape_keys.key_blocks.get(n)
        if kb: body.shape_key_remove(kb); print('dropped key', n)
TOP, LOW = list(range(348, 357)), list(range(357, 366))   # the left's hip and mid-thigh rings, column by column
assert len(me.vertices) == 486, 'expects the unsplit v2 body (486 vertices)'
deform = {b.name for b in rig.data.bones if b.use_deform}
names = {g.index: g.name for g in body.vertex_groups}
kd = kdtree.KDTree(len(me.vertices))
for v in me.vertices: kd.insert(v.co, v.index)
kd.balance()
def mirror(i):
    c, j, d = kd.find(me.vertices[i].co * Vector((-1, 1, 1))); assert d < 1e-5, (i, d); return j

bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
shapes = [bm.verts.layers.shape[k] for k in bm.verts.layers.shape.keys()]
dl = bm.verts.layers.deform.active; uvs = [bm.loops.layers.uv[k] for k in bm.loops.layers.uv.keys()]
old = list(bm.verts)

def combos(A, Lw):
    """For each column: (upper ring sum, lower ring sum, upper weight sum, lower weight sum), each {vertex: coefficient}."""
    ring = set(A); res = []
    for i, (R, L) in enumerate(zip(A, Lw)):
        # P: the column's direction continued up, run across the trunk face it enters
        u = R.co - L.co; best = None
        for f in R.link_faces:
            o = [v for v in f.verts if v is not R]
            if L in o or any(v in Lw for v in o): continue   # the band below
            a, b = o; n = R.normal; flat = lambda d: d - n * d.dot(n)   # all in R's tangent plane, so the fan has no gaps
            M = np.array([list(flat(a.co - R.co)), list(flat(b.co - R.co))]).T
            st = np.linalg.lstsq(M, np.array(list(flat(u))), rcond=None)[0]
            if best is None or st.min() > best[4]: best = (a, b, max(st[0], 0), max(st[1], 0), st.min())
        a, b, s, t, worst = best
        if worst < -1e-6: print('COLUMN %d: the upward line misses the trunk faces (%.3f); nearest edge taken' % (R.index, worst))
        P = {a: s / (s + t), b: t / (s + t)}
        below = [v for v in {e.other_vert(L) for e in L.link_edges} if v.co.z < L.co.z - 0.3]
        B = {v: 1 / len(below) for v in below}
        pt = lambda c: sum((v.co * w for v, w in c.items()), Vector())
        p, r, l, bb = pt(P), R.co, L.co, pt(B)
        L0, L1, L2 = (r - p).length, (l - r).length, (bb - l).length
        # upper ring: parabola through P(-L0), R(0), L(L1), at -UP*L0
        x = -UP * L0; xs = (-L0, 0.0, L1)
        lag = [np.prod([(x - xs[m]) / (xs[k] - xs[m]) for m in range(3) if m != k]) for k in range(3)]
        up = {}
        for c, w in ((P, lag[0]), ({R: 1.0}, lag[1]), ({L: 1.0}, lag[2])):
            for v, k in c.items(): up[v] = up.get(v, 0) + w * k
        # lower ring: cubic Hermite R(0) to L(L1), three-point tangents, at DOWN*L1
        def tangent(cp, cm, cn, hm, hn):   # derivative at the middle point of (prev, mid, next), spacings hm, hn
            d = {}
            for c, w in ((cp, -hn / (hm * (hm + hn))), (cm, (hn - hm) / (hm * hn)), (cn, hm / (hn * (hm + hn)))):
                for v, k in c.items(): d[v] = d.get(v, 0) + w * k
            return d
        mR = tangent(P, {R: 1.0}, {L: 1.0}, L0, L1); mL = tangent({R: 1.0}, {L: 1.0}, B, L1, L2)
        s_ = DOWN; h00, h10, h01, h11 = 2*s_**3 - 3*s_**2 + 1, s_**3 - 2*s_**2 + s_, -2*s_**3 + 3*s_**2, s_**3 - s_**2
        lo = {}
        for c, w in (({R: 1.0}, h00), (mR, h10 * L1), ({L: 1.0}, h01), (mL, h11 * L1)):
            for v, k in c.items(): lo[v] = lo.get(v, 0) + w * k
        wu = {R: 1 - UP}; [wu.__setitem__(v, wu.get(v, 0) + UP * k) for v, k in P.items()]
        wl = {R: 1 - DOWN, L: DOWN}
        res.append((up, lo, wu, wl))
    return res

def normals(P, faces):
    """Angle-weighted vertex normals (as Blender's smooth shading) of positions P over the unsplit mesh's triangles."""
    N = np.zeros_like(P)
    for f in faces:
        for k in range(3):
            a, b, c = P[f[k]], P[f[(k + 1) % 3]], P[f[(k + 2) % 3]]
            e1, e2 = b - a, c - a; n = np.cross(e1, e2); ln = np.linalg.norm(n)
            if ln < 1e-12: continue
            ang = np.arccos(np.clip(e1.dot(e2) / (np.linalg.norm(e1) * np.linalg.norm(e2)), -1, 1))
            N[f[k]] += n / ln * ang
    return N / np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]
FACES = [[v.index for v in f.verts] for f in bm.faces]
LAYERS = [np.array([list(v[l]) for v in old]) for l in shapes]   # every key's positions, unsplit
NORMALS = [normals(P, FACES) for P in LAYERS]
BASIS = list(bm.verts.layers.shape.keys()).index(me.shape_keys.reference_key.name)
def pn(idx, bary, P, N):
    """The point at barycentrics bary on the PN triangle over vertices idx (two for an edge: its cubic)."""
    if len(idx) == 2: idx, bary = list(idx) + [idx[0]], list(bary) + [0.0]
    p = [P[i] for i in idx]; n = [N[i] for i in idx]
    def b(i, j): return (2 * p[i] + p[j] - (p[j] - p[i]).dot(n[i]) * n[i]) / 3
    b210, b120, b021, b012, b102, b201 = b(0, 1), b(1, 0), b(1, 2), b(2, 1), b(2, 0), b(0, 2)
    E = (b210 + b120 + b021 + b012 + b102 + b201) / 6; V = (p[0] + p[1] + p[2]) / 3; b111 = E + (E - V) / 2
    u, v, w = bary
    return (p[0] * u**3 + p[1] * v**3 + p[2] * w**3 + 3 * b210 * u*u*v + 3 * b120 * u*v*v + 3 * b201 * u*u*w
            + 3 * b021 * v*v*w + 3 * b102 * u*w*w + 3 * b012 * v*w*w + 6 * b111 * u*v*w)
def place_pn(c):
    idx = [v.index for v in c]; bary = [c[v] for v in c]
    sh = [Vector(pn(idx, bary, P, N)) for P, N in zip(LAYERS, NORMALS)]
    return sh[BASIS], sh
def place(c):
    co = sum((v.co * k for v, k in c.items()), Vector()); sh = [sum((v[l] * k for v, k in c.items()), Vector()) for l in shapes]
    return co, sh
def weights(c):
    out = {}; groups = set().union(*[set(v[dl].keys()) for v in c])
    for g in groups:
        if names[g] in deform: w = sum(v[dl].get(g, 0.0) * k for v, k in c.items())
        else: w = sum(v[dl][g] * k for v, k in c.items()) if all(g in v[dl] for v in c) else 0.0
        if w > 1e-6: out[g] = w
    return out

report = []; columns = []
for side in 'LR':
    A = [old[i if side == 'L' else mirror(i)] for i in TOP]; Lw = [old[i if side == 'L' else mirror(i)] for i in LOW]
    C = combos(A, Lw)   # all worked out on the unsplit mesh, before anything moves
    def up_from(a, r):   # the neighbour of a that best continues the line from r through a, upwards
        d = (a.co - r.co).normalized()
        return max([e.other_vert(a) for e in a.link_edges if e.other_vert(a) not in sa0 | sl0 and e.other_vert(a) is not r],
                   key=lambda j: (j.co - a.co).normalized().dot(d))
    sa0, sl0 = set(A), set(Lw)
    AB = [up_from(R, L) for R, L in zip(A, Lw)]; AB2 = [up_from(a, R) for a, R in zip(AB, A)]
    if CURVE: newpl = [(place(up), place(lo), weights(wu), weights(wl)) for up, lo, wu, wl in C]
    else: newpl = [(place_pn(wu), place_pn(wl), weights(wu), weights(wl)) for up, lo, wu, wl in C]
    sa, sl = set(A), set(Lw)
    band = [f for f in {f for v in A for f in v.link_faces} if set(f.verts) <= sa | sl and not set(f.verts) <= sa]
    assert len(band) == 18, len(band)
    # how each ring edge runs in the band face below it, and each column's diagonal
    run = {}; diag = {}
    for j in range(9):
        k = (j + 1) % 9
        f = next(f for f in band if A[j] in f.verts and A[k] in f.verts); vs = list(f.verts)
        run[j] = vs[(vs.index(A[j]) + 1) % 3] is A[k]; diag[j] = Lw[k] in f.verts
    N = []
    for (co, sh), _, _, wl in newpl: pass
    for i, R in enumerate(A):
        (_, _), (lco, lsh), _, wl = newpl[i]
        v = bm.verts.new(lco);
        for l, x in zip(shapes, lsh): v[l] = x
        for g, w in wl.items(): v[dl][g] = w
        N.append(v)
    sub = dict(zip(A, N))
    for f in band:   # the band now hangs from the lower ring
        nf = bm.faces.new([sub.get(v, v) for v in f.verts], f)
        for l, lo in zip(nf.loops, f.loops):
            for u in uvs: l[u].uv = lo[u].uv
    bmesh.ops.delete(bm, geom=band, context='FACES_ONLY')
    for e in [e for v in A for e in v.link_edges if not e.link_faces]: bm.edges.remove(e)
    for j in range(9):   # the strip between the rings
        k = (j + 1) % 9; p, q = A, N
        tris = ((p[j], p[k], q[k]), (p[j], q[k], q[j])) if diag[j] else ((p[j], p[k], q[j]), (p[k], q[k], q[j]))
        like = bm.edges.get((A[j], A[k])).link_faces[0]   # the trunk face above: its settings (smooth shading, material)
        for tri in tris: bm.faces.new(tri if run[j] else tri[::-1], like)
    for i, R in enumerate(A):   # the old ring moves up, last, as every sum was taken on the unsplit mesh
        (uco, ush), _, wu, _ = newpl[i]
        R.co = uco
        for l, x in zip(shapes, ush): R[l] = x
        for g in list(R[dl].keys()): del R[dl][g]
        for g, w in wu.items(): R[dl][g] = w
    columns.append((A, N, Lw, AB, AB2))
    report.append('SIDE %s: upper ring %s, lower ring %d-%d' % (side, [v.index for v in A], N[0].index, N[-1].index))
assert all(len(e.link_faces) == 2 for e in bm.edges), 'not closed'
def catmull(p0, p1, p2, p3, f, alpha=0.5):   # centripetal Catmull-Rom, f of the way from p1 to p2
    t1 = np.linalg.norm(p1 - p0)**alpha; t2 = t1 + np.linalg.norm(p2 - p1)**alpha; t3 = t2 + np.linalg.norm(p3 - p2)**alpha; t0 = 0.0
    t = t1 + f * (t2 - t1)
    A1 = ((t1 - t) * p0 + (t - t0) * p1) / (t1 - t0); A2 = ((t2 - t) * p1 + (t - t1) * p2) / (t2 - t1); A3 = ((t3 - t) * p2 + (t - t2) * p3) / (t3 - t2)
    B1 = ((t2 - t) * A1 + (t - t0) * A2) / (t2 - t0); B2 = ((t3 - t) * A2 + (t - t1) * A3) / (t3 - t1)
    return ((t2 - t) * B1 + (t - t1) * B2) / (t2 - t1)
if ROUND or PULL:
    bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
    F = np.array([[v.index for v in f.verts] for f in bm.faces]); pushes = []
    for li, l in enumerate(shapes):
        X = np.array([list(v[l]) for v in bm.verts])
        Nn = np.zeros_like(X); fn = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]])
        for k in range(3): np.add.at(Nn, F[:, k], fn)
        Nn /= np.maximum(np.linalg.norm(Nn, axis=1), 1e-12)[:, None]
        for A, N, Lw, AB, AB2 in columns:
            for u, lo, low, a, a2 in zip(A, N, Lw, AB, AB2):
                pu = X[u.index]; pa = X[a.index]; plo = X[lo.index]
                f = np.linalg.norm(pa - pu) / (np.linalg.norm(pa - pu) + np.linalg.norm(pu - plo))
                c = catmull(X[a2.index], pa, plo, X[low.index], f)
                k = float((c - pu) @ Nn[u.index])   # + : the curve is outside the ring vertex
                k = (max(k, 0.0) if ROUND else 0.0) + (min(k, 0.0) if PULL else 0.0)
                if k != 0:
                    u[l] = Vector(pu + k * Nn[u.index])
                    if li == BASIS: u.co = u[l]
                pushes.append(k)
    print('%s: upper ring moved onto the column curve; most %.3f, mean %.3f over every key' % ('+'.join(n for n, on in (('ROUND', ROUND), ('PULL', PULL)) if on), max(map(abs, pushes)), np.mean(np.abs(pushes))))
bm.normal_update()
bm.to_mesh(me); bm.free(); me.update()
print('\n'.join(report)); print('SPLIT (%s) up %.2f down %.2f: %d vertices, %d faces' % ('column curves' if CURVE else 'PN triangles', UP, DOWN, len(me.vertices), len(me.polygons)))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=False)
