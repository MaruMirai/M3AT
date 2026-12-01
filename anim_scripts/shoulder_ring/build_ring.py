"""Blender: the fan outside the armhole made a full ring of eight, both sides (2026-12-01).
  blender -b Models/v2body.blend --python anim_scripts/shoulder_ring/build_ring.py -- <out.blend> <ring.npz>
The faces between the armhole (26-33) and the elbow ring (295-302) are remade as two bands of quads, each split on its
shorter diagonal (the old faces were triangles too). Eight of the fan's ten vertices are kept as the ring, two go, so
the vertices numbered after them move down. Places and weights: save_fit.py's. Shape keys and the garment groups off
the old surface. The band's UVs are laid anew as one strip on the arm's own row (the old ones were cut into teeth), everything
else's kept; uv_check.py says whether the strip lies over another chart. The right side is the left mirrored.
Never saves over its input."""
import bpy, bmesh, sys, numpy as np
from mathutils import Vector, kdtree
from mathutils.geometry import closest_point_on_tri
out, fit = sys.argv[sys.argv.index('--') + 1:][:2]; fit = np.load(fit)
assert bpy.path.abspath(out) != bpy.data.filepath, 'never over the file it opened'
AH = list(range(26, 34)); EL = list(range(295, 303))
RAIL = {434: 29, 411: 30, 415: 31, 436: 32, 437: 33}              # fan vertices on a line armhole -> elbow ring
DIAG = {432: 29, 435: 30, 431: 31, 433: 32, 438: 33}              # ones on the diagonal of the sector starting there
FAN = sorted(list(RAIL) + list(DIAG)); RING, GONE = FAN[:8], FAN[8:]
body = bpy.data.objects['Body']; me = body.data
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
assert len(me.vertices) == int(fit['nV']), 'not the body the fit was made on'
to_local = body.matrix_world.inverted()
V0 = [v.co.copy() for v in me.vertices]; kd = kdtree.KDTree(len(V0))
for i, p in enumerate(V0): kd.insert(p, i)
kd.balance()
def twin(i):
    _, k, d = kd.find(Vector((-V0[i].x, V0[i].y, V0[i].z))); assert d < 1e-4, (i, d); return k
bones = [str(x) for x in fit['bones']]; gi = {g.name: g.index for g in body.vertex_groups}; gname = {v: k for k, v in gi.items()}
def flip(n): return n[:-2] + '.R' if n.endswith('.L') else n[:-2] + '.L' if n.endswith('.R') else n
deform = {b.name for b in bpy.data.objects['metarig'].data.bones if b.use_deform}
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
uv = bm.loops.layers.uv.active; dl = bm.verts.layers.deform.verify()
keys = [bm.verts.layers.shape[k.name] for k in me.shape_keys.key_blocks]
def bary(p, a, b, c):
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11, d20, d21 = v0.dot(v0), v0.dot(v1), v1.dot(v1), v2.dot(v0), v2.dot(v1)
    den = d00 * d11 - d01 * d01; v = (d11 * d20 - d01 * d21) / den; w = (d00 * d21 - d01 * d20) / den
    return 1 - v - w, v, w
gone_faces, new = [], {}
left = None
for side in 'LR':
    m = (lambda i: i) if side == 'L' else twin
    member = {}                                                   # vertex -> its sectors (0-7, between lines k and k+1)
    for k in range(8):
        for i in (AH[k], EL[k]): member[m(i)] = {k, (k - 1) % 8}
    for f, a in RAIL.items(): member[m(f)] = {a - 26, (a - 27) % 8}
    for f, a in DIAG.items(): member[m(f)] = {a - 26}
    ah = {m(i) for i in AH}; el = {m(i) for i in EL}; fan = {m(i) for i in FAN}; sect = {k: [] for k in range(8)}; tri = {k: [] for k in range(8)}
    for f in bm.faces:
        s = {v.index for v in f.verts}
        if not s <= member.keys() or not (s & fan or (s & ah and s & el)): continue
        c = set.intersection(*[member[i] for i in s]); assert len(c) == 1, (side, s, c); k = c.pop(); sect[k].append(f)
        ls = list(f.loops)
        for j in range(1, len(ls) - 1):
            t = (ls[0], ls[j], ls[j + 1])
            tri[k].append(([l.vert.co.copy() for l in t], [[l.vert[kl].copy() for l in t] for kl in keys], [l[uv].uv.copy() for l in t], [dict(l.vert[dl].items()) for l in t]))
    assert sum(len(t) for t in tri.values()) == 36, (side, {k: len(t) for k, t in tri.items()})
    def look(q, ks):
        best = None
        for k in ks:
            for t in tri[k]:
                p = closest_point_on_tri(q, *t[0]); d = (p - q).length
                if best is None or d < best[0]: best = (d, p, t)
        return best[0], bary(best[1], *best[2][0]), best[2]
    Q = []
    for k in range(8):
        q = to_local @ Vector(fit['P'][k])
        if side == 'R': q.x = -q.x
        Q.append(q)
    data = []
    if side == 'L':
        for k in range(8):
            d, w, t = look(Q[k], range(8)); assert d < 1e-3, (k, d)
            ks = [kc[0] * w[0] + kc[1] * w[1] + kc[2] * w[2] for kc in t[1]]
            other = {}
            for x, g in zip(w, t[3]):
                for n, v in g.items():
                    if gname[n] not in deform: other[gname[n]] = other.get(gname[n], 0) + x * v
            data.append((ks, {n: v for n, v in other.items() if v > 1e-4}))
        left = data
    else: data = [([Vector((-c.x, c.y, c.z)) for c in ks], {flip(n): v for n, v in o.items()}) for ks, o in left]
    # UVs: the old band was cut into teeth (faces with a side on the elbow ring in the arm's strip, the others in the
    # torso's charts). The new one is a single strip on the elbow ring's row, cut where the forearm's is (31 to 300).
    # The elbow ring keeps its UVs; the armhole is spaced by its lengths, as near the old teeth's tips as that allows.
    eu, tip = {}, {}
    for k in range(8):
        j = (k + 1) % 8; base = [f for f in sect[k] if {m(EL[k]), m(EL[j])} <= {v.index for v in f.verts}]; assert len(base) == 1
        for l in base[0].loops:
            if l.vert.index == m(EL[k]): eu[(k, k)] = l[uv].uv.copy()
            if l.vert.index == m(EL[j]): eu[(j, k)] = l[uv].uv.copy()
    for k in range(8):                                            # a line but the cut has one UV, not one a sector
        if AH[k] != 31: eu[(k, k)] = eu[(k, (k - 1) % 8)] = (eu[(k, k)] + eu[(k, (k - 1) % 8)]) / 2
    lo_, hi_ = [Vector([f(u[i] for u in eu.values()) for i in (0, 1)]) for f in (min, max)]
    for k in range(8):                                            # a tip: an armhole corner of a face by the strip
        for f in sect[k]:
            for l in f.loops:
                if l.vert.index in ah and all(lo_[i] - 0.12 < l[uv].uv[i] < hi_[i] + 0.12 for i in (0, 1)) and \
                   all(lo_[0] - 0.03 < x[uv].uv[0] < hi_[0] + 0.03 and lo_[1] - 0.12 < x[uv].uv[1] < hi_[1] + 0.12 for x in f.loops):
                    tip.setdefault(l.vert.index, l[uv].uv.copy())
    CUT = AH.index(31); order = [(CUT + n) % 8 for n in range(8)] + [CUT]   # 31 ... 30, 31
    A0 = [V0[m(AH[k])] for k in order]; at = np.concatenate([[0], np.cumsum([(A0[n + 1] - A0[n]).length for n in range(8)])])
    # corner n of the strip is line order[n]; its sector is order[n] (the one after it) or, at the far end, the one before
    EU = [eu[(order[n], order[n])] for n in range(8)] + [eu[(CUT, (CUT - 1) % 8)]]
    known = [(n, tip[m(AH[order[n]])]) for n in range(1, 8) if m(AH[order[n]]) in tip]
    dens = np.mean([(t - EU[n]).length / (A0[n] - V0[m(EL[order[n]])]).length for n, t in known])
    sgn = 1 if EU[8][0] > EU[0][0] else -1
    off = np.mean([t[0] - sgn * dens * at[n] for n, t in known]); vt = np.mean([t[1] for n, t in known])
    AU = [Vector((off + sgn * dens * at[n], vt)) for n in range(9)]
    print(side, 'strip: tips known at', [AH[order[n]] for n, _ in known], 'density %.4f' % dens, 'elbow row u %.3f to %.3f, armhole row %.3f to %.3f, v %.3f' % (EU[0][0], EU[8][0], AU[0][0], AU[8][0], vt))
    UV = {}
    for n in range(8):
        k, j = order[n], order[n + 1]
        for c, i in ((n, k), (n + 1, j)):
            t = (Q[i] - V0[m(AH[i])]).length / ((Q[i] - V0[m(AH[i])]).length + (V0[m(EL[i])] - Q[i]).length)
            UV[('a', i, k)] = AU[c]; UV[('r', i, k)] = AU[c].lerp(EU[c], t)
        UV[('e', k, k)] = eu[(k, k)]; UV[('e', j, k)] = eu[(j, k)]
    meta = {k: (sect[k][0].smooth, sect[k][0].material_index, sum((f.normal * f.calc_area() for f in sect[k]), Vector()).normalized()) for k in sect}
    old = [f for k in sect for f in sect[k]]; oe = {e for f in old for e in f.edges}
    for f in old: bm.faces.remove(f)
    for e in oe:
        if e.is_valid and not e.link_faces: bm.edges.remove(e)
    ring = [bm.verts[m(i)] for i in RING]
    for k, v in enumerate(ring):
        ks, o = data[k]
        for kl, c in zip(keys, ks): v[kl] = c
        v[keys[0]] = Q[k]; v.co = Q[k]; v[dl].clear()
        for n, x in o.items(): v[dl][gi[n]] = x
        for n, x in zip(bones, fit['W'][k]):
            if x > 0: v[dl][gi[n if side == 'L' else flip(n)]] = float(x)
    vert = {'a': [bm.verts[m(i)] for i in AH], 'r': ring, 'e': [bm.verts[m(i)] for i in EL]}
    for k in range(8):
        j = (k + 1) % 8
        for lo, hi in (('a', 'r'), ('r', 'e')):
            c = [(lo, k), (lo, j), (hi, j), (hi, k)]; P = [vert[n][i].co for n, i in c]
            two = [(0, 1, 2), (0, 2, 3)] if (P[0] - P[2]).length <= (P[1] - P[3]).length else [(0, 1, 3), (1, 2, 3)]
            for t in two:
                cs = [c[x] for x in t]; f = bm.faces.new([vert[n][i] for n, i in cs]); f.normal_update()
                f.smooth, f.material_index = meta[k][:2]
                if f.normal.dot(meta[k][2]) < 0: f.normal_flip()
                where = {vert[n][i].index: (n, i) for n, i in cs}
                for l in f.loops: n, i = where[l.vert.index]; l[uv].uv = UV[(n, i, k)]
    gone_faces += [bm.verts[m(i)] for i in GONE]
for v in gone_faces:
    assert not v.link_faces, v.index
    bm.verts.remove(v)
bm.normal_update(); bm.to_mesh(me); bm.free(); me.update()
print('BUILT %d vertices, %d triangles, non-manifold edges %d' % (len(me.vertices), sum(len(p.vertices) - 2 for p in me.polygons),
      sum(1 for c in __import__('collections').Counter(tuple(sorted(e)) for p in me.polygons for e in p.edge_keys).values() if c != 2)))
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
