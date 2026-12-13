"""Blender: the hips in plain test poses (rest, thigh forward 45, seated 90 with the knee bent, seated knees apart, thigh 120),
close up from four sides, shaded with the wireframe over it. One PNG per pose and view (and shape key), for sheet.py.
  blender -b <rig.blend> --python anim_scripts/hip_helpers/render_hips.py -- <out folder> <tag> [keys, comma list (Basis)] [poses]
Thigh turns are about the world x axis (forward is negative: the knee comes to -y, the front); both legs alike."""
import bpy, sys, os, math
from mathutils import Matrix, Vector, Euler
argv = sys.argv[sys.argv.index('--') + 1:]
out, tag = argv[0], argv[1]; KEYS = (argv[2] if len(argv) > 2 else 'Basis').split(',')
os.makedirs(out, exist_ok=True)
POSES = {'rest': (0, 0, 0), 'flex45': (-45, 30, 0), 'sit': (-90, 90, 0), 'sitwide': (-90, 90, 18), 'flex120': (-120, 130, 6)}
if len(argv) > 3: POSES = {k: POSES[k] for k in argv[3].split(',')}
# view: (camera direction from the target, unit-ish; target; ortho scale)
VIEWS = {'side': ((1, 0, 0.12), (0, -1.2, 11.0), 10.5), 'back': ((0, 1, 0.15), (0, 0, 11.4), 9.5),
         'under': ((0.75, 0.75, -0.55), (1.2, 0.2, 11.0), 8.0), 'front': ((0.65, -1, 0.45), (1.2, -2.2, 11.8), 8.0)}
rig = bpy.data.objects['metarig']; body = bpy.data.objects['Body']
if rig.animation_data: rig.animation_data.action = None   # the file keeps a demo action that would set the pose at render
for pb in rig.pose.bones: pb.matrix_basis = Matrix.Identity(4)
sc = bpy.context.scene
for o in sc.objects:
    o.hide_render = o.name not in ('Body', 'Head')
sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.resolution_x = 640; sc.render.resolution_y = 640
sc.render.film_transparent = True
sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'OBJECT'; sh.show_object_outline = False
body.color = (0.78, 0.74, 0.70, 1)
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'

def set_pose(thigh, shin, spread):
    for pb in rig.pose.bones:
        if pb.name.split('.')[0] in ('thigh', 'shin'):
            pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    for s, sg in (('L', 1), ('R', -1)):
        R = (Matrix.Rotation(math.radians(-spread * sg), 4, 'Y') @ Matrix.Rotation(math.radians(thigh), 4, 'X'))
        for name, M in (('thigh.' + s, R), ('shin.' + s, None)):
            pb = rig.pose.bones[name]
            if M is None:   # the shin bent back by `shin` about the thigh's own sideways axis
                M = Matrix.Rotation(math.radians(shin), 4, 'X')
                full = rig.pose.bones['thigh.' + s].matrix @ rig.pose.bones['thigh.' + s].bone.matrix_local.inverted()
                M = full @ M @ full.inverted()
            rest = pb.bone.matrix_local; cur = pb.matrix
            new = M @ cur
            new.translation = cur.translation
            pb.matrix = new
            bpy.context.view_layer.update()

def wires():
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(body.evaluated_get(dg)); w = bpy.data.objects.new('wire', me)
    w.matrix_world = body.matrix_world.copy(); sc.collection.objects.link(w)
    mo = w.modifiers.new('w', 'WIREFRAME'); mo.thickness = 0.03; mo.use_even_offset = False; mo.use_relative_offset = False
    w.color = (0.12, 0.09, 0.08, 1); return w

NUMBERS = os.environ.get('HIP_NUMBERS') == '1'
def numbers(path):
    """Each left-side vertex near the hips that the camera sees: its place in the picture (0-1, y up), for labels."""
    import json
    from bpy_extras.object_utils import world_to_camera_view
    dg = bpy.context.evaluated_depsgraph_get(); ev = body.evaluated_get(dg); me = ev.to_mesh()
    rest = body.data.vertices; res = {}
    for v in me.vertices:
        r = rest[v.index].co
        if r.x < -0.05 or not (8.8 < r.z < 15.0): continue
        p = body.matrix_world @ v.co; c = world_to_camera_view(sc, cam, p)
        d = (cam.matrix_world.to_quaternion() @ Vector((0, 0, -1)))
        hit, loc, *_ = sc.ray_cast(dg, p - d * 60, d, distance=60 - 0.02)
        if hit and (loc - p).length > 0.05: continue
        res[v.index] = (c.x, c.y)
    ev.to_mesh_clear(); json.dump(res, open(path, 'w'))

for key in KEYS:
    for kb in body.data.shape_keys.key_blocks: kb.value = 1.0 if kb.name == key else 0.0
    for pn, (t, k, sp) in POSES.items():
        set_pose(t, k, sp)
        for wire in (False, True):
            w = wires() if wire else None
            for vn, (d, at, scale) in VIEWS.items():
                d = Vector(d).normalized(); at = Vector(at)
                cam.location = at + d * 40; cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
                cam.data.ortho_scale = scale
                sc.render.filepath = os.path.join(out, '%s_%s_%s_%s%s.png' % (tag, key, pn, vn, '_wire' if wire else ''))
                bpy.ops.render.render(write_still=True)
                if NUMBERS and not wire: numbers(sc.render.filepath[:-4] + '.json')
            if w: me = w.data; bpy.data.objects.remove(w); bpy.data.meshes.remove(me)
print('RENDERED')
