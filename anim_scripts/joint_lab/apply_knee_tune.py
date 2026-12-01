"""Blender: writes a knee_tune.py result into a body, both knees: each changed vertex found by its place (the right's
by the mirrored place), its deform weights replaced by the fit's, .L/.R swapped on the right.
  blender -b <in.blend> --python anim_scripts/joint_lab/apply_knee_tune.py -- <out.blend> <knee_tune_N.npz>
Never saves over its input."""
import bpy, sys, numpy as np
from mathutils import Vector, kdtree
argv = sys.argv[sys.argv.index('--') + 1:]
out, f = argv[0], np.load(argv[1])
assert bpy.path.abspath(out) != bpy.data.filepath, 'never over the file it opened'
body = bpy.data.objects['Body']; me = body.data; rig = bpy.data.objects['metarig']
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
names = [str(n) for n in f['names']]
deform = {b.name for b in rig.data.bones if b.use_deform}
flip = lambda n: n[:-1] + {'L': 'R', 'R': 'L'}[n[-1]] if n[-2:] in ('.L', '.R') else n
toW = body.matrix_world
kd = kdtree.KDTree(len(me.vertices))
for v in me.vertices: kd.insert(toW @ v.co, v.index)
kd.balance()
n = 0
for p, w in zip(f['pos'], f['W']):
    for side in 'LR':
        q = Vector(p)
        if side == 'R': q.x = -q.x
        co, i, dist = kd.find(q); assert dist < 1e-4, (tuple(q), dist)
        for e in list(me.vertices[i].groups):
            g = body.vertex_groups[e.group]
            if g.name in deform: g.remove([i])
        for k, x in enumerate(w):
            if x > 1e-4:
                nm = names[k] if side == 'L' else flip(names[k])
                (body.vertex_groups.get(nm) or body.vertex_groups.new(name=nm)).add([i], float(x), 'REPLACE')
        n += 1
print('TUNED %d vertices (both knees): outer %s, ring above front/sides/back %s' % (n, f['OUT'].tolist(), np.round(f['x'], 2).tolist()))
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
