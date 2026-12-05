"""Adds blade.py's forward fix (2026-12-02) to a built shoulder-rhythm rig (build_blend.py's, version B; v2body.blend has
one): the collar bone as posed (by hand, or by a clip's action) is taken off the lift, as the game would, so the two
don't stack, and the forward turn can start sooner.
  blender -b <in.blend> --python forward_fix.py -- <out.blend> [now|sooner]
New rig properties: lift_own (1: take the posed collar bone off, as blade.py's own=True and the game; 0: add on top, as
the rig did before), lift_reach_gain / _from / _soft (the collar bone's forward turn by the reach, blade.SOONER),
lift_blade_fwd_most. New bones a side (hidden, storage, off to the side): own_vals (the posed collar bone's own up and
forward, read from its quaternion, so no driver reads a bone that hangs from what it drives), tot_vals (the up total),
fwd_vals (collar forward, blade forward, back asked), scale_vals (the share of the up and forward totals left once the
posed collar bone's own turn is taken off). The drivers of collar_up, blade_up, collar_fwd and blade_fwd are rewritten."""
import bpy, sys, os, numpy as np
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; out = os.path.abspath(a[0]); preset = (a[1:] or ['sooner'])[0]; assert out != os.path.abspath(bpy.data.filepath)
HERE = os.path.dirname(os.path.abspath(__file__))
NOW = dict(reach_gain=0.0, reach_from=10.0, reach_soft=30.0, blade_fwd_from=10.0, blade_fwd_soft=40.0, blade_fwd_most=90.0)
SOONER = dict(NOW, reach_gain=0.25, blade_fwd_from=5.0, blade_fwd_soft=30.0, blade_fwd_most=25.0)   # as blade.SOONER
rig = bpy.data.objects['metarig']; arm = rig.data
assert 'blade_aim.L' in arm.bones and 'own_vals.L' not in arm.bones, 'needs a version B rig without this fix'
assert abs(rig.matrix_world.to_scale().x - 1) < 1e-6
bpy.context.view_layer.objects.active = rig
for o in bpy.context.view_layer.objects: o.select_set(o == rig)
mirror = arm.use_mirror_x; arm.use_mirror_x = False
bpy.ops.object.mode_set(mode='EDIT'); eb = arm.edit_bones
for s in 'LR':
    sg = 1 if s == 'L' else -1
    for k, nm in enumerate(('own_vals', 'tot_vals', 'fwd_vals', 'scale_vals')):
        e = eb.new(nm + '.' + s); e.head, e.tail = Vector((6 * sg, 10 + k, 0)), Vector((6 * sg, 10 + k, 0.5)); e.use_deform = False
bpy.ops.object.mode_set(mode='POSE'); arm.use_mirror_x = mirror
rig['lift_own'] = 1.0
for k, v in (NOW if preset == 'now' else SOONER).items(): rig['lift_' + k] = v
pr = lambda k: '["lift_%s"]' % k
def driver(pb, path, idx, expr, extra):
    fc = pb.driver_add(path, idx); d = fc.driver; d.type = 'SCRIPTED'
    for v in list(d.variables): d.variables.remove(v)
    for name, prop in extra.items():
        v = d.variables.new(); v.name = name; v.type = 'SINGLE_PROP'; v.targets[0].id = rig; v.targets[0].data_path = prop
    assert len(expr) < 256, (len(expr), expr); d.expression = expr
    for m in list(fc.modifiers): fc.modifiers.remove(m)
    assert d.is_simple_expression, expr
def ramp(v, f, w): return '(pow(max({v}-{f},0),2)-pow(max({v}-{f}-{w},0),2))/(2*{w})'.format(v=v, f=f, w=w)
for s in 'LR':
    sg = 1 if s == 'L' else -1; pb = lambda n: rig.pose.bones[n + '.' + s]; val = lambda n, k=0: 'pose.bones["%s.%s"].location[%d]' % (n, s, k)
    assert pb('shoulder').rotation_mode == 'QUATERNION'
    # The posed collar bone's direction in the chest's rest frame: c = M q (0, 1, 0), M its rest turn (its parents'
    # driven turns are what this feeds, so they are left out, as blade.py measures the clip's own turn). Out (mirrored on
    # the right), forward (-y) and up.
    M = np.array(arm.bones['shoulder.' + s].matrix_local.to_3x3()); c0 = M[:, 1]
    q = {'w': 'pose.bones["shoulder.%s"].rotation_quaternion[0]' % s, 'x': 'pose.bones["shoulder.%s"].rotation_quaternion[1]' % s,
         'y': 'pose.bones["shoulder.%s"].rotation_quaternion[2]' % s, 'z': 'pose.bones["shoulder.%s"].rotation_quaternion[3]' % s, 'o': pr('own')}
    col = ('2*(x*y-w*z)', '(1-2*(x*x+z*z))', '2*(y*z+w*x)')
    comp = lambda row, k: '(' + '+'.join('%.6f*%s' % (k * row[j], col[j]) for j in range(3)) + ')'
    cout, cfw, cup = comp(M[0], sg), comp(M[1], -1), comp(M[2], 1)
    up0 = np.degrees(np.arcsin(c0[2])); fw0 = np.degrees(np.arctan2(-c0[1], sg * c0[0]))
    driver(pb('own_vals'), 'location', 0, 'o*(degrees(asin(max(min(%s,1),-1)))-%.5f)' % (cup, up0), q)
    driver(pb('own_vals'), 'location', 1, 'o*(degrees(atan2(%s,%s))-%.5f)' % (cfw, cout, fw0), q)
    driver(pb('tot_vals'), 'location', 0, 'min(h+x,um)', {'h': val('share_vals'), 'x': val('excess_vals'), 'um': pr('up_most')})
    lv = 'pose.bones["lift_vals.%s"].location' % s
    driver(pb('fwd_vals'), 'location', 0, 'min(max(fg*%s,rg*%s),fm)*(1-smoothstep(-20,20,k))' % (ramp('a', 'ff', 'fs'), ramp('r', 'rf', 'rs')),
           {'fg': pr('fwd_gain'), 'ff': pr('fwd_from'), 'fs': pr('fwd_soft'), 'fm': pr('fwd_most'), 'rg': pr('reach_gain'), 'rf': pr('reach_from'),
            'rs': pr('reach_soft'), 'a': lv + '[1]', 'k': lv + '[2]', 'r': val('reach_vals')})
    driver(pb('fwd_vals'), 'location', 1, 'min(g*%s,m)' % ramp('r', 'f', 'w'),
           {'g': pr('blade_fwd'), 'f': pr('blade_fwd_from'), 'w': pr('blade_fwd_soft'), 'm': pr('blade_fwd_most'), 'r': val('reach_vals')})
    driver(pb('fwd_vals'), 'location', 2, 'min(bg*%s,bm)' % ramp('k', 'bf', 'bs'), {'bg': pr('back_gain'), 'bf': pr('back_from'), 'bs': pr('back_soft'), 'bm': pr('back_most'), 'k': lv + '[2]'})
    driver(pb('scale_vals'), 'location', 0, 'max(0,t-max(u,0))/max(t,0.000001)', {'t': val('tot_vals'), 'u': val('own_vals')})
    driver(pb('scale_vals'), 'location', 1, 'max(0,c+b-max(f,0))/max(c+b,0.000001)', {'c': val('fwd_vals'), 'b': val('fwd_vals', 1), 'f': val('own_vals', 1)})
    on = {'on': '["shoulder_lift"]'}
    driver(pb('collar_up'), 'rotation_euler', 1, 'radians(on*min(cs*h+x,t)*su)', dict(on, cs=pr('collar_share'), h=val('share_vals'), x=val('excess_vals'), t=val('tot_vals'), su=val('scale_vals')))
    driver(pb('blade_up'), 'rotation_euler', 1, 'radians(on*t*su)', dict(on, t=val('tot_vals'), su=val('scale_vals')))
    driver(pb('collar_fwd'), 'rotation_euler', 1, 'radians(on*(c*sf-max(0,k-max(-f,0))))', dict(on, c=val('fwd_vals'), k=val('fwd_vals', 2), sf=val('scale_vals', 1), f=val('own_vals', 1)))
    driver(pb('blade_fwd'), 'rotation_euler', 1, 'c+radians(on*b*sf)', dict(on, c='pose.bones["collar_fwd.%s"].rotation_euler[1]' % s, b=val('fwd_vals', 1), sf=val('scale_vals', 1)))
    for n in ('own_vals', 'tot_vals', 'fwd_vals', 'scale_vals'): arm.bones[n + '.' + s].hide = True
bpy.ops.object.mode_set(mode='OBJECT')
bpy.ops.wm.save_as_mainfile(filepath=out, copy=True); print('BUILT', out, preset)
