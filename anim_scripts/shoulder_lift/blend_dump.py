"""Dumps the posed Body (world space, the armature evaluated) at frames, with the shoulder lift on or off.
  blender -b <file.blend> --python blend_dump.py -- <out.npz> <lift 0|1> [twice]   (every 10th frame of the timeline)"""
import bpy, sys, numpy as np
a = sys.argv[sys.argv.index('--') + 1:]; sc = bpy.context.scene; rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']
if 'shoulder_lift' in rig: rig['shoulder_lift'] = float(a[1]); rig.update_tag()   # (a property set from Python isn't tagged)
X, B = [], {}
frames = list(range(sc.frame_start, sc.frame_end + 1, 10))
for f in frames:
    sc.frame_set(f)
    if len(a) > 2: sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); ev = body.evaluated_get(dg); me = ev.to_mesh()
    X.append(np.array([tuple(ev.matrix_world @ v.co) for v in me.vertices])); ev.to_mesh_clear()
    re = rig.evaluated_get(dg)
    for n in ('shoulder.L', 'upper_arm.L', 'hand.L', 'shoulder.R', 'hand.R'):
        B.setdefault(n, []).append(np.array(re.matrix_world @ re.pose.bones[n].matrix))
np.savez(a[0], X=np.array(X), frames=frames, **{'B_' + k: np.array(v) for k, v in B.items()})
print('DUMPED', len(frames))
