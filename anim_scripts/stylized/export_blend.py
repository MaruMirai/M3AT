"""Makes the stylized .blend ready to export as a body style (as curvy/export_blend.py does for Curvy): the posable
copy (Body_stylized, Head_stylized, metarig_stylized and their collection) taken out, and the text block
export_frames.py reads body styles from ('M3AT body styles (json)'): the Humanoid key's joint moves (build_blend.py's
'Humanoid joints (json)') and its head size (build_blend.py's DEFAULT_SHRINK, or STYLIZED_SHRINK).
  blender -b Models/unused/v2body_stylized_2026-12-08.blend --python export_blend.py -- <out.blend>
then  BLEND=<out.blend> OUT=<folder> ./export_v2.sh
Since 2026-12-09 night the game lets a style's own head pass MostShrink (SkinnedFigure.MostShrinkOf).
The style also carries 'rig': factors on the pushes of the rig's drivers for the style's flesh, as build_blend.py scales
its posable copy's (the elbow and knee creases by the girths there, the arm ring by the arm's girth at the ring, the trunk
folds by the body's scale); the game's RigProgram.StyleScales applies them. Its limb lengths the game works out itself."""
import bpy, sys, os, json
import numpy as np
out = os.path.abspath(sys.argv[sys.argv.index('--') + 1])
shrink = float(os.environ.get('STYLIZED_SHRINK', '1.2'))
for c in [c for c in bpy.data.collections if c.name.startswith(('Humanoid (pose', 'Stylized (pose'))]:
    for o in list(c.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(c)
for n in ('Body_stylized', 'Head_stylized', 'metarig_stylized'):
    if n in bpy.data.objects:
        bpy.data.objects.remove(bpy.data.objects[n], do_unlink=True)
moves = json.loads(bpy.data.texts['Humanoid joints (json)'].as_string())['moves']
# The pushes' sizes, as build_blend.py works them out (its crease girths 0.97 and 0.78, ring_scale, SC).
D = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'Models/unused', os.environ.get('STYLIZED_DATA', 'stylized_2026-12-08_data'))
r = np.load(os.path.join(D, 'stylized.npz')); base = np.load(os.path.join(D, 'base.npz')); SC = float(r['scale'])
def ring_scale():
    bn = [str(n) for n in base['bones']]; W = base['W']; rb = [str(n) for n in r['bones']]
    w = sum(W[:, bn.index(n)] for n in bn if n.startswith('arm_ring_') and n.endswith('.L'))
    def rad(V, a, b):
        u = (b - a) / np.linalg.norm(b - a); d = V - a; d = d - np.outer(d @ u, u); return w @ np.linalg.norm(d, axis=1) / w.sum()
    return rad(r['P'], r['heads'][rb.index('upper_arm.L')], r['heads'][rb.index('forearm.L')]) / rad(base['V'], base['M'][bn.index('upper_arm.L')][:3, 3], base['M'][bn.index('forearm.L')][:3, 3])
RING = ring_scale() if any(str(n).startswith('arm_ring_') for n in base['bones']) else 1.0
rig = {'elbow_crease': 0.97 * SC, 'knee_crease': 0.78 * SC, 'push_belly': SC, 'push_back': SC}
rig.update({'arm_ring_' + k: RING for k in ('front', 'up', 'back', 'under')})
rig = {k: round(v, 4) for k, v in rig.items()}
t = bpy.data.texts.get('M3AT body styles (json)') or bpy.data.texts.new('M3AT body styles (json)')
t.clear(); t.write(json.dumps({'Humanoid': {'shrink': round(shrink, 4), 'moves': moves, 'rig': rig}}, indent=1))
for o in (bpy.data.objects['Body'], bpy.data.objects['Head']):
    for kb in o.data.shape_keys.key_blocks:
        kb.value = 0
bpy.ops.wm.save_as_mainfile(filepath=out, copy=False)
print('STYLE Humanoid: %d joint moves, head %.4f, rig %s -> %s' % (len(moves), shrink, rig, out))
