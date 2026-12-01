"""Blender's own posed Body in battery poses, for checking the lab: -- <poses.npz (names, bones, R)> <out.npz>"""
import bpy, numpy as np, sys
from mathutils import Matrix
a = sys.argv[sys.argv.index('--') + 1:]; P = np.load(a[0]); rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']
gb = list(P['bones']); order = sorted(rig.data.bones, key=lambda b: len(b.parent_recursive)); out = []
for kb in (body.data.shape_keys.key_blocks if body.data.shape_keys else []): kb.value = 0
for R in P['R']:
    K = {}
    for b in order:
        pb = rig.pose.bones[b.name]; pb.rotation_mode = 'QUATERNION'
        pk = K.get(b.parent.name, Matrix.Identity(4)) if b.parent else Matrix.Identity(4)
        if b.name in gb:
            h = b.head_local; K[b.name] = Matrix.Translation(pk @ h) @ Matrix(R[gb.index(b.name)].tolist()).to_4x4() @ Matrix.Translation(-h)
            pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
        else: K[b.name] = pk; pb.matrix_basis = Matrix.Identity(4)
    for _ in range(4): bpy.context.view_layer.update()
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = ev.to_mesh()
    out.append([tuple(body.matrix_world @ v.co) for v in m.vertices]); ev.to_mesh_clear()
np.savez(a[1], X=np.array(out)); print('BCHECK', len(out))
