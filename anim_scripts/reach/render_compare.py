# Renders exported clips (anim.txt) through walk.limit_arms twice, with the shoulder map off and on (or any other walk
# setting: --set NAME=value applies to the "after" only), side by side, to see what a change to the limits does to the
# clips already made. One video: each clip in turn, before on the left and after on the right, from the front three
# quarters either side and the right side, its name and frame across the top.
#   blender -b Models/v2body.blend --python anim_scripts/reach/render_compare.py -- <out.mp4> <clip> [...]
#       [--set NAME=value ...] [--anim path] [--fps 12] [--frames a-b for every clip]; a clip as clip:a-b for its own
import bpy, math, os, subprocess, sys, tempfile
import numpy as np
from mathutils import Vector
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import walk, anim_pose, survey

args = sys.argv[sys.argv.index('--') + 1:]
out = args.pop(0)
sets, path, fps, span = [], survey.DEFAULT, 12, None
clips = []
while args:
    a = args.pop(0)
    if a == '--set':
        sets.append(args.pop(0))
    elif a == '--anim':
        path = args.pop(0)
    elif a == '--fps':
        fps = int(args.pop(0))
    elif a == '--frames':
        lo, hi = args.pop(0).split('-'); span = (int(lo), int(hi))
    else:
        clips.append(a)
if not sets:
    sets = ['SHOULDER_MAP=True']
src = anim_pose.Clips(path)
base = {k.split('=')[0]: getattr(walk, k.split('=')[0]) for k in sets}
base['SHOULDER_MAP'] = False if 'SHOULDER_MAP' in base else base.get('SHOULDER_MAP', walk.SHOULDER_MAP)
after = {k: eval(v, vars(walk)) for k, v in (s.split('=', 1) for s in sets)}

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

def render(views):
    col = []
    for yaw, up in views:
        a = math.radians(yaw); d = height * 3
        target = Vector((0, 0, 0.55 * height))
        cam_data.ortho_scale = height * 1.5
        cam.location = target + Vector((math.sin(a) * d, -math.cos(a) * d, height * up))
        cam.rotation_euler = (target - cam.location).to_track_quat('-Z', 'Y').to_euler()
        p = os.path.join(tmp, 't.png'); scene.render.filepath = p
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(p); w, h = im.size
        col.append(np.array(im.pixels[:], np.float32).reshape(h, w, 4)); bpy.data.images.remove(im)
    return np.concatenate(col[::-1], axis=0)

def pose(clip, f, settings):
    for k, v in settings.items():
        setattr(walk, k, v)
    walk.HANDS_HELD = walk.hands_held(clip)
    # The limits run here with the angles carried from frame to frame, as baking does; apply_pose then only sets the
    # pose (given a frame it keys it, and Blender then shows the action's keys, not the pose: both sides came out alike).
    X = dict(src.pose(clip, f))
    walk.limit_arms(X, walk.ARM_SEEN)
    walk.ARM_LIMITS = False
    walk.apply_pose(X)
    walk.ARM_LIMITS = True
    bpy.context.view_layer.update()

k = 0
labels = []
for spec in clips:
    clip, _, own = spec.partition(':')   # clip:a-b for that clip's frames a to b
    n = len(src.clips[clip])
    lo, hi = (int(v) for v in own.split('-')) if own else span if span else (0, n)
    frames = range(max(0, lo), min(n, hi))
    seen = {'before': {}, 'after': {}}
    for f in frames:
        row = []
        for settings, name in ((base, 'before'), (after, 'after')):
            walk.ARM_SEEN.clear(); walk.ARM_SEEN.update(seen[name])
            pose(clip, f, settings)
            seen[name] = dict(walk.ARM_SEEN)
            row.append(render(((-35, 0.25), (35, 0.25), (-90, 0.1))))
        sheet = np.concatenate([row[0], np.ones((row[0].shape[0], 12, 4), np.float32), row[1]], axis=1)
        img = bpy.data.images.new('f', sheet.shape[1], sheet.shape[0], alpha=True)
        img.pixels = sheet.ravel()
        img.filepath_raw = os.path.join(tmp, 'f_%04d.png' % k); img.file_format = 'PNG'; img.save()
        bpy.data.images.remove(img)
        labels.append('%s  frame %d/%d   (left: before, right: after)' % (clip, f, n))
        k += 1
    print('COMPARE', clip, len(frames))
with open(os.path.join(tmp, 'labels.txt'), 'w') as fh:
    for i, l in enumerate(labels):
        fh.write("%d %s\n" % (i, l))
# The labels: each frame's text drawn by ffmpeg (sendcmd would be fussy; one drawtext a frame through a concat list).
lst = os.path.join(tmp, 'list.txt')
font = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
for i, l in enumerate(labels):
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', os.path.join(tmp, 'f_%04d.png' % i), '-vf',
                    "drawtext=fontfile=%s:text='%s':x=8:y=8:fontsize=16:fontcolor=white:box=1:boxcolor=black@0.5" % (font, l.replace(':', ' ').replace("'", '')),
                    os.path.join(tmp, 'g_%04d.png' % i)], check=True)
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(fps), '-i', os.path.join(tmp, 'g_%04d.png'),
                '-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', '-pix_fmt', 'yuv420p', '-c:v', 'libx264', out], check=True)
print('COMPARE wrote', out)
