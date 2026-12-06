import bpy, sys, math
from mathutils import Vector
g = bpy.app.driver_namespace['maru_gait_unregister'].__globals__
walk = g['walk']
p = bpy.context.window_manager.maru_gait
args = sys.argv[sys.argv.index('--') + 1:]
kind, out = args[0], args[1]
p.clip = 'drafted:' + kind; p.weapon = True; p.weapon_models = True
g['repose'](); bpy.context.view_layer.update()
k = 1.0 / g['model_scale']()
mw0 = walk.arm.matrix_world.to_quaternion()
w = walk.WEAPONS[kind]
side = w['hand']
f = g['hand_fist'](side)
pt, fc = g['palm_of'](side)
hw = f + mw0 @ g['hand_turn'](side) @ pt * k
def ball(name, at, col):
    me = bpy.data.meshes.get(name) or None
    ob = bpy.data.objects.get(name)
    if ob is None:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.18, location=at)
        ob = bpy.context.active_object; ob.name = name
        mat = bpy.data.materials.new(name); mat.diffuse_color = col; ob.data.materials.append(mat)
    ob.location = at
ball('HollowMark', hw, (1, 0.1, 0.1, 1))
ball('FistMark', f, (0.1, 0.4, 1, 1))
sc = bpy.context.scene
cam = bpy.data.objects.new('HC', bpy.data.cameras.new('HC')); sc.collection.objects.link(cam); sc.camera = cam
sc.render.engine = 'BLENDER_WORKBENCH'; sc.display.shading.color_type = 'MATERIAL'; sc.display.shading.show_xray = True; sc.display.shading.xray_alpha = 0.45
sc.render.resolution_x = sc.render.resolution_y = 500
fw = walk.arm.matrix_world.to_3x3() @ Vector((0, -1, 0)); right = walk.arm.matrix_world.to_3x3() @ Vector((-1, 0, 0))
for tag, d in (('front', fw), ('out', right if side == 'R' else -right), ('top', Vector((0, 0, 1)) + fw * 0.3)):
    d = d.normalized()
    cam.location = hw + d * 9
    cam.rotation_euler = (hw - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = 50
    sc.render.filepath = out + '_' + tag + '.png'
    bpy.ops.render.render(write_still=True)
print('HANDDONE')
