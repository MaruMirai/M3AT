"""Writes a weights .npz (W over the bone names in it, one row per Body vertex) into a v2 body .blend's Body, saved
as a new file. Every bone-named group's weights are replaced, except on the vertices listed in 'keep' (the elbows' and
knees' hand-tuned rings), which are left exactly as they were. Groups that aren't bones (the garment groups, Scalp,
bodyselectnohands) are untouched. Weights under 1e-4 are left out.
  blender -b <in.blend> --python write_weights.py -- <weights.npz> <out.blend>"""
import bpy, numpy as np, sys
args = sys.argv[sys.argv.index('--') + 1:]
d = np.load(args[0]); W = d['W']; names = list(d['names']); keep = set(d['keep'].tolist()) if 'keep' in d.files else set()
body = bpy.data.objects['Body']; rig = bpy.data.objects['metarig']; me = body.data
bones = {b.name for b in rig.data.bones}
assert W.shape[0] == len(me.vertices)
for n in names:
    if n not in body.vertex_groups: body.vertex_groups.new(name=n)
touch = [g for g in body.vertex_groups if g.name in bones or g.name.startswith('pelvis') or g.name.startswith('heel')]
idx = [i for i in range(len(me.vertices)) if i not in keep]
for g in touch: g.remove(idx)
for j, n in enumerate(names):
    g = body.vertex_groups[n]
    for i in idx:
        if W[i, j] >= 1e-4: g.add([i], float(W[i, j]), 'REPLACE')
bpy.ops.wm.save_as_mainfile(filepath=args[1])
print('WROTE', args[1], len(idx), 'vertices reweighted,', len(keep), 'kept')
