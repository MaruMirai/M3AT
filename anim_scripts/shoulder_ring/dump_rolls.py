"""Blender: each demo frame of a blade file: the left arm's swing and roll as the ring reads them, its t and roll share.
  blender -b <hold or blade .blend with demo frames> --python dump_rolls.py"""
import bpy, math
rig=bpy.data.objects['metarig']; sc=bpy.context.scene
print('RR', bpy.data.filepath.split('/')[-1], 'frames', sc.frame_start, sc.frame_end, 'action', rig.animation_data.action, [(m.name,m.frame) for m in sc.timeline_markers][:40])
ms={m.frame:m.name for m in sc.timeline_markers}
for f in (sorted(ms) or range(sc.frame_start,min(sc.frame_end,30)+1)):
    sc.frame_set(f); bpy.context.view_layer.update()
    pv=rig.pose.bones['arm_ring_vals.L'].location; pr=rig.pose.bones['arm_ring_probe.L']
    m=rig.pose.bones['upper_arm.L']; par=m.parent
    loc=(par.bone.matrix_local.inverted()@m.bone.matrix_local).inverted()@par.matrix.inverted()@m.matrix
    q=loc.to_quaternion(); tw=math.degrees(2*math.atan2(q.y,q.w)); tw=(tw+180)%360-180
    sw=math.degrees(2*math.acos(min(1,math.sqrt(q.y*q.y+q.w*q.w))))
    print('RR  %3d %-32s swing %4.0f roll %5.0f | ring t %.2f roll share %4.0f'%(f,ms.get(f,''),sw,tw,pv[0],math.degrees(pv[2])))
