# Marks the floppy ears' inside (the side facing the head) as the vertex group `inner`, which export_cat.py writes as the
# lining. A face is inside when its outward normal points toward the head's middle by more than FACING; each ear keeps
# only its largest edge-joined piece of those; the right ear is the left's mirror. Then reports any face outside the
# inside whose three corners are all in the group (the game would count it as lining too).
import sys, bpy
from mathutils import Vector
from mathutils.kdtree import KDTree
FACING = float(next((a.split('=')[1] for a in sys.argv if a.startswith('facing=')), '0.25'))
o = bpy.data.objects['Floppy_Ears_Gene']; me = o.data; mw = o.matrix_world
head = bpy.data.objects['Head']
dg = bpy.context.evaluated_depsgraph_get()
hp = [head.matrix_world @ v.co for v in head.evaluated_get(dg).to_mesh().vertices]
centre = sum(hp, Vector()) / len(hp)
pts = [mw @ v.co for v in me.vertices]
# Outward: each ear's normals turned so most point away from that ear's middle.
side = lambda i: 0 if pts[i].x > 0 else 1
mid = [Vector(), Vector()]; cnt = [0, 0]
for i, p in enumerate(pts): mid[side(i)] += p; cnt[side(i)] += 1
mid = [m / max(c, 1) for m, c in zip(mid, cnt)]
nrm = {}
out = [0.0, 0.0]
for f in me.polygons:
    n = (mw.to_3x3() @ f.normal).normalized(); c = sum((pts[i] for i in f.vertices), Vector()) / len(f.vertices)
    nrm[f.index] = (n, c); out[side(f.vertices[0])] += n.dot(c - mid[side(f.vertices[0])])
flip = [-1.0 if x < 0 else 1.0 for x in out]
chosen = set()
for f in me.polygons:
    if side(f.vertices[0]) != 0: continue
    n, c = nrm[f.index]; n = n * flip[0]
    if n.dot((centre - c).normalized()) > FACING: chosen.add(f.index)
# Largest edge-joined piece.
edge_faces = {}
for f in me.polygons:
    for k in f.edge_keys: edge_faces.setdefault(k, []).append(f.index)
seen = set(); best = set()
for f0 in chosen:
    if f0 in seen: continue
    piece = set([f0]); stack = [f0]; seen.add(f0)
    while stack:
        f = stack.pop()
        for k in me.polygons[f].edge_keys:
            for g in edge_faces[k]:
                if g in chosen and g not in seen: seen.add(g); piece.add(g); stack.append(g)
    if len(piece) > len(best): best = piece
left = set(v for f in best for v in me.polygons[f].vertices)
kd = KDTree(len(pts))
for i, p in enumerate(pts): kd.insert(p, i)
kd.balance()
right = set()
for i in left:
    p = pts[i]; _, j, d = kd.find(Vector((-p.x, p.y, p.z)))
    if d > 1e-3: raise SystemExit('no mirror twin for %d' % i)
    right.add(j)
g = o.vertex_groups.get('inner') or o.vertex_groups.new(name='inner')
g.remove(list(range(len(me.vertices))))
g.add(sorted(left | right), 1.0, 'REPLACE')
marked = left | right
inside_faces = sum(1 for f in me.polygons if all(v in marked for v in f.vertices))
stray = [f.index for f in me.polygons if f.index not in best and side(f.vertices[0]) == 0 and all(v in marked for v in f.vertices)]
print('LINING facing>%.2f: %d of %d faces a side chosen, %d vertices a side; faces counted as lining %d a side, of them not chosen %d' % (
    FACING, len(best), sum(1 for f in me.polygons if side(f.vertices[0]) == 0), len(left), inside_faces // 2, len(stray)))
for a in sys.argv:
    if a.startswith('out='): bpy.ops.wm.save_as_mainfile(filepath=a[4:], copy=True)
