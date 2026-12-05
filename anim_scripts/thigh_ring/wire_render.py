import bpy, sys, math
a=sys.argv[sys.argv.index('--')+1:]; out, key = a[0], a[1]
if bpy.context.object and bpy.context.object.mode!='OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
rig=bpy.data.objects['metarig']; body=bpy.data.objects['Body']
if rig.animation_data: rig.animation_data.action=None
for pb in rig.pose.bones: pb.rotation_quaternion=(1,0,0,0); pb.rotation_euler=(0,0,0); pb.location=(0,0,0)
for kb in body.data.shape_keys.key_blocks[1:]: kb.value=0
if key!='none': body.data.shape_keys.key_blocks[key].value=1
for o in bpy.data.objects: o.hide_render = o.name!='Body'
wire=body.copy(); wire.data=body.data; bpy.context.scene.collection.objects.link(wire); wire.hide_render=False
m=wire.modifiers.new('w','WIREFRAME'); m.thickness=0.025; m.use_relative_offset=False; m.offset=1.0; m.use_even_offset=False
wire.color=(0.05,0.05,0.05,1); body.color=(0.62,0.62,0.62,1)
sc=bpy.context.scene; sc.render.engine='BLENDER_WORKBENCH'; sc.render.resolution_x=760; sc.render.resolution_y=640
sc.display.shading.light='STUDIO'; sc.display.shading.color_type='OBJECT'
cam=bpy.data.objects.new('PCam', bpy.data.cameras.new('PCam')); sc.collection.objects.link(cam); sc.camera=cam
cam.data.type='ORTHO'; cam.data.ortho_scale=8.5
for view,loc,rot in (('back',(0,40,11.2),(90,0,180)),('side',(40,0,11.2),(90,0,90)),('back3q',(28,28,11.6),(89,0,135))):
    cam.location=loc; cam.rotation_euler=[math.radians(x) for x in rot]
    sc.render.filepath=f'{out}_{key}_{view}.png'; bpy.ops.render.render(write_still=True)
