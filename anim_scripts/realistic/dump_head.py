"""Dumps the v2 file's Head mesh, its keys and Head's weights on the rig's bones.
  blender -b <in.blend> --python dump_head.py -- <out.npz>"""
import bpy, numpy as np, sys
out = sys.argv[sys.argv.index('--') + 1]
o = bpy.data.objects['Head']; me = o.data; me.calc_loop_triangles(); mw = o.matrix_world
m3 = np.array(mw.to_3x3())
sk = me.shape_keys.key_blocks
B = np.array([tuple(p.co) for p in sk[0].data])
keys = {'key_' + k.name: (np.array([tuple(p.co) for p in k.data]) - B) @ m3.T for k in sk[1:]}
gi = {g.index: g.name for g in o.vertex_groups}
used = sorted({gi[g.group] for v in me.vertices for g in v.groups if g.weight > 1e-4})
W = np.zeros((len(me.vertices), len(used)))
for v in me.vertices:
    for g in v.groups:
        if gi[g.group] in used: W[v.index, used.index(gi[g.group])] = g.weight
h = bpy.data.objects['Hairline']
H = np.array([tuple(h.matrix_world @ v.co) for v in h.data.vertices])
np.savez(out, V=B @ m3.T + np.array(mw.translation), T=np.array([tuple(t.vertices) for t in me.loop_triangles]),
         W=W, groups=np.array(used), hairline=H, **keys)
print('HEAD', len(B), used)
"""Run with the body's dump (articulation/dump.py) to pose both."""
