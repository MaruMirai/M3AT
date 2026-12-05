"""Poses a rig by world turns as pose_frames.py does and dumps the driven collar and blade turns (degrees) and own_vals.
  blender -b <file> --python fwd_dump.py -- <in.npz> <out.npz> [property=value ...]"""
import bpy, sys, numpy as np, math
from mathutils import Matrix
a = sys.argv[sys.argv.index('--') + 1:]; D = np.load(a[0]); gb = list(D['bones']); rig = bpy.data.objects['metarig']; arm = rig.data
if rig.animation_data: rig.animation_data.action = None
for kv in a[2:]: k, v = kv.split('='); assert k in rig, k; rig[k] = float(v)
order = sorted(arm.bones, key=lambda b: len(b.parent_recursive)); src = {b.name: ('upper_arm' + b.name[7:] if b.name.startswith('arm_aim.') else b.name) for b in order}
out = []
for R in D['R']:
    K = {}
    for b in order:
        pk = K.get(b.parent.name) if b.parent else Matrix.Identity(4); pb = rig.pose.bones[b.name]
        if src[b.name] in gb:
            h = b.head_local; K[b.name] = Matrix.Translation(pk @ h) @ Matrix(R[gb.index(src[b.name])].tolist()).to_4x4() @ Matrix.Translation(-h)
            if b.name.startswith('upper_arm.'): continue
            pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
        else: K[b.name] = pk
    rig.update_tag(); bpy.context.view_layer.update(); bpy.context.view_layer.update()
    row = []
    for s in 'LR':
        p = rig.pose.bones
        row += [math.degrees(p['collar_up.' + s].rotation_euler[1]), math.degrees(p['collar_fwd.' + s].rotation_euler[1]),
                math.degrees(p['blade_up.' + s].rotation_euler[1]), math.degrees(p['blade_fwd.' + s].rotation_euler[1])]
        row += list(p['own_vals.' + s].location[:2]) if 'own_vals.' + s in p else [0, 0]
    out.append(row)
np.savez(a[1], A=np.array(out)); print('DUMPED', len(out))
