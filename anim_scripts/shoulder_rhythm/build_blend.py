"""Builds the shared shoulder raise (blade.py) into a copy of a v2 body as a rig you can pose, from
shoulder_lift/build_blend.py (which says what arm_aim, collar_fwd, collar_up, the ref bones and lift_vals are).
  blender -b <body.blend> --python build_blend.py -- <out.blend> <demo_poses.npz> <A|B> [arm_ring_out arm_ring_t1]
New, a side each: blade.X, a deforming helper on the collar bone's end taking part of `shoulder`'s weight near the arm's
joint; blade_fwd.X, blade_up.X and blade_turn.X work out its turn. Version B parents upper_arm to the blade, so its
joint moves with it. Then (B) blade_ref.X, gap_vals.X, blade_down.X and blade_aim.X swing the blade towards the arm by
whatever the true angle between them is past the limit. raise_vals.X, share_vals.X and excess_vals.X hold the steps of
the rule, one each, so no driver reads its own bone. Rig properties: shoulder_lift (0 to 1) and lift_*. Don't export from it."""
import bpy, sys, os, numpy as np
from mathutils import Vector, Matrix
a = sys.argv[sys.argv.index('--') + 1:]; out = os.path.abspath(a[0]); VERSION = a[2]; assert VERSION in 'AB'; RING_OUT, RING_T1 = (float(x) for x in (a[3:5] or ('-0.6', '0.7'))); assert out != os.path.abspath(bpy.data.filepath)
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
P = dict(UP_GAIN=0.4, UP_FROM=60.0, UP_SOFT=10.0, UP_MOST=90.0, COLLAR_SHARE=0.4,
         LIMIT=90.0, LIMIT_SOFT=30.0, LAST_LIMIT=110.0, LAST_SOFT=8.0,
         BLADE_FWD=0.5, BLADE_FWD_FROM=10.0, BLADE_FWD_SOFT=40.0, FWD_GAIN=0.35, FWD_FROM=20.0, FWD_SOFT=40.0, FWD_MOST=15.0,
         BACK_GAIN=0.25, BACK_FROM=30.0, BACK_SOFT=40.0, BACK_MOST=12.0)   # as blade.Q and lift.P (check_blend.py compares the poses)
PIVOT, FULL, NONE, BASE = (-0.25, 0.0, 0.45), 0.9, 2.1, 6.0   # as blade.py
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
    for k, nm in enumerate(('reach_vals', 'raise_vals', 'share_vals', 'excess_vals', 'gap_vals')): new(nm + '.' + s, Vector((6 * sg, 4 + k, 0)), Vector((6 * sg, 4 + k, 0.5)), None)
    Lr0 = (ua.tail - ua.head).length
    sh.parent = cu; sh.use_connect = False
    pv = ua.head + Vector((PIVOT[0] * sg, PIVOT[1], PIVOT[2])); along = sh.tail - sh.head
    bf = new('blade_fwd.' + s, ua.head, ua.head + kf * 0.8, chest); bu = new('blade_up.' + s, ua.head, ua.head + ku * 0.8, bf)
    bt = new('blade_turn.' + s, ua.head, ua.head + along * 0.4, bu, sh.roll)
    if VERSION == 'B':
        dn = Vector((np.sin(np.radians(BASE)) * sg, 0, -np.cos(np.radians(BASE))))
        new('blade_ref.' + s, ua.head + dn * Lr0, ua.head + dn * (Lr0 + 0.2), bt)
        bd = new('blade_down.' + s, ua.head, ua.head + dn * 0.6, bt)
        new('blade_aim.' + s, ua.head, ua.head + along * 0.4, bd, sh.roll)
    bl = new('blade.' + s, pv, pv + along * 0.4, sh, sh.roll); bl.use_deform = True
    ua.use_connect = False
    if VERSION == 'B':
        # with the arm, whatever hangs at its joint and reads the arm against its parent (shoulder_ring/build_hold.py's
        # arm_ring bones): the blade rests turned as the shoulder bone, so they read the same on it
        for e in [x for x in eb if x.parent == sh and x.name.startswith('arm_ring_')]: e.parent = bl
        ua.parent = bl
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
    fc = pb.driver_add(path, idx) if idx >= 0 else pb.driver_add(path); d = fc.driver; d.type = 'SCRIPTED'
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
    # the reach forward or across (blade.REACH), degrees, on a bone of its own: on lift_vals, which it reads, it made a
    # dependency cycle
    d = driver(rig.pose.bones['reach_vals.' + s], 'location', 0, 'degrees(asin(max(min(0.5*sin(radians(a))-0.8660254*sin(radians(k)),1),-1)))', {}, {'a': vp + '[1]', 'k': vp + '[2]'})
    assert d.is_simple_expression, d.expression
    for n in ('blade_fwd.', 'blade_up.'): rig.pose.bones[n + s].rotation_mode = 'XYZ'
    val = lambda n, k=0: 'pose.bones["%s.%s"].location[%d]' % (n, s, k)
    def put(n, expr, extra, dist={}):
        d = driver(rig.pose.bones[n + '.' + s], 'location', 0, expr, dist, extra); assert d.is_simple_expression, d.expression
    put('raise_vals', 'e+2*max(a,0)*smoothstep(0.5,0.95,-cos(radians(e)))', {'e': vp + '[0]', 'a': vp + '[1]'})
    put('share_vals', 'g*' + ramp('r', 'f', 'w'), {'g': props['UP_GAIN'], 'r': val('raise_vals'), 'f': props['UP_FROM'], 'w': props['UP_SOFT']})
    # x: the joint's angle less where the easing starts
    x = '(r-%.4f-c*h-l+w/2)' % BASE
    put('excess_vals', '(pow(max({x},0),2)-pow(max({x}-w,0),2))/(2*w)'.format(x=x),
        {'r': val('raise_vals'), 'h': val('share_vals'), 'l': props['LIMIT'], 'w': props['LIMIT_SOFT'], 'c': props['COLLAR_SHARE']})
    tot = 'min(h+x,um)'; up = {'on': '["shoulder_lift"]', 'h': val('share_vals'), 'x': val('excess_vals'), 'um': props['UP_MOST']}
    fw = {'on': '["shoulder_lift"]', 'fg': props['FWD_GAIN'], 'ff': props['FWD_FROM'], 'fs': props['FWD_SOFT'], 'fm': props['FWD_MOST'],
          'bg': props['BACK_GAIN'], 'bf': props['BACK_FROM'], 'bs': props['BACK_SOFT'], 'bm': props['BACK_MOST'], 'a': vp + '[1]', 'k': vp + '[2]'}
    cf = 'radians(on*(min(fg*%s,fm)*(1-smoothstep(-20,20,k))-min(bg*%s,bm)))' % (ramp('a', 'ff', 'fs'), ramp('k', 'bf', 'bs'))
    for bone, expr, v in (('collar_up.', 'radians(on*min(cs*h+x,%s))' % tot, dict(up, cs=props['COLLAR_SHARE'])),
                          ('blade_up.', 'radians(on*%s)' % tot, up), ('collar_fwd.', cf, fw),
                          # the blade's own part on top of the collar bone's turn (read from its driven channel)
                          ('blade_fwd.', 'c+radians(on*g*%s)' % ramp('r', 'f', 'w'),
                           {'on': '["shoulder_lift"]', 'c': 'pose.bones["collar_fwd.%s"].rotation_euler[1]' % s, 'g': props['BLADE_FWD'],
                            'f': props['BLADE_FWD_FROM'], 'w': props['BLADE_FWD_SOFT'], 'r': 'pose.bones["reach_vals.%s"].location[0]' % s})):
        d = driver(rig.pose.bones[bone + s], 'rotation_euler', 1, expr, {}, v); assert d.is_simple_expression, d.expression
    c = rig.pose.bones['blade_turn.' + s].constraints.new('COPY_ROTATION'); c.name = 'The collar bone as posed by hand'
    c.target = rig; c.subtarget = 'shoulder.' + s; c.owner_space = c.target_space = 'LOCAL'
    if VERSION == 'B':
        put('gap_vals', 'degrees(acos(max(min(1-dd*dd/%.5f,1),-1)))' % (2 * L[s] * L[s]), {}, {'dd': ('arm_tip.' + s, 'blade_ref.' + s)})
        c = rig.pose.bones['blade_down.' + s].constraints.new('DAMPED_TRACK'); c.name = 'Hard limit'
        c.target = rig; c.subtarget = 'arm_tip.' + s; c.track_axis = 'TRACK_Y'
        d = driver(c, 'influence', -1, 'on*(pow(max(p-l+w/2,0),2)-pow(max(p-l-w/2,0),2))/(2*w*max(p,1))', {},
                   {'on': '["shoulder_lift"]', 'p': val('gap_vals'), 'l': props['LAST_LIMIT'], 'w': props['LAST_SOFT']}); assert d.is_simple_expression, d.expression
    c = rig.pose.bones['blade.' + s].constraints.new('COPY_ROTATION'); c.name = 'Blade (shoulder rhythm)'
    c.target = rig; c.subtarget = ('blade_aim.' if VERSION == 'B' else 'blade_turn.') + s; c.owner_space = c.target_space = 'WORLD'
    c = rig.pose.bones['upper_arm.' + s].constraints.new('COPY_ROTATION'); c.name = 'Aim (shoulder lift)'
    c.target = rig; c.subtarget = 'arm_aim.' + s; c.owner_space = c.target_space = 'WORLD'; c.mix_mode = 'REPLACE'
    rig.pose.bones['arm_aim.' + s].rotation_mode = 'QUATERNION'
# show the aim bones with the arm's FK bones, the rest hidden
for s in 'LR':
    for n in ('collar_fwd.', 'collar_up.', 'arm_tip.', 'ref_down.', 'ref_out.', 'ref_fwd.', 'lift_vals.', 'reach_vals.', 'blade_fwd.', 'blade_up.', 'blade_turn.', 'raise_vals.', 'share_vals.', 'excess_vals.', 'gap_vals.', 'blade_ref.', 'blade_down.', 'blade_aim.'):
        if n + s in arm.bones: arm.bones[n + s].hide = True
    ab = arm.bones['arm_aim.' + s]; ab.color.palette = 'THEME09'
    for coll in arm.bones['upper_arm.' + s].collections: coll.assign(ab)
# The holding ring's outer side (shoulder_ring/build_hold.py: pushed out by min(k, out), which is what widens the
# shoulder): pushed by out * min(k, 1) instead, so it may be pulled in (out below 0) and it is nothing at rest.
if 'arm_ring_out' in rig:
    n = 0
    for fc in rig.animation_data.drivers:
        e = fc.driver.expression
        if 'arm_ring_' in fc.data_path and 'min(k,m if ' in e:
            t = e[e.index('min(k,m if ') + 11:e.index('>0 else o)')]; fc.driver.expression = e[:e.index('min(k,m if ')] + '(min(k,m) if %s>0 else o*min(k,1))' % t; n += 1
            assert fc.driver.is_simple_expression and len(fc.driver.expression) < 256, fc.driver.expression
    rig.id_properties_ui('arm_ring_out').update(min=-2.0, max=3.0, soft_min=-1.0, soft_max=1.0); rig['arm_ring_out'] = RING_OUT; rig['arm_ring_t1'] = RING_T1
    print('RING outer push, drivers changed:', n)
# the blade's skin: part of shoulder's weight near the arm's joint (blade.split)
body = bpy.data.objects['Body']
for s in 'LR':
    g, old = body.vertex_groups.new(name='blade.' + s), body.vertex_groups['shoulder.' + s]; J = rig.matrix_world @ arm.bones['upper_arm.' + s].head_local
    for v in body.data.vertices:
        w = next((e.weight for e in v.groups if e.group == old.index), 0.0); t = min(max((NONE - (body.matrix_world @ v.co - J).length) / (NONE - FULL), 0), 1); t = t * t * (3 - 2 * t)
        if w * t > 0:
            g.add([v.index], w * t, 'REPLACE')
            if t < 1: old.add([v.index], w * (1 - t), 'REPLACE')
            else: old.remove([v.index])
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
    act.name = 'shoulder_rhythm_demo'
    sc.frame_start, sc.frame_end = 10, 10 * len(D['R']); sc.frame_set(10)
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('BUILT', out)
