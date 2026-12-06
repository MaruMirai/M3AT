# Run after preview.py in Blender: the drafted assault rifle at its type's size and x1.4; where both fists sit on the slab.
import bpy, sys
g = bpy.app.driver_namespace['maru_gait_unregister'].__globals__
walk, Vector = g['walk'], g['Vector']
p = bpy.context.window_manager.maru_gait
kind = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else 'Gun_AssaultRifle'
p.clip = 'drafted:' + kind
p.weapon = True
def measure(tag):
    g['repose']()
    bpy.context.view_layer.update()
    me = bpy.data.objects[g['SLAB']].data
    mw = bpy.data.objects[g['SLAB']].matrix_world
    c = [mw @ v.co for v in me.vertices][:4]
    o, xv, yv = c[0], c[1] - c[0], c[3] - c[0]
    w = walk.WEAPONS[kind]
    out = []
    for side in (w['hand'], 'L' if w['hand'] == 'R' else 'R'):
        f = g['hand_fist'](side) + (g['weapon_shift'](w['hand']) if side == w['hand'] else Vector())
        rel = f - o
        out.append('%s (%.3f, %.3f)' % (side, rel.dot(xv) / xv.length_squared, rel.dot(yv) / yv.length_squared))
    print('MEASURE', tag, 'ratio %.3f' % g['size_ratio'](kind), ' '.join(out), 'error', g['state'].get('error'))
t = g['walk'].weapon_type(kind)
was = getattr(p, 'ts_' + t)
measure('as posed')
setattr(p, 'ts_' + t, was * 1.4)
measure('x1.4')
setattr(p, 'ts_' + t, was * 0.7)
measure('x0.7')
setattr(p, 'ts_' + t, was)
# reach check: arm length against shoulder-to-target at x1.4
orig = g['bend_to']
def spy(side, wrist):
    pose = walk.arm.pose.bones
    up, fo, ha = pose['upper_arm.' + side], pose['forearm.' + side], pose['hand.' + side]
    target = walk.arm.matrix_world.inverted() @ wrist
    print('REACH', side, 'arm %.4f' % ((fo.head - up.head).length + (ha.head - fo.head).length), 'needs %.4f' % (target - up.head).length)
    orig(side, wrist)
    print('REACHED off by %.4f' % (walk.arm.matrix_world @ pose['hand.' + side].head - wrist).length)
g['bend_to'] = spy
setattr(p, 'ts_' + t, was * 1.4)
measure('x1.4 again')
setattr(p, 'ts_' + t, was)
