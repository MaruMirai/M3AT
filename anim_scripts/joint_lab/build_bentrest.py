"""Blender: Maru's bent-rest fanned elbow (2026-11-30) from a fanrest.py fit, for looking at: rings A (294-301) and B
(442-449) share one crease (B's crease two welded onto A's), placed as fitted; the mesh and every shape key bent at
REST degrees as a modeller would (A on the upper arm, B on the forearm, the crease half and half) and the forearm
chain's rest bones turned to match; then the fitted weights. A preview only: the clips are made on the straight
rest, so a file like this needs a bind pose apart from the rest pose before it can be exported (dev_notes).
  blender -b <in.blend> --python anim_scripts/joint_lab/build_bentrest.py -- <out.blend> <fanrest.npz> <frame.npz> <rest degrees>
Both sides (the right mirrored). Never saves over its input."""
import bpy, bmesh, sys, math, numpy as np
from mathutils import Vector, Matrix, kdtree
from mathutils.bvhtree import BVHTree
from mathutils.geometry import closest_point_on_tri

argv = sys.argv[sys.argv.index('--') + 1:]
out = argv[0]; fit = np.load(argv[1]); fr = np.load(argv[2]); REST = float(argv[3])
assert bpy.path.abspath(out) != bpy.data.filepath, 'never over the file it opened'
A = list(range(294, 302)); B = list(range(442, 450)); CREASE = [294, 301]; AM = [295, 296, 297, 298, 299, 300]
BM = [443, 444, 445, 446, 447, 448]; WELD = {442: 294, 449: 301}
CHAIN = ['forearm', 'hand', 'hand.%s.001', 'hand.%s.002', 'thumb', 'thumb.%s.001']

body = bpy.data.objects['Body']; me = body.data; rig = bpy.data.objects['metarig']
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
to_local = body.matrix_world.inverted(); to_world = body.matrix_world
V0 = [v.co.copy() for v in me.vertices]
kd = kdtree.KDTree(len(V0))
for i, p in enumerate(V0): kd.insert(p, i)
kd.balance()
def twin(i):
    co, k, dist = kd.find(Vector((-V0[i].x, V0[i].y, V0[i].z))); assert dist < 1e-4, i; return k
gi = {g.name: g.index for g in body.vertex_groups}
names = None
deform = [b.name for b in rig.data.bones if b.use_deform]

bm = bmesh.new(); bm.from_mesh(me)
bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
uv = bm.loops.layers.uv.active
keys = [bm.verts.layers.shape[k.name] for k in me.shape_keys.key_blocks]
dl = bm.verts.layers.deform.verify()

# the old surface, its UV islands (as apply_fit.py)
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

# 1. the rings to their straight places (left from the fit, right mirrored); keys and UVs off the old surface
moved = []
for i in CREASE + AM + BM:
    p = to_local @ Vector(fit['V'][i])
    moved.append((bm.verts[i], p))
    q = p.copy(); q.x = -q.x
    moved.append((bm.verts[twin(i)], q))
for v, q in moved:
    loc, n, ti, dist = bvh.find_nearest(q)
    cos, kco, _, _ = old[ti]; w = bary(loc, *cos)
    for kl, kc in zip(keys, kco): v[kl] = kc[0] * w[0] + kc[1] * w[1] + kc[2] * w[2]
    v[keys[0]] = q.copy(); v.co = q
for v, q in moved:
    for l in v.link_loops:
        best = None
        for tj in by_island.get(l.face[isl], []):
            Ap, Bp, Cp = old[tj][0]; p2 = closest_point_on_tri(q, Ap, Bp, Cp); dd = (p2 - q).length
            if best is None or dd < best[0]: best = (dd, tj)
        if best:
            cos, _, tuv, _ = old[best[1]]; ww = bary(q, *cos)
            l[uv].uv = tuv[0] * ww[0] + tuv[1] * ww[1] + tuv[2] * ww[2]
bm.faces.layers.int.remove(isl)

# 2. the bend: every vertex and every key turned by its share of REST about the elbow (the modeller's clean bend:
# A on the upper arm, B on the forearm, the crease half and half; the rest by their forearm-chain weight)
J = to_local @ Vector(fr['J']); ax = (to_local.to_3x3() @ Vector(fr['axis'])).normalized()
chain_names = lambda s: [c % s if '%s' in c else c + '.' + s for c in CHAIN]
DEFORM = {gi[n] for n in deform if n in gi}
def chain_share(v, s):
    """The vertex's forearm-chain share of its bone weights, both counted over deforming bones only."""
    dv = v[dl]; tot = sum(x for g, x in dv.items() if g in DEFORM)
    if tot <= 0: return 0.0
    ch = {gi[n] for n in chain_names(s) if n in gi} & DEFORM
    return min(1.0, sum(x for g, x in dv.items() if g in ch) / tot)
fixed = {}
for i in A: fixed[i] = 0.0
for i in BM: fixed[i] = 1.0
for i in CREASE: fixed[i] = 0.5
fixed.update({twin(i): w for i, w in list(fixed.items())})
for v in bm.verts:
    s = 'L' if v.co.x > 0 else 'R'
    w = fixed.get(v.index, chain_share(v, s))
    if w <= 0: continue
    axs = ax if s == 'L' else Vector((ax.x, -ax.y, -ax.z))       # mirrored turn: an axis flips but for its x
    Js = J if s == 'L' else Vector((-J.x, J.y, J.z))
    R = Matrix.Rotation(math.radians(REST), 3, axs)
    for kl in keys:
        c = v[kl]; v[kl] = c + w * ((R @ (c - Js)) + Js - c)
    v.co = v[keys[0]].copy()

# 3. the fitted weights (bone groups only), right mirrored
W = fit['W']
dnames = [n for n in deform]
names = [str(n) for n in np.load(argv[2].replace('frame.npz', 'v22new.npz'))['names']] if False else None
for i in CREASE + AM + BM:
    for side, vi in (('L', i), ('R', twin(i))):
        v = bm.verts[vi]
        fo = gi['forearm.' + side]; up = gi['upper_arm.' + side]
        w = float(fit['x'][5] if i in CREASE else fit['x'][3] if i in AM else fit['x'][4])
        dv = v[dl]; tot = sum(x for g, x in dv.items() if body.vertex_groups[g].name in deform) or 1.0
        for g in [g for g in dv.keys() if body.vertex_groups[g].name in deform]: del dv[g]
        if w < 1: dv[up] = (1 - w) * tot
        if w > 0: dv[fo] = w * tot

# 4. the weld: B's crease onto A's, both sides
bm.verts.ensure_lookup_table()
bmesh.ops.weld_verts(bm, targetmap={bm.verts[b]: bm.verts[a] for b, a in list(WELD.items()) + [(twin(b), twin(a)) for b, a in WELD.items()]})
for e in [e for e in bm.edges if not e.link_faces]: bm.edges.remove(e)
bm.normal_update(); bm.to_mesh(me); bm.free(); me.update()

# 5. the rig: the forearm chain's rest turned by REST about the elbow
bpy.context.view_layer.objects.active = rig; rig.hide_set(False)
mirror = rig.data.use_mirror_x; rig.data.use_mirror_x = False
bpy.ops.object.mode_set(mode='EDIT')
to_rig = rig.matrix_world.inverted()
Jw = to_world @ J
for s in ('L', 'R'):
    axw = (to_world.to_3x3() @ (ax if s == 'L' else Vector((ax.x, -ax.y, -ax.z)))).normalized()
    Jr = to_rig @ (Jw if s == 'L' else Vector((-Jw.x, Jw.y, Jw.z)))
    R = Matrix.Rotation(math.radians(REST), 3, to_rig.to_3x3() @ axw)
    # every new head and tail from the old ones first: a connected bone's head is its parent's tail, so turning
    # them one at a time would turn the joints twice
    ebs = [rig.data.edit_bones[n] for n in chain_names(s) if n in rig.data.edit_bones]
    new = [(eb, R @ (eb.head - Jr) + Jr, R @ (eb.tail - Jr) + Jr, R @ eb.z_axis) for eb in ebs]
    for eb, h, t, z in new:
        eb.head = h; eb.tail = t
    for eb, h, t, z in new:
        eb.head = h; eb.tail = t; eb.align_roll(z)
bpy.ops.object.mode_set(mode='OBJECT'); rig.data.use_mirror_x = mirror
print('BENT %g degrees: %d vertices, %d faces' % (REST, len(me.vertices), len(me.polygons)))
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
