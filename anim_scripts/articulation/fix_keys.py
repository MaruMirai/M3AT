"""Turns round the x of the shape key moves key_flips.npz lists (the v2 body's elbow and knee rings), in a new file.
  blender -b <in.blend> --python fix_keys.py -- <out.blend> <key_flips.npz>"""
import bpy, numpy as np, sys
a = sys.argv[sys.argv.index('--') + 1:]; F = np.load(a[1]); out = bpy.path.abspath(a[0]); assert out != bpy.data.filepath
me = bpy.data.objects['Body'].data; kb = me.shape_keys.key_blocks; base = kb[0].data; n = 0
assert abs(bpy.data.objects['Body'].matrix_world.determinant() - 1) < 1e-4
for k in F.files:
    for i in F[k]:
        i = int(i); x0 = base[i].co.x; d = kb[k].data[i].co.x - x0; kb[k].data[i].co.x = x0 - d; n += 1
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('FIXED', n, 'moves in', [k for k in F.files if len(F[k])])
