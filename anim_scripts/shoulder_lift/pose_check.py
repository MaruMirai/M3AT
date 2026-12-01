"""Poses the .blend by hand as Maru would (no keys, one update a pose), 60 random aims a side with the
trunk turned too (the shoulder bone itself left unposed), the last 20 with five settings changed. pose_compare.py compares.
  blender -b <file> --python pose_check.py -- <out.npz>"""
import bpy, sys, numpy as np, random
from mathutils import Quaternion, Vector
rig = bpy.data.objects['metarig']; rig.animation_data.action = None; random.seed(4); out = []
for pb in rig.pose.bones: pb.matrix_basis.identity()
names = [b.name for b in rig.pose.bones if b.name.split('.')[0] in ('spine', 'shoulder', 'upper_arm', 'forearm', 'hand')]
def q(most): return Quaternion(Vector([random.gauss(0, 1) for _ in range(3)]).normalized(), np.radians(random.uniform(0, most)))
for k in range(60):
    if k == 40:
        for n, v in (('lift_up_gain', 0.6), ('lift_up_from', 80.0), ('lift_up_most', 50.0), ('lift_fwd_gain', 0.5), ('lift_back_from', 10.0)): rig[n] = v
        rig.update_tag()
    for s in 'LR':
        rig.pose.bones['arm_aim.' + s].rotation_quaternion = q(170)
    rig.pose.bones['spine.002'].rotation_mode = 'QUATERNION'; rig.pose.bones['spine.002'].rotation_quaternion = q(40)
    bpy.context.view_layer.update()
    ev = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    out.append([np.array((ev.pose.bones[n].matrix @ rig.data.bones[n].matrix_local.inverted()).to_3x3()) for n in names])
np.savez(sys.argv[-1], R=np.array(out), names=np.array(names)); print('POSED', len(out))
