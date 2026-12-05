"""Adds a vertex on each of the cap-top edges 225-421/422/423 and 224-421 (the next one round to the back) on the left, fitted
there and mirrored to the right (run symfix.py first: the body must be mirror exact), placed and weighted so that,
posed, it sits on the Catmull-Rom curve through its edge's neighbours (rounding the corner the lowered arm makes).
  blender -b <in.blend> --python capround.py -- <out.blend>"""
import bpy, bmesh, math, sys, numpy as np
from mathutils import Vector, Matrix
out = sys.argv[sys.argv.index('--') + 1]
for o in bpy.data.objects:
    if o.mode != 'OBJECT':
        bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode='OBJECT')
body = bpy.data.objects['Body']; arm = body.modifiers['Armature'].object; me = body.data
print('preserve volume', body.modifiers['Armature'].use_deform_preserve_volume)
EDGES = [(225, 421), (225, 422), (225, 423), (224, 421)]
V0 = np.array([v.co[:] for v in me.vertices]); N = len(V0)
adj = {i: set() for i in range(N)}
for e in me.edges: a, b = e.vertices; adj[a].add(b); adj[b].add(a)
def mirror(i):
    p = V0[i] * [-1, 1, 1]; j = int(np.argmin(np.linalg.norm(V0 - p, axis=1))); assert np.linalg.norm(V0[j] - p) < 1e-4; return j
def chain(a, b):
    d = V0[b] - V0[a]; d /= np.linalg.norm(d)
    p0 = min(adj[a] - {b}, key=lambda n: (V0[n] - V0[a]) @ d / np.linalg.norm(V0[n] - V0[a]))
    p3 = max(adj[b] - {a}, key=lambda n: (V0[n] - V0[b]) @ d / np.linalg.norm(V0[n] - V0[b]))
    return [p0, a, b, p3]
CH = [chain(a, b) for a, b in EDGES]; print('chains', CH)
import os
BULGE = float(os.environ.get('BULGE', '1'))
def cr(P): m = (P[1] + P[2]) / 2; return m + BULGE * ((-P[0] + 9 * P[1] + 9 * P[2] - P[3]) / 16 - m)
gn = {g.index: g.name for g in body.vertex_groups}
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
    if (x, z) == (30, -50): print('fore L', arm.pose.bones['forearm.L'].head, 'R', arm.pose.bones['forearm.R'].head)
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    P = np.array([v.co[:] for v in ev.data.vertices])
    S = {n: mwi @ A @ np.array(arm.pose.bones[n].matrix) @ np.linalg.inv(np.array(arm.data.bones[n].matrix_local)) @ Ai @ mw for n in deform}
    data.append((P, S))
pb.rotation_euler = (0, 0, 0); pr.rotation_euler = (0, 0, 0); bpy.context.view_layer.update()
# check our skinning reproduces Blender's on the chain vertices (object space)
P, S = data[12]
for i in CH[1]:
    w = wv(i); M = sum(w[n] * S[n] for n in w); print('check', i, np.round(M[:3, :3] @ V0[i] + M[:3, 3] - P[i], 4))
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
        mid = [np.linalg.norm(sum(w[n] * S[n] for n in w)[:3, :3] @ xx + sum(w[n] * S[n] for n in w)[:3, 3] - (P[a] + P[b]) / 2) for P, S in data]
        if best is None or np.mean(err) < best[0]: best = (np.mean(err), t, xx, w, max(err), np.mean(mid))
    print('edge', a, b, 't %.3f mean err %.4f max %.4f (curve off chord mean %.3f)' % (best[1], best[0], best[4], best[5]), 'rest off cr', np.round(best[2] - cr(V0[ch]), 3))
    fits.append(best)
# build: split the six edges with bmesh, then set places, keys and weights
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
want = []
for (a, b), f in zip(EDGES, fits):
    want.append(((a, b), f, False)); want.append(((mirror(a), mirror(b)), f, True))
emap = {frozenset((e.verts[0].index, e.verts[1].index)): e for e in bm.edges}
res = bmesh.ops.subdivide_edges(bm, edges=[emap[frozenset(k)] for k, _, _ in want], cuts=1, use_grid_fill=False)
newv = [e for e in res['geom_inner'] if isinstance(e, bmesh.types.BMVert)]
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method='BEAUTY', ngon_method='BEAUTY')
bm.verts.index_update(); bm.verts.ensure_lookup_table(); print('new verts', [v.index for v in newv], 'faces', len(bm.faces))
sk = bm.verts.layers.shape; dl = bm.verts.layers.deform.active
gidx = {g.name: g.index for g in body.vertex_groups}
basis_name = me.shape_keys.key_blocks[0].name if me.shape_keys else None
for v in newv:
    # each new vertex still sits at its edge's middle here (several share neighbours, so match by place)
    (a, b), f, mir = min(want, key=lambda w: np.linalg.norm(np.array(v.co[:]) - (V0[w[0][0]] + V0[w[0][1]]) / 2))
    ch = CH[EDGES.index((mirror(a), mirror(b)) if mir else (a, b))]
    if mir: ch = [mirror(i) for i in ch]
    xw = f[2] * ([-1, 1, 1] if mir else 1)
    co = Vector(xw); v.co = co
    for name in sk.keys():
        L = sk[name]; base = cr(V0[ch]); kp = cr(np.array([bm.verts[i][L][:] for i in ch]))
        v[L] = Vector(xw + (kp - base)) if name != basis_name else co
    dv = v[dl]
    for n in deform:
        if gidx[n] in dv: del dv[gidx[n]]
    for n, wt in f[3].items():
        n2 = (n[:-2] + '.R' if n.endswith('.L') else n) if mir else n
        dv[gidx[n2]] = wt
bm.to_mesh(me); me.update(); bm.free()
print('verts', len(me.vertices), 'tris', len(me.polygons))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('SAVED', out)
