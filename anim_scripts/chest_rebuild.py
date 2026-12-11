# Rebuilds the chest's layout as even loops in place of the poked X cells (dev_notes/body_v2.md, "A grid over the
# chest and waist"): the X centres are taken out (each X cell becomes one quad split once) and a new ring is cut
# round the whole trunk between the ring at z 16.36 (6, 51, 52 ...) and the row above it (8, 57, 58 at 17.53 in
# front, through the bust's peak), at height UNDERBUST: the underbust line. Rows over the chest are then 0.6-0.7
# apart, like the rows towards the neck, so a faceted shirt's triangles stay about one size.
#
#   blender -b Models/v2body.blend --python anim_scripts/chest_rebuild.py -- <out.blend> [--underbust Z] [--columns]
#
# --columns also cuts a vertical line down the front through the middle of each chest column (where the X centres
#   were, x about 0.4 and 1.2), from the row at 18.21 to the ring at 16.36.
# New points lie on the PN (cubic Hermite) curve between their edge's ends, in every key from that key's own smooth
# normals, so the keys' shapes carry over; weights, UVs and seams come from the ends. Vertex numbers are kept: the
# first new points take the X centres' freed numbers (72-75, 211-214), the rest follow the old last one.
import bpy, bmesh, sys
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
OUT = argv[0]
UNDERBUST = float(argv[argv.index('--underbust') + 1]) if '--underbust' in argv else 16.95
COLUMNS = '--columns' in argv
X_CENTRES = [72, 73, 74, 75, 211, 212, 213, 214]
RING = [6, 51, 52, 53, 54, 55, 56, 7, 195, 194, 193, 192, 191, 190]   # the closed ring at z 16.36
TOP_ROW_Z = 18.21

ob = bpy.data.objects['Body']
me = ob.data
NV0 = len(me.vertices)
bm = bmesh.new(); bm.from_mesh(me)
bm.verts.ensure_lookup_table()
names = list(bm.verts.layers.shape.keys())
layers = [bm.verts.layers.shape[n] for n in names]
deform = bm.verts.layers.deform.active
uvl = bm.loops.layers.uv.active
old_id = bm.verts.layers.int.new('old_id')
for v in bm.verts:
    v[old_id] = v.index + 1     # 0 marks a new vertex

# 1. The X cells back to quads.
bmesh.ops.dissolve_verts(bm, verts=[bm.verts[i] for i in X_CENTRES])
bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()

def by_old(i):
    for v in bm.verts:
        if v[old_id] == i + 1:
            return v
    raise KeyError(i)

def key_places(v):
    return [np.array(v[l][:]) for l in layers]

def smooth_normals():
    # Per key, area-weighted (the game's), from the current faces.
    N = {}
    for k, l in enumerate(layers):
        acc = {}
        for f in bm.faces:
            vs = f.verts
            P = [np.array(v[l][:]) for v in vs]
            # Newell's normal (twice the area along it), which doesn't depend on where a polygon starts.
            n = sum(np.cross(P[j], P[(j + 1) % len(P)]) for j in range(len(P)))
            for v in vs:
                acc[v] = acc.get(v, 0) + n
        N[k] = {v: a / np.linalg.norm(a) for v, a in acc.items()}
    return N

def hermite(pa, pb, na, nb, t):
    e = pb - pa
    ta = e - np.dot(e, na) * na
    tb = e - np.dot(e, nb) * nb
    h00, h10, h01, h11 = 2*t**3 - 3*t**2 + 1, t**3 - 2*t**2 + t, -2*t**3 + 3*t**2, t**3 - t**2
    return h00 * pa + h10 * ta + h01 * pb + h11 * tb

def cut(edges_t, label):
    # Splits each edge at its t (from its first vertex), placing the new point on each key's Hermite curve, and
    # joins the new points that share a face. Returns the new vertices.
    N = smooth_normals()
    new = []
    for e, a, t in edges_t:
        b = e.other_vert(a)
        places = []
        for k, l in enumerate(layers):
            places.append(hermite(np.array(a[l][:]), np.array(b[l][:]), N[k][a], N[k][b], t))
        ne, nv = bmesh.utils.edge_split(e, a, t)
        for k, l in enumerate(layers):
            nv[l] = places[k]
        nv.co = places[names.index('Basis')] if 'Basis' in names else places[0]
        nv[old_id] = 0
        new.append(nv)
    # Join the new points across each face they share.
    news = set(new)
    for f in list({f for v in new for f in v.link_faces}):
        if not f.is_valid:
            continue
        vs = [v for v in f.verts if v in news]
        if len(vs) == 2:
            bmesh.ops.connect_verts(bm, verts=vs)
    print('CUT %s: %d points' % (label, len(new)))
    return new

# 2. The underbust ring: every edge from the 16.36 ring up to a vertex above it, cut at UNDERBUST.
ring = [by_old(i) for i in RING]
ringset = set(ring)
up = []
for v in ring:
    for e in v.link_edges:
        o = e.other_vert(v)
        if o in ringset or o.co.z <= v.co.z + 0.05:
            continue
        t = (UNDERBUST - v.co.z) / (o.co.z - v.co.z)
        up.append((e, v, float(np.clip(t, 0.25, 0.75))))
# Diagonals across the band leave triangles with only one cut edge: take out the band's diagonals first, so its
# faces are quads (or a few-sided faces at the armpit) with exactly two upward edges each.
band = {f for v in ring for f in v.link_faces if all(w in ringset or w.co.z > v.co.z - 0.05 for w in f.verts)}
diag = []
for e in {e for f in band for e in f.edges}:
    a, b = e.verts
    if (a in ringset) == (b in ringset):
        continue
    if len([f for f in e.link_faces if f in band]) == 2:
        r, o = (a, b) if a in ringset else (b, a)
        # an upward edge whose two faces both reach another ring vertex: a diagonal if the faces' other ring
        # vertices lie either side of r along the ring... keep the most upright edge from each ring vertex
        diag.append((e, r, o))
keep = set()
for v in ring:
    cand = [(e, o) for e, r, o in diag if r is v]
    allup = [e for e in v.link_edges if e.other_vert(v) not in ringset and e.other_vert(v).co.z > v.co.z + 0.05]
    if not allup:
        continue
    best = max(allup, key=lambda e: (e.other_vert(v).co.z - v.co.z) / (e.other_vert(v).co - v.co).length)
    keep.add(best)
drop = [e for e, r, o in diag if e not in keep]
bmesh.ops.dissolve_edges(bm, edges=drop, use_verts=False)
bm.edges.ensure_lookup_table()
up = []
for v in ring:
    for e in v.link_edges:
        o = e.other_vert(v)
        if o in ringset or o.co.z <= v.co.z + 0.05:
            continue
        t = (UNDERBUST - v.co.z) / (o.co.z - v.co.z)
        up.append((e, v, float(np.clip(t, 0.25, 0.75))))
under = cut(up, 'underbust')
print('DIAGONALS taken out', len(drop))

# 3. Optional vertical lines through the middle of each front chest column.
if COLUMNS:
    across = []
    for f in list(bm.faces):
        pass
    rows = [v for v in bm.verts if abs(v.co.y) > 0 and v.co.y < -1.0 and 16.3 < v.co.z < TOP_ROW_Z + 0.05]
    es = set()
    for v in rows:
        for e in v.link_edges:
            o = e.other_vert(v)
            if o.co.y > -1.0 or not (16.3 < o.co.z < TOP_ROW_Z + 0.05):
                continue
            if abs(o.co.z - v.co.z) < 0.15 and abs(o.co.x - v.co.x) > 0.5 and max(abs(o.co.x), abs(v.co.x)) < 1.7:
                es.add(e)
    edges_t = []
    for e in es:
        a, b = sorted(e.verts, key=lambda v: abs(v.co.x))
        edges_t.append((e, a, 0.5))
    cut(edges_t, 'columns')

# 4. Every face back to triangles, each quad split on its shorter diagonal.
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method='SHORT_EDGE', ngon_method='BEAUTY')

# 5. Numbers: old vertices keep theirs; the first new ones take the freed numbers, the rest follow.
freed = sorted(X_CENTRES)
newv = [v for v in bm.verts if v[old_id] == 0]
order = {}
for v in bm.verts:
    if v[old_id]:
        order[v] = v[old_id] - 1
nxt = NV0
for k, v in enumerate(newv):
    if k < len(freed):
        order[v] = freed[k]
    else:
        order[v] = nxt; nxt += 1
assert len(set(order.values())) == len(order)
bm.verts.sort(key=lambda v: order[v])
bm.verts.ensure_lookup_table()
bm.verts.layers.int.remove(old_id)
bm.normal_update()
nv = len(bm.verts); nf = len(bm.faces)
bm.to_mesh(me); me.update()
kb = me.shape_keys.key_blocks
for i, v in enumerate(me.vertices):
    v.co = kb[0].data[i].co
# Checks: closed, mirror in every key.
P = np.array([v.co[:] for v in me.vertices])
mi = [int(np.linalg.norm(P - P[i] * [-1, 1, 1], axis=1).argmin()) for i in range(len(P))]
for k in kb:
    K = np.array([d.co[:] for d in k.data])
    print('MIRROR %-12s %.4f' % (k.name, np.abs(K[mi] * [-1, 1, 1] - K).max()))
bm2 = bmesh.new(); bm2.from_mesh(me)
print('OPEN edges', sum(1 for e in bm2.edges if len(e.link_faces) != 2))
print('CHESTREBUILD vertices %d -> %d, triangles %d' % (NV0, nv, nf))
bpy.ops.wm.save_as_mainfile(filepath=OUT, copy=True)
