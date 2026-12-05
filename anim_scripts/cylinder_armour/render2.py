"""Renders an armour .blend on the V2 rig: rest and clip frames, several views.
blender -b <file.blend> --python render2.py -- <out prefix> <poses: rest,clip@frame,...> <views: front,back,side,q,qb,top> [scale]"""
import bpy, sys, math, colorsys, os
import numpy as np
from mathutils import Vector, Matrix
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts/night_weights')
from animread import read

a = sys.argv[sys.argv.index('--') + 1:]
out, poses, views = a[0], a[1].split(','), a[2].split(',')
ortho = float(a[3]) if len(a) > 3 else 27.0
sc = bpy.context.scene
rig = bpy.data.objects['metarig']
if rig.animation_data: rig.animation_data.action = None
SHOW = (() if os.environ.get('NOBODY') else ('Body',)) + ('Head', 'Undersuit', 'Plates') + tuple(o.name for o in bpy.data.objects if o.name.startswith(('Plates', 'Undersuit', 'Pauldron')))
for o in sc.objects:
    if o.type == 'MESH':
        o.hide_render = o.name not in SHOW
        o.hide_viewport = o.name not in SHOW
body = bpy.data.objects['Body']
if body.data.shape_keys:
    for kb in body.data.shape_keys.key_blocks[1:]: kb.value = 0
for o in bpy.data.objects:
    if o.type == 'MESH' and o.data.shape_keys and o.name in SHOW:
        for kb in o.data.shape_keys.key_blocks[1:]: kb.value = 0
# colours: plates by island (face attribute 'plate'), the rest flat
for o in bpy.data.objects:
    if o.type != 'MESH' or o.hide_render: continue
    me = o.data
    ca = me.color_attributes.new('vc', 'FLOAT_COLOR', 'CORNER')
    pa = me.attributes.get('plate')
    for p in me.polygons:
        if o.name in ('Body', 'Head'):
            c = (0.86, 0.70, 0.60)
        elif o.name.startswith('Undersuit'):
            c = (0.30, 0.31, 0.35)
        elif pa is not None:
            k = pa.data[p.index].value
            c = colorsys.hsv_to_rgb((k * 0.381) % 1, 0.35, 0.92)
        else:
            c = (0.8, 0.75, 0.5)
        for li in p.loop_indices: ca.data[li].color = c + (1,)
    me.color_attributes.active_color = ca
sc.render.engine = 'BLENDER_WORKBENCH'
sh = sc.display.shading; sh.light = 'STUDIO'; sh.color_type = 'VERTEX'; sh.show_object_outline = True
sh.show_cavity = False
if os.environ.get('MAGENTA'):
    sh.background_type = 'WORLD'; sc.world = sc.world or bpy.data.worlds.new('w'); sc.world.color = (1, 0, 1)
sc.render.resolution_x = 420; sc.render.resolution_y = 560
cam_data = bpy.data.cameras.new('c'); cam_data.type = 'ORTHO'; cam_data.ortho_scale = ortho
cam = bpy.data.objects.new('c', cam_data); sc.collection.objects.link(cam); sc.camera = cam

clips = None
arm = rig.data
order = sorted(arm.bones, key=lambda b: len(b.parent_recursive))
src = {b.name: ('upper_arm' + b.name[7:] if b.name.startswith('arm_aim.') else b.name) for b in order}
live = 'arm_aim.L' in arm.bones


def pose(spec):
    global clips
    for pb in rig.pose.bones: pb.matrix_basis = Matrix.Identity(4)
    if spec != 'rest':
        name, fr = spec.split('@')
        if clips is None:
            clips, gb, _, _ = read()
            pose.gb = gb
        cn = next(c for c in clips if c.startswith(name))
        R = clips[cn][0]; r = R[min(int(fr), len(R) - 1)]
        gb = pose.gb; K = {}
        for b in order:
            pk = K.get(b.parent.name) if b.parent else Matrix.Identity(4); pb = rig.pose.bones[b.name]
            if src[b.name] in gb:
                h = b.head_local
                K[b.name] = Matrix.Translation(pk @ h) @ Matrix(r[gb.index(src[b.name])].tolist()).to_4x4() @ Matrix.Translation(-h)
                if live and b.name.startswith('upper_arm.'): continue
                pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
            else:
                K[b.name] = pk
    rig.update_tag(); bpy.context.view_layer.update(); bpy.context.view_layer.update()


VIEWS = {'front': (0, 5), 'back': (180, 5), 'side': (90, 5), 'q': (35, 20), 'qb': (215, 20), 'top': (20, 70), 'left': (-90, 5),
         'low': (25, -25)}
for p in poses:
    pose(p)
    # centre on the body's middle as posed
    ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    co = np.array([v.co for v in ev.data.vertices]); c = Vector(((co.min(0) + co.max(0)) / 2).tolist()); c.z += 1.5
    for v in views:
        az, el = VIEWS[v]
        aa, e = math.radians(az), math.radians(el)
        d = Vector((math.sin(aa) * math.cos(e), -math.cos(aa) * math.cos(e), math.sin(e)))
        cam.location = c + d * 60
        cam.rotation_euler = (-d).to_track_quat('-Z', 'Y').to_euler()
        cam_data.clip_end = 200
        sc.render.filepath = '%s_%s_%s.png' % (out, p.replace('@', '-'), v)
        bpy.ops.render.render(write_still=True)
print('RENDERED')
