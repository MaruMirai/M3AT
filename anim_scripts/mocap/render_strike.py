# Renders strike clips (walk.strike_at) as the game times a blow, with a box standing in for the weapon, to judge a blow
# before exporting it.
#   blender -b Models/v2body.blend --python anim_scripts/mocap/render_strike.py -- <out.mp4> <clip> [<clip> ...]
#       [--keyed <clip>] [--down] [--phases a,b,...] [--timing wind,recover] [NAME=value ...]
# Each clip is one column (front three-quarter over side); --keyed <clip> adds that clip played from its keys
# (walk.strike_keyed_at with MOCAP_GUNS emptied), to compare with the take. The game winds a blow up over WindTicks (20)
# to the hit at phase 0.5 and takes it through and back over RecoverTicks (48), 60 ticks a second (WalkFigures.MeleeOf);
# the video is drawn at that pace, 60 frames a second, and a copy four times as slow beside it (<out>_slow.mp4).
# --phases: only those phases, laid side by side in one still (out ending .png): a quick look while posing.
# --down: a body lying on the ground in the next cell (a flat box), for the melee_down_ blows, the view widened to it.
import bpy, math, os, subprocess, sys, tempfile
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
out = args.pop(0)
cols = []
down = '--down' in args
if down:
    args.remove('--down')
still = None
if '--phases' in args:
    i = args.index('--phases')
    still = [float(v) for v in args[i + 1].split(',')]
    del args[i:i + 2]
timing = None
while args:
    a = args.pop(0)
    if a == '--timing':   # wind-up and recovery ticks, e.g. 12,36, in place of the game's
        timing = [int(v) for v in args.pop(0).split(',')]
    elif a == '--keyed':
        cols.append((args.pop(0), True))
    elif '=' in a:
        k, v = a.split('=', 1)
        setattr(walk, k, eval(v, vars(walk)))
    else:
        cols.append((a, False))
WIND, RECOVER = timing or (20, 48)   # (WalkFigures.WindTicks, RecoverTicks: 12, 36 until 2026-12-09)
phases = [0.5 * k / WIND for k in range(WIND)] + [0.5 + 0.5 * k / RECOVER for k in range(RECOVER + 1)]
phases += [1.0] * 12   # the guard held a moment before it loops
if still:
    phases = still

if walk.arm.animation_data:
    walk.arm.animation_data.action = None
body = walk.body_parts()
for o in body:
    if o.mode != 'OBJECT':
        with bpy.context.temp_override(active_object=o, object=o, selected_objects=[o]):
            bpy.ops.object.mode_set(mode='OBJECT')
for o in bpy.data.objects:
    if o.type == 'MESH':
        o.hide_render = o not in body
scene = bpy.context.scene
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.color_type = 'OBJECT'
scene.display.shading.show_shadows = False
for o in body:
    o.color = (0.8, 0.65, 0.55, 1)
scene.render.resolution_x = 320
scene.render.resolution_y = 380
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
bpy.context.object.color = (0.35, 0.38, 0.35, 1)
# The weapon: a box from the butt (behind the grip) to the muzzle, made unit and placed per frame.
bpy.ops.mesh.primitive_cube_add(size=1)
box = bpy.context.object
box.color = (0.2, 0.2, 0.25, 1)
# A marker for the target: a cell ahead, at head height.
cam_data = bpy.data.cameras.new('c')
cam_data.type = 'ORTHO'
cam = bpy.data.objects.new('c', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
height = max((walk.arm.matrix_world @ walk.head[b]).z for b in walk.head)
size = walk.LEG / walk.MODEL_LEG
if down:
    # A body on the ground a cell ahead (the figure faces -y; FIGURE_HEIGHT 1.25 cells), lying across the way.
    cell = height / 1.25
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -cell, 0.08 * cell))
    lying = bpy.context.object
    lying.scale = (0.85 * cell, 0.4 * cell, 0.16 * cell)
    lying.color = (0.55, 0.3, 0.3, 1)

def place_weapon(X, clip):
    keys, guard, hold, side = walk.strike_names()[clip]
    if hold is None:
        box.hide_render = True
        return
    box.hide_render = False
    w = walk.WEAPONS[hold]
    hn = 'hand.' + side
    R = X[hn].to_3x3().normalized()
    fist = X[hn] @ walk.head[hn] + R @ (walk.tail[hn] - walk.head[hn]).normalized() * walk.HAND_GRIP * size
    grip = walk.held_grip(w, fist, R)
    ra, rt = walk.hold_rest(w)
    if walk.is_melee(hold):
        ra, rt = walk.blade_rest(hold)
    a, t = R @ ra, R @ rt
    n = walk.weapon_length(hold) * size
    behind = w.get('behind', 0.0)
    middle = grip + a * n * behind   # (the sprite's middle, as preview.place_slab: a hold's 'at' brings it to the hand)
    M = Matrix((a, t, a.cross(t))).transposed()
    box.matrix_world = Matrix.Translation(middle) @ M.to_4x4() @ Matrix.Diagonal((n, n * 0.12, n * 0.05, 1))

tmp = tempfile.mkdtemp()
frames = []
for f, p in enumerate(phases):
    tiles = []
    for c, (clip, keyed) in enumerate(cols):
        if keyed:
            saved = dict(walk.MOCAP_GUNS)
            walk.MOCAP_GUNS.clear()
            X = walk.strike_keyed_at(p, clip)[0]
            walk.MOCAP_GUNS.update(saved)
        else:
            X = walk.strike_at(p, clip)[0]
        walk.apply_pose(X)
        place_weapon(X, clip)
        bpy.context.view_layer.update()
        col = []
        for view, yaw in (('front', -40), ('side', -90)):
            a = math.radians(yaw)
            d = height * 3
            target = Vector((0, -(0.45 if down else 0.25) * height, 0.5 * height))
            cam_data.ortho_scale = height * (1.8 if down else 1.5)
            cam.location = target + Vector((math.sin(a) * d, -math.cos(a) * d, height * 0.4))
            cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
            path = os.path.join(tmp, 'tile.png')
            scene.render.filepath = path
            bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(path)
            w, h = im.size
            col.append(np.array(im.pixels[:], np.float32).reshape(h, w, 4))
            bpy.data.images.remove(im)
        tiles.append(np.concatenate(col[::-1], axis=0))   # bottom up: the side view below
    sheet = np.concatenate(tiles, axis=1)
    img = bpy.data.images.new('f', sheet.shape[1], sheet.shape[0], alpha=True)
    img.pixels = sheet.ravel()
    img.filepath_raw = os.path.join(tmp, 'f_%03d.png' % f)
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)
    print('STRIKE frame %d/%d' % (f + 1, len(phases)))
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
if still:
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', os.path.join(tmp, 'f_%03d.png'), '-vf',
                    'tile=%dx1' % len(phases), '-frames:v', '1', out], check=True)
    print('STRIKE wrote', out)
    sys.exit(0)
for name, rate in ((out, 60), (out[:-4] + '_slow.mp4', 15)):
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(rate), '-i', os.path.join(tmp, 'f_%03d.png'),
                    '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', '-pix_fmt', 'yuv420p', '-c:v', 'libx264', name], check=True)
print('STRIKE wrote', out)
