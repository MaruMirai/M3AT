"""Moves arm_mid.L/R's head (its roll's pivot) onto the middle of the upper arm's tube at the middle ring.
mode 'par': same direction as before; 'tube': along the line from the shoulder ring's centre to ring A's."""
import bpy, sys
from mathutils import Vector
a=sys.argv[sys.argv.index('--')+1:]; out, mode = a[0], a[1]
rig=bpy.data.objects['metarig']; body=bpy.data.objects['Body']; me=body.data
def C(ids,s): return sum(((lambda c: Vector((c.x if s=='L' else -c.x,c.y,c.z)))(me.vertices[i].co) for i in ids),Vector())/len(ids)
SH=[409,413,429,430,431,432,433,434]; MID=list(range(454,462)); RA=list(range(293,301))
bpy.context.view_layer.objects.active=rig; bpy.ops.object.mode_set(mode='EDIT'); eb=rig.data.edit_bones
for s in 'LR':
    b=eb['arm_mid.'+s]; h,t=b.head.copy(),b.tail.copy(); L=(t-h).length; d=(t-h).normalized(); roll=b.roll
    c=C(MID,s)
    if mode=='tube': d=(C(RA,s)-C(SH,s)).normalized()
    nh=c-d*((c-h).dot(d)); b.use_connect=False; b.head=nh; b.tail=nh+d*L; b.roll=roll
    print('MOVED',s,tuple(round(x,3) for x in h),'->',tuple(round(x,3) for x in nh))
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('SAVED',out)
