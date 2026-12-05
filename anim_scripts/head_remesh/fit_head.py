# Puts a new head mesh on the rig in place of the Head: the new mesh (any shape near the old head, e.g. Maru's
# decimation of the reshaped sculpt, HeadFull_reshaped_noneck in Models/unused/v2bodyHead.blend) takes the old Head's
# bone weights, Scalp, gene keys and UVs from the old head where it lies, and replaces the Head's mesh; the Head object
# itself (parent, armature modifier, groups) stays. The Hairline is laid back on the new head.
#
#   blender -b Models/v2body.blend --python anim_scripts/head_remesh/fit_head.py -- <source.blend> <object> <out.blend>
#
# How each value is carried, for a new vertex, from the nearest point on the old head (its face and barycentric place):
# - weights and the small gene keys' moves: interpolated over that face (weights renormalised, under 0.002 dropped);
# - ShrinkHead: its fitted scaling about one point (as build_head.py), plus the interpolated remainder, as the head
#   shrinking by about half would otherwise keep each new vertex's own distance off the old surface;
# - UVs per face corner: each new face is given the UV island of the old face nearest its middle, and its corners take
#   UVs from the nearest point within that island only, so no face straddles a seam with UVs from both sides.
# The new mesh is triangulated (beauty) and must be in the Head's own space or carry its place as its object's matrix.
# Each key keeps its old settings (value, range): a new key starts at 1 in Blender 5. Vertex group names are made again,
# as they live on the mesh in Blender 5.
# So nothing else moves, the old head's measures are kept on the Head as custom properties export_frames.py reads:
# face_chin and face_top (the face frame Facial Animation's layers and the flat beards are laid out from) and figure_top
# (what the figure's height is scaled to). A Head that already has them keeps them.
import bpy, bmesh, sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:]
SRC, NAME, OUT = argv[0], argv[1], argv[2]
DROP = 0.002

head = bpy.data.objects['Head']
old = head.data


def face_frame():
    """The lowest and highest head-led vertex of Body and Head in the head bone's frame, standing pose, as
    export_frames.py's find_face measures them (the face frame Facial Animation's layers and the flat beards are laid
    out from)."""
    sys.path.insert(0, 'anim_scripts')   # run from the repository's root
    import walk
    rig = head.parent
    action = rig.animation_data.action if rig.animation_data else None
    saved = {b.name: b.matrix_basis.copy() for b in rig.pose.bones}
    rig.animation_data_create()
    rig.animation_data.action = None
    walk.apply_pose(walk.stand_pose())
    bpy.context.view_layer.update()
    loc, turn, _ = (rig.matrix_world @ rig.pose.bones[walk.HEAD].matrix).decompose()
    inv = turn.inverted()
    dg = bpy.context.evaluated_depsgraph_get()
    ys, tops = [], []
    for name in ('Body', 'Head'):
        o = bpy.data.objects[name]
        gi = o.vertex_groups[walk.HEAD].index
        bones = {g.index for g in o.vertex_groups if g.name in rig.data.bones}
        ev = o.evaluated_get(dg).to_mesh()
        for v, vo in zip(ev.vertices, o.data.vertices):
            gs = [g for g in vo.groups if g.group in bones]
            if gs and max(gs, key=lambda g: g.weight).group == gi:
                ys.append((inv @ (o.matrix_world @ v.co - loc)).y)
            tops.append((o.matrix_world @ v.co).z)
        o.evaluated_get(dg).to_mesh_clear()
    rig.animation_data.action = action
    for b in rig.pose.bones:
        b.matrix_basis = saved[b.name]
    bpy.context.view_layer.update()
    return min(ys), max(ys), max(tops)   # the last: the figure's top (export_frames.py scales it to FIGURE_HEIGHT)


# The old head's face frame, kept on the new one (export_frames.py's face_chin and face_top) unless already pinned.
PIN = (head.get('face_chin'), head.get('face_top'), head.get('figure_top'))
if None in PIN:
    PIN = face_frame()
print('FIT face frame kept: chin %.5f top %.5f; figure top %.5f' % PIN)
with bpy.data.libraries.load(SRC) as (src, dst):
    dst.objects = [NAME]
new_ob = dst.objects[0]
bpy.context.scene.collection.objects.link(new_ob)
bpy.context.view_layer.update()

# The new mesh in the Head's own space, triangulated.
to_head = head.matrix_world.inverted() @ new_ob.matrix_world
bm = bmesh.new()
bm.from_mesh(new_ob.data)
bm.transform(to_head)
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method='BEAUTY', ngon_method='BEAUTY')
bm.verts.ensure_lookup_table()
bm.faces.ensure_lookup_table()
NP = np.array([tuple(v.co) for v in bm.verts])
NF = [tuple(v.index for v in f.verts) for f in bm.faces]

# The old head.
OP = np.array([tuple(v.co) for v in old.vertices])
OF = [tuple(p.vertices) for p in old.polygons]
assert all(len(f) == 3 for f in OF)
keys = old.shape_keys.key_blocks
basis_name = keys[0].name
KD = {k.name: np.array([tuple(d.co) for d in k.data]) - OP for k in keys if k.name != keys[0].name}
# Each key's settings, kept: a new key starts at value 1 in Blender 5, which would leave every gene key on.
KSET = {k.name: (k.value, k.slider_min, k.slider_max, k.vertex_group, k.interpolation, k.mute) for k in keys}
groups = [g.name for g in head.vertex_groups]
OW = np.zeros((len(OP), len(groups)))
for v in old.vertices:
    for g in v.groups:
        OW[v.index, g.group] = g.weight
uvl = old.uv_layers.active.data
OUV = {}   # (face, vertex) -> uv
for p in old.polygons:
    for li in p.loop_indices:
        OUV[(p.index, old.loops[li].vertex_index)] = np.array(tuple(uvl[li].uv))

# UV islands of the old head: faces joined across an edge whose two corners agree in UV.
parent = list(range(len(OF)))
def find(a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a
edge_faces = {}
for fi, f in enumerate(OF):
    for k in range(3):
        a, b = f[k], f[(k + 1) % 3]
        edge_faces.setdefault((min(a, b), max(a, b)), []).append(fi)
for (a, b), fs in edge_faces.items():
    if len(fs) == 2:
        f0, f1 = fs
        if all(np.allclose(OUV[(f0, v)], OUV[(f1, v)], atol=1e-5) for v in (a, b)):
            parent[find(f0)] = find(f1)
island = [find(f) for f in range(len(OF))]
islands = sorted(set(island))
print('FIT old head: %d vertices, %d triangles, %d UV islands; new: %d vertices, %d triangles'
      % (len(OP), len(OF), len(islands), len(NP), len(NF)))

old_tree = BVHTree.FromPolygons([Vector(p) for p in OP], OF)
island_trees = {}
for isl in islands:
    fs = [fi for fi in range(len(OF)) if island[fi] == isl]
    island_trees[isl] = (BVHTree.FromPolygons([Vector(p) for p in OP], [OF[fi] for fi in fs]), fs)


def bary(fi, q):
    a, b, c = (OP[i] for i in OF[fi])
    v0, v1, v2 = b - a, c - a, q - a
    d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
    den = d00 * d11 - d01 * d01
    w1 = (d11 * d20 - d01 * d21) / den
    w2 = (d00 * d21 - d01 * d20) / den
    w = np.clip(np.array([1 - w1 - w2, w1, w2]), 0, 1)
    return w / w.sum()


# ShrinkHead fitted as a scaling about one point (old: s * (X - c) + c - X = (s - 1) X + (1 - s) c).
A = np.zeros((3 * len(OP), 4))
A[:, 0] = OP.reshape(-1)
for k in range(3):
    A[k::3, 1 + k] = 1
shrink = np.linalg.lstsq(A, KD['ShrinkHead'].reshape(-1), rcond=None)[0] if 'ShrinkHead' in KD else None
def shrink_lin(X):
    return shrink[0] * X + shrink[1:]

# Each new vertex from the nearest point on the old head.
NW = np.zeros((len(NP), len(groups)))
NK = {k: np.zeros((len(NP), 3)) for k in KD}
gap = np.zeros(len(NP))
for i, X in enumerate(NP):
    loc, n, fi, dist = old_tree.find_nearest(Vector(X))
    gap[i] = dist
    w = bary(fi, np.array(loc))
    ids = OF[fi]
    NW[i] = w @ OW[list(ids)]
    for k, d in KD.items():
        if k == 'ShrinkHead' and shrink is not None:
            NK[k][i] = shrink_lin(X) + w @ (d[list(ids)] - shrink_lin(OP[list(ids)]))
        else:
            NK[k][i] = w @ d[list(ids)]
print('FIT new vertices off the old head: mean %.3f, 90%% %.3f, most %.3f' % (gap.mean(), np.percentile(gap, 90), gap.max()))

# Weights: bone groups renormalised to 1 (non-bone groups such as Scalp kept as they are), small ones dropped.
rig = head.parent
bone = np.array([g in rig.data.bones for g in groups])
bw = NW[:, bone]
bw[bw < DROP] = 0
bw /= bw.sum(1, keepdims=True)
NW[:, bone] = bw
NW[~np.isfinite(NW)] = 0

# UVs per corner.
NUV = []
for f in NF:
    mid = NP[list(f)].mean(0)
    _, _, fi, _ = old_tree.find_nearest(Vector(mid))
    tree, fs = island_trees[island[fi]]
    corner = []
    for v in f:
        loc, _, li, _ = tree.find_nearest(Vector(NP[v]))
        ofi = fs[li]
        w = bary(ofi, np.array(loc))
        corner.append(sum(w[k] * OUV[(ofi, OF[ofi][k])] for k in range(3)))
    NUV.append(corner)

# The new mesh data, put on the Head object.
me = bpy.data.meshes.new('Head')
me.from_pydata([tuple(p) for p in NP], [], NF)
me.update()
uv = me.uv_layers.new(name=old.uv_layers.active.name)
for p, corner in zip(me.polygons, NUV):
    for li, c in zip(p.loop_indices, corner):
        uv.data[li].uv = tuple(c)
for p in me.polygons:
    p.use_smooth = old.polygons[0].use_smooth
old_name = old.name
head.data = me
bpy.data.meshes.remove(old)
me.name = old_name
# Vertex group names live on the mesh in Blender 5, so the new mesh starts with none: made again in the old order.
for name in groups:
    head.vertex_groups.new(name=name)
assert [g.name for g in head.vertex_groups] == groups
for gi, g in enumerate(head.vertex_groups):
    for i in np.nonzero(NW[:, gi] > 0)[0]:
        g.add([int(i)], float(NW[i, gi]), 'REPLACE')
head.shape_key_add(name=basis_name, from_mix=False)
for k in KD:
    kb = head.shape_key_add(name=k, from_mix=False)
    for i, d in enumerate(NK[k]):
        kb.data[i].co = Vector(NP[i] + d)
for kb in head.data.shape_keys.key_blocks:
    kb.slider_min, kb.slider_max = KSET[kb.name][1], KSET[kb.name][2]
    kb.value, kb.vertex_group, kb.interpolation, kb.mute = KSET[kb.name][0], KSET[kb.name][3], KSET[kb.name][4], KSET[kb.name][5]
# Seams where UVs part.
bm2 = bmesh.new()
bm2.from_mesh(me)
lay = bm2.loops.layers.uv.active
for e in bm2.edges:
    if len(e.link_faces) == 2:
        f0, f1 = e.link_faces
        def uv_at(f, v):
            return next(l[lay].uv for l in f.loops if l.vert == v)
        e.seam = any((uv_at(f0, v) - uv_at(f1, v)).length > 1e-5 for v in e.verts)
bm2.to_mesh(me)
bm2.free()
bpy.data.objects.remove(new_ob)

# Checks: closed, mirror of weights and keys.
bm3 = bmesh.new()
bm3.from_mesh(me)
print('FIT closed: %s' % all(e.is_manifold for e in bm3.edges))
bm3.free()
mirror = np.array([np.linalg.norm(NP - p * np.array([-1, 1, 1]), axis=1).argmin() for p in NP])
print('FIT mirror gap %.5f' % np.linalg.norm(NP[mirror] * np.array([-1, 1, 1]) - NP, axis=1).max())
def flipped(g):
    return g.replace('.L', '.R') if '.L' in g else g.replace('.R', '.L')
flip = [groups.index(flipped(g)) if flipped(g) in groups else gi for gi, g in enumerate(groups)]
print('FIT weight mirror gap %.4f' % np.abs(NW[mirror][:, flip] - NW).max())
for k in KD:
    print('FIT key %-14s mirror gap %.4f, most move %.3f (old %.3f)' % (
        k, np.linalg.norm(NK[k][mirror] * np.array([-1, 1, 1]) - NK[k], axis=1).max(),
        np.linalg.norm(NK[k], axis=1).max(), np.linalg.norm(KD[k], axis=1).max()))

# The Hairline laid back on the new head.
hl = bpy.data.objects.get('Hairline')
if hl is not None and hl.type == 'MESH':
    tree = BVHTree.FromPolygons([head.matrix_world @ Vector(p) for p in NP], NF)
    inv = hl.matrix_world.inverted()
    most = 0.0
    for v in hl.data.vertices:
        X = hl.matrix_world @ v.co
        loc = tree.find_nearest(X)[0]
        most = max(most, (loc - X).length)
        v.co = inv @ loc
    print('FIT hairline laid on the new head, moved %.3f at most' % most)

head['face_chin'], head['face_top'], head['figure_top'] = PIN
now = face_frame()
print('FIT the new head alone would measure chin %.5f top %.5f; figure top %.5f' % now)
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print('FIT saved', OUT)
