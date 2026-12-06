"""Carries the shoulder cap's partial middle ring (the vertices capround.py added between the armhole ring and the
shoulder ring, at the top) down both sides, symmetric front and back, and into the armhole ring below
(Maru, 2026-12-05). On the left (the right is the mirror):
  back:  one vertex on 167-358 (the back), joined to 408 (the cap's back) above and into 166 below;
  front: one on 170-361 (front-up, the mirror of 408) and one on 171-362 (the front), joined to 410 above, into 164.
Each new vertex is fitted as capround.py's are: weights a mix of its edge's ends, rest place solved so that, posed,
it lands on the Catmull-Rom curve across the band. The texture seam between the torso and the arm, which zigzagged
across the band, is set along the new chain; only the band's own faces get new UVs (fitted to their neighbours'
places on the sheet), so the rest of the layout is unchanged.
  blender -b Models/v2body.blend --python capband.py -- <out.blend>"""
import bpy, bmesh, math, sys, os, numpy as np
from mathutils import Vector
out = sys.argv[sys.argv.index('--') + 1]
for o in bpy.data.objects:
    if o.mode != 'OBJECT':
        bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode='OBJECT')
body = bpy.data.objects['Body']; arm = body.modifiers['Armature'].object; me = body.data
BULGE = float(os.environ.get('BULGE', '1.6'))
V0 = np.array([v.co[:] for v in me.vertices]); N = len(V0)
assert N == 505, N
adj = {i: set() for i in range(N)}
for e in me.edges: a, b = e.vertices; adj[a].add(b); adj[b].add(a)
def mirror(i):
    p = V0[i] * [-1, 1, 1]; j = int(np.argmin(np.linalg.norm(V0 - p, axis=1))); assert np.linalg.norm(V0[j] - p) < 1e-4; return j
# left-side edges (armhole ring vertex, shoulder ring vertex) the new vertices go on: Mb, Mf1, Mf2
EDGES = [(167, 358), (170, 361), (171, 362)]
def chain(a, b):
    d = V0[b] - V0[a]; d /= np.linalg.norm(d)
    p0 = min(adj[a] - {b}, key=lambda n: (V0[n] - V0[a]) @ d / np.linalg.norm(V0[n] - V0[a]))
    p3 = max(adj[b] - {a}, key=lambda n: (V0[n] - V0[b]) @ d / np.linalg.norm(V0[n] - V0[b]))
    return [p0, a, b, p3]
CH = [chain(a, b) for a, b in EDGES]; print('chains', CH)
def cr(P): m = (P[1] + P[2]) / 2; return m + BULGE * ((-P[0] + 9 * P[1] + 9 * P[2] - P[3]) / 16 - m)
gn = {g.index: g.name for g in body.vertex_groups}; gidx = {g.name: g.index for g in body.vertex_groups}
deform = [g.name for g in body.vertex_groups if g.name in arm.data.bones and arm.data.bones[g.name].use_deform]
def wv(i):
    d = {gn[g.group]: g.weight for g in me.vertices[i].groups if gn[g.group] in deform}
    s = sum(d.values()); return {k: v / s for k, v in d.items()}
mw = np.array(body.matrix_world); A = np.array(arm.matrix_world); Ai = np.linalg.inv(A); mwi = np.linalg.inv(mw)
pb = arm.pose.bones['arm_aim.L']; pb.rotation_mode = 'XYZ'; pr = arm.pose.bones['arm_aim.R']; pr.rotation_mode = 'XYZ'
POSES = [(0, 0)] + [(x, z) for z in (-60, -50, -40, -25, -10, 15, 40, 70) for x in (-60, -30, 0, 30)]
data = []
for x, z in POSES:
    pb.rotation_euler = (math.radians(x), 0, math.radians(z)); pr.rotation_euler = (math.radians(x), 0, -math.radians(z)); bpy.context.view_layer.update()
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    P = np.array([v.co[:] for v in ev.data.vertices])
    S = {n: mwi @ A @ np.array(arm.pose.bones[n].matrix) @ np.linalg.inv(np.array(arm.data.bones[n].matrix_local)) @ Ai @ mw for n in deform}
    data.append((P, S))
pb.rotation_euler = (0, 0, 0); pr.rotation_euler = (0, 0, 0); bpy.context.view_layer.update()
P, S = data[12]
for i in CH[0][1:3]:
    w = wv(i); M = sum(w[n] * S[n] for n in w); print('skin check', i, np.round(M[:3, :3] @ V0[i] + M[:3, 3] - P[i], 4))
fits = []
for (a, b), ch in zip(EDGES, CH):
    wa, wb = wv(a), wv(b); best = None
    for t in np.linspace(0, 1, 41):
        w = {n: (1 - t) * wa.get(n, 0) + t * wb.get(n, 0) for n in set(wa) | set(wb)}
        w = {n: v for n, v in w.items() if v > 0.01}; s = sum(w.values()); w = {n: v / s for n, v in w.items()}
        rows, rhs = [], []
        for k, (P, S) in enumerate(data):
            M = sum(w[n] * S[n] for n in w); tg = cr(P[ch]); r = 3.0 if k == 0 else 1.0
            rows.append(r * M[:3, :3]); rhs.append(r * (tg - M[:3, 3]))
        xx, *_ = np.linalg.lstsq(np.vstack(rows), np.concatenate(rhs), rcond=None)
        err = [np.linalg.norm(sum(w[n] * S[n] for n in w)[:3, :3] @ xx + sum(w[n] * S[n] for n in w)[:3, 3] - cr(P[ch])) for P, S in data]
        if best is None or np.mean(err) < best[0]: best = (np.mean(err), t, xx, w, max(err))
    print('edge', a, b, 't %.3f mean err %.4f max %.4f' % (best[1], best[0], best[4]), 'rest off cr', np.round(best[2] - cr(V0[ch]), 3),
          'weights', {k: round(v, 2) for k, v in best[3].items()})
    fits.append(best)

# The band's faces, in right-side numbers as seen in Maru's screenshot (armhole ring 25-32, shoulder ring 156-163,
# cap 403-406; mirrored for the left). 'Mb', 'Mf1', 'Mf2' are the new vertices. Parts of the sheet: TB the torso's
# back piece, TF its front piece, A the arm.
R_EDGES = {'Mb': (28, 159), 'Mf1': (31, 162), 'Mf2': (32, 163)}
OLD = [(28, 29, 159), (29, 159, 404), (27, 28, 158), (28, 158, 159),
       (31, 162, 405), (31, 162, 163), (31, 32, 163), (25, 32, 163), (25, 157, 163)]
NEW = [((29, 28, 'Mb'), 'TB'), ((29, 'Mb', 404), 'TB'), ((28, 27, 'Mb'), 'TB'),
       ((404, 'Mb', 159), 'A'), (('Mb', 27, 158), 'A'), (('Mb', 158, 159), 'A'),
       ((31, 'Mf1', 405), 'TB'), ((31, 32, 'Mf2'), 'TF'), ((31, 'Mf2', 'Mf1'), 'TF'), ((32, 25, 'Mf2'), 'TF'),
       (('Mf1', 162, 405), 'A'), (('Mf1', 163, 162), 'A'), (('Mf1', 'Mf2', 163), 'A'), (('Mf2', 25, 157), 'A'), (('Mf2', 157, 163), 'A')]
# old faces whose UVs give each part's places (these all exist before and lie in that part)
REF = {'TB': [(28, 159, 29), (27, 158, 28), (29, 404, 403), (405, 31, 30), (29, 403, 30)],
       'TF': [(31, 32, 61), (32, 163, 25), (32, 25, 58)],
       'A': [(159, 404, 29), (28, 158, 159), (159, 160, 404), (405, 162, 31), (31, 163, 32), (25, 163, 157), (159, 160, 373)]}
# the vertices whose sheet places each new place is fitted from (the arm's strip is cut open at 157, so nearest isn't safe)
FIT = {('Mb', 'TB'): (28, 159, 29, 27, 404), ('Mb', 'A'): (28, 158, 159, 404, 160), (27, 'A'): (28, 158, 159, 160),
       ('Mf1', 'TB'): (31, 405, 30, 403), ('Mf1', 'TF'): (31, 32, 25, 163), ('Mf1', 'A'): (31, 162, 163, 405, 32),
       ('Mf2', 'TF'): (32, 163, 25, 31), ('Mf2', 'A'): (32, 163, 25, 157, 162)}

bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
uvl = bm.loops.layers.uv.active; sk = bm.verts.layers.shape; dl = bm.verts.layers.deform.active
basis_name = me.shape_keys.key_blocks[0].name
fdict = {frozenset(v.index for v in f.verts): f for f in bm.faces}
def face(vs): return fdict[frozenset(vs)]
mat_tmpl = face(OLD[0]); smooth = mat_tmpl.smooth; mat = mat_tmpl.material_index
summary = {}
for side in ('R', 'L'):
    m = (lambda i: i) if side == 'R' else mirror
    # each part's known places on the sheet, per vertex
    known = {}
    for part, fl in REF.items():
        d = {}
        for vs in fl:
            f = face([m(i) for i in vs])
            for l in f.loops:
                u = tuple(l[uvl].uv)
                if l.vert.index in d: assert np.allclose(d[l.vert.index], u, atol=1e-5), (side, part, l.vert.index, d[l.vert.index], u)
                d[l.vert.index] = u
        known[part] = d
    # new vertices: place, keys, weights
    nv = {}
    for name, (fit, (a, b), ch) in zip(('Mb', 'Mf1', 'Mf2'), zip(fits, EDGES, CH)):
        ra, rb = R_EDGES[name]
        assert {m(ra), m(rb)} == ({mirror(a), mirror(b)} if side == 'R' else {a, b}), (side, name)
        mir = side == 'R'
        chs = [mirror(i) for i in ch] if mir else ch
        xw = fit[2] * ([-1, 1, 1] if mir else 1)
        v = bm.verts.new(Vector(xw)); bm.verts.ensure_lookup_table()
        for kn in sk.keys():
            L = sk[kn]; base = cr(V0[chs]); kp = cr(np.array([bm.verts[i][L][:] for i in chs]))
            v[L] = Vector(xw + (kp - base)) if kn != basis_name else Vector(xw)
        dv = v[dl]; da, db = bm.verts[chs[1]][dl], bm.verts[chs[2]][dl]
        for g in set(da.keys()) | set(db.keys()):
            if gn[g] in deform: continue
            w = (da.get(g, 0) + db.get(g, 0)) / 2
            if w > 0: dv[g] = w
        for n, wt in fit[3].items():
            n2 = (n[:-2] + '.R' if n.endswith('.L') else n) if mir else n
            dv[gidx[n2]] = wt
        nv[name] = v
    bm.verts.index_update(); bm.verts.ensure_lookup_table()
    def V(k): return nv[k] if isinstance(k, str) else bm.verts[m(k)]
    # outward: the old faces' normals
    outward = {}
    for vs in OLD:
        f = face([m(i) for i in vs])
        for v in f.verts: outward.setdefault(v.index, Vector()); outward[v.index] += f.normal
    for vs in OLD: bm.faces.remove(face([m(i) for i in vs]))
    for vs, part in NEW:
        verts = [V(k) for k in vs]
        o = sum((outward.get(v.index, Vector()) for v in verts), Vector())
        n = (verts[1].co - verts[0].co).cross(verts[2].co - verts[0].co)
        if n.dot(o) < 0: verts = verts[::-1]
        f = bm.faces.new(verts); f.smooth = smooth; f.material_index = mat
        f.normal_update()
        # sheet places: known, or an affine fit of the part's nearby known places to their 3D places
        kd = known[part]
        for l in f.loops:
            i = l.vert.index
            if i in kd: l[uvl].uv = kd[i]; continue
            key = next(k for k in list(nv) + list(range(N)) if V(k) == l.vert)
            ids = [m(j) for j in FIT[(key, part)]]
            X = np.array([bm.verts[j].co[:] for j in ids]); U = np.array([kd[j] for j in ids])
            c = X.mean(0); _, _, vt = np.linalg.svd(X - c); B = vt[:2]
            Q = np.c_[(X - c) @ B.T, np.ones(len(ids))]; coef, *_ = np.linalg.lstsq(Q, U, rcond=None)
            u = np.r_[(np.array(l.vert.co[:]) - c) @ B.T, 1] @ coef
            kd[i] = tuple(u); l[uvl].uv = kd[i]
        summary.setdefault(side, []).append((part, [l.vert.index for l in f.loops], [tuple(round(x, 3) for x in l[uvl].uv) for l in f.loops]))
# drop edges left with no face; set seams where the sheet's places part
for e in [e for e in bm.edges if not e.link_faces]: bm.edges.remove(e)
for e in bm.edges:
    if len(e.link_faces) != 2: continue
    f1, f2 = e.link_faces
    u1 = {l.vert.index: tuple(l[uvl].uv) for l in f1.loops}; u2 = {l.vert.index: tuple(l[uvl].uv) for l in f2.loops}
    e.seam = not all(np.allclose(u1[v.index], u2[v.index], atol=1e-5) for v in e.verts)
for s, fl in summary.items():
    for x in fl: print(s, x)
bm.normal_update()
bad = [f.index for f in bm.faces if f.calc_area() < 1e-6]
print('degenerate', bad)
# winding check: every manifold edge used once each way
for e in bm.edges:
    if len(e.link_faces) == 2:
        a, b = e.verts
        d = [((l.vert == a) and (l.link_loop_next.vert == b)) for f in e.link_faces for l in f.loops if l.vert in (a, b) and l.link_loop_next.vert in (a, b)]
        assert sum(d) == 1, ('winding', a.index, b.index)
bm.to_mesh(me); me.update(); bm.free()
print('verts', len(me.vertices), 'tris', len(me.polygons), 'new', list(range(505, len(me.vertices))))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('SAVED', out)
