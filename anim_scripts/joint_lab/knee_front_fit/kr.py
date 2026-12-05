"""blender -b file --python kr.py -- out_prefix  [extra python]: left knee bent 0/45/90/120/145 about the shin's own x (hinge); side view from outside, ring vertices marked."""
import bpy, sys, math, json
from mathutils import Vector, Matrix, Quaternion
from bpy_extras.object_utils import world_to_camera_view
a=sys.argv[sys.argv.index('--')+1:]; out=a[0]; extra=a[1] if len(a)>1 else ''
sc=bpy.context.scene; rig=bpy.data.objects['metarig']; body=bpy.data.objects['Body']
if rig.animation_data: rig.animation_data.action=None
for o in bpy.data.objects: o.hide_render = o.name!='Body'
exec(extra)
sc.render.engine='BLENDER_WORKBENCH'; sc.display.shading.light='STUDIO'; sc.render.resolution_x=520; sc.render.resolution_y=520
sc.render.film_transparent=False
cam=bpy.data.cameras.new('c'); cam.type='ORTHO'; cam.ortho_scale=7.5; co=bpy.data.objects.new('c',cam); sc.collection.objects.link(co); sc.camera=co
kn=rig.matrix_world@rig.data.bones['shin.L'].head_local
marks={'A':[376,377,378,379,380,381,382,383,384],'B':[441,442,443,444,445]}
res={}
for ang in [0,45,90,120,145]:
    pb=rig.pose.bones['shin.L']; pb.rotation_mode='XYZ'; pb.rotation_euler=(math.radians(ang),0,0)
    bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get(); ev=body.evaluated_get(dg); m=ev.data
    for vn,d in [('out',Vector((1,0,0))),('in',Vector((-1,0,0)))]:
        c=kn+Vector((0,0,-0.6)); co.location=c+d*30; z=d; x=Vector((0,0,1)).cross(z).normalized(); y=z.cross(x)
        co.matrix_world=Matrix((x,y,z)).transposed().to_4x4(); co.location=c+d*30; bpy.context.view_layer.update()
        sc.render.filepath=f'{out}_{ang}_{vn}.png'; bpy.ops.render.render(write_still=True)
        res[f'{ang}_{vn}']={k:[list(world_to_camera_view(sc,co,ev.matrix_world@m.vertices[i].co))[:2] for i in v] for k,v in marks.items()}
json.dump(res,open(out+'_marks.json','w')); print('DONE')
