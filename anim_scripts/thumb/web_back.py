"""Blender: on a v2 file that already has the separate thumb (build_thumb.py's, maybe hand-edited, as Maru's
Models/v2body.blend of 2026-12-02), moves the web between thumb and fingers one band back toward the wrist (Maru's ask,
2026-12-02): the knuckle ring's 317-324 is closed off with the palm by a face 309-317-324-316, and the thumb's 7-corner
root ring (344-350) is joined to the 5-corner hole left (309, 316, 437, 436, 435), zipped by angle round the thumb.
No vertex is added, moved or re-weighted; only faces change. Both sides.
  blender -b <in.blend> --python anim_scripts/thumb/web_back.py -- <out.blend>"""
import bpy, bmesh, sys, os, numpy as np

out = os.path.abspath(sys.argv[sys.argv.index('--') + 1]); assert out != os.path.abspath(bpy.data.filepath), 'never over the file it opened'
ROOT = list(range(344, 351))                 # the thumb's root ring, in build_thumb's order
OLD_HOLE = [309, 317, 324, 316, 437, 436, 435]
HOLE = [309, 316, 437, 436, 435]
CLOSE = [309, 317, 324, 316]

body = bpy.data.objects['Body']; me = body.data; rig = bpy.data.objects['metarig']
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
V0 = np.array([v.co for v in me.vertices])
def mirror_of(i):
    d = np.linalg.norm(V0 - V0[i] * [-1, 1, 1], axis=1); j = int(d.argmin()); assert d[j] < 1e-4, (i, d[j]); return j
uv = me.uv_layers['UVMap'].data; UVs = np.zeros((len(V0), 2)); UVn = np.zeros(len(V0))
for l in me.loops: UVs[l.vertex_index] += uv[l.index].uv; UVn[l.vertex_index] += 1
UVs /= np.maximum(UVn, 1)[:, None]

bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); uvl = bm.loops.layers.uv['UVMap']; made = []
for s in 'LR':
    m = (lambda i: i) if s == 'L' else mirror_of
    root, old, hole, close = [m(i) for i in ROOT], set(m(i) for i in OLD_HOLE), [m(i) for i in HOLE], [m(i) for i in CLOSE]
    rs = set(root)
    gone = [f for f in bm.faces if any(v.index in rs for v in f.verts) and any(v.index in old for v in f.verts)]
    assert len(gone) >= 7, ('the band between hole and root ring not found', s, len(gone))
    for f in gone: bm.faces.remove(f)
    for e in [e for e in bm.edges if not e.link_faces]: bm.edges.remove(e)
    # the thumb's line: from its root bone's head to its last bone's tail
    a = np.array(rig.data.bones['thumb.' + s].head_local); c = np.array(rig.data.bones['thumb.%s.001' % s].tail_local)
    ax = (c - a) / np.linalg.norm(c - a); P = lambda i: np.array(bm.verts[i].co); ctr = np.mean([P(i) for i in hole], 0)
    # angles round the thumb's line from the hole's first corner, increasing the way the hole runs
    d0 = P(hole[0]) - ctr; d0 -= (d0 @ ax) * ax; d0 /= np.linalg.norm(d0); w = np.cross(ax, d0)
    rc = np.mean([P(i) for i in root], 0)   # each loop measured round its own middle (the root ring hangs below the hole's)
    def ang(i, cc):
        d = P(i) - cc; x = np.arctan2(d @ w, d @ d0) % (2 * np.pi); return 0.0 if x > 2 * np.pi - 1e-5 else x
    if np.unwrap([ang(i, ctr) for i in hole])[-1] < 0: w = -w
    ha = list(np.unwrap([ang(i, ctr) for i in hole]))
    if np.unwrap([ang(i, rc) for i in root])[-1] < np.unwrap([ang(i, rc) for i in root])[0]: root = root[::-1]
    k0 = int(np.argmin([ang(i, rc) for i in root])); root = root[k0:] + root[:k0]; ta = list(np.unwrap([ang(i, rc) for i in root]))
    assert all(np.diff(ha) > 0) and all(np.diff(ta) > 0) and ha[-1] < 2 * np.pi and ta[-1] < 2 * np.pi, (ha, ta)
    ha.append(ha[0] + 2 * np.pi); ta.append(ta[0] + 2 * np.pi); H = hole + hole[:1]; T = root + root[:1]
    i = j = 0; faces = []
    while i < len(hole) or j < len(root):
        if j < len(root) and (i >= len(hole) or ta[j + 1] <= ha[i + 1]): faces.append((H[i], T[j + 1], T[j])); j += 1
        else: faces.append((H[i], H[i + 1], T[j])); i += 1
    faces.append(tuple(close))
    for f in faces:
        F = bm.faces.new([bm.verts[k] for k in f]); made.append(F)
        for l in F.loops: l[uvl].uv = UVs[l.vert.index]
# wound as their neighbours: each shared edge run the other way
done = set(bm.faces) - set(made); flips = 0
def runs(f, a, b): return any(l.vert is a and l.link_loop_next.vert is b for l in f.loops)
while set(made) - done:
    moved = False
    for f in [f for f in made if f not in done]:
        for e in f.edges:
            o = [g for g in e.link_faces if g is not f and g in done]
            if o:
                a, b = e.verts
                if runs(f, a, b) == runs(o[0], a, b): f.normal_flip(); flips += 1
                done.add(f); moved = True; break
    assert moved
bad = [e.index for e in bm.edges if len(e.link_faces) != 2]
bm.normal_update(); bm.to_mesh(me); bm.free(); me.update()
print('WEB back: faces made', len(made), 'flipped', flips, 'edges not on two faces', bad, 'triangles', sum(len(p.vertices) - 2 for p in me.polygons))
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
