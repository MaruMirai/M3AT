# Poses the rig from an exported anim.txt (any clip, any frame, as the game plays it) and renders it from in front, the
# side and above, one column a pose.
#   blender -b Models/v2body.blend --python anim_scripts/reach/render_anim.py -- <out.png> <clip>:<frame> [...]
#       [--anim path/to/anim.txt] [--limit]
# anim.txt's space is x right, y up, z forward (Blender's -x, z, -y): a turn q there is P q P^T in Blender's.
import bpy, math, os, subprocess, sys, tempfile
import numpy as np
from mathutils import Matrix, Vector, Quaternion
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import walk
import survey

args = sys.argv[sys.argv.index('--') + 1:]
out = args.pop(0)
path = survey.DEFAULT
if '--anim' in args:
    i = args.index('--anim'); path = args[i + 1]; del args[i:i + 2]
import anim_pose
source = anim_pose.Clips(path)
pose_of = source.pose

# As exported (the limits were applied before), or with --limit through walk's limits again (the shoulder map's swing).
again = '--limit' in args
if again:
    args.remove('--limit')
walk.ARM_LIMITS = again
walk.SHOULDER_MAP = again
walk.COLLAR_CAP = False
if walk.arm.animation_data:
    walk.arm.animation_data.action = None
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
scene.render.resolution_x = 300
scene.render.resolution_y = 340
cam_data = bpy.data.cameras.new('c'); cam_data.type = 'ORTHO'
cam = bpy.data.objects.new('c', cam_data); scene.collection.objects.link(cam); scene.camera = cam
W = walk.arm.matrix_world
height = max((W @ walk.head[b]).z for b in walk.head)
tmp = tempfile.mkdtemp()
tiles = []
for spec in args:
    clip, f = spec.rsplit(':', 1)
    walk.HANDS_HELD = walk.hands_held(clip)
    walk.apply_pose(pose_of(clip, int(f)))
    bpy.context.view_layer.update()
    col = []
    for yaw, up in ((0, 0.2), (-90, 0.1), (0, 5.0)):
        a = math.radians(yaw); d = height * 3
        target = Vector((0, 0, 0.6 * height))
        cam_data.ortho_scale = height * 1.3
        cam.location = target + Vector((math.sin(a) * d, -math.cos(a) * d, height * up))
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        p = os.path.join(tmp, 't.png'); scene.render.filepath = p
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(p); w, h = im.size
        col.append(np.array(im.pixels[:], np.float32).reshape(h, w, 4)); bpy.data.images.remove(im)
    tiles.append(np.concatenate(col[::-1], axis=0))
sheet = np.concatenate(tiles, axis=1)
img = bpy.data.images.new('f', sheet.shape[1], sheet.shape[0], alpha=True)
img.pixels = sheet.ravel(); img.filepath_raw = out; img.file_format = 'PNG'; img.save()
print('ANIM wrote', out)
