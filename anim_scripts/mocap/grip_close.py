# Close-ups of the hands on a melee weapon through a blow, as the game holds it (2026-12-08: the weapon looked to sit off
# the hands, toward the body, in blows): the pose as baked (walk.strike_at through apply_pose), a cylinder for the handle
# and a thin box for the blade placed by the clip's hold (walk.held_grip, walk.blade_rest), as render_strike.py's box.
#   blender -b Models/v2body.blend --python anim_scripts/mocap/grip_close.py -- <out.png> <clip> <t,t,...>
#       [--views yaw:pitch,...] [--exec 'statements in walk'] [NAME=value ...]
import bpy, math, os, sys, tempfile
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
out, clip, ats = args[0], args[1], [float(v) for v in args[2].split(',')]
views = [(-60, 15), (0, 10), (60, 20), (-140, 25)]
rest = args[3:]
while rest:
    a = rest.pop(0)
    if a == '--views':
        views = [tuple(float(x) for x in v.split(':')) for v in rest.pop(0).split(',')]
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
scene.render.resolution_x = scene.render.resolution_y = 360
size = walk.LEG / walk.MODEL_LEG
keys, guard, hold, side = walk.strike_names()[clip]
w = walk.WEAPONS[hold]
hn = 'hand.' + side
fist = walk.head[hn] + (walk.tail[hn] - walk.head[hn]).normalized() * walk.HAND_GRIP * size
grip = walk.held_grip(w, fist, Matrix.Identity(3))
ra, rt = walk.blade_rest(hold)
r = 0.014 * walk.LEG   # the handle's radius (the tools' handles are 0.026-0.031 leg lengths across)
bpy.ops.mesh.primitive_cylinder_add(radius=1, depth=1, vertices=16)
handle = bpy.context.object
handle.color = (0.25, 0.18, 0.12, 1)
bpy.ops.mesh.primitive_cube_add(size=1)
blade = bpy.context.object
blade.color = (0.55, 0.58, 0.62, 1)
rest_hand = rig.matrix_world @ rig.data.bones[hn].matrix_local
cam_data = bpy.data.cameras.new('c')
cam_data.type = 'ORTHO'
cam = bpy.data.objects.new('c', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
tmp = tempfile.mkdtemp()
rows = []
for t in ats:
    X = walk.strike_at(t, clip)[0]
    walk.HANDS_HELD = walk.hands_held(clip)
    walk.apply_pose(X)
    bpy.context.view_layer.update()
    K = (rig.matrix_world @ rig.pose.bones[hn].matrix) @ rest_hand.inverted()
    R = K.to_3x3().normalized()
    a, top = (R @ ra).normalized(), (R @ rt).normalized()
    g0 = K @ grip
    # (Slid along its line so the handle is at the fist, as the game's GripSlide puts the weapon's grip spot in it.)
    f = K @ fist
    g = g0 + a * (f - g0).dot(a)
    off = (f - g).length / walk.LEG
    # Each hand's handle point (walk.tool_fist, where a handle lies in the v2 fist) from the handle's line.
    gaps = []
    for s_ in ('R', 'L'):
        hb = 'hand.' + s_
        Kb = (rig.matrix_world @ rig.pose.bones[hb].matrix) @ (rig.matrix_world @ rig.data.bones[hb].matrix_local).inverted()
        pt, _ = walk.tool_fist(s_, 1 if s_ == 'L' else -1)
        q = Kb @ (walk.head[hb] + pt)
        gaps.append('%s %.4f' % (s_, ((q - g) - a * (q - g).dot(a)).length / walk.LEG))
    print('GRIP t %.2f: the fist %.4f leg lengths off the weapon\'s line; handle points off it: %s' % (t, off, ', '.join(gaps)))
    M = Matrix((a.cross(top), top, a)).transposed()   # z along the weapon
    lo, hi = -0.16 * walk.LEG, 0.06 * walk.LEG         # the handle from below the left fist to the guard
    handle.matrix_world = Matrix.Translation(g + a * (lo + hi) * 0.5) @ M.to_4x4() @ Matrix.Diagonal((r, r, hi - lo, 1))
    blade.matrix_world = Matrix.Translation(g + a * (hi + 0.35 * walk.LEG)) @ M.to_4x4() @ Matrix.Diagonal((0.012 * walk.LEG, 0.07 * walk.LEG, 0.7 * walk.LEG, 1))
    bpy.context.view_layer.update()
    target = g
    tiles = []
    for yaw, pitch in views:
        ya, p = math.radians(yaw), math.radians(pitch)
        d = 3.0
        cam_data.ortho_scale = 0.45 * walk.LEG
        cam.location = target + Vector((math.sin(ya) * math.cos(p) * d, -math.cos(ya) * math.cos(p) * d, math.sin(p) * d))
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        path = os.path.join(tmp, 'tile.png')
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(path)
        wd, ht = im.size
        tiles.append(np.array(im.pixels[:], np.float32).reshape(ht, wd, 4))
        bpy.data.images.remove(im)
    rows.append(np.concatenate(tiles, axis=1))
sheet = np.concatenate(rows[::-1], axis=0)
img = bpy.data.images.new('f', sheet.shape[1], sheet.shape[0], alpha=True)
img.pixels = sheet.ravel()
img.filepath_raw = os.path.abspath(out)
img.file_format = 'PNG'
img.save()
print('GRIP wrote', out)
