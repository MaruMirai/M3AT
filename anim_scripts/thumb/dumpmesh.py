import bpy, sys, numpy as np
out = sys.argv[sys.argv.index('--')+1]
o = bpy.data.objects['Body']; rig = bpy.data.objects['metarig']
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
rig.data.pose_position = 'REST'
for k in (o.data.shape_keys.key_blocks if o.data.shape_keys else []): k.value = 0
dg = bpy.context.evaluated_depsgraph_get(); e = o.evaluated_get(dg); m = e.to_mesh()
V = np.array([o.matrix_world @ v.co for v in m.vertices]); m.calc_loop_triangles()
T = np.array([t.vertices[:] for t in m.loop_triangles])
names = [g.name for g in o.vertex_groups]; W = {}
for v in o.data.vertices:
    for g in v.groups: W.setdefault(names[g.group], np.zeros(len(V)))[v.index] = g.weight
np.savez(out, V=V, T=T, **{'w_'+k: x for k, x in W.items()})
print('DONE', len(V), len(T))
