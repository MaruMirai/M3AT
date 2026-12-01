"""Builds the live shoulder lift into a copy of the v2 body (lift.py's rule as bones and drivers you can pose), and keys
demo_poses.npz on its timeline, a marker each 10 frames.
  blender -b Models/v2body.blend --python build_blend.py -- <out.blend> [demo_poses.npz]

What it adds, a side each (all non-deforming; the body's weights and shape keys are untouched):
  arm_aim.X     the arm's aim: pose this in place of upper_arm (same rest, parented to the chest). upper_arm copies its
                turn in the world (a Copy Rotation constraint), so the arm points where you put it whatever the shoulder does.
  collar_fwd.X, collar_up.X   two driven turns put in between the chest and the shoulder bone (shoulder.X is reparented
                to collar_up.X): forward/back about the chest's vertical, then up about the line across the collar bone.
                At 0 they change nothing, and shoulder.X can still be posed by hand on top.
  arm_tip.X, ref_down.X, ref_out.X, ref_fwd.X   points the drivers measure the aim by (distances, so no scripts run);
  lift_vals.X   holds the elevation, how far across and how far behind in its location (a driver's expression is limited to 255).
The rig object carries the settings: shoulder_lift (1 on, 0 off, between scales it) and the curve's numbers (lift.py)."""
import bpy, sys, os, numpy as np
from mathutils import Vector, Matrix
a = sys.argv[sys.argv.index('--') + 1:]; out = os.path.abspath(a[0]); assert out != os.path.abspath(bpy.data.filepath)
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
P = dict(UP_GAIN=1.0, UP_FROM=100.0, UP_SOFT=40.0, UP_MOST=60.0, FWD_GAIN=0.35, FWD_FROM=20.0, FWD_SOFT=40.0, FWD_MOST=15.0,
         BACK_GAIN=0.25, BACK_FROM=30.0, BACK_SOFT=40.0, BACK_MOST=12.0)   # as lift.P (check_blend.py compares the poses)
rig = bpy.data.objects['metarig']; arm = rig.data
bpy.context.view_layer.objects.active = rig
for o in bpy.context.view_layer.objects: o.select_set(o == rig)
mirror = arm.use_mirror_x; arm.use_mirror_x = False   # else making the .R bones rewrites the .L ones
bpy.ops.object.mode_set(mode='EDIT'); eb = arm.edit_bones
L = {}
for s in 'LR':
    sg = 1 if s == 'L' else -1
    sh, ua = eb['shoulder.' + s], eb['upper_arm.' + s]; chest = eb['spine.003']
    c0 = (sh.tail - sh.head).normalized(); h = Vector((c0.x, c0.y, 0)).normalized()
    ku = h.cross(Vector((0, 0, 1))); kf = Vector((0, 0, -1.0 * sg))
    def new(name, head, tail, parent, roll=0.0):
        e = eb.new(name); e.head, e.tail, e.roll = head, tail, roll; e.parent = parent; e.use_deform = False; e.use_connect = False; return e
    cf = new('collar_fwd.' + s, sh.head, sh.head + kf * 0.8, chest)
    cu = new('collar_up.' + s, sh.head, sh.head + ku * 0.8, cf)
    sh.parent = cu
    aim = new('arm_aim.' + s, ua.head, ua.tail, chest, ua.roll)
    Lr = (ua.tail - ua.head).length; L[s] = Lr
    new('arm_tip.' + s, ua.tail, ua.tail + (ua.tail - ua.head).normalized() * 0.3, aim)
    for nm, d in (('ref_down', (0, 0, -1)), ('ref_out', (sg, 0, 0)), ('ref_fwd', (0, -1, 0))):
        p = ua.head + Vector(d) * Lr; new(nm + '.' + s, p, p + Vector((0, 0, 0.2)), chest)
    new('lift_vals.' + s, Vector((6 * sg, 3, 0)), Vector((6 * sg, 3, 0.5)), None)   # storage, off to the side, never moved by hand
bpy.ops.object.mode_set(mode='POSE'); arm.use_mirror_x = mirror
rig['shoulder_lift'] = 1.0
for k, v in P.items(): rig['lift_' + k.lower()] = v
props = {k: '["lift_%s"]' % k.lower() for k in P}
def driver(pb, path, idx, expr, dist, extra):
    fc = pb.driver_add(path, idx); d = fc.driver; d.type = 'SCRIPTED'
    for v in list(d.variables): d.variables.remove(v)
    for name, (b1, b2) in dist.items():
        v = d.variables.new(); v.name = name; v.type = 'LOC_DIFF'
        for t, bn in zip(v.targets, (b1, b2)): t.id = rig; t.bone_target = bn; t.transform_space = 'WORLD_SPACE'
    for name, prop in extra.items():
        v = d.variables.new(); v.name = name; v.type = 'SINGLE_PROP'; v.targets[0].id = rig; v.targets[0].data_path = prop
    assert len(expr) < 256, (len(expr), expr)
    d.expression = expr
    for m in list(fc.modifiers): fc.modifiers.remove(m)
    return d
def ramp(v, f, w):
    """lift.ramp(v - f, w) as an expression."""
    return '(max({v}-{f},0)*max({v}-{f},0)-max({v}-{f}-{w},0)*max({v}-{f}-{w},0))/(2*{w})'.format(v=v, f=f, w=w)
for s in 'LR':
    # The aim measured once into lift_vals.X's location (x elevation, y how far across, z how far behind, degrees), as a driver's expression is limited to 255 characters; the collar turns read it from there.
    k = 2 * L[s] * L[s]
    cos = lambda v: '(1-%s*%s/%.5f)' % (v, v, k)
    dist = {'dd': ('arm_tip.' + s, 'ref_down.' + s), 'do': ('arm_tip.' + s, 'ref_out.' + s), 'df': ('arm_tip.' + s, 'ref_fwd.' + s)}
    vals = rig.pose.bones['lift_vals.' + s]
    for i, (expr, n) in enumerate((('degrees(acos(max(min(%s,1),-1)))' % cos('dd'), 'dd'),
                                   ('degrees(asin(max(min(-%s,1),-1)))' % cos('do'), 'do'),
                                   ('degrees(asin(max(min(-%s,1),-1)))' % cos('df'), 'df'))):
        d = driver(vals, 'location', i, expr, {n: dist[n]}, {}); assert d.is_simple_expression, d.expression
    vp = 'pose.bones["lift_vals.%s"].location' % s
    for n in ('collar_fwd.', 'collar_up.'): rig.pose.bones[n + s].rotation_mode = 'XYZ'
    d = driver(rig.pose.bones['collar_up.' + s], 'rotation_euler', 1, 'radians(on*min(ug*%s,um))' % ramp('e', 'uf', 'us'),
               {}, {'on': '["shoulder_lift"]', 'ug': props['UP_GAIN'], 'uf': props['UP_FROM'], 'us': props['UP_SOFT'], 'um': props['UP_MOST'], 'e': vp + '[0]'})
    assert d.is_simple_expression, d.expression
    d = driver(rig.pose.bones['collar_fwd.' + s], 'rotation_euler', 1,
               'radians(on*(min(fg*%s,fm)*(1-smoothstep(-20,20,k))-min(bg*%s,bm)))' % (ramp('a', 'ff', 'fs'), ramp('k', 'bf', 'bs')), {},
               {'on': '["shoulder_lift"]', 'fg': props['FWD_GAIN'], 'ff': props['FWD_FROM'], 'fs': props['FWD_SOFT'], 'fm': props['FWD_MOST'],
                'bg': props['BACK_GAIN'], 'bf': props['BACK_FROM'], 'bs': props['BACK_SOFT'], 'bm': props['BACK_MOST'], 'a': vp + '[1]', 'k': vp + '[2]'})
    assert d.is_simple_expression, d.expression
    c = rig.pose.bones['upper_arm.' + s].constraints.new('COPY_ROTATION'); c.name = 'Aim (shoulder lift)'
    c.target = rig; c.subtarget = 'arm_aim.' + s; c.owner_space = c.target_space = 'WORLD'; c.mix_mode = 'REPLACE'
    rig.pose.bones['arm_aim.' + s].rotation_mode = 'QUATERNION'
# show the aim bones with the arm's FK bones, the rest hidden
for s in 'LR':
    for n in ('collar_fwd.', 'collar_up.', 'arm_tip.', 'ref_down.', 'ref_out.', 'ref_fwd.', 'lift_vals.'): arm.bones[n + s].hide = True
    ab = arm.bones['arm_aim.' + s]; ab.color.palette = 'THEME09'
    for coll in arm.bones['upper_arm.' + s].collections: coll.assign(ab)
# the demo poses
if len(a) > 1:
    D = np.load(a[1]); gb = list(D['bones']); sc = bpy.context.scene
    order = sorted(arm.bones, key=lambda b: len(b.parent_recursive))
    for k, R in enumerate(D['R']):
        K = {}; fr = 10 * (k + 1)
        for b in order:
            pk = K.get(b.parent.name, Matrix.Identity(4)) if b.parent else Matrix.Identity(4); pb = rig.pose.bones[b.name]
            src_name = 'upper_arm' + b.name[7:] if b.name.startswith('arm_aim.') else b.name
            if src_name in gb:
                hh = b.head_local
                K[b.name] = Matrix.Translation(pk @ hh) @ Matrix(R[gb.index(src_name)].tolist()).to_4x4() @ Matrix.Translation(-hh)
                pb.rotation_mode = 'QUATERNION'
                pb.matrix_basis = b.matrix_local.inverted() @ pk.inverted() @ K[b.name] @ b.matrix_local
                pb.keyframe_insert('rotation_quaternion', frame=fr)
            else: K[b.name] = pk
        sc.timeline_markers.new(str(D['names'][k]), frame=fr)
    act = rig.animation_data.action; curves = []
    for layer in getattr(act, 'layers', []):
        for strip in layer.strips:
            for bag in strip.channelbags: curves += list(bag.fcurves)
    for c in curves or act.fcurves:
        for kp in c.keyframe_points: kp.interpolation = 'CONSTANT'
    act.name = 'shoulder_lift_demo'
    sc.frame_start, sc.frame_end = 10, 10 * len(D['R']); sc.frame_set(10)
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('BUILT', out)
