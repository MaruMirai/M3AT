"""Blender: the elbow's approved layout on both knees, from a knee_fan.py fit (2026-11-30).
  blender -b Models/v2body.blend --python anim_scripts/joint_lab/build_knee_fan.py -- <out.blend> <knee_fan.npz>
1. Ring B cut into the band between the knee ring A (375-383) and mid-shin (384-392): a new vertex on each straight
   edge, except the crease pair's (behind the knee), whose faces take A's own crease vertices (380, 381): one crease.
2. A's and B's vertices to the fit's places (the right side mirrored); shape keys and UVs read off the old surface
   (as apply_fit.py: keys by the old triangle's barycentrics, UVs off the nearest old triangle on the same island).
3. Weights: both rings' fronts wholly on knee_half.X, the crease pair wholly on knee_crease.X (and mid-shin's, if
   the fit set them).
4. Bones, as add_crease_bones.py's for the elbow: knee_half.X (child of the thigh at the knee, Copy Rotation 0.5
   from the shin), knee_crease.X (its child, a driver on local z, the bend's inner side: knee_push_gain *
   r * min(1/cos(b/2) - 1, knee_push_cap)) and knee_ref.X (no deform: the ankle's place were the shin straight, its
   distance from the real ankle 2 L sin(b/2)). knee_push_gain and knee_push_cap are custom properties on the rig.
Never saves over its input."""
import bpy, bmesh, sys, numpy as np
from mathutils import Vector, kdtree
from mathutils.bvhtree import BVHTree
from mathutils.geometry import closest_point_on_tri

argv = sys.argv[sys.argv.index('--') + 1:]
out, fit = argv[0], np.load(argv[1])
assert bpy.path.abspath(out) != bpy.data.filepath, 'never over the file it opened'
A = list(range(375, 384)); MS = list(range(384, 393))
AC = [int(i) for i in fit['AC']]; AM = [int(i) for i in fit['AM']]; BMf = [int(i) for i in fit['BM']]
newv = [tuple(int(x) for x in r) for r in fit['newv']]          # (A vertex, mid-shin vertex, fit's new number)
FV = fit['V']; FW = fit['W']; nV0 = min(i for a, b, i in newv)
MID = len(fit['x']) > 3

body = bpy.data.objects['Body']; me = body.data; rig = bpy.data.objects['metarig']
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
assert len(me.vertices) == nV0, 'not the body the fit was made on (%d vertices, fit %d)' % (len(me.vertices), nV0)
to_local = body.matrix_world.inverted()
V0 = [v.co.copy() for v in me.vertices]
assert all((to_local @ Vector(FV[i]) - V0[i]).length < 1e-4 for i in MS), 'mid-shin moved: not the fit\'s body'
kd = kdtree.KDTree(len(V0))
for i, p in enumerate(V0): kd.insert(p, i)
kd.balance()
def twin(i):
    co, k, dist = kd.find(Vector((-V0[i].x, V0[i].y, V0[i].z))); assert dist < 1e-4, (i, dist); return k

bm = bmesh.new(); bm.from_mesh(me)
bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
uv = bm.loops.layers.uv.active
keys = [bm.verts.layers.shape[k.name] for k in me.shape_keys.key_blocks]
dl = bm.verts.layers.deform.verify()
gi = {g.name: g.index for g in body.vertex_groups}
for s in 'LR':
    for n in ('knee_half.', 'knee_crease.'):
        if n + s not in gi: gi[n + s] = body.vertex_groups.new(name=n + s).index
deform = {b.name for b in rig.data.bones if b.use_deform} | {'knee_half.L', 'knee_half.R', 'knee_crease.L', 'knee_crease.R'}
DEF = {gi[n] for n in deform if n in gi}

# the old surface and its UV islands (as apply_fit.py)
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

# 1. the cut, each side
newvert = {}                                                      # (fit's new number, side) -> BMVert
for side in 'LR':
    m = (lambda i: i) if side == 'L' else twin
    bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
    Vb = {i: bm.verts[m(i)] for i in A + MS}
    pairs = list(zip(A, MS))
    band = [f for f in bm.faces if {v.index for v in f.verts} <= {m(i) for i in A + MS}
            and {v.index for v in f.verts} & {m(i) for i in A} and {v.index for v in f.verts} & {m(i) for i in MS}]
    assert len(band) == 18, (side, len(band))
    cut = {}
    for a, b, i in newv:
        va, vb = Vb[a], Vb[b]
        nv = bm.verts.new(va.co.lerp(vb.co, 0.3))
        for kl in keys: nv[kl] = va[kl].lerp(vb[kl], 0.3)
        cut[a] = nv; newvert[(i, side)] = nv
    for a in AC: cut[a] = Vb[a]
    faces = []
    for k in range(9):
        k0, k1 = A[k], A[(k + 1) % 9]; m0, m1 = MS[k], MS[(k + 1) % 9]
        tris = [f for f in band if {v.index for v in f.verts} <= {m(k0), m(k1), m(m0), m(m1)}]
        assert len(tris) == 2, (side, k)
        nrm = (tris[0].normal + tris[1].normal).normalized()
        u = {}
        for f in tris:
            for l in f.loops: u[l.vert.index] = l[uv].uv.copy()
        uk0, uk1, um0, um1 = u[m(k0)], u[m(k1)], u[m(m0)], u[m(m1)]
        uc0 = uk0 if k0 in AC else uk0.lerp(um0, 0.3); uc1 = uk1 if k1 in AC else uk1.lerp(um1, 0.3)
        for verts, uvs in (([cut[k1], Vb[k1], Vb[k0], cut[k0]], [uc1, uk1, uk0, uc0]),
                           ([Vb[m1], cut[k1], cut[k0], Vb[m0]], [um1, uc1, uc0, um0])):
            keep = [q for q in range(4) if verts[q] is not verts[q - 1]]
            if len(keep) < 3: continue
            faces.append(([verts[q] for q in keep], [uvs[q] for q in keep], nrm, tris[0]))
    old_edges = {e for f in band for e in f.edges}
    meta = [(t[3][isl], t[3].smooth, t[3].material_index) for t in faces]
    for f in band: bm.faces.remove(f)
    for e in old_edges:
        if e.is_valid and not e.link_faces: bm.edges.remove(e)
    for (verts, uvs, nrm, _), (island, smooth, mat) in zip(faces, meta):
        f = bm.faces.new(verts); f.normal_update()
        if f.normal.dot(nrm) < 0: f.normal_flip()
        for l in f.loops: l[uv].uv = uvs[[id(v) for v in verts].index(id(l.vert))]
        f[isl] = island; f.smooth = smooth; f.material_index = mat
bm.verts.index_update(); bm.verts.ensure_lookup_table()

# 2. places (left from the fit, right mirrored), keys and UVs off the old surface; 3. weights
def vert(i, side):
    if i >= nV0: return newvert[(i, side)]
    return bm.verts[i if side == 'L' else twin(i)]
def set_only(v, group):
    for g in [g for g in v[dl].keys() if g in DEF]: del v[dl][g]
    v[dl][gi[group]] = 1.0
moved = []
for i in AC + AM + BMf:
    p = to_local @ Vector(FV[i])
    for side in 'LR':
        q = p.copy()
        if side == 'R': q.x = -q.x
        v = vert(i, side); moved.append((v, q))
        set_only(v, ('knee_crease.' if i in AC else 'knee_half.') + side)
if MID:
    names = ['thigh', 'shin']
    for i in MS:
        for side in 'LR':
            v = vert(i, side); tot = sum(w for g, w in v[dl].items() if g in DEF) or 1.0
            for g in [g for g in v[dl].keys() if g in DEF]: del v[dl][g]
            sh = float(fit['x'][3])
            v[dl][gi['shin.' + side]] = sh * tot
            if sh < 1: v[dl][gi['thigh.' + side]] = (1 - sh) * tot
for v, q in moved:
    loc, n, ti, dist = bvh.find_nearest(q)
    cos, kco, _, _ = old[ti]; w = bary(loc, *cos)
    for kl, kc in zip(keys, kco): v[kl] = kc[0] * w[0] + kc[1] * w[1] + kc[2] * w[2]
    v[keys[0]] = q.copy(); v.co = q
for k in range(0, len(moved), 2):                                 # the right's keys: the left's mirrored
    a, b = moved[k][0], moved[k + 1][0]
    for kl in keys[1:]:
        c = a[kl].copy(); c.x = -c.x; b[kl] = c
for v, q in moved:
    for l in v.link_loops:
        best = None
        for tj in by_island.get(l.face[isl], []):
            Ap, Bp, Cp = old[tj][0]; p2 = closest_point_on_tri(q, Ap, Bp, Cp); dd = (p2 - q).length
            if best is None or dd < best[0]: best = (dd, tj)
        cos, _, tuv, _ = old[best[1]]; ww = bary(q, *cos)
        l[uv].uv = tuv[0] * ww[0] + tuv[1] * ww[1] + tuv[2] * ww[2]
        if best[0] > 0.05: print('UV far: vertex %d is %.3f off its island' % (v.index, best[0]))
bm.faces.layers.int.remove(isl)
bm.normal_update(); bm.to_mesh(me); bm.free(); me.update()
print('CUT AND PLACED: %d vertices, %d faces' % (len(me.vertices), len(me.polygons)))

# 4. the bones
bpy.context.view_layer.objects.active = rig; rig.hide_set(False); rig.select_set(True)
mirror = rig.data.use_mirror_x; rig.data.use_mirror_x = False
bpy.ops.object.mode_set(mode='EDIT')
eb = rig.data.edit_bones; length = {}
to_rig = rig.matrix_world.inverted().to_3x3()
for s in 'LR':
    flip = Vector((1, 1, 1)) if s == 'L' else Vector((-1, 1, 1))
    n = (to_rig @ (Vector(fit['n']) * flip)).normalized(); inner = (to_rig @ (Vector(fit['inner']) * flip)).normalized()
    sh, th = eb['shin.' + s], eb['thigh.' + s]
    length[s] = sh.length
    h = eb.new('knee_half.' + s); h.head = sh.head; h.tail = sh.head + (sh.tail - sh.head) * 0.2; h.roll = sh.roll
    h.parent = th; h.use_connect = False; h.use_deform = True
    c = eb.new('knee_crease.' + s); c.head = sh.head; c.tail = sh.head + n * 0.5; c.align_roll(inner)
    c.parent = h; c.use_connect = False; c.use_deform = True
    r = eb.new('knee_ref.' + s); r.head = sh.tail; r.tail = sh.tail + (sh.tail - sh.head) * 0.1
    r.parent = th; r.use_connect = False; r.use_deform = False
bpy.ops.object.mode_set(mode='OBJECT'); rig.data.use_mirror_x = mirror
rig['knee_push_gain'] = 1.0; rig['knee_push_cap'] = float(fit['cap'])
for k, top in (('knee_push_gain', 2.0), ('knee_push_cap', 20.0)):
    rig.id_properties_ui(k).update(min=0.0, max=top)
r = float(fit['r'])
for s in 'LR':
    con = rig.pose.bones['knee_half.' + s].constraints.new('COPY_ROTATION')
    con.target = rig; con.subtarget = 'shin.' + s; con.influence = 0.5
    con.target_space = con.owner_space = 'POSE'
    d = rig.pose.bones['knee_crease.' + s].driver_add('location', 2).driver
    d.type = 'SCRIPTED'
    v = d.variables.new(); v.name = 'd'; v.type = 'LOC_DIFF'
    for t, b in zip(v.targets, ('foot.' + s, 'knee_ref.' + s)):
        t.id = rig; t.bone_target = b
    for name in ('knee_push_gain', 'knee_push_cap'):
        v = d.variables.new(); v.name = name[10:]; v.type = 'SINGLE_PROP'
        v.targets[0].id = rig; v.targets[0].data_path = '["%s"]' % name
    # a simple expression (no **), or it does nothing with auto-run scripts off
    d.expression = 'gain*%.4f*min(1/sqrt(max(1-d*d/%.4f,0.0025))-1,cap)' % (r, (2 * length[s]) ** 2)
bpy.context.view_layer.update()
print('KNEE BONES r %.3f, shin %.3f: %s' % (r, length['L'], rig.animation_data.drivers[-1].driver.expression))
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
