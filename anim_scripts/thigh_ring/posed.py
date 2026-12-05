import bpy, sys, numpy as np, math
from mathutils import Euler, Quaternion, Vector
args=sys.argv[sys.argv.index('--')+1:]; out=args[0]; render=len(args)>1
if bpy.context.object and bpy.context.object.mode!='OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
rig=bpy.data.objects['metarig']; body=bpy.data.objects['Body']
print('ACTION', rig.animation_data.action if rig.animation_data else None)
if rig.animation_data: rig.animation_data.action=None
for o in bpy.data.objects: o.hide_render = o.name!='Body'
# poses: thigh rotations about its local x (forward) etc; both legs
POSES={'rest':{}, 'sit90':{'thigh':(math.radians(-90),0,0),'shin':(math.radians(90),0,0)},
       'crouch130':{'thigh':(math.radians(-130),0,0),'shin':(math.radians(140),0,0)},
       'side60':{'thigh':(0,0,math.radians(60))}, 'back30':{'thigh':(math.radians(30),0,0)},
       'stride':{'thigh':(math.radians(-45),0,0),'shin':(math.radians(30),0,0)}}
res={}
for kname in ['none','Female','Male','Fat','Hulk']:
    for kb in body.data.shape_keys.key_blocks[1:]: kb.value=0
    if kname!='none': body.data.shape_keys.key_blocks[kname].value=1
    for pn,P in POSES.items():
        for pb in rig.pose.bones: pb.rotation_quaternion=(1,0,0,0); pb.rotation_euler=(0,0,0); pb.location=(0,0,0)
        for s,sg in (('L',1),('R',-1)):
            for b,(x,y,z) in P.items():
                pb=rig.pose.bones[b+'.'+s]; q=Euler((x,y*sg,z*sg),'XYZ').to_quaternion()
                if pb.rotation_mode=='QUATERNION': pb.rotation_quaternion=q
                else: pb.rotation_euler=q.to_euler(pb.rotation_mode)
        for _ in range(3): bpy.context.view_layer.update()
        dg=bpy.context.evaluated_depsgraph_get(); ev=body.evaluated_get(dg); m=ev.to_mesh()
        co=np.array([v.co[:] for v in m.vertices]); ev.to_mesh_clear()
        res[f'{kname}|{pn}']=co
        if render and kname in ('none','Female') and pn in ('rest','sit90','crouch130','side60'):
            sc=bpy.context.scene; sc.render.engine='BLENDER_WORKBENCH'; sc.render.resolution_x=500; sc.render.resolution_y=600
            sc.display.shading.light='STUDIO'; sc.display.shading.show_cavity=True
            cam=bpy.data.objects.get('PCam') or bpy.data.objects.new('PCam', bpy.data.cameras.new('PCam'))
            if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
            sc.camera=cam; cam.data.type='ORTHO'; cam.data.ortho_scale=13
            for view,loc,rot in (('A',(0,-40,9),(90,0,0)),('side',(40,-1,9),(90,0,90)),('B',(0,40,9),(90,0,180)),('under',(6,-25,-4),(125,0,15))):
                cam.location=loc; cam.rotation_euler=[math.radians(a) for a in rot]
                sc.render.filepath=f'{out}_{kname}_{pn}_{view}.png'; bpy.ops.render.render(write_still=True)
np.savez(out+'.npz',**res)
