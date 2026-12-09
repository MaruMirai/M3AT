"""Front and side renders of the figure at several key mixes side by side, the chibi first.
blender -b <file with Stylized keys> --python lineup.py -- <out.png> "<k=v,k=v>" ...  ('-' for the chibi)"""
import bpy, sys, math, numpy as np
from mathutils import Vector, Matrix
args = sys.argv[sys.argv.index('--') + 1:]; out = args[0]; mixes = args[1:]
ob = bpy.data.objects; sc = bpy.context.scene
for o in ob: o.hide_render = True
ob['metarig'].data.pose_position = 'REST'
dg = bpy.context.evaluated_depsgraph_get()
mat = bpy.data.materials.new('g'); mat.diffuse_color = (0.75, 0.75, 0.75, 1)
x = 0; made = []; FULL = None; STEP = 26
for mix in mixes:
    kv = dict(p.split('=') for p in mix.split(',')) if mix != '-' else {}
    for n in ('Body', 'Head'):
        for kb in ob[n].data.shape_keys.key_blocks[1:]: kb.value = float(kv.get(kb.name, 0))
    dg.update()
    pair = []
    for n in ('Body', 'Head'):
        e = ob[n].evaluated_get(dg); me = bpy.data.meshes.new_from_object(e)
        me.transform(ob[n].matrix_world); c = bpy.data.objects.new(n + mix, me); sc.collection.objects.link(c)
        me.materials.clear(); me.materials.append(mat); pair.append(c)
    zs = np.array([v.co.z for c in pair for v in c.data.vertices]); lo = zs.min()
    if FULL is None: FULL = zs.max() - lo
    k = FULL / (zs.max() - lo)   # the game's kept-height rule: every figure the chibi's height
    for c in pair:
        c.data.transform(Matrix.Translation((0, 0, -lo))); c.scale = (k, k, k); c.location.x = x; made.append(c)
    print('MIX %s: scaled x%.3f' % (mix, k))
    x += STEP
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
cam = ob.new('C', bpy.data.cameras.new('C')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'
mid = (x - STEP) / 2
for name, d, rot in (('front', Vector((0, 1, 0)), 0), ('side', Vector((0, 1, 0)), -90)):
    for c in made: c.rotation_euler.z = math.radians(rot)
    sc.render.resolution_x = 420 * len(mixes); sc.render.resolution_y = 560
    cam.location = Vector((mid, 0, 15)) - d * 80; cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam.data.ortho_scale = max(STEP * len(mixes), 32 * 420 * len(mixes) / 560)
    sc.render.filepath = out.replace('.png', '_%s.png' % name); bpy.ops.render.render(write_still=True)
