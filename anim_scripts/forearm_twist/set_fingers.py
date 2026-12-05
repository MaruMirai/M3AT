"""Blender: the fingers' weights cleaned, both hands (fingers.py's "clean, half and half"): the knuckle ring half hand
and half hand.X.001, the middle ring half hand.X.001 and half hand.X.002, the fingertips all hand.X.002, and the palm
short of the knuckles none of the fingers'. No bones are added.
  blender -b <in.blend> --python set_fingers.py -- <out.blend> <fingers.npz>"""
import bpy, sys, os, numpy as np
from mathutils import Vector, kdtree
out, f = sys.argv[sys.argv.index('--') + 1:][:2]; f = np.load(f); out = os.path.abspath(out); assert out != os.path.abspath(bpy.data.filepath), 'never over the file it opened'
body = bpy.data.objects['Body']; me = body.data; rig = bpy.data.objects['metarig']; deform = {b.name for b in rig.data.bones if b.use_deform}
kd = kdtree.KDTree(len(me.vertices))
for v in me.vertices: kd.insert(body.matrix_world @ v.co, v.index)
kd.balance(); n = 0
for p, w in zip(f['P'], f['W']):
    for s in 'LR':
        c, i, d = kd.find(Vector(p) if s == 'L' else Vector((-p[0], p[1], p[2]))); assert d < 1e-4, (tuple(p), s, d)
        for g in [body.vertex_groups[g.group] for g in me.vertices[i].groups]:
            if g.name in deform: g.remove([i])
        for nm, x in zip(f['names'], w):
            if x > 1e-4: body.vertex_groups[str(nm).replace('.L', '.' + s)].add([i], float(x), 'REPLACE')
        n += 1
print('FINGERS set', n, 'vertices'); bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
