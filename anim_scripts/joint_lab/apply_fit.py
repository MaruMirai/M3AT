"""Blender: writes joint_lab fits (fitjoint.py / kneering.py .npz) into a copy of a body, both sides.
  blender -b <in.blend> --python anim_scripts/joint_lab/apply_fit.py -- <out.blend> <data.npz> <fit.npz> [<fit.npz> ...]
data.npz is b_export.py's dump of in.blend (the fits' vertex numbers and bone order). Each fit's V (world, left side)
and W are set on the vertices it changed, and mirrored onto their twins on the other side with .L/.R swapped.
A kneering fit (it has newv: rows of upper ring vertex, lower ring vertex, new vertex number) first cuts its ring into
the body on both sides: the band of triangles between the two rings is replaced by quads split at the new vertices.
Moved vertices stay on the old surface, so each shape key's place for one is read off the old surface too (the old
Basis triangle the new place lies on, the same barycentrics in each key), and each corner's UV off the nearest old
triangle on the same UV island (corners on a seam keep their own island). Never saves over in.blend."""
import bpy, bmesh, sys, re, numpy as np
from mathutils import Vector, kdtree
from mathutils.bvhtree import BVHTree
from mathutils.geometry import closest_point_on_tri

argv = sys.argv[sys.argv.index('--') + 1:]
out, data_path, fits = argv[0], argv[1], argv[2:]
assert bpy.path.abspath(out) != bpy.data.filepath, 'never over the file it opened'
data = np.load(data_path)
names = [str(n) for n in data['names']]
SIDE = re.compile(r'(?<=[._])([LR])(?=$|[._])')
flip = lambda n: SIDE.sub(lambda m: {'L': 'R', 'R': 'L'}[m.group(1)], n)
CUT_AT = 0.35     # kneering.py's fraction along each straight edge (only the starting place: the fit moves them)

body = bpy.data.objects['Body']; me = body.data
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
to_local = body.matrix_world.inverted()
V0 = np.array([tuple(v.co) for v in me.vertices])
assert np.allclose(V0, np.array([tuple(to_local @ Vector(p)) for p in data['V']]), atol=1e-5), 'data.npz is not this body'
kd = kdtree.KDTree(len(V0))
for i, p in enumerate(V0): kd.insert(p, i)
kd.balance()
def twin(i):
    p = V0[i]; co, j, dist = kd.find((-p[0], p[1], p[2]))
    assert dist < 0.35, 'no twin for %d' % i
    if dist > 1e-4 and i not in warned:
        warned.add(i); print('NOT MIRRORED: vertex %d and its twin %d are %.3f apart; the twin becomes its mirror' % (i, j, dist))
    return j
warned = set()

bm = bmesh.new(); bm.from_mesh(me)
bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
uv = bm.loops.layers.uv.active
keys = [bm.verts.layers.shape[k.name] for k in me.shape_keys.key_blocks] if me.shape_keys else []   # Basis first
dl = bm.verts.layers.deform.verify()
gidx = {g.name: g.index for g in body.vertex_groups}
for n in names + [flip(n) for n in names]:
    if n not in gidx: gidx[n] = body.vertex_groups.new(name=n).index
deform_groups = {gidx[n] for n in names} | {gidx[flip(n)] for n in names}

# UV islands of the old mesh: faces joined across an edge whose two ends have the same UV on both sides
isl = bm.faces.layers.int.new('jl_island')
parent = list(range(len(bm.faces)))
def find(a):
    while parent[a] != a: parent[a] = parent[parent[a]]; a = parent[a]
    return a
for e in bm.edges:
    fs = e.link_faces
    if len(fs) != 2: continue
    def uvs_at(f):
        return {l.vert.index: l[uv].uv.copy() for l in f.loops if l.vert in e.verts}
    u0, u1 = uvs_at(fs[0]), uvs_at(fs[1])
    if all((u0[k] - u1[k]).length < 1e-5 for k in u0):
        parent[find(fs[0].index)] = find(fs[1].index)
for f in bm.faces: f[isl] = find(f.index)

# the old surface: per triangle its corners' places, key places, UVs and island
old_tris = []
for f in bm.faces:
    ls = list(f.loops)
    for k in range(1, len(ls) - 1):
        tri = (ls[0], ls[k], ls[k + 1])
        old_tris.append(([l.vert.co.copy() for l in tri], [[l.vert[kl].copy() for l in tri] for kl in keys],
                         [l[uv].uv.copy() for l in tri], f[isl]))
bvh = BVHTree.FromPolygons([c for t in old_tris for c in t[0]], [(3 * i, 3 * i + 1, 3 * i + 2) for i in range(len(old_tris))])
by_island = {}
for ti, t in enumerate(old_tris): by_island.setdefault(t[3], []).append(ti)

def bary(p, a, b, c):
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11, d20, d21 = v0.dot(v0), v0.dot(v1), v1.dot(v1), v2.dot(v0), v2.dot(v1)
    den = d00 * d11 - d01 * d01
    v = (d11 * d20 - d01 * d21) / den; w = (d00 * d21 - d01 * d20) / den
    return 1 - v - w, v, w

# 1. cut the knee rings: new vertices on the left first (in newv order), then their twins
new_index = {}   # fit's new vertex number -> (left mesh index, right mesh index)
for fp in fits:
    fit = np.load(fp)
    if 'newv' not in fit: continue
    newv = [tuple(int(x) for x in r) for r in fit['newv']]
    made = [[], []]
    for side in (0, 1):
        m = (lambda i: i) if side == 0 else twin
        bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
        pairs = [(m(a), m(b)) for a, b, i in newv]          # the straight edges, in ring order
        A = {a for a, b in pairs}; B = {b for a, b in pairs}
        band = [f for f in bm.faces if {v.index for v in f.verts} <= A | B
                and {v.index for v in f.verts} & A and {v.index for v in f.verts} & B]
        cut = {}
        Vb = {i: bm.verts[i] for ab in pairs for i in ab}   # before any new vertex makes the lookup table stale
        for a, b in pairs:
            va, vb = Vb[a], Vb[b]
            nv = bm.verts.new(va.co.lerp(vb.co, CUT_AT))
            for kl in keys: nv[kl] = va[kl].lerp(vb[kl], CUT_AT)
            for g, w in va[dl].items(): nv[dl][g] = w * (1 - CUT_AT)
            for g, w in vb[dl].items(): nv[dl][g] = nv[dl].get(g, 0.0) + w * CUT_AT
            cut[(a, b)] = nv; made[side].append(nv)
        quads = []
        n = len(pairs)
        for k in range(n):
            (k0, m0), (k1, m1) = pairs[k], pairs[(k + 1) % n]
            tris = [f for f in band if {v.index for v in f.verts} <= {k0, k1, m0, m1}]
            assert len(tris) == 2, 'band quad %d is not two triangles' % k
            nrm = (tris[0].normal + tris[1].normal).normalized()
            u = {}
            for f in tris:
                for l in f.loops: u[l.vert.index] = l[uv].uv.copy()
            c0, c1 = cut[(k0, m0)], cut[(k1, m1)]
            uc0 = u[k0].lerp(u[m0], CUT_AT); uc1 = u[k1].lerp(u[m1], CUT_AT)
            for verts, uvs in (([c1, Vb[k1], Vb[k0], c0], [uc1, u[k1], u[k0], uc0]),
                               ([Vb[m1], c1, c0, Vb[m0]], [u[m1], uc1, uc0, u[m0]])):
                quads.append((verts, uvs, nrm, tris[0][isl], tris[0].smooth, tris[0].material_index))
        old_edges = {e for f in band for e in f.edges}
        for f in band: bm.faces.remove(f)
        # the band's own edges (its straight and diagonal ones) are left loose by removing its faces: drop them
        for e in old_edges:
            if e.is_valid and not e.link_faces: bm.edges.remove(e)
        for verts, uvs, nrm, island, smooth, mat in quads:
            f = bm.faces.new(verts); f.normal_update()
            if f.normal.dot(nrm) < 0: f.normal_flip()
            for l in f.loops: l[uv].uv = uvs[[id(v) for v in verts].index(id(l.vert))]
            f[isl] = island; f.smooth = smooth; f.material_index = mat
    bm.verts.index_update(); bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
    for k, (a, b, i) in enumerate(newv): new_index[i] = (made[0][k].index, made[1][k].index)
    print('CUT %d vertices a side' % len(newv))

# 2. move and reweight
moved = []
pairs_moved = []   # (left, right): the right's keys are the left's mirrored
nV = len(data['V'])
for fp in fits:
    fit = np.load(fp); V = fit['V']; W = fit['W']
    for i in range(len(V)):
        if i < nV:
            if np.allclose(V[i], data['V'][i], atol=1e-6) and np.allclose(W[i], data['W'][i], atol=1e-6): continue
            pair = (i, twin(i))
        else:
            pair = new_index[i]
        p = to_local @ Vector(V[i])
        pairs_moved.append((bm.verts[pair[0]], bm.verts[pair[1]]))
        for side, vi in enumerate(pair):
            v = bm.verts[vi]; q = p.copy()
            if side: q.x = -q.x
            moved.append((v, q))
            for g in [g for g in v[dl].keys() if g in deform_groups]: del v[dl][g]
            for k, w in enumerate(W[i]):
                if w > 1e-4: v[dl][gidx[names[k] if not side else flip(names[k])]] = float(w)

# 3. key places and UVs off the old surface
for v, q in moved:
    loc, nrm, ti, dist = bvh.find_nearest(q)
    cos, kco, uvs, island = old_tris[ti]
    w = bary(loc, *cos)
    for kl, kc in zip(keys, kco):
        v[kl] = kc[0] * w[0] + kc[1] * w[1] + kc[2] * w[2]
    if keys: v[keys[0]] = q.copy()   # the Basis is the mesh; left behind, to_mesh would add the difference to every key
    v.co = q
# the right side's keys: the left's mirrored (the right's old surface needn't be the left's mirror, as when a vertex
# was moved by hand on one side only)
for a, b in pairs_moved:
    for kl in keys[1:]:
        k = a[kl].copy(); k.x = -k.x; b[kl] = k
for v, q in moved:
    for l in v.link_loops:
        best = None
        for tj in by_island[l.face[isl]]:
            A, B, C = old_tris[tj][0]
            p2 = closest_point_on_tri(q, A, B, C); d = (p2 - q).length
            if best is None or d < best[0]: best = (d, tj, p2)
        cos, _, tuv, _ = old_tris[best[1]]
        # barycentrics of the place itself (not clamped into the triangle): a corner that slid off its island,
        # say off a seam ring into the other island's faces, carries on along its own island's map
        ww = bary(q, *cos)
        l[uv].uv = tuv[0] * ww[0] + tuv[1] * ww[1] + tuv[2] * ww[2]
        if best[0] > 0.05: print('UV far: vertex %d is %.3f off its island' % (v.index, best[0]))
bm.faces.layers.int.remove(isl)
bm.to_mesh(me); bm.free(); me.update()
print('APPLIED %d vertex places; %d vertices, %d faces' % (len(moved), len(me.vertices), len(me.polygons)))
# 4. a fit made with the pivot moved (mitre.py's shift) moves the joint: the lower bone's head (and the upper bone's
# tail, which is joined to it) to the fit's J, mirrored on the other side
for fp in fits:
    fit = np.load(fp)
    if 'J' not in fit or float(fit['shift']) == 0: continue
    rig = bpy.data.objects['metarig']; lower = str(fit['lower']) if 'lower' in fit else 'forearm.L'
    bpy.context.view_layer.objects.active = rig; rig.hide_set(False)
    bpy.ops.object.mode_set(mode='EDIT')
    to_rig = rig.matrix_world.inverted()
    for name, sign in ((lower, 1), (flip(lower), -1)):
        eb = rig.data.edit_bones[name]; j = Vector(fit['J']); j.x *= sign
        old = eb.head.copy(); eb.head = to_rig @ j
        if eb.parent and eb.use_connect is False and (eb.parent.tail - old).length < 1e-4: eb.parent.tail = eb.head
        print('MOVED %s head by %.3f' % (name, (eb.head - old).length))
    bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
