# Renders a shield draw (walk.shield_draw_at) on the bare chibi with the shield itself, placed as the game places it
# (SkinnedFigure.ShieldPlace: on the back until the grab, then onto the hand as the clip holds it there, held_grip, over
# SHIELD_SLIDE, turning in the hand to the guard's grip, held_at, over the rest), to judge a draw before exporting it.
#   blender -b Models/v2body.blend --python anim_scripts/mocap/render_shield.py -- <out.mp4|out.png> [<shield> ...]
#       [--phases a,b,...] [NAME=value ...]
# <shield>: a garment in Models/garments (CE_BallisticShield, the default, or CE_MeleeShield), one column each: behind
# the left shoulder, the left side and the front. --phases: only those (shares of the draw, the game's shieldOut), side by
# side in one still (out ending .png). NAME=value: walk.py numbers changed for the render (evaluated in walk's names).
# The push past packs and clothes on the back (ShieldPush) is left out.
import bpy, math, os, subprocess, sys, tempfile
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

STANDOFF = {'CE_MeleeShield': 1.25, 'CE_BallisticShield': 1.75}   # as export_frames.py's
args = sys.argv[sys.argv.index('--') + 1:]
out = args.pop(0)
still = None
if '--phases' in args:
    i = args.index('--phases')
    still = [float(v) for v in args[i + 1].split(',')]
    del args[i:i + 2]
names = []
for a in args:
    if '=' in a:
        k, v = a.split('=', 1)
        setattr(walk, k, eval(v, vars(walk)))
    else:
        names.append(a)
names = names or ['CE_BallisticShield']
if 'SHIELD_TAKE_NAME' in ' '.join(args) and walk.SHIELD_TAKE:
    tm = walk.DRAW_TAKE_TIMES[walk.SHIELD_TAKE_NAME]   # (as walk.py sets them from the take)
    walk.SHIELD_GRAB = (tm['grab'] - tm['start']) / (tm['end'] - tm['start'])
N = walk.SHIELD_DRAW_FRAMES
phases = still or [f / N for f in range(N + 1)] + [1.0] * 6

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
W = walk.arm.matrix_world
garments = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'Models', 'garments')

def held_at(pts, standoff):
    """export_frames.shield_held_at's matrix (armature space): rest on the back to rest in the guard's grip."""
    c = pts.mean(0)
    w, v = np.linalg.eigh(np.cov((pts - c).T))
    n = Vector(v[:, 0]).normalized()
    if n.y < 0:
        n = -n
    y = -n
    z = (Vector((0, 0, 1)) - n * n.z).normalized()
    x = y.cross(z)
    R = Matrix((x, y, z)).transposed()
    q = (pts - c) @ np.array(R)
    lo, hi = q.min(0), q.max(0)
    mid, half = (lo + hi) / 2, (hi - lo) / 2
    near = (abs(q[:, 0] - mid[0]) < 0.25 * half[0]) & (abs(q[:, 2] - mid[2]) < 0.25 * half[2])
    back = q[near, 1].max() if near.any() else hi[1]
    grip = Vector(c) + R @ Vector((mid[0], back + standoff, mid[2]))
    return walk.shield_rest()[0] @ (Matrix.Translation(grip) @ R.to_4x4()).inverted()

def between(a, b, u):
    """HipGear.Between: place lerped, turn slerped."""
    if u <= 0:
        return a
    if u >= 1:
        return b
    la, ra, sa = a.decompose()
    lb, rb, sb = b.decompose()
    return Matrix.LocRotScale(la.lerp(lb, u), ra.slerp(rb, u), sa.lerp(sb, u))

def ss(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0))) if e1 != e0 else float(x >= e1)
    return t * t * (3 - 2 * t)

shields = []
for name in names:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(garments, name + '.glb'))
    objs = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    for o in [o for o in bpy.data.objects if o not in before and o.type != 'MESH']:
        o.hide_render = True
    dg = bpy.context.evaluated_depsgraph_get()
    pts = np.array([tuple(W.inverted() @ (o.matrix_world @ v.co)) for o in objs for v in o.data.vertices])
    for o in objs:
        for m in list(o.modifiers):
            o.modifiers.remove(m)
        o.parent = None
        o.color = (0.25, 0.25, 0.3, 1)
    rim = walk.shield_rim([tuple(p) for p in pts])
    grip = walk.shield_grip_rest(rim)
    held = held_at(pts, STANDOFF.get(name, 1.5))
    middle = Vector(pts.mean(0))
    shields.append((name, objs, [o.matrix_world.copy() for o in objs], rim, grip, held, middle))
    print('SHIELD %s: edge at (%.2f, %.2f, %.2f)' % ((name,) + tuple(rim)))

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
cam_data = bpy.data.cameras.new('c')
cam_data.type = 'ORTHO'
cam = bpy.data.objects.new('c', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
height = max((W @ walk.head[b]).z for b in walk.head)
pack = walk.GEAR['pack']['bone']

tmp = tempfile.mkdtemp()
for f, s in enumerate(phases):
    tiles = []
    for name, objs, rests, rim, grip, held, middle in shields:
        for other in shields:
            for o in other[1]:
                o.hide_render = other[0] != name
        X = walk.shield_draw_at(s * (N - 1) / N, rim)[0]
        walk.apply_pose(X)
        for _ in range(3):
            walk.arm.update_tag()
            bpy.context.view_layer.update()
        P = {b: walk.arm.pose.bones[b].matrix @ walk.arm.data.bones[b].matrix_local.inverted() for b in (pack, 'hand.L')}
        back = P[pack]
        if s <= walk.SHIELD_GRAB:
            M = back
        else:
            c, uc = Matrix.Translation(middle), Matrix.Translation(-middle)
            turned = ss(walk.SHIELD_GRAB, 1.0, s)
            on = P['hand.L'] @ between(grip @ c, held @ c, turned)
            taken = ss(walk.SHIELD_GRAB, walk.SHIELD_GRAB + walk.SHIELD_SLIDE, s)
            M = between(back @ c, on, taken) @ uc
        for o, r in zip(objs, rests):
            o.matrix_world = W @ M @ W.inverted() @ r
        col = []
        for view, yaw, up in (('back', -145, 0.4), ('side', 90, 0.2), ('front', 25, 0.3)):
            a = math.radians(yaw)
            d = height * 3
            target = Vector((0, 0, 0.55 * height))
            cam_data.ortho_scale = height * 1.3
            cam.location = target + Vector((math.sin(a) * d, -math.cos(a) * d, height * up))
            cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
            path = os.path.join(tmp, 'tile.png')
            scene.render.filepath = path
            bpy.ops.render.render(write_still=True)
            im = bpy.data.images.load(path)
            w, h = im.size
            col.append(np.array(im.pixels[:], np.float32).reshape(h, w, 4))
            bpy.data.images.remove(im)
        tiles.append(np.concatenate(col[::-1], axis=0))
    sheet = np.concatenate(tiles, axis=1)
    img = bpy.data.images.new('f', sheet.shape[1], sheet.shape[0], alpha=True)
    img.pixels = sheet.ravel()
    img.filepath_raw = os.path.join(tmp, 'f_%03d.png' % f)
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)
os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
if still:
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', os.path.join(tmp, 'f_%03d.png'), '-vf',
                    'tile=%dx1' % len(phases), '-frames:v', '1', out], check=True)
else:
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '12', '-i', os.path.join(tmp, 'f_%03d.png'),
                    '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', '-pix_fmt', 'yuv420p', '-c:v', 'libx264', out], check=True)
print('SHIELD wrote', out)
