"""Close-ups of part of the figure at several key mixes side by side (as lineup.py, each mix scaled to the first's
height by the game's kept-height rule), from the front, side, back and three-quarter, with the wire.
blender -b <file with Humanoid keys> --python closeup.py -- <out prefix> <centre height> <view size> "<k=v,k=v>" ...
('-' for the chibi; centre height in Blender units over the floor of the first mix; writes <prefix>_<view>.png)"""
import bpy, sys, math, numpy as np
from mathutils import Vector, Matrix
args = sys.argv[sys.argv.index('--') + 1:]; out = args[0]; zc = float(args[1]); size = float(args[2]); mixes = args[3:]
ob = bpy.data.objects; sc = bpy.context.scene
for o in ob: o.hide_render = True
for o in ob:
    if o.type == 'ARMATURE': o.data.pose_position = 'REST'
dg = bpy.context.evaluated_depsgraph_get()
mats = []
for c in ((0.75, 0.75, 0.75, 1), (0.12, 0.12, 0.12, 1)):
    m = bpy.data.materials.new('m'); m.diffuse_color = c; mats.append(m)
STEP = 14; x = 0; made = []; FULL = None
for mix in mixes:
    kv = dict(p.split('=') for p in mix.split(',')) if mix != '-' else {}
    for n in ('Body', 'Head'):
        for kb in ob[n].data.shape_keys.key_blocks[1:]: kb.value = float(kv.get(kb.name, 0))
    dg.update()
    pair = []
    for n in ('Body', 'Head'):
        e = ob[n].evaluated_get(dg); me = bpy.data.meshes.new_from_object(e)
        me.transform(ob[n].matrix_world); c = bpy.data.objects.new(n + mix, me); sc.collection.objects.link(c)
        me.materials.clear(); [me.materials.append(m) for m in mats]
        w = c.modifiers.new('wire', 'WIREFRAME'); w.thickness = 0.012; w.use_replace = False; w.material_offset = 1
        pair.append(c)
    zs = np.array([v.co.z for c in pair for v in c.data.vertices]); lo = zs.min()
    if FULL is None: FULL = zs.max() - lo
    k = FULL / (zs.max() - lo)
    for c in pair:
        c.data.transform(Matrix.Translation((0, 0, -lo))); c.scale = (k, k, k); c.location.x = x; made.append(c)
    x += STEP
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
cam = ob.new('C', bpy.data.cameras.new('C')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'
mid = (x - STEP) / 2
sc.render.resolution_x = int(360 * len(mixes)); sc.render.resolution_y = 420
for name, rot in (('front', 0), ('side', -90), ('back', 180), ('three', -40)):
    for c in made: c.rotation_euler.z = math.radians(rot)
    d = Vector((0, 1, 0.12 if name == 'three' else 0)).normalized()
    cam.location = Vector((mid, 0, zc)) - d * 80; cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam.data.ortho_scale = size * 360 / 420 if len(mixes) == 1 else max(STEP * len(mixes), size * 360 * len(mixes) / 420)   # (one mix: framed by size alone)
    sc.render.filepath = '%s_%s.png' % (out, name); bpy.ops.render.render(write_still=True)
print('CLOSEUP', out)
