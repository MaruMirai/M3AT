# Takes the neck off a full-poly head (reshape_sculpt.py's HeadFull_reshaped) and closes it as the rig's Head is
# closed: the sculpt is taken away as far up the neck as it stands outside Head (the low-poly head, which passes under
# the jaw and across the neck), and the hole is filled with a patch at about the sculpt's own edge length, smoothed
# into a membrane spanning it, the sculpt's edge round it rounded off. Adds <object>_noneck beside it, its origin where the object's is, and saves the file in place.
#
#   blender -b <file.blend> --python anim_scripts/head_remesh/cut_neck.py -- [object=HeadFull_reshaped] [out=<file.blend>]
import bpy, bmesh, sys, math
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
opt = dict(a.split('=', 1) for a in argv)
NAME = opt.get('object', 'HeadFull_reshaped')
OUT = opt.get('out', bpy.data.filepath)
OUTSIDE = 0.06         # rig units: sculpt vertices further than this outside Head, joined to the neck's cut, go
SPACING = 0.12         # rig units: the patch's edge length (the sculpt's are about 0.1)
MEMBRANE = 200         # passes smoothing the patch into a membrane
BAND = 3               # rings of the sculpt round the hole smoothed with it
NECK_TOP = 21.4        # world height: nothing above this is neck (the head's underside reaches it only far back)

if bpy.context.object and bpy.context.object.mode != 'OBJECT':
    bpy.ops.object.mode_set(mode='OBJECT')
src = bpy.data.objects[NAME]
head = bpy.data.objects['Head']
assert np.allclose(np.array(src.matrix_world), np.array(head.matrix_world)) or \
    np.allclose(np.array(src.location), np.array(head.matrix_world.translation)), 'the head and Head sit in different places'
OFF = np.array(src.location)
htree = BVHTree.FromPolygons([v.co for v in head.data.vertices], [p.vertices[:] for p in head.data.polygons])  # local, as src's

bm = bmesh.new()
bm.from_mesh(src.data)
bm.verts.ensure_lookup_table()


def outside(v):
    loc, n, i, d = htree.find_nearest(v.co)
    return (v.co - loc).dot(n)


# The neck: flooded from the lowest vertex (on the cut's cap) through vertices standing outside Head.
start = min(bm.verts, key=lambda v: v.co.z)
neck = {start}
stack = [start]
while stack:
    v = stack.pop()
    for e in v.link_edges:
        o = e.other_vert(v)
        if o not in neck and o.co.z + OFF[2] < NECK_TOP and outside(o) > OUTSIDE:
            neck.add(o)
            stack.append(o)
bmesh.ops.delete(bm, geom=list(neck), context='VERTS')
rim = [e for e in bm.edges if e.is_boundary]
# The hole's edge in order.
nxt = {}
for e in rim:
    f = e.link_faces[0]
    for l in f.loops:
        if l.edge is e:
            nxt[l.link_loop_next.vert] = l.vert      # against the face's turn: round the hole
loop = [next(iter(nxt))]
while nxt[loop[-1]] != loop[0]:
    loop.append(nxt[loop[-1]])
assert len(loop) == len(nxt), 'the neck\'s hole has more than one edge loop'
print('NECK %d vertices of neck taken off; the hole is %d round, between heights %.2f and %.2f'
      % (len(neck), len(loop), min(v.co.z for v in loop) + OFF[2], max(v.co.z for v in loop) + OFF[2]))

# The patch: laid out in the plane across the hole's mean normal, points at SPACING in rows (each row offset by half),
# triangulated with the hole's edge as a constraint, then each point cast onto Head along that normal.
L = np.array([tuple(v.co) for v in loop])
c = L.mean(0)
_, _, vt = np.linalg.svd(L - c)
nrm = vt[2]
if nrm[2] > 0:
    nrm = -nrm                                    # facing out of the head (downward)
ax1 = np.cross(nrm, [1.0, 0, 0])
if np.linalg.norm(ax1) < 0.1:
    ax1 = np.cross(nrm, [0, 1.0, 0])
ax1 /= np.linalg.norm(ax1)
ax2 = np.cross(nrm, ax1)
B2 = np.stack([(L - c) @ ax1, (L - c) @ ax2], 1)


def inside(p, poly):
    x, y = p
    res = False
    j = len(poly) - 1
    for i in range(len(poly)):
        (xi, yi), (xj, yj) = poly[i], poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            res = not res
        j = i
    return res


# B2's second coordinate runs across the figure (ax2 is along x, as the hole is symmetric), so the rows are laid out
# symmetrically about the middle line: one on it, the rest in mirrored pairs, each row's offset by its distance's parity.
assert abs(abs(ax2[0]) - 1) < 1e-3, 'the hole isn\'t symmetric about the middle line'
pts = []
lo, hi = B2.min(0), B2.max(0)
step = SPACING * math.sqrt(3) / 2
for k in range(-int(hi[1] / step) - 2, int(hi[1] / step) + 3):
    y = k * step
    x = lo[0] + (SPACING / 2 if k % 2 else 0)
    while x <= hi[0]:
        p = np.array([x, y])
        if inside(p, B2) and np.min(np.linalg.norm(B2 - p, axis=1)) > 0.6 * SPACING:
            pts.append(p)
        x += SPACING
n_b = len(B2)
coords = [Vector(p) for p in B2] + [Vector(p) for p in pts]
edges = [(k, (k + 1) % n_b) for k in range(n_b)]
out = delaunay_2d_cdt(coords, edges, [list(range(n_b))], 2, 1e-7, True)
cv, ce, cf, ov, oe, of = out
assert len(cv) == len(coords), 'the patch\'s triangulation added or merged points'
new_verts = []
for p in pts:
    q = c + p[0] * ax1 + p[1] * ax2
    hits = [htree.ray_cast(Vector(q - nrm * 3), Vector(nrm), 6.0), htree.ray_cast(Vector(q + nrm * 3), Vector(-nrm), 6.0)]
    hits = [h for h in hits if h[0] is not None]
    loc = min(hits, key=lambda h: (np.array(h[0]) - q) @ (np.array(h[0]) - q))[0] if hits else Vector(q)
    new_verts.append(bm.verts.new(loc))
allv = loop + new_verts
made = []
for f in cf:
    vs = [allv[ov[i][0]] for i in f]
    made.append(bm.faces.new(vs))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
# The patch smoothed into a membrane spanning the hole (its edge held), so it carries on from the sculpt round it
# without Head's flat facets or a step where the sculpt stands a little outside Head; then a narrow band of the sculpt
# round the hole (BAND rings) smoothed with it, to round off the hole's ragged edge.
def relax(verts, passes):
    for it in range(passes):
        moved = {}
        for v in verts:
            m = sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges)
            moved[v] = v.co.lerp(m, 0.5)
        for v, p in moved.items():
            v.co = p


relax(new_verts, MEMBRANE)
band = set(loop)
ring = set(loop)
for k in range(BAND):
    ring = {e.other_vert(v) for v in ring for e in v.link_edges} - band - set(new_verts)
    band |= ring
relax(list(band) + new_verts, 6)
gap = [htree.find_nearest(v.co)[3] for v in new_verts]
print('NECK the patch lies %.3f off Head on average, %.3f at most' % (np.mean(gap), np.max(gap)))
bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')     # left loose by the neck's going
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_edges], context='VERTS')
open_edges = sum(1 for e in bm.edges if e.is_boundary)
bad_list = [(len(e.link_faces), tuple(round(x, 2) for x in e.verts[0].co)) for e in bm.edges if not e.is_manifold]
me = bpy.data.meshes.new(NAME + '_noneck')
bm.to_mesh(me)
bm.free()
for p in me.polygons:
    p.use_smooth = True
ob = bpy.data.objects.new(NAME + '_noneck', me)
ob.location = src.location.copy()
for col in src.users_collection:
    col.objects.link(ob)
P = np.array([tuple(v.co) for v in me.vertices])
t = BVHTree.FromPolygons([v.co for v in me.vertices], [p.vertices[:] for p in me.polygons])
sym = max(t.find_nearest(Vector((-p[0], p[1], p[2])))[3] for p in P)
print('NECK patch %d points, %d triangles; %s: %d vertices, %d triangles, %d open and %d non-manifold edges, mirror gap %.4f'
      % (len(pts), len(made), ob.name, len(me.vertices), len(me.polygons), open_edges, len(bad_list), sym))
if bad_list:
    print('NECK non-manifold edges (faces, at):', bad_list[:5])
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print('NECK saved %s' % OUT)
