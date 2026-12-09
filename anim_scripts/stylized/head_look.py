"""Close-ups of the head on the evaluated mesh (wire drawn): front, side, three-quarter, back-three-quarter.
blender -b <file> --python head_look.py -- <out prefix> [key=value ...]  (Body and Head keys; ShrinkHead on Head)"""
import bpy, sys, math, numpy as np
from mathutils import Vector
args = sys.argv[sys.argv.index('--') + 1:]; out = args[0]; keys = dict(a.split('=') for a in args[1:])
ob = bpy.data.objects; sc = bpy.context.scene
for o in ob: o.hide_render = o.name not in ('Body', 'Head')
ob['metarig'].data.pose_position = 'REST'
for n in ('Body', 'Head'):
    for kb in ob[n].data.shape_keys.key_blocks[1:]: kb.value = float(keys.get(kb.name, 0))
    m = ob[n].modifiers.new('wire', 'WIREFRAME'); m.thickness = 0.012; m.use_replace = False; m.material_offset = 1
    ob[n].data.materials.clear()
    for c in ((0.78, 0.74, 0.70, 1), (0.15, 0.15, 0.15, 1)):
        mt = bpy.data.materials.new('m'); mt.diffuse_color = c; ob[n].data.materials.append(mt)
# (bounds from the keys' own mix: the evaluated mesh carries the wire modifier's extra geometry)
kbs = ob['Head'].data.shape_keys.key_blocks; B = np.array([tuple(p.co) for p in kbs[0].data])
P = B + sum(kb.value * (np.array([tuple(p.co) for p in kb.data]) - B) for kb in kbs[1:])
P = P + np.array(ob['Head'].matrix_world.translation); lo, hi = P.min(0), P.max(0); c = (lo + hi) / 2; h = hi[2] - lo[2]
c[2] -= 0.12 * h
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
sc.render.resolution_x = 600; sc.render.resolution_y = 700
cam = ob.new('C', bpy.data.cameras.new('C')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = 1.65 * h
for name, d in (('front', (0, -1, 0)), ('side', (1, 0, 0)), ('three', (1, -1.2, 0.15)), ('back', (1, 1.2, 0.3))):
    d = Vector(d).normalized(); cam.location = Vector(c) + d * 50; cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = '%s_%s.png' % (out, name); bpy.ops.render.render(write_still=True)
print('HEAD height %.3f' % h)
