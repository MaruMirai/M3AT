"""Blender: a fanned elbow on v2body2 (Maru's sketch, 2026-11-30): ring A (the 90-degree diagonal) kept; ring B moved
onto a line past A on the back, its crease vertices welded onto A's (no forearm ring left; the lower fan ring);
a new partial ring above A (the upper fan ring), all meeting at A's crease vertices.
  blender -b <in.blend> --python anim_scripts/joint_lab/build_fan.py -- <out.blend> <places.npz> <wUp> <wA> <wLo> <wCrease>
places.npz (fan_places.py): world places, left side, for the upper ring's new vertices (UP, one per A column but the
crease two) and for B's middle six (LO). The upper ring: the faces above A take the new vertices in place of A's back
six, and a strip joins them to A (quads, triangles at the crease ends). Shape keys and UVs of every moved or new
vertex are read off the old surface (the triangle it lies on; UVs per island, as apply_fit.py). Weights: forearm
share wUp / wA (A's crease two: wCrease) / wLo. Both sides; the right is the mirror. Never saves over its input."""
import bpy, bmesh, sys, numpy as np
from mathutils import Vector, kdtree
from mathutils.bvhtree import BVHTree
from mathutils.geometry import closest_point_on_tri

argv = sys.argv[sys.argv.index('--') + 1:]
out, places = argv[0], np.load(argv[1])
wUp, wA, wLo, wC = map(float, argv[2:6])
assert bpy.path.abspath(out) != bpy.data.filepath, 'never over the file it opened'
A = list(range(294, 302)); B = list(range(442, 450))
CREASE = (294, 301); MID = [295, 296, 297, 298, 299, 300]      # A's columns that get fan vertices
BMID = [443, 444, 445, 446, 447, 448]; BCREASE = {442: 294, 449: 301}

body = bpy.data.objects['Body']; me = body.data
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
to_local = body.matrix_world.inverted()
V0 = [v.co.copy() for v in me.vertices]
kd = kdtree.KDTree(len(V0))
for i, p in enumerate(V0): kd.insert(p, i)
kd.balance()
def twin(i):
    co, k, dist = kd.find(Vector((-V0[i].x, V0[i].y, V0[i].z))); assert dist < 1e-4, i; return k

rig = bpy.data.objects['metarig']
deform = [b.name for b in rig.data.bones if b.use_deform]
gi = {g.name: g.index for g in body.vertex_groups}
deform_idx = {gi[n] for n in deform if n in gi}

bm = bmesh.new(); bm.from_mesh(me)
bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
uv = bm.loops.layers.uv.active
keys = [bm.verts.layers.shape[k.name] for k in me.shape_keys.key_blocks]
dl = bm.verts.layers.deform.verify()

# UV islands and the old surface, before anything changes (as apply_fit.py)
isl = bm.faces.layers.int.new('jl_island')
parent = list(range(len(bm.faces)))
def find(a):
    while parent[a] != a: parent[a] = parent[parent[a]]; a = parent[a]
    return a
for e in bm.edges:
    fs = e.link_faces
    if len(fs) != 2: continue
    u0 = {l.vert.index: l[uv].uv.copy() for l in fs[0].loops if l.vert in e.verts}
    u1 = {l.vert.index: l[uv].uv.copy() for l in fs[1].loops if l.vert in e.verts}
    if all((u0[k] - u1[k]).length < 1e-5 for k in u0): parent[find(fs[0].index)] = find(fs[1].index)
for f in bm.faces: f[isl] = find(f.index)
old = []
for f in bm.faces:
    ls = list(f.loops)
    for k in range(1, len(ls) - 1):
        tri = (ls[0], ls[k], ls[k + 1])
        old.append(([l.vert.co.copy() for l in tri], [[l.vert[kl].copy() for l in tri] for kl in keys], [l[uv].uv.copy() for l in tri], f[isl]))
bvh = BVHTree.FromPolygons([c for t in old for c in t[0]], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(old))])
by_island = {}
for ti, t in enumerate(old): by_island.setdefault(t[3], []).append(ti)
def bary(p, a, b, c):
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11, d20, d21 = v0.dot(v0), v0.dot(v1), v1.dot(v1), v2.dot(v0), v2.dot(v1)
    den = d00 * d11 - d01 * d01; v = (d11 * d20 - d01 * d21) / den; w = (d00 * d21 - d01 * d20) / den
    return 1 - v - w, v, w

def set_share(v, w, side):
    up, fo = gi['upper_arm.' + side], gi['forearm.' + side]
    dv = v[dl]
    tot = sum(x for g, x in dv.items() if g in deform_idx) or 1.0
    rest = {g: x for g, x in dv.items() if g in deform_idx and g != fo}; rsum = sum(rest.values())
    for g in list(dv.keys()):
        if g in deform_idx: del dv[g]
    if rsum > 0:
        for g, x in rest.items():
            if x * (1 - w) * tot / rsum > 1e-4: dv[g] = x * (1 - w) * tot / rsum
    elif w < 1: dv[up] = (1 - w) * tot
    if w > 0: dv[fo] = w * tot

REFS = {}
for side in ('L', 'R'):
    m = (lambda i: i) if side == 'L' else twin
    REFS[side] = {i: bm.verts[m(i)] for i in A + B}

placed = []   # (vert, local place): keys and UVs read for these at the end
for side in ('L', 'R'):
    R = REFS[side]
    Bset = {R[i] for i in B}
    a_mid = {R[i]: i for i in MID}
    # the faces above A: touching A's back six, none of B
    up_faces = [f for f in bm.faces if set(f.verts) & set(a_mid) and not set(f.verts) & Bset]
    # the new upper ring: a copy of each of A's back six, moved to its place at the end
    W = {}
    for k, i in enumerate(MID):
        a = R[i]; nv = bm.verts.new(a.co)
        for kl in keys: nv[kl] = a[kl].copy()
        for g, x in a[dl].items(): nv[dl][g] = x
        W[i] = nv
        p = to_local @ Vector(places['UP'][k])
        if side == 'R': p.x = -p.x
        placed.append((nv, p))
    # the faces above A now hold the new ring in place of A's back six
    for f in up_faces:
        vs = [W[a_mid[v]] if v in a_mid else v for v in f.verts]
        uvs = [l[uv].uv.copy() for l in f.loops]; mat = f.material_index; sm = f.smooth; il = f[isl]
        bm.faces.remove(f)
        nf = bm.faces.new(vs); nf.material_index = mat; nf.smooth = sm; nf[isl] = il
        for l, u in zip(nf.loops, uvs): l[uv].uv = u
    # the strip between the new ring and A: per neighbouring pair of A's columns, a quad, or a triangle at a crease end
    for k in range(len(A)):
        i0, i1 = A[k], A[(k + 1) % len(A)]
        if i0 in CREASE and i1 in CREASE: continue        # the crease edge itself: no strip there
        a0, a1 = R[i0], R[i1]
        w0 = W.get(i0, a0); w1 = W.get(i1, a1)
        vs = [a0, a1, w1, w0]
        vs = [v for n, v in enumerate(vs) if v not in vs[:n]]
        nf = bm.faces.new(vs)
        # wind it to match the face above, which holds the edge w0-w1 the other way round
        g = [x for x in w0.link_faces if x is not nf and w1 in x.verts]
        if g:
            lg = [l for l in g[0].loops if l.vert is w0][0]
            ln = [l for l in nf.loops if l.vert is w0][0]
            if (lg.link_loop_next.vert is w1) == (ln.link_loop_next.vert is w1): nf.normal_flip()
            nf[isl] = g[0][isl]
        nf.smooth = True
    # the lower ring: B's middle six to their places, its crease two welded onto A's
    for k, i in enumerate(BMID):
        p = to_local @ Vector(places['LO'][k])
        if side == 'R': p.x = -p.x
        placed.append((R[i], p))
    bmesh.ops.weld_verts(bm, targetmap={R[b]: R[a] for b, a in BCREASE.items()})
    for i in MID: set_share(W[i], wUp, side)
    for i in A: set_share(R[i], wC if i in CREASE else wA, side)
    for i in BMID: set_share(R[i], wLo, side)
    print('SIDE %s: %d faces above A rebuilt, 6 new vertices, B pinched' % (side, len(up_faces)))

# keys and UVs off the old surface
for v, q in placed:
    loc, n, ti, dist = bvh.find_nearest(q)
    cos, kco, _, _ = old[ti]; w = bary(loc, *cos)
    for kl, kc in zip(keys, kco): v[kl] = kc[0] * w[0] + kc[1] * w[1] + kc[2] * w[2]
    v[keys[0]] = q.copy(); v.co = q
for v, q in placed:
    for l in v.link_loops:
        best = None
        for tj in by_island.get(l.face[isl], []):
            Ap, Bp, Cp = old[tj][0]; p2 = closest_point_on_tri(q, Ap, Bp, Cp); dd = (p2 - q).length
            if best is None or dd < best[0]: best = (dd, tj)
        if best:
            cos, _, tuv, _ = old[best[1]]; ww = bary(q, *cos)
            l[uv].uv = tuv[0] * ww[0] + tuv[1] * ww[1] + tuv[2] * ww[2]
# the strip's corners at A: A's own UV in the strip's island
for f in bm.faces:
    for l in f.loops:
        if l.vert in {REFS[s][i] for s in REFS for i in A} and l[uv].uv.length == 0:
            src = [x for x in l.vert.link_loops if x.face is not f and x.face[isl] == f[isl]]
            if src: l[uv].uv = src[0][uv].uv.copy()
bm.faces.layers.int.remove(isl)
# edges the rebuilt faces no longer use (A's back six to the ring above)
for e in [e for e in bm.edges if not e.link_faces]: bm.edges.remove(e)
bm.normal_update()
bm.to_mesh(me); bm.free(); me.update()
print('BUILT %d vertices, %d faces' % (len(me.vertices), len(me.polygons)))
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
