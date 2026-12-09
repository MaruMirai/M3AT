"""Renders Body + Head with the wire, front/side/three-quarter and a foot close-up.
blender -b <file.blend> --python look.py -- <out prefix> [key=value ...]  (shape key values on Body/Head)"""
import bpy, sys, math
args = sys.argv[sys.argv.index('--') + 1:]
out = args[0]
ob = bpy.data.objects; sc = bpy.context.scene
keys = dict(a.split('=') for a in args[1:])
for o in ob:
    o.hide_render = o.name not in ('Body', 'Head')
for n in ('Body', 'Head'):
    sk = ob[n].data.shape_keys
    if sk:
        for kb in sk.key_blocks[1:]:
            kb.value = float(keys.get(kb.name, 0))
    m = ob[n].modifiers.new('wire', 'WIREFRAME'); m.thickness = 0.015; m.use_replace = False; m.use_even_offset = False
    m.material_offset = 1
    ob[n].data.materials.clear()
    for c in ((0.75, 0.75, 0.75, 1), (0.1, 0.1, 0.1, 1)):
        mat = bpy.data.materials.new('m'); mat.diffuse_color = c; ob[n].data.materials.append(mat)
# rest pose
arm = ob['metarig']; arm.data.pose_position = 'REST'
sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.resolution_x = 700; sc.render.resolution_y = 900
sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
cam = ob.new('C', bpy.data.cameras.new('C')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'
from mathutils import Vector
def shot(name, target, direction, sz, rx=700, ry=900):
    sc.render.resolution_x = rx; sc.render.resolution_y = ry
    t = Vector(target); d = Vector(direction).normalized()
    cam.location = t + d * 60
    cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler(); cam.data.ortho_scale = sz
    sc.render.filepath = '%s_%s.png' % (out, name); bpy.ops.render.render(write_still=True)
H = float(keys.get('_h', 15))
shot('front', (0, 0, H), (0, -1, 0), 2 * H + 2)
shot('side', (0, 0, H), (1, 0, 0), 2 * H + 2)
shot('three', (0, 0, H), (1, -1, 0.3), 2 * H + 2)
F = float(keys.get('_foot', 2.6))
shot('foot_side', (F, -0.8, 1.6), (1, 0, 0), 6.5, 800, 600)
shot('foot_three', (F, -0.8, 1.4), (1, -1.2, 0.7), 6.5, 800, 600)
shot('foot_under', (F, -0.8, 0), (0.15, 0, -1), 6.5, 600, 600)
shot('foot_front', (F, -0.8, 1.6), (0.2, -1, 0.1), 6.5, 600, 600)
