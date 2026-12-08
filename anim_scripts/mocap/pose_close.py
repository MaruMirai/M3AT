# Close-up renders of a clip's poses on the body, for judging skin at a joint (2026-12-08 night: the punch's shoulder, the
# chop's axe against the shoulder). Each pose is set as the game plays it (walk.apply_pose, arm limits included) and drawn
# from a few angles round a bone, framed on it; one row a pose, written as one PNG.
#   blender -b Models/v2body.blend --python anim_scripts/mocap/pose_close.py -- <out.png> <what> <at,at,...> [--bone B]
#       [--scale S] [--views yaw:pitch,...] [--exec 'statements in walk'] [NAME=value ...]
# <what>: a strike clip (strike_at at each phase), or 'take:<kind>' (a tracker-take work stroke, walk.take_at, its tool
# drawn in the right hand as the game carries it: walk.take_held).
import bpy, math, os, subprocess, sys, tempfile
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
out, what, ats = args[0], args[1], [float(v) for v in args[2].split(',')]
bone, scale, views = 'upper_arm.R', 0.55, [(-40, 15), (0, 10), (-110, 25), (160, 25)]
offset = (0.0, 0.0, 0.0)
rest = args[3:]
while rest:
    a = rest.pop(0)
    if a == '--bone':
        bone = rest.pop(0)
    elif a == '--scale':
        scale = float(rest.pop(0))
    elif a == '--views':
        views = [tuple(float(x) for x in v.split(':')) for v in rest.pop(0).split(',')]
    elif a == '--offset':
        offset = tuple(float(x) for x in rest.pop(0).split(','))   # leg lengths from the bone's head (world axes)
    elif a == '--exec':
        exec(rest.pop(0), vars(walk))   # statements run in walk's namespace (e.g. to change a key of a dict)
    elif '=' in a:
        k, v = a.split('=', 1)
        setattr(walk, k, eval(v, vars(walk)))
rig = walk.arm
if rig.animation_data:
    rig.animation_data.action = None
body = walk.body_parts()
for o in bpy.data.objects:
    if o.type == 'MESH':
        o.hide_render = o not in body
scene = bpy.context.scene
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.color_type = 'OBJECT'
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = 'BOTH'
for o in body:
    o.color = (0.8, 0.65, 0.55, 1)
scene.render.resolution_x = 360
scene.render.resolution_y = 360
cam_data = bpy.data.cameras.new('c')
cam_data.type = 'ORTHO'
cam = bpy.data.objects.new('c', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
height = max((rig.matrix_world @ walk.head[b]).z for b in walk.head)

tool_obj, held = None, None
if what.startswith('take:'):
    kind = what[5:]
    held = walk.take_held(kind)
    vs, fs = [], []
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "M3AT: Maru's 3D Animated Toons", 'Models', walk.WORK[kind]['tool'] + '.obj')
    for line in open(path):
        q = line.split()
        if q and q[0] == 'v':
            x, y, z = map(float, q[1:4])
            vs.append((-x, z, y))
        elif q and q[0] == 'f':
            fs.append([int(i.split('/')[0]) - 1 for i in q[1:]])
    me = bpy.data.meshes.new('tool')
    me.from_pydata(vs, [], fs)
    tool_obj = bpy.data.objects.new('tool', me)
    tool_obj.color = (0.25, 0.3, 0.45, 1)
    scene.collection.objects.link(tool_obj)

def pose(t):
    if what.startswith('take:'):
        return walk.take_at(what[5:], t)[0]
    return walk.strike_at(t, what)[0]

tmp = tempfile.mkdtemp()
rows = []
for t in ats:
    X = pose(t)
    walk.HANDS_HELD = walk.hands_held(what if not what.startswith('take:') else 'work_' + what[5:])
    walk.apply_pose(X)
    bpy.context.view_layer.update()
    if tool_obj is not None:
        K = (rig.matrix_world @ rig.pose.bones['hand.R'].matrix) @ (rig.matrix_world @ rig.data.bones['hand.R'].matrix_local).inverted()
        tool_obj.matrix_world = K @ held
        bpy.context.view_layer.update()
    pb = rig.pose.bones[bone]
    target = rig.matrix_world @ pb.head + Vector(offset) * walk.LEG
    tiles = []
    for yaw, pitch in views:
        a, p = math.radians(yaw), math.radians(pitch)
        d = height * 3
        cam_data.ortho_scale = height * scale
        cam.location = target + Vector((math.sin(a) * math.cos(p) * d, -math.cos(a) * math.cos(p) * d, math.sin(p) * d))
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        path = os.path.join(tmp, 'tile.png')
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(path)
        w, h = im.size
        tiles.append(np.array(im.pixels[:], np.float32).reshape(h, w, 4))
        bpy.data.images.remove(im)
    rows.append(np.concatenate(tiles, axis=1))
sheet = np.concatenate(rows[::-1], axis=0)
img = bpy.data.images.new('f', sheet.shape[1], sheet.shape[0], alpha=True)
img.pixels = sheet.ravel()
img.filepath_raw = os.path.abspath(out)
img.file_format = 'PNG'
img.save()
print('CLOSE wrote', out)
