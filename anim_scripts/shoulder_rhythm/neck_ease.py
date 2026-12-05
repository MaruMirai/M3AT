"""Blender: moves a share of `shoulder`'s weight onto the chest (spine.003) on the skin beside the neck, so a high
shoulder lift (the level limit) crowds the neck less. The share is STRENGTH where the skin meets the neck, fading to
none by FADE units out from the neck's middle line; the blade's weight is left alone.
  blender -b <in.blend> --python neck_ease.py -- <out.blend> <strength>"""
import bpy, sys, os
from mathutils import Vector
out, k = sys.argv[sys.argv.index('--') + 1:]; k = float(k); out = os.path.abspath(out); assert out != os.path.abspath(bpy.data.filepath)
NEAR, FADE, LOW = 0.9, 2.2, 18.6   # units from the middle line (x), and the lowest it reaches (z)
body = bpy.data.objects['Body']; n = 0
for s in 'LR':
    sh, ch = body.vertex_groups['shoulder.' + s], body.vertex_groups['spine.003']
    for v in body.data.vertices:
        p = body.matrix_world @ v.co; sg = 1 if s == 'L' else -1
        if p.x * sg <= 0 or p.z < LOW: continue
        w = next((e.weight for e in v.groups if e.group == sh.index), 0.0)
        if w <= 0: continue
        t = min(max((FADE - abs(p.x)) / (FADE - NEAR), 0), 1); t *= min(max((p.z - LOW) / 0.6, 0), 1); t = t * t * (3 - 2 * t)
        if t <= 0: continue
        c = next((e.weight for e in v.groups if e.group == ch.index), 0.0)
        sh.add([v.index], w * (1 - k * t), 'REPLACE'); ch.add([v.index], c + w * k * t, 'REPLACE'); n += 1
print('NECK eased', n, 'vertex weights, strength', k)
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
