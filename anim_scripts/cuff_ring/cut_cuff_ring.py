"""Adds Maru's trouser cuff ring (drawn by hand on the right leg, Models/unused/panthem.blend, 2026-12-12) to both legs of
Body: 11 vertices a leg between the ankle ring and the foot's top ring, joining the foot's own ring at the back, so the
trousers' hem and the shoes share a ring and no shoe triangle crosses the hem. The points and edges are Maru's as cut,
the close ones on the outer side included; only the weights, shape keys and UVs are worked out again, from the body
triangle each point lies on (the knife left them summed: weights of 2 to 3, every key moving them 3.4 units). Old
vertices keep their numbers: the right leg's new ones are 571 to 581, as in that file, the left leg's 582 to 592.
  blender -b <copy of v2body.blend> --python cut_cuff_ring.py        (saves in place)"""
import bpy, bmesh
from mathutils import Vector
from mathutils.geometry import barycentric_transform, intersect_point_tri
body = bpy.data.objects['Body']; me = body.data
N0 = len(me.vertices)
assert N0 == 571, 'made for the 571-vertex body, this one has %d' % N0
# cuff_ring.json: the drawing's points, the triangles it replaces and the ones it makes (right leg).
import json, os
D = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cuff_ring.json')))
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
shapes = [l for l in bm.verts.layers.shape.values()]
deform = bm.verts.layers.deform.active
uv = bm.loops.layers.uv.active
co = [v.co.copy() for v in bm.verts]
mirror = []
for p in co:
    q = Vector((-p.x, p.y, p.z))
    m = min(range(N0), key=lambda i: (co[i] - q).length)
    assert (co[m] - q).length < 1e-3
    mirror.append(m)
by = {frozenset(v.index for v in f.verts): f for f in bm.faces}
seams = {frozenset(v.index for v in e.verts) for e in bm.edges if e.seam}

def shares(p, tri):
    """p's shares of the triangle's corners, or None off it."""
    a, b, c = (co[i] for i in tri)
    if intersect_point_tri(p, a, b, c) is None and min((p - x).length for x in (a, b, c)) > 10:
        return None
    w = barycentric_transform(p, a, b, c, Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
    on = a * w[0] + b * w[1] + c * w[2]
    return list(w) if min(w) > -2e-3 and (on - p).length < 1e-3 else None

for side in ('R', 'L'):
    flip = side == 'L'
    old = lambda i: mirror[i] if flip else i
    gone = [tuple(old(i) for i in t) for t in D['gone']]
    for t in gone:
        assert frozenset(t) in by, t
    new = {}
    uv_of = {t: {l.vert.index: l[uv].uv.copy() for l in by[frozenset(t)].loops} for t in gone}
    for k in sorted(D['places'], key=int):
        p = Vector(D['places'][k])
        if flip:
            p.x = -p.x
        t, w = next((t, shares(p, t)) for t in gone if shares(p, t))
        pairs = [(i, x) for i, x in zip(t, w) if x > 1e-3]
        total = sum(x for _, x in pairs)
        pairs = [(i, x / total) for i, x in pairs]
        v = bm.verts.new(sum((co[i] * x for i, x in pairs), Vector()))
        bm.verts.ensure_lookup_table()
        assert (v.co - p).length < 5e-3, (k, (v.co - p).length)
        for l in shapes:
            v[l] = sum((bm.verts[i][l] * x for i, x in pairs), Vector())
        ws = {}
        for i, x in pairs:
            for g, y in bm.verts[i][deform].items():
                ws[g] = ws.get(g, 0.0) + x * y
        for g, y in ws.items():
            if y > 1e-4:
                v[deform][g] = y
        new[int(k)] = v
    place = lambda i: new[i] if i in new else bm.verts[old(i)]
    mats = {t: by[frozenset(t)].material_index for t in gone}
    smooth = by[frozenset(gone[0])].smooth
    made = []
    for f in D['tris']:
        vs = [place(i) for i in (reversed(f) if flip else f)]
        made.append((vs, next(t for t in gone if all(shares(v.co, t) for v in vs))))
    bmesh.ops.delete(bm, geom=[by[frozenset(t)] for t in gone], context='FACES_ONLY')
    for vs, t in made:
        f = bm.faces.new(vs)
        f.smooth = smooth; f.material_index = mats[t]
        for l in f.loops:
            w = shares(l.vert.co, t)
            l[uv].uv = sum((uv_of[t][i] * x for i, x in zip(t, w)), Vector((0, 0)))
    bm.verts.index_update(); bm.verts.ensure_lookup_table()
# Edges left with no face (the cut-through ones), and a seam kept on both halves of an edge that had one.
bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')
bm.verts.index_update(); bm.verts.ensure_lookup_table()
for e in bm.edges:
    a, b = e.verts
    if max(a.index, b.index) >= N0:
        for s in seams:
            i, j = s
            d = (co[j] - co[i]); L = d.length
            if all(((v.co - co[i]).cross(d)).length / L < 1e-3 and -1e-3 < (v.co - co[i]).dot(d) / L < L + 1e-3 for v in (a, b)):
                e.seam = True
print('CUT', N0, '->', len(bm.verts), 'faces', len(bm.faces), 'open edges', sum(len(e.link_faces) == 1 for e in bm.edges),
      'loose', sum(not v.link_faces for v in bm.verts), 'seams', len(seams), '->', sum(e.seam for e in bm.edges))
bm.to_mesh(me); bm.free(); me.update()
bpy.ops.wm.save_mainfile()
