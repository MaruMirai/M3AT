"""blender -b <blend> --python render.py -- <outprefix> <angle,...>  : renders left shoulder for arm_aim.L Z rotations."""
import bpy, math, sys, os, json
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector, Euler
a=sys.argv[sys.argv.index('--')+1:]; pre=a[0]; angs=[tuple(float(y) for y in x.split(':')) if ':' in x else (0.0,float(x)) for x in a[1].split(',')]
sc=bpy.context.scene
KEY=os.environ.get('KEY')
if KEY: bpy.data.objects['Body'].data.shape_keys.key_blocks[KEY].value=1
for o in bpy.data.objects:
    if o.mode!='OBJECT':
        bpy.context.view_layer.objects.active=o; bpy.ops.object.mode_set(mode='OBJECT')
body=bpy.data.objects['Body']; arm=bpy.data.objects['metarig']
for o in sc.objects:
    o.hide_render = o not in (body, bpy.data.objects.get('Head'))
sc.render.engine='BLENDER_WORKBENCH'; sc.display.shading.light='STUDIO'; sc.display.shading.color_type='SINGLE'
sc.display.shading.single_color=(0.75,0.75,0.75)
sc.render.resolution_x=sc.render.resolution_y=700; sc.render.film_transparent=False
sc.world.color=(1,1,1) if sc.world else None
cam=bpy.data.cameras.new('c'); cam.type='ORTHO'; cam.ortho_scale=float(os.environ.get('OS','4.2'))
co=bpy.data.objects.new('c',cam); sc.collection.objects.link(co); sc.camera=co
wm=bpy.data.materials.new('w'); wm.diffuse_color=(0,0,0,1)
pb=arm.pose.bones['arm_aim.L']; pb.rotation_mode='XYZ'
views={'front':Vector((0,-1,0.15)),'back':Vector((0,1,0.15)),'top':Vector((0.15,0.25,1)),'out':Vector((1,0.15,0.2)),'backhi':Vector((-0.25,1,0.6)),'backout':Vector((0.7,1,0.35))}
want=os.environ.get('VIEWS','front,back,top,backhi').split(',')
for ang in angs:
    pb.rotation_euler=(math.radians(ang[0]),0,math.radians(ang[1])); bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get(); ev=body.evaluated_get(dg)
    me=bpy.data.meshes.new_from_object(ev); wo=bpy.data.objects.new('wire',me); wo.matrix_world=body.matrix_world.copy()
    sc.collection.objects.link(wo); md=wo.modifiers.new('w','WIREFRAME'); md.thickness=0.012; md.use_replace=True
    wo.data.materials.append(wm); sc.display.shading.color_type='MATERIAL'
    body.active_material and None
    tgt=arm.matrix_world@arm.pose.bones['upper_arm.L'].head + Vector((float(os.environ.get('TX','0.4')),0,float(os.environ.get('TZ','0.1'))))
    for vn in want:
        d=views[vn].normalized(); co.location=tgt+d*20; co.rotation_euler=(-d).to_track_quat('-Z','Y').to_euler()
        lab={}
        for v in me.vertices:
            w=wo.matrix_world@v.co
            if (w-tgt).length<2.2 and w.x>0:
                p=world_to_camera_view(sc,co,w); lab[v.index]=(p.x,1-p.y,p.z)
        json.dump(lab,open('%s_%s_%s.json'%(pre,vn,'%d_%d'%ang),'w'))
        sc.render.filepath='%s_%s_%s.png'%(pre,vn,'%d_%d'%ang); bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(wo); bpy.data.meshes.remove(me)
