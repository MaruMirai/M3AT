import bpy, sys, math, numpy as np
a=sys.argv[sys.argv.index('--')+1:]; out=a[0]
rig=bpy.data.objects['metarig']; body=bpy.data.objects['Body']
if rig.animation_data: rig.animation_data.action=None
exec(a[1] if len(a)>1 else '')
bones=[b.name for b in rig.data.bones if b.use_deform]; rest={n:(rig.matrix_world@rig.data.bones[n].matrix_local).inverted() for n in bones}
angs=list(range(0,165,5)); K=[]; X=[]
for ang in angs:
    pb=rig.pose.bones['shin.L']; pb.rotation_mode='XYZ'; pb.rotation_euler=(math.radians(ang),0,0)
    bpy.context.view_layer.update(); bpy.context.view_layer.update()
    K.append([np.array((rig.matrix_world@rig.pose.bones[n].matrix@rest[n]))[:3] for n in bones])
    ev=body.evaluated_get(bpy.context.evaluated_depsgraph_get()); X.append([ev.matrix_world@v.co for v in ev.data.vertices])
np.savez(out,K=np.array(K),X=np.array(X),angs=np.array(angs),bones=np.array(bones),mw=np.array(body.matrix_world))
print('DUMPED')
