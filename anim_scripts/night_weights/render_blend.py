"""Renders a v2 body .blend in game poses with Workbench, one picture per (pose, view) in a shot list.
shots.json: [{"pose": index into poses.npz, "centre": [x,y,z], "dir": [dx,dy,dz] (camera looks along it),
"up": [ux,uy,uz], "scale": ortho size, "out": png path}]. Poses as pose_dump.py sets them.
  blender -b <in.blend> --python render_blend.py -- <poses.npz> <shots.json> [shape key name]"""
import bpy, numpy as np, sys, json
from mathutils import Matrix, Vector
args = sys.argv[sys.argv.index('--') + 1:]
P = np.load(args[0]); shots = json.load(open(args[1])); key = args[2] if len(args) > 2 else ''
rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']
sc = bpy.context.scene; sc.render.engine = 'BLENDER_WORKBENCH'
sc.render.resolution_x = sc.render.resolution_y = 360
sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (0.85, 0.68, 0.58)
sh.show_cavity = True; sh.cavity_type = 'WORLD'; sh.show_object_outline = True; sh.object_outline_color = (0.1, 0.1, 0.1)
sc.display.render_aa = '8'
for o in bpy.data.objects: o.hide_render = o.name not in ('Body', 'Head')
for kb in (body.data.shape_keys.key_blocks if body.data.shape_keys else []): kb.value = 1.0 if kb.name == key else 0.0
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.clip_start = 0.1; cam.data.clip_end = 200
# faint wire over the body, as Maru sees the faces when posing
wire = body.copy(); wire.data = body.data; sc.collection.objects.link(wire)
mod = wire.modifiers.new('wire', 'WIREFRAME'); mod.thickness = 0.012; mod.use_replace = True; mod.use_even_offset = False
wire.color = (0.15, 0.1, 0.08, 1); sh.color_type = 'OBJECT'; body.color = (0.85, 0.68, 0.58, 1)
for o in bpy.data.objects:
    if o.name == 'Head': o.color = (0.85, 0.68, 0.58, 1)
# put the wire's modifier after the armature
gb = list(P['bones'])
for pb in rig.pose.bones: pb.rotation_mode = 'QUATERNION'
order = sorted(rig.data.bones, key=lambda b: len(b.parent_recursive))
cur = None
for s in shots:
    if s['pose'] != cur:
        cur = s['pose']; R = P['R'][cur]; K = {}
        for b in order:
            pk = K.get(b.parent.name, Matrix.Identity(4)) if b.parent else Matrix.Identity(4)
            if b.name in gb:
                r = Matrix(R[gb.index(b.name)].tolist()).to_4x4(); h = b.head_local
                K[b.name] = Matrix.Translation(pk @ h) @ r @ Matrix.Translation(-h)
            else: K[b.name] = pk
        for b in order:
            pb = rig.pose.bones[b.name]
            if b.name in gb:
                pk = K[b.parent.name] if b.parent else Matrix.Identity(4)
                pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
            else: pb.matrix_basis = Matrix.Identity(4)
        for _ in range(3): bpy.context.view_layer.update()
    d = Vector(s['dir']).normalized(); c = Vector(s['centre'])
    cam.location = c - d * 60
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler() if 'up' not in s else \
        Matrix((d.cross(Vector(s['up'])).normalized(), Vector(s['up']), -d)).transposed().to_euler()
    cam.data.ortho_scale = s['scale']
    sc.render.filepath = s['out']; bpy.ops.render.render(write_still=True)
print('RENDERED', len(shots))
