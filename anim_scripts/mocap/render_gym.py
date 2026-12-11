# Renders a procedural gym clip (gym_procedural.CLIPS) on the chibi with its Rimbody props, as videos to judge before
# anything goes into walk.py or the game (2026-12-08 night). Workbench, front three-quarter and side side by side.
#   blender -b Models/v2body.blend --python anim_scripts/mocap/render_gym.py -- <clip> <out.mp4>
#       [--close <bone>] [--slow k] [--stills n] [--shape key] [--size px] [--loops n] [--xray] [--set NAME=value,...]
# --close: the cameras close on that bone's average place. --slow k: also writes <out>_slow.mp4 at 1/k speed.
# --stills n: n frames spread over the loop (or --range a:b of it) as one contact sheet <out>.png instead of a video. --set: gym_procedural
# (or walk, as walk.NAME) numbers changed for the render. --no-fixed / --no-moving: hide the fixed or the moving props.
import bpy, math, os, sys, subprocess, shutil, tempfile
from mathutils import Vector, Matrix
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import walk
import gym_procedural as G

args = sys.argv[sys.argv.index('--') + 1:]
name, out = args[0], os.path.abspath(args[1])


def opt(key, default=None):
    return args[args.index(key) + 1] if key in args else default


for pair in (opt('--set') or '').split(','):
    if '=' in pair:
        k, v = pair.split('=')
        mod = walk if k.startswith('walk.') else G
        k = k.split('.')[-1]
        old = getattr(mod, k)
        setattr(mod, k, type(old)(float(v)) if not isinstance(old, (tuple, list)) else tuple(float(x) for x in v.split(':')))

at, seconds, setup, fixed = G.CLIPS[name]
if setup:
    setup()
fps = 30
frames = max(2, int(round(seconds * fps)))
loops = int(opt('--loops', '2'))
CELL = G.CELL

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


def material(nm, rgb):
    m = bpy.data.materials.get(nm) or bpy.data.materials.new(nm)
    m.diffuse_color = (rgb[0], rgb[1], rgb[2], 1)
    return m


skin = material('_skin', (0.85, 0.68, 0.56))
shape = opt('--shape')
for o in body:
    if shape and o.data.shape_keys and shape in o.data.shape_keys.key_blocks:
        for k in o.data.shape_keys.key_blocks:
            k.value = 0.0
        o.data.shape_keys.key_blocks[shape].value = 1.0
    if not o.data.materials:
        o.data.materials.append(skin)
    for i in range(len(o.data.materials)):
        o.data.materials[i] = skin

scene = bpy.context.scene
scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.color_type = 'MATERIAL'
scene.display.shading.show_shadows = True
scene.display.shading.show_cavity = True
px = int(opt('--size', '480'))
scene.render.resolution_x = px
scene.render.resolution_y = px
if '--xray' in args:
    scene.display.shading.show_xray = True
    scene.display.shading.xray_alpha = 0.45

bpy.ops.mesh.primitive_plane_add(size=CELL * 10, location=(0, 0, 0))
bpy.context.object.data.materials.append(material('_floor', (0.35, 0.36, 0.33)))

COLOURS = {'stuff': (0.55, 0.56, 0.6), 'stuff_dark': (0.16, 0.16, 0.18), 'stuff_shift': (0.5, 0.52, 0.45),
           'halters': (0.7, 0.66, 0.62), 'green': (0.2, 0.7, 0.3), 'red': (0.8, 0.2, 0.2)}
_meshes = {}


def obj_mesh(path, parts=None):
    """An OBJ (game units, +y up) as a Blender mesh in cells, Blender axes. parts: keep only these connected pieces
    (indices by size, largest first), for one weight out of a pair."""
    key = (path, tuple(parts) if parts else None)
    if key in _meshes:
        return _meshes[key]
    verts, faces, mats, cur = [], [], [], None
    for line in open(path):
        t = line.split()
        if not t:
            continue
        if t[0] == 'v':
            verts.append([float(x) for x in t[1:4]])
        elif t[0] == 'usemtl':
            cur = t[1]
        elif t[0] == 'f':
            faces.append([int(x.split('/')[0]) - 1 for x in t[1:]])
            mats.append(cur)
    if parts is not None:
        faces, mats = G.pieces(verts, faces, mats, parts)
    me = bpy.data.meshes.new(os.path.basename(path))
    me.from_pydata([(-v[0], v[2], v[1]) for v in verts], [], [list(reversed(f)) for f in faces])
    names = sorted(set(m or 'stuff' for m in mats))
    for n in names:
        me.materials.append(material('_p_' + n, COLOURS.get(n, (0.6, 0.6, 0.6))))
    for poly, m in zip(me.polygons, mats):
        poly.material_index = names.index(m or 'stuff')
    me.validate()
    _meshes[key] = me
    return me


def in_blender(M):
    """A placing in cells (Blender axes) as Blender units."""
    S = Matrix.Diagonal((CELL, CELL, CELL, 1))
    return S @ M


objs = {}


def prop_obj(key, path, parts=None):
    if key not in objs:
        o = bpy.data.objects.new(key, obj_mesh(path, parts))
        scene.collection.objects.link(o)
        objs[key] = o
    return objs[key]


for i, (path, at_cells, yaw, scale) in enumerate([] if '--no-fixed' in args else fixed):   # --no-fixed: moving props only
    o = prop_obj('fixed%d' % i, path)
    at_cells = at_cells() if callable(at_cells) else at_cells
    o.matrix_world = in_blender(Matrix.Translation(Vector(at_cells)) @ Matrix.Rotation(math.radians(yaw), 4, 'Z')
                                @ Matrix.Scale(scale, 4))


def pose(t):
    X, moving = at(t)
    walk.apply_pose(X)
    for key, spec in ({} if '--no-moving' in args else moving).items():   # --no-moving: the fixed props only
        path, M = spec[0], spec[1]
        parts = spec[2] if len(spec) > 2 else None
        o = prop_obj(key, path, parts)
        o.matrix_world = in_blender(M)
    bpy.context.view_layer.update()
    return X


# One framing over the loop: the bones' and the props' reach.
pts = []
close = opt('--close')
for f in range(0, frames, max(1, frames // 12)):
    X = pose(f / frames)
    if close:
        pts.append(X[close] @ walk.head[close])
        continue
    pts += [X[b] @ walk.head[b] for b in X if b in walk.head] + [X[b] @ walk.tail[b] for b in X if b in walk.tail]
    for o in objs.values():
        pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
lo = Vector([min(q[k] for q in pts) for k in range(3)])
hi = Vector([max(q[k] for q in pts) for k in range(3)])
height = 1.35 * CELL
if close:
    target = (lo + hi) / 2
    span = max((hi - lo).length * 1.3, 0.45 * CELL)
else:
    lo.z = 0
    hi.z += 0.25 * CELL
    target = (lo + hi) / 2
    span = max((hi - lo).length * 1.0, 1.45 * CELL)
if opt('--span'):     # --span cells: the cameras' width, whatever the framing found
    span = float(opt('--span')) * CELL
cams = []
# --cams yaw:height,...: each camera's way round (degrees from in front) and its height over the target (in figure
# heights, 4 away): the gym's high views see past a barbell's plates.
views = [tuple(float(v) for v in c.split(':')) for c in (opt('--cams') or '30:0.6,90:0.6').split(',')]
for yaw, up in views:
    cd = bpy.data.cameras.new('c%d' % len(cams))
    cd.type = 'ORTHO'
    cd.ortho_scale = span
    c = bpy.data.objects.new('c%d' % len(cams), cd)
    scene.collection.objects.link(c)
    a = math.radians(yaw)
    c.location = target + Vector((math.sin(a) * height * 4, -math.cos(a) * height * 4, height * up))
    c.rotation_euler = (target - c.location).to_track_quat('-Z', 'Y').to_euler()
    cams.append(c)

tmp = tempfile.mkdtemp(prefix='gym_')
stills = int(opt('--stills', '0'))
if stills:
    import numpy as np
    shots = []
    a0, a1 = (float(v) for v in (opt('--range') or '0:1').split(':'))   # --range a:b: the stills over that share of the loop
    for k in range(stills):
        pose(a0 + (a1 - a0) * k / stills)
        row = []
        for i, c in enumerate(cams):
            scene.camera = c
            scene.render.filepath = os.path.join(tmp, 's%d_%02d.png' % (i, k))
            bpy.ops.render.render(write_still=True)
            row.append(scene.render.filepath)
        shots.append(row)
    ims = [[bpy.data.images.load(p) for p in row] for row in shots]
    w, h = ims[0][0].size
    sheet = np.zeros((2 * h, stills * w, 4), np.float32)
    for k, row in enumerate(ims):
        for i, im in enumerate(row):
            sheet[(1 - i) * h:(2 - i) * h, k * w:(k + 1) * w] = np.array(im.pixels[:], np.float32).reshape(h, w, 4)
    img = bpy.data.images.new('sheet', stills * w, 2 * h, alpha=True)
    img.pixels = sheet.ravel()
    img.filepath_raw = out
    img.file_format = 'PNG'
    img.save()
    print('GYM sheet', out)
else:
    for f in range(frames):
        pose(f / frames)
        for i, c in enumerate(cams):
            scene.camera = c
            scene.render.filepath = os.path.join(tmp, 'v%d_%04d.png' % (i, f))
            bpy.ops.render.render(write_still=True)
    os.makedirs(os.path.dirname(out), exist_ok=True)

    def mux(path, speed):
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-stream_loop', str(loops - 1), '-framerate', str(fps / speed),
                        '-i', os.path.join(tmp, 'v0_%04d.png'), '-stream_loop', str(loops - 1), '-framerate',
                        str(fps / speed), '-i', os.path.join(tmp, 'v1_%04d.png'), '-filter_complex', 'hstack,fps=30',
                        '-pix_fmt', 'yuv420p', '-c:v', 'libx264', '-crf', '20', path], check=True)
    mux(out, 1.0)
    if opt('--slow'):
        mux(out.replace('.mp4', '_slow.mp4'), float(opt('--slow')))
    print('GYM video', out, frames, 'frames')
shutil.rmtree(tmp, ignore_errors=True)
