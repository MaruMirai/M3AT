import bpy, numpy as np
from mathutils import Euler, Quaternion
ob = bpy.data.objects; dg = lambda: bpy.context.evaluated_depsgraph_get()
def ev(n):
    bpy.context.view_layer.update(); o = ob[n].evaluated_get(dg()); me = o.to_mesh()
    return np.array([tuple(o.matrix_world @ v.co) for v in me.vertices])
rig, rig2 = ob['metarig'], ob['metarig_stylized']
bad = [(o.name, f.data_path) for o in list(bpy.data.objects) + list(bpy.data.shape_keys) if o.animation_data for f in o.animation_data.drivers if not f.driver.is_valid]
print('CHECK invalid drivers', bad[:10], len(bad))
hk = ob['Head_stylized'].data.shape_keys.key_blocks
def own(n): r = rig2.evaluated_get(dg()); return (ev(n) - np.array(r.matrix_world.translation)) / np.array(r.scale)
kb = ob['Body_stylized'].data.shape_keys.key_blocks
key = np.array([tuple(p.co) for p in (kb.get('Humanoid') or kb['Stylized']).data])
for sh in (0, 1):
    hk['ShrinkHead'].value = sh
    print('CHECK rest shrink %d: stylized off its key %.5f; chibi off its basis %.5f' % (sh, np.abs(own('Body_stylized') - key).max(), np.abs(ev('Body') - np.array([tuple(p.co) for p in ob['Body'].data.shape_keys.key_blocks[0].data])).max()))
VALS = ('lift_vals.L', 'gap_vals.L', 'arm_ring_vals.L', 'arm_bend.L', 'raise_vals.L', 'excess_vals.L', 'share_vals.L', 'tot_vals.L', 'fwd_vals.L', 'own_vals.L', 'reach_vals.L')
POSES = {'arm forward 90': [('arm_aim.L', (90, 0, 0))], 'arm side 150': [('arm_aim.L', (0, 0, -150))], 'arm across': [('arm_aim.L', (60, 0, 60))],
         'arm up 170 fwd': [('arm_aim.L', (170, 0, 0))], 'elbow 120': [('forearm.L', (120, 0, 0))], 'both': [('arm_aim.L', (100, 0, -40)), ('forearm.L', (90, 0, 0))]}
print('aim', [c.type for c in rig.pose.bones['arm_aim.L'].constraints], rig.pose.bones['arm_aim.L'].rotation_mode)
for name, turns in POSES.items():
    for r in (rig, rig2):
        for pb in r.pose.bones: pb.rotation_mode = 'XYZ' if pb.name in [t[0] for t in turns] else pb.rotation_mode
        for b, e in turns: r.pose.bones[b].rotation_euler = Euler([np.radians(x) for x in e])
    bpy.context.view_layer.update()
    worst = []
    for v in VALS:
        a = np.array(rig.pose.bones[v].location); c = np.array(rig2.pose.bones[v].location); worst.append((np.abs(a - c).max(), v, a.round(3), c.round(3)))
    w = max(worst, key=lambda x: x[0])
    print('CHECK %-15s worst driver gap %.4f (%s chibi %s stylized %s)' % (name, *w))
    for r in (rig, rig2):
        for b, e in turns: r.pose.bones[b].rotation_euler = Euler()
