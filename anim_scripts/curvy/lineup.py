"""Front, side and back renders: the chibi, the Curvy key (at the file's ShrinkHead) and the reference character as
build_key.py scales and places it, side by side, all at the chibi's height, with a wire over each.
  blender -b <v2body_curvy .blend> --python lineup.py -- <out.png>"""
import bpy, sys, os, math, numpy as np
from mathutils import Vector, Matrix
out = sys.argv[sys.argv.index('--') + 1]
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
DATA = os.path.join(ROOT, 'Models/unused', os.environ.get('CURVY_DATA', 'curvy_2026-12-09_data'))
ob = bpy.data.objects; sc = bpy.context.scene
for o in ob: o.hide_render = True
ob['metarig'].data.pose_position = 'REST'
dg = bpy.context.evaluated_depsgraph_get()
mat = bpy.data.materials.new('g'); mat.diffuse_color = (0.78, 0.74, 0.70, 1)
r = np.load(os.path.join(DATA, 'curvy.npz')); shrink = float(r['shrink'])
x = 0; made = []; FULL = None; STEP = 30
for mix in ('-', 'Curvy=1,ShrinkHead=%.4f' % shrink):
    kv = dict(p.split('=') for p in mix.split(',')) if mix != '-' else {}
    for n in ('Body', 'Head'):
        for kb in ob[n].data.shape_keys.key_blocks[1:]: kb.value = float(kv.get(kb.name, 0))
    dg.update(); pair = []
    for n in ('Body', 'Head'):
        e = ob[n].evaluated_get(dg); me = bpy.data.meshes.new_from_object(e)
        me.transform(ob[n].matrix_world); c = bpy.data.objects.new(n + mix, me); sc.collection.objects.link(c)
        me.materials.clear(); me.materials.append(mat); pair.append(c)
    zs = np.array([v.co.z for c in pair for v in c.data.vertices]); lo = zs.min()
    if FULL is None: FULL = zs.max() - lo
    k = FULL / (zs.max() - lo)
    for c in pair: c.data.transform(Matrix.Translation((0, 0, -lo))); c.scale = (k, k, k); c.location.x = x; made.append(c)
    print('MIX %s: scaled x%.3f' % (mix, k)); x += STEP
# the reference, as build_key.Ref places it
sys.path.insert(0, HERE); import importlib.util
spec = importlib.util.spec_from_file_location('ck', os.path.join(HERE, 'build_key.py')); ck = importlib.util.module_from_spec(spec); spec.loader.exec_module(ck)
s = ck.R.Source(); ref = ck.Ref(s)
for P, T in ((ref.PB, ref.TB), (ref.PH, ref.TH)):
    me = bpy.data.meshes.new('ref'); me.from_pydata([tuple(p) for p in P], [], [tuple(int(i) for i in t) for t in T]); me.update()
    c = bpy.data.objects.new('ref', me); sc.collection.objects.link(c); me.materials.append(mat)
    zs = P[:, 2]; c.location = (x, 0, 0); c.data.transform(Matrix.Translation((0, 0, -ref.floor))); made.append(c)
for c in made:
    w = c.modifiers.new('w', 'WIREFRAME'); w.thickness = 0.03; w.use_replace = False; w.material_offset = 1
    m2 = bpy.data.materials.new('k'); m2.diffuse_color = (0.15, 0.15, 0.15, 1); c.data.materials.append(m2)
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
sc.render.image_settings.media_type = 'IMAGE'; sc.render.image_settings.file_format = 'PNG'
cam = ob.new('C', bpy.data.cameras.new('C')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.type = 'ORTHO'
n = 3; mid = (n - 1) * STEP / 2
for name, rot in (('front', 0), ('side', -90), ('back', 180)):
    for c in made: c.rotation_euler.z = math.radians(rot)
    sc.render.resolution_x = 520 * n; sc.render.resolution_y = 700
    d = Vector((0, 1, 0)); cam.location = Vector((mid, 0, 15)) - d * 80; cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    cam.data.ortho_scale = max(STEP * n, 32 * 520 * n / 700)
    sc.render.filepath = out.replace('.png', '_%s.png' % name); bpy.ops.render.render(write_still=True)
