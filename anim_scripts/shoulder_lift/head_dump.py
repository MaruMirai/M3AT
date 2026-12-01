"""Dumps the v2 file's Head mesh (world space, triangles, weights over the rig's bones in dump.py's order) so the
pictures show the head beside a raised shoulder.  blender -b <in.blend> --python head_dump.py -- <out.npz>"""
import bpy, numpy as np, sys
out = sys.argv[sys.argv.index('--') + 1]; o = bpy.data.objects['Head']; rig = bpy.data.objects['metarig']; me = o.data
me.calc_loop_triangles(); V = np.array([tuple(o.matrix_world @ v.co) for v in me.vertices]); T = np.array([tuple(t.vertices) for t in me.loop_triangles])
names = [b.name for b in sorted(rig.data.bones, key=lambda b: len(b.parent_recursive))]; gi = {g.index: g.name for g in o.vertex_groups}
W = np.zeros((len(V), len(names)))
for v in me.vertices:
    for g in v.groups:
        n = gi[g.group]
        if n in names and rig.data.bones[n].use_deform: W[v.index, names.index(n)] = g.weight
np.savez(out, V=V, T=T, W=W, bones=np.array(names)); print('HEAD', V.shape, T.shape, W.sum(1).min())
