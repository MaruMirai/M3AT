"""Blender: the Body at some demo frames, two views each, as <prefix>_<frame>_<view>.png (roll_with_blade.png was put
together from these).  blender -b <blade file> --python blade_shots.py -- <prefix> <frame,frame,...>"""
import bpy,sys
from mathutils import Vector
out,frames=sys.argv[-2],[int(x) for x in sys.argv[-1].split(',')]
sc=bpy.context.scene; rig=bpy.data.objects['metarig']; body=bpy.data.objects['Body']; sc.render.engine='BLENDER_WORKBENCH'; sc.render.resolution_x=sc.render.resolution_y=300
sh=sc.display.shading; sh.light='STUDIO'; sh.color_type='SINGLE'; sh.single_color=(.85,.68,.58); sh.show_cavity=True; sh.show_object_outline=True; sc.render.image_settings.file_format='PNG'
for o in bpy.data.objects: o.hide_render=o.name!='Body'
body.hide_set(False)
cam=bpy.data.objects.new('c',bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera=cam; cam.data.type='ORTHO'; cam.data.ortho_scale=8; cam.data.clip_end=200
for f in frames:
    sc.frame_set(f); bpy.context.view_layer.update(); c=rig.matrix_world@rig.pose.bones['upper_arm.L'].head
    for j,d in enumerate(((-.35,1,-.15),(-1,.25,.1))):
        d=Vector(d).normalized(); cam.location=c-d*60; cam.rotation_euler=d.to_track_quat('-Z','Y').to_euler(); sc.render.filepath='%s_%d_%d.png'%(out,f,j); bpy.ops.render.render(write_still=True)
