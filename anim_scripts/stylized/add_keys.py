"""Puts stylized.npz's moves on Body and Head as a 'Stylized' key (world moves taken into each object's own axes).
  blender -b <cut file> --python add_keys.py -- [<out.blend>]   (saves in place without one)"""
import bpy, sys, os, numpy as np
a = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
D = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'Models/unused', os.environ.get('STYLIZED_DATA', 'stylized_2026-12-08_data'))
r = np.load(os.path.join(D, 'stylized.npz'))
for name, dk in (('Body', 'D'), ('Head', 'HD')):
    o = bpy.data.objects[name]; inv = np.array(o.matrix_world.to_3x3().inverted())
    kbs = o.data.shape_keys.key_blocks
    kb = kbs.get('Stylized') or o.shape_key_add(name='Stylized', from_mix=False)
    kb.relative_key = kbs[0]; kb.slider_min, kb.slider_max = 0, 1
    basis = np.array([tuple(p.co) for p in kbs[0].data])
    kb.data.foreach_set('co', (basis + r[dk] @ inv.T).astype(np.float32).ravel())
print('KEYS added')
bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a[0])) if a else bpy.ops.wm.save_mainfile()
