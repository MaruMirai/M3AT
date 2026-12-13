# Renders draw clips (walk.draw_at, draw_names) with a box standing in for the weapon, and measures how deep the wrist,
# the knuckles and the weapon go into the bare body, to judge a draw before exporting it.
#   blender -b Models/v2body.blend --python anim_scripts/mocap/render_draw.py -- <out.mp4|out.png> <clip> [<clip> ...]
#       [--phases a,b,...] [--measure] [NAME=value ...]
# Each clip is one column: back three-quarter (the hand's side) above, top view below. The weapon is in its slot until
# the game's slide (DRAW_SIZES 'slide' before DRAW_AT), swung to the hand over the slide (WalkFigures.DrawWeapon,
# DrawnShare) and in the hand after, as the game draws it. --measure prints the depths per frame and renders nothing.
# --phases: only those phases (0..1), side by side in one still (out ending .png).
import bpy, math, os, subprocess, sys, tempfile
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
out = args.pop(0)
cols, still = [], None
measure = '--measure' in args
if measure:
    args.remove('--measure')
if '--phases' in args:
    i = args.index('--phases')
    still = [float(v) for v in args[i + 1].split(',')]
    del args[i:i + 2]
for a in args:
    if '=' in a:
        k, v = a.split('=', 1)
        setattr(walk, k, eval(v, vars(walk)))
    else:
        cols.append(a)
n_frames = max(walk.draw_frames(c) for c in cols) if cols and hasattr(walk, 'draw_frames') else walk.DRAW_FRAMES
phases = still or [f / n_frames for f in range(n_frames)] + [1.0] * 6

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
size = walk.LEG / walk.MODEL_LEG
W = walk.arm.matrix_world

def posed(name):
    """The bone's rest -> posed transform (armature space) as the rig has it after apply_pose's limits."""
    return walk.arm.pose.bones[name].matrix @ walk.arm.data.bones[name].matrix_local.inverted()

def weapon_line(clip, t):
    """The weapon's middle, way, top and length (armature space) at t, as the game places it."""
    slot, kind = walk.draw_names()[clip]
    name = walk.HOLSTER_WEAPON[kind]
    w, h = walk.WEAPONS[name], walk.HOLSTERS[slot]
    n = walk.weapon_length(name) * size
    melee = walk.is_melee(name)
    # In the hand.
    hn = 'hand.' + w['hand']
    R = posed(hn).to_3x3().normalized()
    fist = posed(hn) @ walk.head[hn] + R @ (walk.tail[hn] - walk.head[hn]).normalized() * walk.HAND_GRIP * size
    grip = walk.held_grip(w, fist, R)
    ra, rt = walk.hold_rest(w)
    la, lt = walk.blade_rest(name) if melee else (ra, rt)   # the line drawn: the blade for a melee weapon
    ha, ht = R @ la, R @ lt
    hm = grip + (R @ ra) * n * w.get('behind', 0.0)
    # In the slot (the trunk as posed; an arm slot's bone isn't drawn from here): the hold's frame on the slot's.
    X = {b: posed(b) for b in walk.head}
    at, sa, st = walk.holster_frame(slot, X, melee)
    Rs = Matrix((sa, st, sa.cross(st))).transposed() @ Matrix((ra, rt, ra.cross(rt))).transposed().inverted()
    sm = at + sa * n * h.get('behind', 0.0)
    sa, st = Rs @ la, Rs @ lt
    slide = walk.draw_slide(clip)
    grab, _, pass_from, pass_to = walk.draw_shares(clip)
    nf = walk.draw_frames(clip)
    t = min(1.0, t * nf / (nf - 1))
    d = walk.smooth(min(1.0, max(0.0, (t - (grab - slide)) / slide))) if slide > 0 else float(t >= grab)
    if pass_from is not None:
        # Drawn by the other hand: the holding hand's hold mirrored onto it (WalkFigures.DrawWeapon), passed to the
        # holding hand from pass_from to pass_to.
        s = walk.smooth(min(1.0, max(0.0, (t - pass_from) / (pass_to - pass_from))))
        other = 'hand.' + ('R' if w['hand'] == 'L' else 'L')
        M = posed(other) @ Matrix.Scale(-1.0, 4, Vector((1, 0, 0))) @ posed(hn).inverted()
        la_, lt_ = (M.to_3x3() @ ha).normalized(), (M.to_3x3() @ ht).normalized()
        qa = Matrix((la_, lt_, la_.cross(lt_))).transposed().to_quaternion().slerp(
            Matrix((ha, ht, ha.cross(ht))).transposed().to_quaternion(), s).to_matrix()
        hm = (M @ hm).lerp(hm, s)
        ha, ht = qa.col[0], qa.col[1]
    q = Matrix((sa, st, sa.cross(st))).transposed().to_quaternion().slerp(
        Matrix((ha, ht, ha.cross(ht))).transposed().to_quaternion(), d).to_matrix()
    return sm.lerp(hm, d), q, n

def drawing_side(clip):
    """The hand that draws: for a take draw (walk.DRAW_TAKE_SLOTS) the left if mirrored, else the right; else the
    holding hand."""
    take = walk.draw_take(clip) if hasattr(walk, 'draw_take') else None
    if take:
        return 'L' if take[1] else 'R'
    return walk.WEAPONS[walk.HOLSTER_WEAPON[walk.draw_names()[clip][1]]]['hand']

ARM_BONES = ('upper_arm', 'forearm', 'hand', 'f_', 'thumb', 'palm', 'arm_', 'elbow_', 'fore_', 'wrist_')
bones = set(walk.arm.data.bones.keys())

def depths(clip):
    """How deep the wrist, the knuckles and the weapon's points are in the body (model units, 0 outside)."""
    dg = bpy.context.evaluated_depsgraph_get()
    verts, polys = [], []
    for o in body:
        e = o.evaluated_get(dg)
        m = e.to_mesh()
        base = len(verts)
        verts += [W.inverted() @ (o.matrix_world @ v.co) for v in m.vertices]
        names = {g.index: g.name for g in o.vertex_groups}
        def armed(v):   # weighted mostly to an arm, a hand or a finger: not the trunk
            ws = [(g.weight, names.get(g.group, '')) for g in o.data.vertices[v].groups if names.get(g.group, '') in bones]
            return bool(ws) and max(ws)[1].startswith(ARM_BONES)
        polys += [[base + i for i in p.vertices] for p in m.polygons if not any(armed(i) for i in p.vertices)]
        e.to_mesh_clear()
    tree = BVHTree.FromPolygons(verts, polys)
    def crossings(p, d):
        n, q = 0, p
        for _ in range(64):
            loc, _, _, dist = tree.ray_cast(q, d)
            if loc is None:
                return n
            n += 1
            q = loc + d * 1e-5
        return n
    def depth(p):
        # Inside by the parity of the surfaces crossed on three rays (most of three, as the mesh has seams): then how
        # deep, else 0.
        ins = sum(crossings(p, d) % 2 for d in (Vector((0, 0, 1)), Vector((0.6, 0.8, 0)), Vector((-0.6, 0, -0.8))))
        if ins < 2:
            return 0.0
        loc, nrm, _, _ = tree.find_nearest(p)
        return (p - loc).length if loc is not None else 0.0
    side = drawing_side(clip)
    hn = 'hand.' + side
    wrist = posed(hn) @ walk.head[hn]
    knuck = posed(hn) @ walk.tail[hn]
    return depth(wrist), depth(knuck), tree, depth

# The trunk and the head as ellipsoids, each on its bone as posed: the chest's as preview.py's torso_gap has it (fitted to
# the Body between the hips and the neck), the head's the Head mesh's box at rest. (The surface itself won't do: without
# the arms it has holes, and the weapon is near it everywhere in the guard.)
TORSO_MIDDLE = Vector((0.0, -0.5497, -0.3787))
TORSO_AXES = Vector((2.4254, 1.901, 2.3855))
_head = [o for o in body if o.name == 'Head'] or body
_hv = [W.inverted() @ (o.matrix_world @ v.co) for o in _head for v in o.data.vertices
       if o.name == 'Head' or v.co.z > 0]
_lo = Vector(tuple(min(v[i] for v in _hv) for i in range(3)))
_hi = Vector(tuple(max(v[i] for v in _hv) for i in range(3)))
HEAD_MIDDLE, HEAD_AXES = (_lo + _hi) / 2, (_hi - _lo) / 2

def inner(q, bone, middle, axes):
    """How far q (armature space) is inside the ellipsoid middle, axes on bone as posed (0 outside)."""
    d = posed(bone).inverted() @ q - middle
    n = d.length
    if n < 1e-9:
        return 1.0
    u = d / n
    surface = 1.0 / math.sqrt((u.x / axes.x) ** 2 + (u.y / axes.y) ** 2 + (u.z / axes.z) ** 2)
    return max(0.0, surface - n)

if measure:
    for clip in cols:
        print('DRAW', clip)
        walk.HANDS_HELD = walk.hands_held(clip)
        total, pasts = [], []
        for p in phases:
            X = walk.draw_at(p, clip)[0]
            walk.apply_pose(X)
            bpy.context.view_layer.update()
            dw, dk, tree, depth = depths(clip)
            m, q, n = weapon_line(clip, p)
            a, top = q.col[0], q.col[1]
            pts = [m + a * n * s for s in np.linspace(-0.5, 0.5, 41)]
            trunk = [inner(q, 'spine.003', walk.head['spine.003'] + TORSO_MIDDLE, TORSO_AXES) for q in pts]
            heads = [inner(q, walk.HEAD, HEAD_MIDDLE, HEAD_AXES) for q in pts]
            ds = [max(a_, b_) for a_, b_ in zip(trunk, heads)]
            where = ('trunk ' if max(trunk) > 0 else '') + ('head' if max(heads) > 0 else '')
            inside = sum(d > 0 for d in ds) / len(ds)
            total.append(inside)
            side = drawing_side(clip)
            ua, fa = 'upper_arm.' + side, 'forearm.' + side
            X_ = {b: posed(b) for b in ('spine.003', ua, fa)}
            past = max(0.0, walk.shoulder_over(X_, side, X_[fa] @ walk.head[fa] - X_[ua] @ walk.head[ua]))
            pasts.append(past)
            print('DRAW  t %.3f wrist %.3f knuckles %.3f weapon deepest %.3f, %2d%% of its length in the body %-10s shoulder past %.0f' % (
                p, dw / walk.LEG, dk / walk.LEG, max(ds) / walk.LEG, round(inside * 100), where, past))
        print('DRAW %s: weapon in the body over the clip, mean %.1f%% of its length, %d frames with any; shoulder past the map on %d frames, most %.0f' % (
            clip, 100 * sum(total) / len(total), sum(v > 0 for v in total), sum(v > 0 for v in pasts), max(pasts)))
    sys.exit(0)

scene.render.engine = 'BLENDER_WORKBENCH'
scene.display.shading.light = 'STUDIO'
scene.display.shading.color_type = 'OBJECT'
scene.display.shading.show_shadows = False
scene.display.shading.show_xray = False
for o in body:
    o.color = (0.8, 0.65, 0.55, 0.6)
scene.render.resolution_x = 320
scene.render.resolution_y = 380
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
bpy.context.object.color = (0.35, 0.38, 0.35, 1)
bpy.ops.mesh.primitive_cube_add(size=1)
box = bpy.context.object
box.color = (0.15, 0.15, 0.6, 1)
cam_data = bpy.data.cameras.new('c')
cam_data.type = 'ORTHO'
cam = bpy.data.objects.new('c', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
height = max((W @ walk.head[b]).z for b in walk.head)

tmp = tempfile.mkdtemp()
for f, p in enumerate(phases):
    tiles = []
    for clip in cols:
        walk.HANDS_HELD = walk.hands_held(clip)
        X = walk.draw_at(p, clip)[0]
        walk.apply_pose(X)
        bpy.context.view_layer.update()
        m, q, n = weapon_line(clip, p)
        box.matrix_world = W @ Matrix.Translation(m) @ q.to_4x4() @ Matrix.Diagonal((n, n * 0.12, n * 0.05, 1))
        side = drawing_side(clip)
        col = []
        # The figure faces -y, its left +x: behind the hand's shoulder, then from above, then from the front.
        for view, yaw, up in (('back', 145 if side == 'R' else -145, 0.4), ('side', -90 if side == 'R' else 90, 0.2),
                              ('front', -35 if side == 'R' else 35, 0.3)):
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
print('DRAW wrote', out)
