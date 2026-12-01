"""Dumps a v2 body .blend for the articulation lab: Body's rest vertices, polygons and triangles, its weights over the
rig's deforming bones, its shape keys' moves, every bone's rest matrix, tail and parent, and the push settings.
  blender -b <in.blend> --python dump.py -- <out.npz>"""
import bpy, numpy as np, sys
out = sys.argv[sys.argv.index('--') + 1]
body = bpy.data.objects['Body']; rig = bpy.data.objects['metarig']; me = body.data
me.calc_loop_triangles(); mw = body.matrix_world
V = np.array([tuple(mw @ v.co) for v in me.vertices])
T = np.array([tuple(t.vertices) for t in me.loop_triangles])
TP = np.array([t.polygon_index for t in me.loop_triangles])
E = np.array([tuple(e.vertices) for e in me.edges])
bones = sorted(rig.data.bones, key=lambda b: len(b.parent_recursive)); names = [b.name for b in bones]
W = np.zeros((len(V), len(names))); gi = {g.index: g.name for g in body.vertex_groups}
for v in me.vertices:
    for g in v.groups:
        n = gi[g.group]
        if n in names and rig.data.bones[n].use_deform: W[v.index, names.index(n)] = g.weight
keys = {}
if me.shape_keys:
    B = np.array([tuple(p.co) for p in me.shape_keys.key_blocks[0].data])
    for kb in me.shape_keys.key_blocks[1:]:
        keys['key_' + kb.name] = np.array([tuple(p.co) for p in kb.data]) - B
np.savez(out, V=V, T=T, TP=TP, E=E, W=W, bones=np.array(names), deform=np.array([b.use_deform for b in bones]),
         parent=np.array([names.index(b.parent.name) if b.parent else -1 for b in bones]),
         M=np.array([np.array(rig.matrix_world @ b.matrix_local) for b in bones]),
         tail=np.array([tuple(rig.matrix_world @ b.tail_local) for b in bones]),
         push=np.array([rig.get('push_gain', 1.0), rig.get('push_cap', 1.5), rig.get('knee_push_gain', 1.0), rig.get('knee_push_cap', 1.0)]), **keys)
print('DUMPED', V.shape, T.shape, len(names))
