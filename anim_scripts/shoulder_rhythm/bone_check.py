"""What Maru sees when posing: arm_aim turned as by hand (both arms, the action unlinked), and the angle between the real
shoulder and upper_arm bones read from Blender's evaluated rig, not worked out.  blender -b <file> --python bone_check.py"""
import bpy, math
from mathutils import Matrix, Vector
rig = bpy.data.objects['metarig']; rig.animation_data.action = None
for p in rig.pose.bones: p.matrix_basis = Matrix()
def put(s, d):
    b = rig.data.bones['arm_aim.' + s]; y = (b.tail_local - b.head_local).normalized(); q = y.rotation_difference(d)
    m = b.matrix_local.to_3x3(); pb = rig.pose.bones['arm_aim.' + s]; pb.rotation_mode = 'QUATERNION'; pb.rotation_quaternion = (m.inverted() @ q.to_matrix() @ m).to_quaternion()
def read(s):
    e = rig.evaluated_get(bpy.context.evaluated_depsgraph_get()); v = lambda n: (e.pose.bones[n + '.' + s].tail - e.pose.bones[n + '.' + s].head).normalized()
    c, a = v('shoulder'), v('upper_arm'); return math.degrees(c.angle(a)), math.degrees(math.asin(c.z)), math.degrees(a.angle(d_[s]))
r = math.radians; rows = [('side %d' % e, (math.sin(r(e)), 0, -math.cos(r(e)))) for e in (60, 90, 120, 135, 150, 165, 175, 180, 190, 200)]
rows += [('forward %d' % e, (0.02, -math.sin(r(e)), -math.cos(r(e)))) for e in (120, 150, 170)] + [('diagonal 160', (.7 * math.sin(r(160)), -.714 * math.sin(r(160)), -math.cos(r(160))))]
for on in (1.0, 0.0):
    rig['shoulder_lift'] = on
    for n, d in rows:
        d_ = {'L': Vector(d).normalized(), 'R': Vector((-d[0], d[1], d[2])).normalized()}
        for s in 'LR': put(s, d_[s])
        rig.update_tag(); bpy.context.view_layer.update(); L, R = read('L'), read('R')
        print('BONES lift %d %-12s bend seen L %5.1f R %5.1f | shoulder bone above level L %5.1f R %5.1f | arm off its aim %.2f' % (on, n, L[0], R[0], L[1], R[1], max(L[2], R[2])))
