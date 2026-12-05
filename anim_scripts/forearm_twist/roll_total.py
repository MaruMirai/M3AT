"""Blender: the arm's roll helpers read the hand's whole roll, not its roll wrapped into a window (2026-12-04, a prototype).
   blender -b Models/v2body.blend --python anim_scripts/forearm_twist/roll_total.py -- <out.blend> [--up-most DEG]
   (never over its input)
Or in an open Blender (the pose preview too): open this file in the Text Editor and Run Script. It changes the open file,
with the cap GUI_UP_MOST, and leaves saving it to you; run again, it changes nothing more.

arm_share's x (the roll the shoulder, elbow and forearm rings share out, build_arm.py) came from fore_probe alone: the hand's
roll about the forearm's line, which can't tell +190 from -170 degrees, so it was taken within a window (-200 .. +148,
crossing back over 148 .. 160). The clips' hands use nearly the whole circle (2026-12-04: the left hand often at -150 .. -180,
the right at +140 .. +170), so a hand turning through the window's edge spun the rings 135-175 degrees in one frame
(work_pickaxe, work_axe, read, the weapon draws), and frames inside the crossing wrung the forearm.

The clips already say which way round: walk.arm_to puts FOREARM_TWIST (half) of the hand's twist into the forearm bone, which
no skin is weighted to, and export_frames' clip pass (clip_pass.roll) keeps that continuous through each clip. So the whole
roll is fore_probe's taken on the turn nearest twice the forearm's own twist against the upper arm:
    W = w + 360 * floor((2a - w) / 360 + 1/2)
clamped to +-ROLL_MOST. A clip whose forearm carries none of it (a hand in line) gets w as it is, within half a turn of 0.

--up-most DEG: the upper arm's share of that roll (arm_share y: 0.5 straight, 0.2 bent; arm_roll, fore_free and so the
elbow's ring, arm_mid) held within +-DEG, a rig property roll_up_most, the forearm's rings (fore_roll, then wrist_half)
taking the rest. Read whole, a hand turned 160 gave the upper arm 32-80 degrees, which turns the elbow's crease off its bend
(Maru, 2026-12-04: the elbow looked less natural than with the old window, which often wrapped that share to near 0); a real
arm turns a hand with the elbow bent mostly in the forearm."""
import bpy, sys, os
GUI_UP_MOST = 30.0   # the cap used when run inside an open Blender (Maru's pick, 2026-12-04)
if '--' in sys.argv:
    out = os.path.abspath(sys.argv[sys.argv.index('--') + 1])
    assert out != os.path.abspath(bpy.data.filepath), 'never over the file it opened'
else:
    out = None
ROLL_MOST = 330.0
args = sys.argv[sys.argv.index('--') + 1:] if out else []
UP_MOST = (float(args[args.index('--up-most') + 1]) if '--up-most' in args else None) if out else GUI_UP_MOST
SHARE_OF_FOREARM = 2.0   # 1 / walk.FOREARM_TWIST
rig = bpy.data.objects['metarig']
for s, sg in (('L', 1), ('R', -1)):
    fc = next(f for f in rig.animation_data.drivers if f.data_path == 'pose.bones["arm_share.%s"].location' % s and f.array_index == 0)
    d = fc.driver
    if 'floor(' in d.expression:
        print('ROLL already read whole', s); continue
    print('ROLL before', s, d.expression)
    a = d.variables.get('a') or d.variables.new()
    a.name = 'a'; a.type = 'TRANSFORMS'; t = a.targets[0]
    t.id = rig; t.bone_target = 'forearm.' + s; t.transform_type = 'ROT_Y'; t.transform_space = 'LOCAL_SPACE'; t.rotation_mode = 'SWING_TWIST_Y'
    w = '%d*degrees(w)' % sg
    d.expression = '%d*radians(clamp(%s+360*floor((%g*%d*degrees(a)-(%s))/360+0.5),%g,%g))' % (sg, w, SHARE_OF_FOREARM, sg, w, -ROLL_MOST, ROLL_MOST)
    assert len(d.expression) < 256
    print('ROLL after ', s, d.expression)
if UP_MOST is not None:
    rig['roll_up_most'] = UP_MOST
    capped = 'clamp(r*q,-radians(c),radians(c))'
    for s in ('L', 'R'):
        for bone in ('arm_roll', 'fore_free', 'fore_roll', 'arm_mid'):
            fc = next(f for f in rig.animation_data.drivers if f.data_path == 'pose.bones["%s.%s"].rotation_euler' % (bone, s) and f.array_index == 1)
            d = fc.driver
            if 'clamp(r*q' in d.expression:
                print('ROLL cap already on', bone + '.' + s); continue
            e = d.expression.replace('r*(1-q)', '(r-%s)' % capped) if 'r*(1-q)' in d.expression else d.expression.replace('r*q', capped)
            assert e != d.expression and 'clamp' not in d.expression, (bone, d.expression)
            c = d.variables.new(); c.name = 'c'; c.type = 'SINGLE_PROP'; c.targets[0].id = rig; c.targets[0].data_path = '["roll_up_most"]'
            d.expression = e
            print('ROLL cap', bone + '.' + s, e)
if out:
    bpy.ops.wm.save_as_mainfile(filepath=out, copy=True)
    print('ROLL saved', out)
else:
    for o in bpy.context.view_layer.objects: o.update_tag()
    print('ROLL applied to the open file; save it to keep it')
