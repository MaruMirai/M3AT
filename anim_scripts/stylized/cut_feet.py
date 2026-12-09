"""Adds vertices to both feet for a foot shape on a body key, keeping every old vertex's number (new ones are appended)
and the chibi's surface (the new vertices are on the old edges; weights, UVs and every shape key interpolated).
Two cuts a foot, each splitting every edge it crosses at the edge's middle (Maru, 2026-12-09: rather than where a flat
plane meets it, which left vertices near an edge's end):
  the ring: every edge from the ankle ring down to the sole's top ring (heel and instep);
  the ball: every edge crossing y = -1.1 between that new ring and the ankle ring (the instep at the ball).
Writes which new vertices are which to <data>/foot_cuts.json (build_key.py's foot reads it). Saves in place.
  blender -b <copy of v2body.blend> --python cut_feet.py"""
import bpy, bmesh, json, os
body = bpy.data.objects['Body']; me = body.data
n0 = len(me.vertices)
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'Models/unused',
                    os.environ.get('STYLIZED_DATA', 'stylized_2026-12-08_data'))
bm = bmesh.new(); bm.from_mesh(me)
def split_mid(edges):
    """Each edge split at its middle, the new vertices joined across every face two of them share, then triangulated."""
    r = bmesh.ops.subdivide_edges(bm, edges=edges, cuts=1, use_grid_fill=False)
    new = [e for e in r['geom_inner'] if isinstance(e, bmesh.types.BMVert)]
    faces = {f for v in new for f in v.link_faces if len(f.verts) > 3}
    bmesh.ops.triangulate(bm, faces=list(faces), quad_method='BEAUTY', ngon_method='BEAUTY')
    return new
cuts = {}
for sd, sx in (('L', 1), ('R', -1)):
    side = lambda v: v.co.x * sx > 0.3
    # The rings by height on the chibi's foot (Body's own places): the ankle ring 1.3 to 2.1, the sole's top 0.3 to 0.55.
    ankle = {v for v in bm.verts if side(v) and 1.3 < v.co.z < 2.1}
    sole = {v for v in bm.verts if side(v) and 0.3 < v.co.z < 0.55}
    ring = split_mid([e for e in bm.edges if (e.verts[0] in ankle and e.verts[1] in sole) or (e.verts[1] in ankle and e.verts[0] in sole)])
    ringco = [v.co.copy() for v in ring]   # (the ball's split rebuilds faces round it, which leaves these references stale)
    ringset = set(ring)
    ball = split_mid([e for e in bm.edges if {e.verts[0] in ringset or e.verts[0] in ankle, e.verts[1] in ringset or e.verts[1] in ankle} == {True}
                      and (e.verts[0].co.y + 1.1) * (e.verts[1].co.y + 1.1) < 0])
    cuts[sd] = dict(ring=ringco, ball=[v.co.copy() for v in ball])   # by place, found again below
bm.verts.index_update()
newv = [v for v in bm.verts if v.index >= n0]
def find(co): return min(newv, key=lambda v: (v.co - co).length).index
cuts = {sd: {k: [find(co) for co in c] for k, c in d.items()} for sd, d in cuts.items()}
bm.to_mesh(me); bm.free(); me.update()
print('CUT', n0, '->', len(me.vertices), 'faces', len(me.polygons), 'ngons', sum(len(p.vertices) > 3 for p in me.polygons),
      {s: {k: len(v) for k, v in c.items()} for s, c in cuts.items()})
os.makedirs(DATA, exist_ok=True); json.dump(cuts, open(os.path.join(DATA, 'foot_cuts.json'), 'w'))
bpy.ops.wm.save_mainfile()
