import bpy, math, sys, numpy as np
from mathutils import Matrix, Vector
out=sys.argv[sys.argv.index('--')+1]; f=np.load(sys.argv[sys.argv.index('--')+2])
rig=bpy.data.objects['metarig']; body=bpy.data.objects['Body']; ax=Vector(f['axis']); res={}
rig.data.pose_position='POSE'
if rig.animation_data: rig.animation_data.action=None
def pose(deg,roll=0):
    for pb in rig.pose.bones: pb.matrix_basis=Matrix()
    bpy.context.view_layer.update()
    for s in 'LR':
        a=ax if s=='L' else Vector((ax.x,-ax.y,-ax.z)); pb=rig.pose.bones['forearm.'+s]; h=pb.head.copy(); y=(pb.tail-pb.head).normalized()
        pb.matrix=Matrix.Translation(h)@Matrix.Rotation(math.radians(deg),4,a)@Matrix.Rotation(math.radians(roll),4,y)@Matrix.Translation(-h)@pb.matrix
    bpy.context.view_layer.update()
    ev=body.evaluated_get(bpy.context.evaluated_depsgraph_get()); me=ev.to_mesh()
    V=np.array([tuple(body.matrix_world@v.co) for v in me.vertices]); ev.to_mesh_clear(); return V
for g in (0,45,90,120,145):
    res['P%d'%g]=pose(g); print('POSE %d push L %.4f R %.4f'%(g,rig.pose.bones['elbow_crease.L'].location.z,rig.pose.bones['elbow_crease.R'].location.z))
res['roll']=pose(0,60); print('ROLL 60, no bend: push %.4f'%rig.pose.bones['elbow_crease.L'].location.z)
print('DRIVERS valid',[d.driver.is_valid for d in rig.animation_data.drivers], 'simple', [d.driver.is_simple_expression for d in rig.animation_data.drivers])
res['rest']=np.array([tuple(body.matrix_world@v.co) for v in body.data.vertices]); np.savez(out,**res)
