import bpy, sys, math
from mathutils import Vector
g = bpy.app.driver_namespace['maru_gait_unregister'].__globals__
walk = g['walk']
p = bpy.context.window_manager.maru_gait
args = sys.argv[sys.argv.index('--') + 1:]
kind, out = args[0], args[1]
p.clip = 'drafted:' + kind; p.weapon = True; p.weapon_models = True
g['repose'](); bpy.context.view_layer.update()
w = walk.WEAPONS[kind]
f = g['hand_fist'](w['hand'])
o = g['hand_fist']('L' if w['hand'] == 'R' else 'R')
aim = (f + o) / 2
sc = bpy.context.scene
cam = bpy.data.objects.get('ReviewCam') or bpy.data.objects.new('ReviewCam', bpy.data.cameras.new('ReviewCam'))
if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
sc.camera = cam
fw = walk.arm.matrix_world.to_3x3() @ Vector((0, -1, 0))   # the figure's front
for i, (yaw, tag) in enumerate(((0, 'front'), (70, 'side'))):
    d = (Vector((math.sin(math.radians(yaw)), 0, 0)) + fw * math.cos(math.radians(yaw))).normalized()
    cam.location = aim + d * 14 + Vector((0, 0, 3))
    cam.rotation_euler = (aim - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = 50
    sc.render.engine = 'BLENDER_WORKBENCH'
    sc.display.shading.light = 'STUDIO'; sc.display.shading.color_type = 'MATERIAL'
    sc.render.resolution_x = sc.render.resolution_y = 600
    for o_ in bpy.data.objects:
        if o_.name.startswith(g['SLAB']) or o_.type in ('MESH',):
            o_.hide_render = o_.hide_viewport
    sc.render.filepath = out + '_' + tag + '.png'
    bpy.ops.render.render(write_still=True)
print('RENDERED', out)
