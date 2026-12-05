"""Renders the chibi and the realistic copy in a set of poses and mixes.  -- <out prefix> <which: rest|poses|types>"""
import bpy, sys, math, numpy as np
from mathutils import Euler
a = sys.argv[sys.argv.index('--') + 1:]; out, which = a[0], a[1]
ob = bpy.data.objects; sc = bpy.context.scene
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
show = {'Body', 'Head', 'Body_realistic', 'Head_realistic'}
for o in ob: o.hide_render = o.name not in show
for r in ('metarig', 'metarig_realistic'):
    if ob[r].animation_data: ob[r].animation_data.action = None
# (ShrinkHead as the file opens: its default head, DEFAULT_HEADS in build_blend.py)
sc.render.engine = 'BLENDER_WORKBENCH'; sc.render.resolution_x = 900; sc.render.resolution_y = 700
sc.display.shading.light = 'STUDIO'; sc.display.shading.show_cavity = True; sc.display.shading.color_type = 'SINGLE'
sc.render.film_transparent = False
cam = ob.get('PCam') or ob.new('PCam', bpy.data.cameras.new('PCam'))
if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
sc.camera = cam; cam.data.type = 'ORTHO'; cam.data.ortho_scale = 46
VIEWS = {'front': ((12, -80, 15), (90, 0, 0), 46), 'side': ((90, 0, 15), (90, 0, 90), 46), 'back': ((12, 80, 15), (90, 0, 180), 46), 'three': ((70, -60, 17), (85, 0, 45), 52),
         'hips': ((24, -60, 13), (90, 0, 0), 12), 'hipsback': ((24, 60, 13), (90, 0, 180), 12), 'hipside': ((70, 0, 13), (90, 0, 90), 12),
         'shoulder': ((31, -60, 22), (90, 0, 0), 12), 'shouldertop': ((31, -20, 60), (30, 0, 0), 12), 'hand': ((41, -60, 15), (90, 0, 0), 7)}
def pose(P):
    for r in (ob['metarig'], ob['metarig_realistic']):
        for pb in r.pose.bones:
            if pb.rotation_mode == 'QUATERNION': pb.rotation_quaternion = (1, 0, 0, 0)
            else: pb.rotation_euler = (0, 0, 0)
        for b, (x, y, z) in P.items():
            for s, sg in (('L', 1), ('R', -1)):
                n = b + '.' + s if b + '.' + s in r.pose.bones else b
                pb = r.pose.bones[n]; q = Euler((math.radians(x), math.radians(y) * sg, math.radians(z) * sg), 'XYZ').to_quaternion()
                if pb.rotation_mode == 'QUATERNION': pb.rotation_quaternion = q
                else: pb.rotation_euler = q.to_euler(pb.rotation_mode)
    for _ in range(3): bpy.context.view_layer.update()
def mix(k):
    for o in ('Body', 'Body_realistic'):
        for kb in ob[o].data.shape_keys.key_blocks[1:]:
            if not kb.name.startswith('Realistic'): kb.value = 0
        for n, v in k: ob[o].data.shape_keys.key_blocks[n].value = v
    ob['Body_realistic'].data.shape_keys.key_blocks['Realistic'].value = 1
def shot(name, views):
    for v in views:
        cam.location, rot, cam.data.ortho_scale = VIEWS[v]; cam.rotation_euler = [math.radians(x) for x in rot]
        sc.render.filepath = '%s_%s_%s.png' % (out, name, v); bpy.ops.render.render(write_still=True)
if which == 'rest':
    mix([]); pose({}); shot('rest', ('front', 'back', 'hips', 'hipsback', 'shoulder', 'shouldertop', 'hand'))
    for o in ('Body', 'Head'): ob[o].hide_render = True
    shot('rest', ('side', 'three', 'hipside'))
elif which == 'poses':
    mix([])
    for n, P in {'arm_fwd90': {'arm_aim': (90, 0, 0)}, 'arm_up150': {'arm_aim': (0, 0, -150)}, 'arm_across': {'arm_aim': (70, 0, 60), 'forearm': (60, 0, 0)},
                 'sit': {'thigh': (-90, 0, 0), 'shin': (95, 0, 0), 'arm_aim': (0, 0, -60), 'forearm': (110, 0, 0)},
                 'crouch': {'thigh': (-125, 0, 0), 'shin': (135, 0, 0), 'spine.002': (25, 0, 0)},
                 'stride': {'thigh': (-40, 0, 0), 'shin': (35, 0, 0), 'spine.003': (-15, 0, 0), 'spine.006': (-30, 0, 20)}}.items():
        pose(P); shot(n, ('front', 'three'))
else:
    pose({})
    for n, k in {'Fat': [('Fat', 1)], 'Hulk': [('Hulk', 1)], 'Thin': [('Thin', 1)], 'Female': [('Female', 1)], 'Male': [('Male', 1)], 'Pregnant': [('Female', 1), ('Pregnant', 1)]}.items():
        mix(k); shot(n, ('front', 'side'))
