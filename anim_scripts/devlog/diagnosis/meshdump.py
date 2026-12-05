import bpy, sys, numpy as np
b = bpy.data.objects['Body']; me = b.data; me.calc_loop_triangles()
V = np.array([tuple(b.matrix_world @ v.co) for v in me.vertices]); T = np.array([tuple(t.vertices) for t in me.loop_triangles])
g = {x.index: x.name for x in b.vertex_groups}
W = {}
for v in me.vertices:
    for e in v.groups: W.setdefault(g[e.group], np.zeros(len(me.vertices)))[v.index] = e.weight
np.savez(sys.argv[-1], V=V, T=T, **{'w_' + k: x for k, x in W.items()})
