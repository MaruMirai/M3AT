import bpy, sys, math
out=sys.argv[sys.argv.index('--')+1]; key=sys.argv[sys.argv.index('--')+2]
if bpy.context.object and bpy.context.object.mode!='OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
rig=bpy.data.objects['metarig']; body=bpy.data.objects['Body']
if rig.animation_data: rig.animation_data.action=None
for pb in rig.pose.bones: pb.rotation_quaternion=(1,0,0,0); pb.rotation_euler=(0,0,0); pb.location=(0,0,0)
for o in bpy.data.objects: o.hide_render = o.name!='Body'
for kb in body.data.shape_keys.key_blocks[1:]: kb.value=0
if key!='none': body.data.shape_keys.key_blocks[key].value=1
sc=bpy.context.scene; sc.render.engine='BLENDER_WORKBENCH'; sc.render.resolution_x=700; sc.render.resolution_y=600
sc.display.shading.light='STUDIO'; sc.display.shading.show_cavity=False; sc.display.shading.show_specular_highlight=True
cam=bpy.data.objects.new('PCam', bpy.data.cameras.new('PCam')); sc.collection.objects.link(cam); sc.camera=cam
cam.data.type='ORTHO'; cam.data.ortho_scale=9
for view,loc,rot in (('back',(0,40,10.8),(90,0,180)),('front',(0,-40,10.8),(90,0,0)),('side',(40,0,10.8),(90,0,90)),('back3q',(28,28,11.5),(88,0,135))):
    cam.location=loc; cam.rotation_euler=[math.radians(a) for a in rot]
    sc.render.filepath=f'{out}_{key}_{view}.png'; bpy.ops.render.render(write_still=True)
