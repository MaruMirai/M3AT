"""Makes the curvy .blend ready to export as a body style: the posable copy (Body_curvy, Head_curvy, metarig_curvy and
their collection) taken out, and the text block export_frames.py reads body styles from ('M3AT body styles (json)'):
the Curvy key's joint moves (build_blend.py's 'Curvy joints (json)') and its head size (curvy.npz's shrink).
  blender -b Models/unused/v2body_curvy_2026-12-09.blend --python export_blend.py -- <out.blend>
then  BLEND=<out.blend> OUT=<folder> ./export_v2.sh"""
import bpy, sys, os, json, numpy as np
out = os.path.abspath(sys.argv[sys.argv.index('--') + 1])
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
D = os.path.join(ROOT, 'Models/unused', os.environ.get('CURVY_DATA', 'curvy_2026-12-09_data'))
r = np.load(os.path.join(D, 'curvy.npz'))
for c in [c for c in bpy.data.collections if c.name.startswith('Curvy (pose')]:
    for o in list(c.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(c)
for n in ('Body_curvy', 'Head_curvy', 'metarig_curvy'):
    if n in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[n], do_unlink=True)
moves = json.loads(bpy.data.texts['Curvy joints (json)'].as_string())['moves']
t = bpy.data.texts.get('M3AT body styles (json)') or bpy.data.texts.new('M3AT body styles (json)')
t.clear(); t.write(json.dumps({'Curvy': {'shrink': round(float(r['shrink']), 4), 'moves': moves}}, indent=1))
for o in (bpy.data.objects['Body'], bpy.data.objects['Head']):
    for kb in o.data.shape_keys.key_blocks:
        kb.value = 0
bpy.ops.wm.save_as_mainfile(filepath=out, copy=False)
print('STYLE Curvy: %d joint moves, head %.4f -> %s' % (len(moves), float(r['shrink']), out))
