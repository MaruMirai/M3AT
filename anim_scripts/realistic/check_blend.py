"""Checks the built .blend: Body at rest is v2body's, each driven mix is stack.py's, and the copy poses as the numpy one.
  blender -b <built.blend> --python check_blend.py -- <dir with the reference: check.npz>"""
import bpy, sys, numpy as np
from mathutils import Matrix
ref = np.load(sys.argv[sys.argv.index('--') + 1]); ob = bpy.data.objects; rig = ob['metarig_realistic']
def ev(n):
    bpy.context.view_layer.update(); o = ob[n].evaluated_get(bpy.context.evaluated_depsgraph_get()); me = o.to_mesh()
    return np.array([tuple(o.matrix_world @ v.co) for v in me.vertices])
off = np.array(rig.matrix_world.translation); kb = ob['Head_realistic'].data.shape_keys.key_blocks
def own(n): return (ev(n) - off) / np.array(ob['metarig_realistic'].evaluated_get(bpy.context.evaluated_depsgraph_get()).scale)   # at the rig's own size
def height(): a = np.vstack([ev('Body_realistic'), ev('Head_realistic')])[:, 2]; return np.ptp(a)
full = np.ptp(np.vstack([ev('Body'), ev('Head')])[:, 2])
for v in (0, 0.5, 1, 1.1, 1.35):
    kb['ShrinkHead'].value = v; h = height(); print('CHECK shrink %.2f: height %.4f, the chibi %.4f, heads %.3f (shown %.3f)' % (v, h, full, h / np.ptp(ev('Head_realistic')[:, 2]), ob['metarig_realistic'].evaluated_get(bpy.context.evaluated_depsgraph_get())['heads_tall']))
print('CHECK chibi at rest', np.abs(ev('Body') - ref['chibi']).max(), np.abs(ev('Head') - ref['chibihead']).max())
bkb = ob['Body_realistic'].data.shape_keys.key_blocks
kb['ShrinkHead'].value = 1; print('CHECK shrunk head', np.abs(own('Head_realistic') - ref['shrunk']).max()); kb['ShrinkHead'].value = 0
print('CHECK realistic at rest', np.abs(own('Body_realistic') - ref['rest']).max(), np.abs(own('Head_realistic') - ref['head']).max())
for k in ('Fat', 'Hulk', 'Thin', 'Female', 'Pregnant'):
    bkb[k].value = 1; print('CHECK mix', k, np.abs(own('Body_realistic') - ref['mix_' + k]).max()); bkb[k].value = 0
hk = kb; hk['Nose_Pig'].value = 1
print('CHECK head Nose_Pig', np.abs(own('Head_realistic') - ref['nose']).max()); hk['Nose_Pig'].value = 0
kb['ShrinkHead'].value = 1   # the crease pushes have to allow for the rig's scale
for bone in ('forearm.L', 'shin.L', 'thigh.L', 'upper_arm.L'):
    pb = rig.pose.bones[bone]; R = Matrix(ref['turn_' + bone].tolist()).to_4x4(); h = pb.bone.matrix_local.translation
    pb.matrix = Matrix.Translation(h) @ R @ Matrix.Translation(-h) @ pb.bone.matrix_local
    bpy.context.view_layer.update()
    print('CHECK pose', bone, np.abs(own('Body_realistic') - ref['pose_' + bone]).max()); pb.matrix_basis = Matrix()
bad = [(o.name, f.data_path) for o in list(bpy.data.objects) + list(bpy.data.shape_keys) if o.animation_data for f in o.animation_data.drivers if not f.driver.is_valid]
print('CHECK invalid drivers', bad)
