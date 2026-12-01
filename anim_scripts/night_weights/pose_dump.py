"""Poses a v2 body rig in each pose of poses.npz (select_poses.py: world turns per bone from the game's clips) and
dumps every deforming bone's skinning matrix (pose matrix times inverse rest), with the helper bones (elbow_half,
elbow_crease, knee_*) as the rig's own constraints and drivers put them. Each bone turns about its own rest head,
carried by its parent (the v2 rig's heads, not the game rig's). Also the evaluated Body for the first CHECK poses, to
check numpy's skinning against Blender's.
  blender -b <in.blend> --python pose_dump.py -- <poses.npz> <out.npz> [check]"""
import bpy, numpy as np, sys
from mathutils import Matrix
args = sys.argv[sys.argv.index('--') + 1:]
P = np.load(args[0]); out = args[1]; CHECK = int(args[2]) if len(args) > 2 else 3
rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']
assert rig.matrix_world == Matrix.Identity(4)
gb = list(P['bones']); deform = [b.name for b in rig.data.bones if b.use_deform]
for pb in rig.pose.bones:
    pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = Matrix.Identity(4)
order = [b for b in rig.data.bones]   # parents come before children in this list
def depth(b): return 0 if b.parent is None else 1 + depth(b.parent)
order.sort(key=depth)
for kb in (body.data.shape_keys.key_blocks if body.data.shape_keys else []): kb.value = 0.0
Ks = []; checks = []
for p, R in enumerate(P['R']):
    K = {}
    for b in order:
        pk = K.get(b.parent.name, Matrix.Identity(4)) if b.parent else Matrix.Identity(4)
        if b.name in gb:
            r = Matrix(R[gb.index(b.name)].tolist()).to_4x4()
            h = b.head_local; h2 = pk @ h
            K[b.name] = Matrix.Translation(h2) @ r @ Matrix.Translation(-h)
        else:
            K[b.name] = pk   # helpers and the rest: set by constraints below; this is only for their children's FK
    for b in order:
        pb = rig.pose.bones[b.name]
        if b.name in gb:
            pk = K[b.parent.name] if b.parent else Matrix.Identity(4)
            pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
        else:
            pb.matrix_basis = Matrix.Identity(4)
    for _ in range(3): bpy.context.view_layer.update()
    bpy.context.scene.frame_set(0)
    for _ in range(2): bpy.context.view_layer.update()
    Ks.append([np.array(rig.pose.bones[n].matrix @ rig.data.bones[n].matrix_local.inverted()) for n in deform])
    if p < CHECK:
        dg = bpy.context.evaluated_depsgraph_get(); ev = body.evaluated_get(dg); m = ev.to_mesh()
        checks.append(np.array([tuple(body.matrix_world @ v.co) for v in m.vertices])); ev.to_mesh_clear()
np.savez(out, K=np.array(Ks), deform=np.array(deform), names=P['names'], check=np.array(checks))
print('POSED', len(Ks), 'poses', len(deform), 'bones')
