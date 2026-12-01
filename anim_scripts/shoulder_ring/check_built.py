"""Blender: the built file against the one it came from: left mirrors right (places, every key, weights), weights sum
to 1, everything off the ring unchanged, and Blender's posed body against the lab's for common.py's poses.
  blender -b <built.blend> --python check_built.py -- <old dump.npz> <new dump.npz> <posed.npz>"""
import bpy, sys, numpy as np
from mathutils import Matrix, kdtree
old, new, posed = [np.load(x) for x in sys.argv[sys.argv.index('--') + 1:]]
body = bpy.data.objects['Body']; me = body.data; rig = bpy.data.objects['metarig']
V = np.array([tuple(v.co) for v in me.vertices]); kb = me.shape_keys.key_blocks
kd = kdtree.KDTree(len(V)); [kd.insert(p, i) for i, p in enumerate(V)]; kd.balance()
tw = np.array([kd.find((-x, y, z))[1] for x, y, z in V]); F = np.array([-1, 1, 1])
print('mirror: places %.5f' % np.abs(V[tw] * F - V).max(), {k.name: round(float(np.abs(np.array([tuple(p.co) for p in k.data])[tw] * F - np.array([tuple(p.co) for p in k.data])).max()), 4) for k in kb})
names = {g.index: g.name for g in body.vertex_groups}; fl = lambda n: n.replace('.L', '\0').replace('.R', '.L').replace('\0', '.R')   # hand.L.001 too
G = [{names[g.group]: g.weight for g in v.groups} for v in me.vertices]
D = {b.name for b in rig.data.bones if b.use_deform}
print('mirror: weights', max(abs(x - G[tw[i]].get(fl(n), 0)) for i, g in enumerate(G) for n, x in g.items() if n in D), 'sums off 1 by', max(abs(sum(x for n, x in g.items() if n in D) - 1) for g in G))
a, c = old['V'], new['V']; d = np.linalg.norm(c[:, None] - a[None], axis=2); j = d.argmin(1); same = d.min(1) < 1e-5
k = [x for x in old.files if x.startswith('key_')]
print('vertices not in the old body (the ring): %d; the other %d: weights differ by %.6f, keys by %.6f' % ((~same).sum(), same.sum(), np.abs(old['W'][j[same]] - new['W'][same]).max(), max(np.abs(old[x][j[same]] - new[x][same]).max() for x in k)))
print('ring, keys largest move: ', {x[4:]: round(float(np.linalg.norm(new[x][~same], axis=1).max()), 2) for x in k})
order = sorted(rig.data.bones, key=lambda b: len(b.parent_recursive)); gb = [str(x) for x in posed['bones']]; worst = 0
for k_ in kb: k_.value = 0
for pb in rig.pose.bones: pb.rotation_mode = 'QUATERNION'
for R, X in zip(posed['R'], posed['X']):
    K = {}
    for b in order:
        pk = K.get(b.parent.name, Matrix.Identity(4)) if b.parent else Matrix.Identity(4); K[b.name] = pk
        if b.name in gb:
            h = b.head_local; K[b.name] = Matrix.Translation(pk @ h) @ Matrix(R[gb.index(b.name)].tolist()).to_4x4() @ Matrix.Translation(-h)
    for b in order:
        pk = K[b.parent.name] if b.parent else Matrix.Identity(4)
        rig.pose.bones[b.name].matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local if b.name in gb else Matrix.Identity(4)
    for _ in range(3): bpy.context.view_layer.update()
    e = body.evaluated_get(bpy.context.evaluated_depsgraph_get()); P = np.array([tuple(e.matrix_world @ v.co) for v in e.data.vertices])
    worst = max(worst, np.abs(P - X).max())
print('CHECKED: Blender against the lab, worst %.5f over %d poses' % (worst, len(posed['R'])))
