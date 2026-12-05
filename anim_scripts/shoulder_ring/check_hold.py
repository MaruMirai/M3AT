"""Blender: the live rig against the lab, posed on the left, and the same poses mirrored onto the right.
  blender -b <hold.blend> --python check_hold.py -- <posed.npz>"""
import bpy, sys, numpy as np
from mathutils import Matrix
d = np.load(sys.argv[-1]); gb = [str(x) for x in d['bones']]; body = bpy.data.objects['Body']; rig = bpy.data.objects['metarig']; me = body.data
for k in me.shape_keys.key_blocks: k.value = 0
V = np.array([tuple(body.matrix_world @ v.co) for v in me.vertices]); M = np.diag([-1., 1, 1]); tw = np.array([np.linalg.norm(V @ M - v, axis=1).argmin() for v in V])
order = sorted(rig.data.bones, key=lambda b: len(b.parent_recursive)); sw = lambda n: n.replace('.L', '\0').replace('.R', '.L').replace('\0', '.R')
for pb in rig.pose.bones:
    if not pb.name.startswith('arm_ring'): pb.rotation_mode = 'QUATERNION'
for side in 'LR':
    res = []
    for R, X, nm in zip(d['R'], d['X'], d['names']):
        K = {}; get = lambda n: R[gb.index(n)] if side == 'L' else M @ R[gb.index(sw(n))] @ M
        for b in order:
            pk = K.get(b.parent.name, Matrix.Identity(4)) if b.parent else Matrix.Identity(4); K[b.name] = pk
            if b.name in gb: h = b.head_local; K[b.name] = Matrix.Translation(pk @ h) @ Matrix(get(b.name).tolist()).to_4x4() @ Matrix.Translation(-h)
        for b in order:
            if b.name not in gb: continue
            pk = K[b.parent.name] if b.parent else Matrix.Identity(4); rig.pose.bones[b.name].matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
        bpy.context.view_layer.update(); e = body.evaluated_get(bpy.context.evaluated_depsgraph_get())   # one update only, as when posing by hand
        Y = np.array([tuple(e.matrix_world @ v.co) for v in e.data.vertices]); Z = X if side == 'L' else X[tw] @ M
        res.append((float(np.nanmax(np.abs(Y - Z))), str(nm))); arm = V[:, 0] * (1 if side == 'L' else -1) > 1.2; assert not np.isnan(Z[arm]).any()
    print('CHECK %s: worst %.5f (%s) over %d poses (every vertex of the posed arm compared)' % ((side,) + max(res) + (len(res),)), [x for x in sorted(res, reverse=True)[:4]])
