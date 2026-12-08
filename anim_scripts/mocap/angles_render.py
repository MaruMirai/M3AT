# Renders a clip from several angles at once, a tile an angle in one row, as a video: for comparing a fix before and after
# (2026-12-08 night). Run once per version, then stack the two (angles_stack.sh does both and the stacking).
#   blender -b Models/v2body.blend --python anim_scripts/mocap/angles_render.py -- <out.mp4> <what> [--fps F]
#       [--views name:yaw:pitch,...] [--size px] [--zoom z] [--at share] [--exec 'statements in walk'] [NAME=value ...]
# <what>:
#   strike:<clip>          the strike as walk.strike_at poses it, a picture a game tick (12 ticks wound up, 36 back).
#   baked:<clip>:<frames>  the strike baked at that many frames (walk.bake_loop) and played between them as the game's
#                          SkinnedFigure.Sample does (keys made linear), a picture a game tick.
#   take:<kind>            a tracker-take work stroke (walk.take_at), a picture a frame of the take, its tool in the
#                          right hand as the game carries it (walk.take_held).
# A box stands in for a strike's weapon (placed on the hand as render_strike.py places it); a take draws its own tool.
# Also writes <out>_slow.mp4 at a quarter of the speed.
import bpy, math, os, subprocess, sys, tempfile
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
out, what = args[0], args[1]
fps, size_px, zoom, aim_z = None, 320, 1.0, 0.65
views = [('front', 0, 8), ('front right', -45, 12), ('right', -90, 5), ('back right', -140, 15), ('back left', 140, 15)]
rest = args[2:]
while rest:
    a = rest.pop(0)
    if a == '--fps':
        fps = float(rest.pop(0))
    elif a == '--size':
        size_px = int(rest.pop(0))
    elif a == '--zoom':
        zoom = float(rest.pop(0))
    elif a == '--at':
        aim_z = float(rest.pop(0))   # the height looked at, a share of the figure's
    elif a == '--views':
        views = [(v.split(':')[0], float(v.split(':')[1]), float(v.split(':')[2])) for v in rest.pop(0).split(',')]
    elif a == '--exec':
        exec(rest.pop(0), vars(walk))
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
for o in body:
    o.color = (0.8, 0.65, 0.55, 1)
scene.render.resolution_x = size_px
scene.render.resolution_y = size_px
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
bpy.context.object.color = (0.35, 0.38, 0.35, 1)
cam_data = bpy.data.cameras.new('c')
cam_data.type = 'ORTHO'
cam = bpy.data.objects.new('c', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
height = max((rig.matrix_world @ walk.head[b]).z for b in walk.head)
size = walk.LEG / walk.MODEL_LEG
rest_hand = rig.matrix_world @ rig.data.bones['hand.R'].matrix_local

def hand_move():
    return (rig.matrix_world @ rig.pose.bones['hand.R'].matrix) @ rest_hand.inverted()

kind, place_tool = what.split(':')[0], None
if kind in ('strike', 'baked'):
    clip = what.split(':')[1]
    keys, guard, hold, side = walk.strike_names()[clip]
    WIND, RECOVER = 12, 36
    steps = [0.5 * k / WIND for k in range(WIND)] + [0.5 + 0.5 * k / RECOVER for k in range(RECOVER + 1)] + [1.0] * 10
    fps = fps or 60.0
    box = None
    if hold is not None:
        bpy.ops.mesh.primitive_cube_add(size=1)
        box = bpy.context.object
        box.color = (0.2, 0.2, 0.25, 1)
        w = walk.WEAPONS[hold]
        hn = 'hand.' + side
        fist = walk.head[hn] + (walk.tail[hn] - walk.head[hn]).normalized() * walk.HAND_GRIP * size
        grip = walk.held_grip(w, fist, Matrix.Identity(3))
        ra, rt = walk.blade_rest(hold) if walk.is_melee(hold) else walk.hold_rest(w)
        n = walk.weapon_length(hold) * size
        middle = grip + ra * n * w.get('behind', 0.0)

        def place_tool():
            K = hand_move()
            R = K.to_3x3().normalized()
            a, t = R @ ra, R @ rt
            M = Matrix((a, t, a.cross(t))).transposed()
            box.matrix_world = Matrix.Translation(K @ middle) @ M.to_4x4() @ Matrix.Diagonal((n, n * 0.1, n * 0.04, 1))
    if kind == 'baked':
        count = int(what.split(':')[2])
        act, _ = walk.bake_loop('%s~%d' % (clip, count), lambda t: walk.strike_at(t, clip), count)
        curves = act.fcurves if hasattr(act, 'fcurves') else [fc for l in act.layers for s in l.strips for b in s.channelbags for fc in b.fcurves]
        for fc in curves:
            for k in fc.keyframe_points:
                k.interpolation = 'LINEAR'

        def pose(ph):
            at = 1 + min(ph, 0.99999) * count
            scene.frame_set(int(at), subframe=at - int(at))
    else:
        def pose(ph):
            walk.HANDS_HELD = walk.hands_held(clip)
            walk.apply_pose(walk.strike_at(ph, clip)[0])
elif kind == 'take':
    tk = what.split(':')[1]
    n_ = walk.TOOL_CLIPS[tk]['frames']
    steps = [f / n_ for f in range(n_)]
    fps = fps or n_ / (walk.WORK[tk]['ticks'] / 60.0)
    held = walk.take_held(tk)
    vs, fs = [], []
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                        "M3AT: Maru's 3D Animated Toons", 'Models', walk.WORK[tk]['tool'] + '.obj')
    for line in open(path):
        q = line.split()
        if q and q[0] == 'v':
            x, y, z = map(float, q[1:4])
            vs.append((-x, z, y))
        elif q and q[0] == 'f':
            fs.append([int(i.split('/')[0]) - 1 for i in q[1:]])
    me = bpy.data.meshes.new('tool')
    me.from_pydata(vs, [], fs)
    tool = bpy.data.objects.new('tool', me)
    tool.color = (0.25, 0.3, 0.45, 1)
    scene.collection.objects.link(tool)

    def place_tool():
        tool.matrix_world = hand_move() @ held
    walk.ARM_SEEN.clear()

    def pose(t):
        walk.HANDS_HELD = walk.hands_held('work_' + tk)
        walk.apply_pose(walk.take_at(tk, t)[0], 1)   # (a frame given: arm angles taken on from the frame before, as baked)
else:
    raise SystemExit('unknown: ' + what)

tmp = tempfile.mkdtemp()
for f, s in enumerate(steps):
    pose(s)
    bpy.context.view_layer.update()
    if place_tool is not None:
        place_tool()
        bpy.context.view_layer.update()
    tiles = []
    for name, yaw, pitch in views:
        a, p = math.radians(yaw), math.radians(pitch)
        d = height * 3
        target = Vector((0, -0.2 * height, aim_z * height))
        cam_data.ortho_scale = height * 1.8 / zoom
        cam.location = target + Vector((math.sin(a) * math.cos(p) * d, -math.cos(a) * math.cos(p) * d, math.sin(p) * d))
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        tp = os.path.join(tmp, 'tile.png')
        scene.render.filepath = tp
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(tp)
        w_, h_ = im.size
        tiles.append(np.array(im.pixels[:], np.float32).reshape(h_, w_, 4))
        bpy.data.images.remove(im)
    sheet = np.concatenate(tiles, axis=1)
    img = bpy.data.images.new('f', sheet.shape[1], sheet.shape[0], alpha=True)
    img.pixels = sheet.ravel()
    img.filepath_raw = os.path.join(tmp, 'f_%03d.png' % f)
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)
    print('ANGLES frame %d/%d' % (f + 1, len(steps)))
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
for name, rate in ((out, fps), (out[:-4] + '_slow.mp4', fps / 4.0)):
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '%.3f' % rate, '-i', os.path.join(tmp, 'f_%03d.png'),
                    '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', '-pix_fmt', 'yuv420p', '-c:v', 'libx264', name], check=True)
print('ANGLES wrote', out, 'views:', ', '.join(v[0] for v in views))
