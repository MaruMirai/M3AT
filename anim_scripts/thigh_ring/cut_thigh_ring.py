"""Blender: cut a ring across each upper leg, between the hip ring (348-356 on the left) and the mid-thigh ring
(357-365), at t of the way down (default 0.5), so the hips can be shaped rounder by hand.

blender -b <in.blend> --python anim_scripts/thigh_ring/cut_thigh_ring.py -- <out.blend> [t] [--drop-old]

The new vertices go on the edges along the leg, so the rest shape barely changes (the band's diagonals now
stop at the new ring). Each new vertex takes the lerp of its column's two ends in place, every shape key, the
UVs (per face, so a seam column keeps both sides' UVs) and the deform weights (union of the two ends'
groups). Mask groups (names not a deforming bone: -Pants, bodyselectnohands...) take a vertex only if both
ends are in them, so no face is newly hidden. An edge split from a seam is a seam. Old vertices keep their
numbers; the new ones are appended, the left's first. --drop-old deletes the Male_old/Female_old keys
gender_keys.py leaves for comparison. Body is switched to Object Mode first (v2body.blend is saved in Edit
Mode and key writes are lost otherwise)."""
import bpy, bmesh, sys, os
from mathutils import Vector, kdtree
args = sys.argv[sys.argv.index('--') + 1:]
out = os.path.abspath(args[0]); t = float(args[1]) if len(args) > 1 and not args[1].startswith('--') else 0.5
assert out != os.path.abspath(bpy.data.filepath), 'never over the file it opened'
body = bpy.data.objects['Body']; me = body.data; rig = bpy.data.objects['metarig']
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
if '--drop-old' in args:
    for n in ('Male_old', 'Female_old'):
        kb = me.shape_keys.key_blocks.get(n)
        if kb: body.shape_key_remove(kb); print('dropped key', n)
TOP, LOW = list(range(348, 357)), list(range(357, 366))   # the left's rings, column by column
deform = {b.name for b in rig.data.bones if b.use_deform}
kd = kdtree.KDTree(len(me.vertices))
for v in me.vertices: kd.insert(v.co, v.index)
kd.balance()
def mirror(i):
    c, j, d = kd.find(me.vertices[i].co * Vector((-1, 1, 1))); assert d < 1e-5, (i, d); return j
names = {g.index: g.name for g in body.vertex_groups}
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); n0 = len(bm.verts); old = list(bm.verts)
shapes = [bm.verts.layers.shape[k] for k in bm.verts.layers.shape.keys()]
dl = bm.verts.layers.deform.active; uvs = [bm.loops.layers.uv[k] for k in bm.loops.layers.uv.keys()]
split = 0.0; N = len(TOP)
for side in 'LR':
    A = [old[i if side == 'L' else mirror(i)] for i in TOP]; B = [old[i if side == 'L' else mirror(i)] for i in LOW]
    sa, sb = set(A), set(B)
    seam = {}
    for a, b in zip(A, B):
        e = bm.edges.get((a, b)); assert e, ('no edge along the leg', a.index, b.index); seam[a] = e.seam
    faces = [f for f in {f for v in A for f in v.link_faces} if set(f.verts) <= sa | sb and not set(f.verts) <= sa and not set(f.verts) <= sb]
    assert len(faces) == 2 * N and all(len(f.verts) == 3 for f in faces), len(faces)
    new = []
    for a, b in zip(A, B):
        v = bm.verts.new(a.co.lerp(b.co, t)); v.normal = a.normal.lerp(b.normal, t)
        for l in shapes: v[l] = a[l].lerp(b[l], t)
        for g in set(a[dl].keys()) | set(b[dl].keys()):
            wa, wb = a[dl].get(g, 0.0), b[dl].get(g, 0.0)
            if names[g] in deform: w = (1 - t) * wa + t * wb
            else: w = (1 - t) * wa + t * wb if g in a[dl] and g in b[dl] else 0.0
            if w > 0: v[dl][g] = w
        new.append(v)
    for j in range(N):
        k = (j + 1) % N; col = [f for f in faces if set(f.verts) <= {A[j], A[k], B[j], B[k]}]; assert len(col) == 2, (side, j, len(col))
        by = {}   # each edge along the leg's UVs, from the face of this column that has it
        for c in (j, k):
            f = next(f for f in col if A[c] in f.verts and B[c] in f.verts); L = {l.vert: l for l in f.loops}
            ua, ub = [L[A[c]][l].uv.copy() for l in uvs], [L[B[c]][l].uv.copy() for l in uvs]
            by[A[c]], by[B[c]], by[new[c]] = ua, ub, [x.lerp(y, t) for x, y in zip(ua, ub)]
        for f in col:
            for l in f.loops: split = max([split] + [(l[u].uv - x).length for u, x in zip(uvs, by[l.vert])])
        f = next(f for f in col if A[j] in f.verts and A[k] in f.verts); vs = list(f.verts)
        fwd = vs[(vs.index(A[j]) + 1) % 3] is A[k]; diag = B[k] in f.verts
        for p, q in ((A, new), (new, B)):
            for tri in (((p[j], p[k], q[k]), (p[j], q[k], q[j])) if diag else ((p[j], p[k], q[j]), (p[k], q[k], q[j]))):
                nf = bm.faces.new(tri if fwd else tri[::-1], f)
                for l in nf.loops:
                    for u, x in zip(uvs, by[l.vert]): l[u].uv = x
    bmesh.ops.delete(bm, geom=faces, context='FACES_ONLY')
    for e in [e for v in A for e in v.link_edges if not e.link_faces]: bm.edges.remove(e)   # the old diagonals and edges along
    for a, b in zip(A, B):
        for x, y in ((a, new[A.index(a)]), (new[A.index(a)], b)): bm.edges.get((x, y)).seam = seam[a]
    print('SIDE %s: top %s low %s new %d-%d' % (side, [v.index for v in A], [v.index for v in B], new[0].index, new[-1].index))
assert all(len(e.link_faces) == 2 for e in bm.edges), 'not closed'
bm.to_mesh(me); bm.free(); me.update()
print('RING t=%.2f: %d -> %d vertices, %d faces, seams %d; UVs of a column disagree by at most %.5f' % (
    t, n0, len(me.vertices), len(me.polygons), sum(e.use_seam for e in me.edges), split))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=False)
