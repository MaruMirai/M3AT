"""Blender: removes the hidden cap inside each foot of the v2 body (2026-12-01). Each foot had 7 triangles spanning
the ring above the sole, a wall inside the foot whose ring edges each had three faces (v2body's 18 non-manifold
edges): the body wasn't closed, so its signed volume depended on the origin and moved with the foot.
Finds every edge with more than two faces, takes the loops those edges make, and removes the faces whose corners
all lie on one such loop; then checks that no edge has other than two faces.
  blender -b <in.blend> --python anim_scripts/joint_lab/remove_foot_caps.py -- <out.blend>
Never saves over its input."""
import bpy, bmesh, sys
out = sys.argv[sys.argv.index('--') + 1]
assert bpy.path.abspath(out) != bpy.data.filepath, 'never over the file it opened'
body = bpy.data.objects['Body']; me = body.data
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
bm = bmesh.new(); bm.from_mesh(me)
bad = [e for e in bm.edges if len(e.link_faces) > 2]
# the loops: vertices joined by non-manifold edges, grouped
parent = {}
def find(v):
    while parent.setdefault(v, v) != v: v = parent[v]
    return v
for e in bad: parent[find(e.verts[0])] = find(e.verts[1])
loops = {}
for e in bad:
    for v in e.verts: loops.setdefault(find(v), set()).add(v)
caps = [f for f in bm.faces if any(set(f.verts) <= s for s in loops.values())]
print('NON-MANIFOLD %d edges in %d loops (%s vertices); removing %d faces' % (
    len(bad), len(loops), '/'.join(str(len(s)) for s in loops.values()), len(caps)))
edges = {e for f in caps for e in f.edges}
for f in caps: bm.faces.remove(f)
for e in edges:
    if e.is_valid and not e.link_faces: bm.edges.remove(e)
left = [e for e in bm.edges if len(e.link_faces) != 2]
assert not left, '%d edges still without two faces' % len(left)
bm.to_mesh(me); bm.free(); me.update()
print('CLOSED: %d vertices, %d faces' % (len(me.vertices), len(me.polygons)))
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
