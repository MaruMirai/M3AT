"""Keys poses on a rig, one every 10 frames with a marker each and no blending between them, in a new file.  -- <out.blend> <poses.npz>"""
import bpy, sys, os, numpy as np
from mathutils import Matrix
a = sys.argv[sys.argv.index('--') + 1:]; out = os.path.abspath(a[0]); assert out != bpy.data.filepath
P = np.load(a[1]); rig = bpy.data.objects['metarig']; gb = list(P['bones']); order = sorted(rig.data.bones, key=lambda b: len(b.parent_recursive)); sc = bpy.context.scene
for k, R in enumerate(P['R']):
    K = {}; fr = 10 * (k + 1)
    for b in order:
        pk = K.get(b.parent.name, Matrix.Identity(4)) if b.parent else Matrix.Identity(4); pb = rig.pose.bones[b.name]
        if b.name in gb:
            h = b.head_local; K[b.name] = Matrix.Translation(pk @ h) @ Matrix(R[gb.index(b.name)].tolist()).to_4x4() @ Matrix.Translation(-h)
            pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
            pb.keyframe_insert('rotation_quaternion', frame=fr)
        else: K[b.name] = pk
    sc.timeline_markers.new(str(P['names'][k]), frame=fr)
act = rig.animation_data.action
curves = []
for layer in getattr(act, 'layers', []):
    for strip in layer.strips:
        for bag in strip.channelbags: curves += list(bag.fcurves)
for c in curves or act.fcurves:
    for kp in c.keyframe_points: kp.interpolation = 'CONSTANT'
sc.frame_start, sc.frame_end = 10, 10 * len(P['R']); sc.frame_set(10)
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('COLLAR', out, len(P['R']), 'poses', len(curves), 'curves')
