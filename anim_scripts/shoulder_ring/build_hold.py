"""Blender: the shoulder ring on driven bones, so the arm keeps its thickness forward and across while the cap stays.
  blender -b <a ring file, v2body_shoulderring_70shoulder.blend> --python build_hold.py -- <out.blend> <hold.npz>
Bones a side (.L/.R), all hung from the upper arm's parent, which they read the arm against:
  arm_ring_probe  no deform; copies the elbow's place. Its local place over the arm's length is the arm's direction
  arm_ring_vals   no deform; location x the ring's share of the swing t, y the mitre k = 1/cos((1 - t) swing) - 1, z its roll
  arm_ring_dir    no deform; location x, z the bend's direction across the arm, in the ring's frame
  arm_ring_swing  no deform; Damped Track to the elbow by t: that share of the swing with no roll
  arm_ring_roll   no deform, its child; turned about the arm by the roll
  arm_ring_front/up/back/under   deform, its children, pushed along the bend by k times their own place along it
Custom properties on the rig (sliders): arm_ring_t0/t1 (the share from arm_ring_from to arm_ring_to degrees),
arm_ring_roll (share of the roll), arm_ring_gap_from/gap_to (degrees: between them the
ring's roll crosses to the other end's instead, as the arm's roll wraps), arm_ring_in/out (most push, crease and
outer side). Simple driver expressions, so auto-run scripts can be off. Never saves over its input."""
import bpy, sys, numpy as np
from mathutils import Vector
out, fit = sys.argv[sys.argv.index('--') + 1:][:2]; fit = np.load(fit)
assert bpy.path.abspath(out) != bpy.data.filepath, 'never over the file it opened'
body = bpy.data.objects['Body']; me = body.data; rig = bpy.data.objects['metarig']
if bpy.context.object and bpy.context.object.mode != 'OBJECT': bpy.ops.object.mode_set(mode='OBJECT')
Q4 = ['front', 'up', 'back', 'under']; F = Vector((-1, 1, 1)); il = body.matrix_world.inverted()
deform = {b.name for b in rig.data.bones if b.use_deform}
gr = {n + s: body.vertex_groups.get('arm_ring_' + n + s) or body.vertex_groups.new(name='arm_ring_' + n + s) for n in Q4 for s in ('.L', '.R')}
for p, w in zip(fit['P'], fit['Q']):
    for s in ('.L', '.R'):
        q = Vector(p); q = il @ (q if s == '.L' else Vector((-q.x, q.y, q.z)))
        v = min(me.vertices, key=lambda v: (v.co - q).length); assert (v.co - q).length < 1e-4, (s, (v.co - q).length)
        for g in [body.vertex_groups[g.group] for g in v.groups]:
            if g.name in deform: g.remove([v.index])
        for n, x in zip(Q4, w):
            if x > 1e-6: gr[n + s].add([v.index], float(x), 'REPLACE')
bpy.context.view_layer.objects.active = rig; rig.hide_set(False); rig.select_set(True)
mirror = rig.data.use_mirror_x; rig.data.use_mirror_x = False     # or the .R bones rewrite the .L ones
bpy.ops.object.mode_set(mode='EDIT'); eb = rig.data.edit_bones; info = {}
for s in ('.L', '.R'):
    ua = eb['upper_arm' + s]; y = (ua.tail - ua.head).normalized(); x, z = ua.x_axis.copy(), ua.z_axis.copy(); L = (eb['forearm' + s].head - ua.head).length
    assert (eb['forearm' + s].head - ua.tail).length < 1e-3, 'the elbow is not at the upper arm\'s tail'
    def new(n, head, parent, dfm=False, ln=0.35):
        b = eb.new('arm_ring_' + n + s); b.head = head; b.tail = head + y * ln; b.align_roll(z); b.parent = parent; b.use_connect = False; b.use_deform = dfm; return b
    for n in ('probe', 'vals', 'dir'): new(n, ua.tail if n == 'probe' else ua.head, ua.parent, ln=0.15)
    sw = new('swing', ua.head, ua.parent); ro = new('roll', ua.head, sw); info[s] = (L, {})
    for n, o in zip(Q4, fit['off']):
        o = Vector(o) if s == '.L' else Vector(o) * F; new(n, ua.head + o, ro, True); info[s][1][n] = (o.dot(x), o.dot(z))
bpy.ops.object.mode_set(mode='OBJECT'); rig.data.use_mirror_x = mirror
for k, v, top in (('t0', .3, 1), ('t1', .6, 1), ('from', 40., 180), ('to', 100., 180), ('roll', .5, 1), ('gap_from', 40., 180), ('gap_to', 170., 180), ('in', .8, 3), ('out', .2, 3)):
    rig['arm_ring_' + k] = v; rig.id_properties_ui('arm_ring_' + k).update(min=0.0, max=float(top), soft_min=0.0, soft_max=float(top))
def drive(owner, path, i, expr, **vs):
    d = (owner.driver_add(path, i) if i >= 0 else owner.driver_add(path)).driver; d.type = 'SCRIPTED'
    for n, src in vs.items():
        v = d.variables.new(); v.name = n; t = v.targets[0]
        if src[0] == 'prop': v.type = 'SINGLE_PROP'; t.id = rig; t.data_path = src[1]
        else:
            v.type = 'TRANSFORMS'; t.id = rig; t.bone_target = src[1]; t.transform_type = src[2]; t.transform_space = 'LOCAL_SPACE'
            if len(src) > 3: t.rotation_mode = src[3]
    assert len(expr) < 256, len(expr); d.expression = expr; return d
P = lambda n: ('prop', '["arm_ring_%s"]' % n); drivers = []
for s in ('.L', '.R'):
    L, off = info[s]; pb = lambda n: rig.pose.bones['arm_ring_' + n + s]; loc = lambda n, c: ('prop', 'pose.bones["arm_ring_%s%s"].location[%d]' % (n, s, c))
    c = pb('probe').constraints.new('COPY_LOCATION'); c.target = rig; c.subtarget = 'forearm' + s
    probe = lambda a: ('tr', 'arm_ring_probe' + s, 'LOC_' + a)
    ang = 'acos(max(-1,min(1,1+y/%.6f)))' % L
    drivers.append(drive(pb('vals'), 'location', 0, 'a+(b-a)*smoothstep(f,g,degrees(%s))' % ang, y=probe('Y'), a=P('t0'), b=P('t1'), f=P('from'), g=P('to')))
    # its own t is worked out again: a driver reading another value on its own bone is an update late
    drivers.append(drive(pb('vals'), 'location', 1, '1/max(cos((1-a-(b-a)*smoothstep(f,g,degrees(%s)))*%s),0.05)-1' % (ang, ang), y=probe('Y'), a=P('t0'), b=P('t1'), f=P('from'), g=P('to')))
    # half the roll from gap_to - 360 to gap_from, crossing to the other end's value between them (mirrored on the right)
    sg = 1 if s == '.L' else -1; v = '(%d*degrees(w) if %d*degrees(w)<g else %d*degrees(w)-360)' % (sg, sg, sg)
    drivers.append(drive(pb('vals'), 'location', 2, '%d*radians(r*(min(%s,a)+(g-360-a)*smoothstep(a,g,%s)))' % (sg, v, v),
                         w=('tr', 'upper_arm' + s, 'ROT_Y', 'SWING_TWIST_Y'), r=P('roll'), a=P('gap_from'), g=P('gap_to')))
    n = 'max(sqrt(x*x+z*z),0.000001)'
    drivers.append(drive(pb('dir'), 'location', 0, '(x*cos(w)-z*sin(w))/' + n, x=probe('X'), z=probe('Z'), w=loc('vals', 2)))
    drivers.append(drive(pb('dir'), 'location', 2, '(x*sin(w)+z*cos(w))/' + n, x=probe('X'), z=probe('Z'), w=loc('vals', 2)))
    c = pb('swing').constraints.new('DAMPED_TRACK'); c.target = rig; c.subtarget = 'forearm' + s; c.track_axis = 'TRACK_Y'
    drivers.append(drive(c, 'influence', -1, 't', t=loc('vals', 0)))
    pb('roll').rotation_mode = 'XYZ'; drivers.append(drive(pb('roll'), 'rotation_euler', 1, 'w', w=loc('vals', 2)))
    for q in Q4:
        ox, oz = off[q]; along = '(x*%.5f+z*%.5f)' % (ox, oz)
        for i, v in ((0, 'x'), (2, 'z')):
            drivers.append(drive(pb(q), 'location', i, '%s*%s*min(k,m if %s>0 else o)' % (v, along, along), x=loc('dir', 0), z=loc('dir', 2), k=loc('vals', 1), m=P('in'), o=P('out')))
bpy.context.view_layer.update()
print('HELD: %d drivers, %d not valid, %d not simple' % (len(drivers), sum(not d.is_valid for d in drivers), sum(not d.is_simple_expression for d in drivers)))
bpy.ops.wm.save_as_mainfile(filepath=bpy.path.abspath(out), copy=True)
