"""Poses a file's rig by world turns (npz: R [P, bones, 3, 3], bones) and dumps the skinned Body, through arm_aim where
the file has it and upper_arm where it hasn't.  blender -b <file> --python pose_frames.py -- <in.npz> <out.npz> <lift 0|1> [property=value ...]"""
import bpy, sys, numpy as np
from mathutils import Matrix
a = sys.argv[sys.argv.index('--') + 1:]; D = np.load(a[0]); gb = list(D['bones']); rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; arm = rig.data
if rig.animation_data: rig.animation_data.action = None   # (the drivers stay)
if 'shoulder_lift' in rig: rig['shoulder_lift'] = float(a[2]); rig.update_tag()
for kv in a[3:]: k, v = kv.split('='); assert k in rig, k; rig[k] = float(v); rig.update_tag()
order = sorted(arm.bones, key=lambda b: len(b.parent_recursive)); X = []
# the bones worked out by drivers or constraints are passed over: a posed bone's turn is given against its nearest posed parent's
src = {b.name: ('upper_arm' + b.name[7:] if b.name.startswith('arm_aim.') else b.name) for b in order}
live = 'arm_aim.L' in arm.bones
for R in D['R']:
    K = {}
    for b in order:
        pk = K.get(b.parent.name) if b.parent else Matrix.Identity(4); pb = rig.pose.bones[b.name]
        if src[b.name] in gb:
            h = b.head_local; K[b.name] = Matrix.Translation(pk @ h) @ Matrix(R[gb.index(src[b.name])].tolist()).to_4x4() @ Matrix.Translation(-h)
            if live and b.name.startswith('upper_arm.'): continue
            pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
        else: K[b.name] = pk
    rig.update_tag(); bpy.context.view_layer.update(); bpy.context.view_layer.update()
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get()); me = ev.to_mesh()
    X.append(np.array([tuple(ev.matrix_world @ v.co) for v in me.vertices])); ev.to_mesh_clear()
np.savez(a[1], X=np.array(X)); print('DUMPED', len(X))
