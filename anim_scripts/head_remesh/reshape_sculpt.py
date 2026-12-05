# Carries a hand reshape of the remeshed head over to the full-poly sculpt, so the sculpt can be decimated afresh in
# the reshaped shape. The reshape is the move of each vertex between two versions of the same Head (build_head.py's,
# and the hand-edited copy), carried over as a smooth field: Gaussian bumps fitted to the Head's vertex moves.
#
#   blender -b <reshaped.blend> --python anim_scripts/head_remesh/reshape_sculpt.py -- <original.blend> <sculpt.blend> <out.blend> [sigma=0.6]
#
# <reshaped.blend> is the hand-edited file (its Head the reshape; it is also the file saved to <out.blend>, with the
# rest of it as it was), <original.blend> the build_head.py output it was edited from (same vertices), <sculpt.blend>
# Models/unused/chibifullpoly.blend. Adds two objects, both in the rig's space, unrigged:
#   Sculpt_reshaped  the whole sculpt (head and body), reshaped
#   HeadFull_reshaped  its head alone, cut through the neck at NECK_CUT and capped, its origin where Head's is
#                      (0.141 up), so a decimated copy lines up with Head
import bpy, bmesh, sys
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index('--') + 1:]
ORIGINAL, SCULPT, OUT = argv[:3]
REACH = 0.4            # rig units: sculpt vertices further than this from the original Head (the sculpt's own ears) don't move
SIGMA = float(dict(a.split('=') for a in argv[3:]).get('sigma', 0.6))   # rig units: the width of each smooth bump of the moves (the Head's edges near the mouth are about 0.55)
NECK_CUT = 19.9        # height the head is cut off at: the neck is a plain tube from 19.6 to 19.9, the chin starts at 20.0

if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
new = bpy.data.objects['Head']
OFF = np.array(new.matrix_world.translation)
Pn = np.array([tuple(v.co) for v in new.data.vertices]) + OFF
with bpy.data.libraries.load(ORIGINAL) as (src, dst):
    dst.objects = ['Head']
orig_ob = dst.objects[0]
orig = orig_ob.data
Po = np.array([tuple(v.co) for v in orig.vertices]) + OFF
Fo = [tuple(p.vertices) for p in orig.polygons]
assert np.allclose(np.array(orig_ob.location), np.array(new.location)), 'the two Heads sit in different places'
assert len(Po) == len(Pn) and Fo == [tuple(p.vertices) for p in new.data.polygons], 'the two Heads are not the same mesh'
D = Pn - Po
print('RESHAPE %d Head vertices moved, at most %.3f' % ((np.linalg.norm(D, axis=1) > 1e-5).sum(), np.linalg.norm(D, axis=1).max()))
tree = BVHTree.FromPolygons([Vector(p) for p in Po], Fo)
bpy.data.objects.remove(orig_ob)

with bpy.data.libraries.load(SCULPT) as (src, dst):
    dst.objects = ['Object_2']
sc = dst.objects[0]
V = np.array([(v.co.x, v.co.z, -v.co.y) for v in sc.data.vertices])      # its file's turn into the rig's space
SF = [tuple(p.vertices) for p in sc.data.polygons]
bpy.data.objects.remove(sc)

# The moves as a smooth field: Gaussian bumps centred on the original Head's vertices near the moved ones (the unmoved
# ones round them held at no move), fitted so the field is each vertex's own move there. Interpolating across the Head's
# triangles instead printed their edges into the sculpt as creases, which smoothing over the sculpt didn't take out
# without losing the moves.
moved = np.linalg.norm(D, axis=1) > 1e-5
near = np.array([np.linalg.norm(Po[moved] - p, axis=1).min() < 3 * SIGMA for p in Po])
Cn, Dn = Po[near], D[near]
K = np.exp(-np.sum((Cn[:, None] - Cn[None]) ** 2, -1) / (2 * SIGMA ** 2))
Wt = np.linalg.solve(K + 1e-6 * np.eye(len(Cn)), Dn)
d = np.zeros_like(V)
for i0 in range(0, len(V), 2000):
    X = V[i0:i0 + 2000]
    Kx = np.exp(-np.sum((X[:, None] - Cn[None]) ** 2, -1) / (2 * SIGMA ** 2))
    d[i0:i0 + 2000] = Kx @ Wt
d[V[:, 2] < NECK_CUT - 0.5] = 0.0
# The sculpt's own ears and anything else far from the Head's surface stay put.
far = np.array([tree.find_nearest(Vector(x))[3] > REACH for x in V])
d[far] = 0.0
fit = np.abs(np.exp(-np.sum((Po[:, None] - Cn[None]) ** 2, -1) / (2 * SIGMA ** 2)) @ Wt - D).max()
print('RESHAPE %d bumps of %.2f; the field misses the Head\'s own moves by %.4f at most; sculpt vertices moved %d, at most %.3f'
      % (len(Cn), SIGMA, fit, (np.linalg.norm(d, axis=1) > 1e-4).sum(), np.linalg.norm(d, axis=1).max()))
V2 = V + d

# How near the reshaped sculpt is to the reshaped Head, against the sculpt and the original Head.
newtree = BVHTree.FromPolygons([Vector(p) for p in Pn], Fo)
moved = np.linalg.norm(D, axis=1) > 1e-5
for name, pts, t in (('before', Po[moved], tree), ('after', Pn[moved], newtree)):
    st = BVHTree.FromPolygons([Vector(p) for p in (V if name == 'before' else V2)], SF)
    ds = [st.find_nearest(Vector(p))[3] for p in pts]
    print('RESHAPE the moved Head vertices to the sculpt %s: mean %.3f, most %.3f' % (name, np.mean(ds), np.max(ds)))


def make(name, verts, faces, origin):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v - origin) for v in verts], [], faces)
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    ob.location = Vector(origin)
    bpy.context.scene.collection.objects.link(ob)
    return ob


make('Sculpt_reshaped', V2, SF, np.zeros(3))

# The head alone: cut through the neck, the part above kept and the cut capped.
bm = bmesh.new()
for v in V2:
    bm.verts.new(Vector(v - OFF))
bm.verts.ensure_lookup_table()
for f in SF:
    bm.faces.new([bm.verts[i] for i in f])
cut = NECK_CUT - OFF[2]
res = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(0, 0, cut), plane_no=(0, 0, 1),
                             clear_inner=True)
# Keep the piece holding the head's top; anything else above the cut (the arms are well below) would show here.
top = max(bm.verts, key=lambda v: v.co.z)
seen = {top}
stack = [top]
while stack:
    v = stack.pop()
    for e in v.link_edges:
        o = e.other_vert(v)
        if o not in seen:
            seen.add(o)
            stack.append(o)
lost = [v for v in bm.verts if v not in seen]
bmesh.ops.delete(bm, geom=lost, context='VERTS')
rim = [e for e in bm.edges if e.is_boundary]
filled = bmesh.ops.holes_fill(bm, edges=rim, sides=0)
bmesh.ops.triangulate(bm, faces=filled['faces'])
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
holes = sum(1 for e in bm.edges if e.is_boundary)
me = bpy.data.meshes.new('HeadFull_reshaped')
bm.to_mesh(me)
bm.free()
for p in me.polygons:
    p.use_smooth = True
ob = bpy.data.objects.new('HeadFull_reshaped', me)
ob.location = Vector(OFF)
bpy.context.scene.collection.objects.link(ob)
print('RESHAPE head alone: %d vertices, %d faces, %d open edges, %d pieces left off below the cut'
      % (len(me.vertices), len(me.polygons), holes, len(lost)))
bpy.ops.wm.save_as_mainfile(filepath=OUT, copy=True)
print('RESHAPE saved %s' % OUT)
