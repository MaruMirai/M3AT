# Renders a strike clip as the game plays it, a picture a game tick, once for each baked frame count given, side by side:
# each baked as export_frames.py bakes it (walk.bake_loop) and played between its frames as SkinnedFigure.Sample blends
# them (the keys made linear, each bone's turn on its parent blended straight between the two frames either side). A box
# stands in for the weapon (placed on the hand as render_strike.py places it) and a trail follows its tip over the last
# ticks, so a jump in its speed or a corner in its path shows. (2026-12-08 night, for the two-handed jiggle.)
#   blender -b Models/v2body.blend --python anim_scripts/mocap/strike_ticks_render.py -- <out.mp4> <clip> 24,72
#       [--close] [NAME=value ...]
# Writes <out>.mp4 at 60 frames a second (the game's ticks) and <out>_slow.mp4 at 10.
import bpy, math, os, subprocess, sys, tempfile
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
out, clip, counts = args[0], args[1], [int(v) for v in args[2].split(',')]
for a in args[3:]:
    if '=' in a:
        k, v = a.split('=', 1)
        setattr(walk, k, eval(v, vars(walk)))
WIND, RECOVER = 12, 36
ticks = [0.5 * k / WIND for k in range(WIND)] + [0.5 + 0.5 * k / RECOVER for k in range(RECOVER + 1)] + [1.0] * 8
TRAIL = 10
size = walk.LEG / walk.MODEL_LEG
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
for o in body:
    o.color = (0.8, 0.65, 0.55, 1)
scene.render.resolution_x = 420
scene.render.resolution_y = 420
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
bpy.context.object.color = (0.35, 0.38, 0.35, 1)
bpy.ops.mesh.primitive_cube_add(size=1)
box = bpy.context.object
box.color = (0.2, 0.2, 0.25, 1)
curve = bpy.data.curves.new('trail', 'CURVE')
curve.dimensions = '3D'
curve.bevel_depth = 0.018
spline = curve.splines.new('POLY')
spline.points.add(TRAIL - 1)
trail = bpy.data.objects.new('trail', curve)
trail.color = (0.95, 0.45, 0.1, 1)
scene.collection.objects.link(trail)
cam_data = bpy.data.cameras.new('c')
cam_data.type = 'ORTHO'
cam = bpy.data.objects.new('c', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
height = max((rig.matrix_world @ walk.head[b]).z for b in walk.head)

keys, guard, hold, side = walk.strike_names()[clip]
w = walk.WEAPONS[hold]
hn = 'hand.' + side
fist = walk.head[hn] + (walk.tail[hn] - walk.head[hn]).normalized() * walk.HAND_GRIP * size
grip = walk.held_grip(w, fist, Matrix.Identity(3))
ra, rt = walk.blade_rest(hold) if walk.is_melee(hold) else walk.hold_rest(w)
n = walk.weapon_length(hold) * size
middle = grip + ra * n * w.get('behind', 0.0)
rest_hand = rig.matrix_world @ rig.data.bones[hn].matrix_local

actions = {}
for count in counts:
    act, _ = walk.bake_loop('%s~%d' % (clip, count), lambda t: walk.strike_at(t, clip), count)
    for fc in (act.fcurves if hasattr(act, 'fcurves') else [fc for l in act.layers for s in l.strips for b in s.channelbags for fc in b.fcurves]):
        for k in fc.keyframe_points:
            k.interpolation = 'LINEAR'
    actions[count] = act

def place(tip_hist):
    bpy.context.view_layer.update()
    K = (rig.matrix_world @ rig.pose.bones[hn].matrix) @ rest_hand.inverted()
    R = K.to_3x3().normalized()
    a, t = R @ ra, R @ rt
    M = Matrix((a, t, a.cross(t))).transposed()
    box.matrix_world = Matrix.Translation(K @ middle) @ M.to_4x4() @ Matrix.Diagonal((n, n * 0.1, n * 0.04, 1))
    tip_hist.append(K @ (middle + ra * n * 0.5))
    pts = (tip_hist[-TRAIL:] + [tip_hist[-1]] * TRAIL)[:TRAIL] if len(tip_hist) < TRAIL else tip_hist[-TRAIL:]
    for p, q in zip(spline.points, pts):
        p.co = (q.x, q.y, q.z, 1.0)

tmp = tempfile.mkdtemp()
hist = {c: [] for c in counts}
for f, ph in enumerate(ticks):
    cols = []
    for count in counts:
        rig.animation_data.action = actions[count]
        at = 1 + min(ph, 0.99999) * count
        scene.frame_set(int(at), subframe=at - int(at))
        place(hist[count])
        tiles = []
        for yaw in (-90, -35):
            a = math.radians(yaw)
            d = height * 3
            target = Vector((0, -0.55 * height, 0.5 * height))
            cam_data.ortho_scale = height * 1.8
            cam.location = target + Vector((math.sin(a) * d, -math.cos(a) * d, height * 0.3))
            cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
            path = os.path.join(tmp, 'tile.png')
            scene.render.filepath = path
            bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(path)
            wd, ht = im.size
            tiles.append(np.array(im.pixels[:], np.float32).reshape(ht, wd, 4))
            bpy.data.images.remove(im)
        cols.append(np.concatenate(tiles[::-1], axis=0))
    sheet = np.concatenate(cols, axis=1)
    img = bpy.data.images.new('f', sheet.shape[1], sheet.shape[0], alpha=True)
    img.pixels = sheet.ravel()
    img.filepath_raw = os.path.join(tmp, 'f_%03d.png' % f)
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)
    print('TICKS frame %d/%d' % (f + 1, len(ticks)))
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
label = '  |  '.join('%d baked frames' % c for c in counts)
for name, rate in ((out, 60), (out[:-4] + '_slow.mp4', 10)):
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(rate), '-i', os.path.join(tmp, 'f_%03d.png'),
                    '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', '-pix_fmt', 'yuv420p', '-c:v', 'libx264', name], check=True)
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', os.path.join(tmp, 'f_%03d.png'), '-vf',
                'select=between(n\\,12\\,23),tile=12x1', '-frames:v', '1', out[:-4] + '_strip.png'], check=True)
print('TICKS wrote', out, '(columns: %s)' % label)
