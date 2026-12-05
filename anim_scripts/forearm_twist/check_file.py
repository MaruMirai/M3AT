"""Blender: does a built file pose right in one update (as when posing by hand), is the mesh sound, and what changed in
its UVs and objects.  blender -b <file> --python check_file.py -- <in.npz of poses>"""
import bpy, sys, numpy as np, bmesh
from mathutils import Matrix
D = np.load(sys.argv[sys.argv.index('--') + 1]); gb = list(D['bones']); rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']; arm = rig.data
order = sorted(arm.bones, key=lambda b: len(b.parent_recursive)); src = {b.name: ('upper_arm' + b.name[7:] if b.name.startswith('arm_aim.') else b.name) for b in order}; worst = 0
def skin():
    me = body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data; c = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', c); return c.copy()
for r in D['R']:
    K = {}
    for b in order:
        pk = K.get(b.parent.name) if b.parent else Matrix.Identity(4); pb = rig.pose.bones[b.name]
        if src[b.name] in gb:
            h = b.head_local; K[b.name] = Matrix.Translation(pk @ h) @ Matrix(r[gb.index(src[b.name])].tolist()).to_4x4() @ Matrix.Translation(-h)
            if b.name.startswith('upper_arm.'): continue
            pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
        else: K[b.name] = pk
    bpy.context.view_layer.update(); a = skin()
    for _ in range(3): rig.update_tag(); bpy.context.view_layer.update()
    worst = max(worst, np.abs(skin() - a).max())
print('CHECK one update against four: worst %.6f over %d poses' % (worst, len(D['R'])))
bm = bmesh.new(); bm.from_mesh(body.data); print('CHECK not closed edges %d, loose vertices %d, faces that run against a neighbour %d, smallest face %.5f, volume %.4f' % (sum(len(e.link_faces) != 2 for e in bm.edges), sum(not v.link_edges for v in bm.verts), sum(not e.is_contiguous for e in bm.edges), min(f.calc_area() for f in bm.faces), bm.calc_volume()))
d = [f for f in rig.animation_data.drivers]; print('CHECK drivers %d, not valid %d, not simple %d; bones %d, deforming %d' % (len(d), sum(not f.driver.is_valid for f in d), sum(not f.driver.is_simple_expression for f in d), len(arm.bones), sum(b.use_deform for b in arm.bones)))
