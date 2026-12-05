import bpy, math, sys, numpy as np
a=sys.argv[sys.argv.index('--')+1:]; out=a[0]; angs=[float(x) for x in a[1].split(',')]
for o in bpy.data.objects:
    if o.mode!='OBJECT':
        bpy.context.view_layer.objects.active=o; bpy.ops.object.mode_set(mode='OBJECT')
body=bpy.data.objects['Body']; arm=bpy.data.objects['metarig']; pb=arm.pose.bones['arm_aim.L']; pb.rotation_mode='XYZ'
R={}
for ang in angs:
    pb.rotation_euler=(0,0,math.radians(ang)); bpy.context.view_layer.update()
    ev=body.evaluated_get(bpy.context.evaluated_depsgraph_get()); R[ang]=np.array([body.matrix_world@v.co for v in ev.data.vertices])
F=[list(p.vertices) for p in body.data.polygons]
np.save(out,dict(P=R,F=F),allow_pickle=True)
