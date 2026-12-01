"""Dumps a v2 body .blend for the night weighting work (numpy, outside Blender):
Body's rest vertices (world), triangles, edges, its weights over every bone-named group (thumbs too, which the v2 rig
lacks), its shape keys' moves, Head's vertices and weights, and the rig's deforming bones' rest matrices.
  blender -b <in.blend> --python dump.py -- <out.npz>"""
import bpy, numpy as np, sys
out = sys.argv[sys.argv.index('--') + 1]
body = bpy.data.objects['Body']; rig = bpy.data.objects['metarig']; me = body.data
me.calc_loop_triangles()
mw = body.matrix_world
V = np.array([tuple(mw @ v.co) for v in me.vertices])
T = np.array([tuple(t.vertices) for t in me.loop_triangles])
E = np.array([tuple(e.vertices) for e in me.edges])
BONEISH = {'spine', 'shoulder', 'upper_arm', 'forearm', 'hand', 'thumb', 'pelvis', 'thigh', 'shin', 'foot', 'toe', 'heel',
           'elbow_half', 'elbow_crease', 'knee_half', 'knee_crease', 'hip_half', 'arm_half'}
groups = [g.name for g in body.vertex_groups if g.name.split('.')[0] in BONEISH]
gi = {g.index: g.name for g in body.vertex_groups}
W = np.zeros((len(V), len(groups)))
for v in me.vertices:
    for g in v.groups:
        n = gi[g.group]
        if n in groups: W[v.index, groups.index(n)] = g.weight
keys = {}
if me.shape_keys:
    basis = me.shape_keys.key_blocks[0]
    B = np.array([tuple(p.co) for p in basis.data])
    for kb in me.shape_keys.key_blocks[1:]:
        keys['key_' + kb.name] = np.array([tuple(p.co) for p in kb.data]) - B
deform = [b.name for b in rig.data.bones if b.use_deform]
ML = np.array([np.array(rig.matrix_world @ b.matrix_local) for b in rig.data.bones if b.use_deform])
tails = np.array([tuple(rig.matrix_world @ b.tail_local) for b in rig.data.bones if b.use_deform])
parent = [rig.data.bones[n].parent.name if rig.data.bones[n].parent else '' for n in deform]
head = bpy.data.objects['Head']; hm = head.data; hm.calc_loop_triangles()
HV = np.array([tuple(head.matrix_world @ v.co) for v in hm.vertices])
hgi = {g.index: g.name for g in head.vertex_groups}
HW = {}
for v in hm.vertices:
    for g in v.groups:
        HW.setdefault(hgi[g.group], np.zeros(len(HV)))[v.index] = g.weight
np.savez(out, V=V, T=T, E=E, W=W, groups=np.array(groups), deform=np.array(deform), ML=ML, tails=tails,
         parent=np.array(parent), HV=HV, HT=np.array([tuple(t.vertices) for t in hm.loop_triangles]),
         HWn=np.array(list(HW)), HW=np.array(list(HW.values())), **keys)
print('DUMPED', V.shape, T.shape, len(groups), 'groups', list(keys))
