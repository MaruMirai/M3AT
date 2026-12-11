# Renders a clip json on the chibi as a video, with a prop held between the palms (an OBJ in game units: cells, +y up),
# to look over a clip with the thing it handles before it is in the game.
#   blender -b Models/v2body.blend --python anim_scripts/mocap/render_video.py -- <clip name> <out folder>
#       [--prop <obj> --anchor x y z --scale s --hang] [--cams yaw,yaw] [--close-on bone] [--span heights] [--lift cells] [--fit rock|rock_hold|bar|bar_back|front_bar|front_bar_plain|front_bar_palms] [--bone-scale] [--see-through] [--close] [--game-scale] [--size s] [--shape key] [--fit-set NAME=value,...] [--floor] [--once (rock_hold: the clip isn't a loop)] [--press (rock_hold: pressed up in front of the face)]
# Every frame of the clip (walk.kneel_at with --floor, else walk.mocap_at) is rendered from the front three-quarter
# and the side with Workbench as frame_NNNN.png (both views side by side, through ffmpeg afterwards). The prop's
# --anchor (its own units, as in the OBJ) is put at the middle of the two palms, --lift cells above it; it lies along
# the figure's left-right, or with --hang its up axis (OBJ y) points from the hands toward the shoulders (a kettlebell
# hanging on straight arms). --scale: the game's drawing scale (1 for a building, IsoRim's carried 0.8 times the
# ModelDef's scale for an item).
import bpy, math, os, sys
import numpy as np
from mathutils import Vector, Matrix
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import walk

args = sys.argv[sys.argv.index('--') + 1:]
name, out = args[0], args[1]
floor = '--floor' in args


def opt(key, n=1, default=None):
    if key not in args:
        return default
    i = args.index(key)
    return args[i + 1] if n == 1 else args[i + 1:i + 1 + n]


prop_path = opt('--prop')
anchor = Vector([float(v) for v in opt('--anchor', 3, ['0', '0', '0'])])
scale = float(opt('--scale', 1, '1'))
lift = float(opt('--lift', 1, '0'))
hang = '--hang' in args
clip = walk.clip_file(name)
frames = clip['frames'] if isinstance(clip, dict) and 'frames' in clip else 60
os.makedirs(out, exist_ok=True)
if walk.arm.animation_data:
    walk.arm.animation_data.action = None
    for t in list(walk.arm.animation_data.nla_tracks):
        walk.arm.animation_data.nla_tracks.remove(t)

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
# --shape <key>: the body drawn (and any fit planned) with that body-type shape key in full (Thin, Male, Female, Fat, Hulk)
shape = opt('--shape')
if shape:
    for o in body:
        if o.data.shape_keys and shape in o.data.shape_keys.key_blocks:
            for k in o.data.shape_keys.key_blocks:
                k.value = 0.0
            o.data.shape_keys.key_blocks[shape].value = 1.0
for o in body:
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
scene.render.resolution_x = 480
scene.render.resolution_y = 480
scene.render.film_transparent = False
if '--see-through' in args:     # everything half clear (Workbench's X-ray), to see where a prop is against the body
    scene.display.shading.show_xray = True
    scene.display.shading.xray_alpha = 0.45

height = max((walk.arm.matrix_world @ v).z for v in [walk.head[b] for b in walk.head])
# Blender units a map cell: the standing figure's mesh is FIGURE_HEIGHT (1.25 cells) tall, to the top of its head (the
# highest bone's head is well short of it: measured from that, until 2026-12-07, the props came out 0.71 of their size).
walk.apply_pose(walk.stand_pose())
bpy.context.view_layer.update()
_dg = bpy.context.evaluated_depsgraph_get()
per_cell = max((o.matrix_world @ v.co).z for o in body for v in o.evaluated_get(_dg).to_mesh().vertices) / 1.25
if '--bone-scale' in args:     # the old, wrong scale (props 0.71 of their size), to remake a video from before 2026-12-07
    per_cell = height / 1.25
if '--game-scale' in args:     # the game's standard grown pawn: FIGURE_HEIGHT x walk.GAME_SCALE (1.35 cells), not 1.25
    per_cell /= walk.GAME_SCALE
# --size s: a pawn s times the standard size. The figure moves as the standard fit has it (planned at per_cell); the
# props are their own size in the world (draw_cell, Blender units a cell against this pawn), and the bar only moves up
# or down near the floor, to where its plates touch it (gym_fit.ground_shifts).
size = float(opt('--size', 1, '1'))
draw_cell = per_cell / size

bpy.ops.mesh.primitive_plane_add(size=per_cell * 8, location=(0, 0, 0))
plane = bpy.context.object
plane.data.materials.append(material('_floor', (0.35, 0.36, 0.33)))

# The prop: read by hand, so its axes are the exporter's own (Blender (x, y, z) is the game's (-x, z, y)) and each
# face keeps its material. stuff* faces take a metal grey, as IsoRim's stuff tint would for steel.
COLOURS = {'stuff': (0.55, 0.56, 0.6), 'stuff_dark': (0.16, 0.16, 0.18), 'stuff_shift': (0.5, 0.52, 0.45),
           'stuff_rock': (0.5, 0.47, 0.42), 'halters': (0.7, 0.66, 0.62)}
prop = None
if prop_path:
    verts, faces, mats, cur = [], [], [], None
    for line in open(prop_path):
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
    me = bpy.data.meshes.new('prop')
    me.from_pydata([((-(v[0] - anchor.x)) * draw_cell * scale, (v[2] - anchor.z) * draw_cell * scale,
                     (v[1] - anchor.y) * draw_cell * scale) for v in verts], [], [list(reversed(f)) for f in faces])
    names = sorted(set(m or 'stuff' for m in mats))
    for n in names:
        me.materials.append(material('_p_' + n, COLOURS.get(n, (0.6, 0.6, 0.6))))
    for poly, m in zip(me.polygons, mats):
        poly.material_index = names.index(m or 'stuff')
    me.validate()
    prop = bpy.data.objects.new('prop', me)
    scene.collection.objects.link(prop)


def palm(X, side):
    b = 'hand.' + side
    return X[b] @ walk.head[b].lerp(walk.tail[b], 0.5)


fit = opt('--fit')       # rock or bar: the prop pushed clear of the body and the hands put on it (gym_fit.py)
if fit:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import gym_fit
    # --fit-set NAME=value,...: gym_fit numbers changed for this render only (to compare settings)
    if '--fit-set' in args:
        for pair in opt('--fit-set').split(','):
            k, v = pair.split('=')
            setattr(gym_fit, k, float(v))
centre = None
centre_turn = [None]   # the prop's turn (3x3) for the frame being posed, when the fit turns it
plan = None
shifts = None        # the bar's rise near the floor for this pawn's size, by clip frame (--size)
swing_now = [None]   # each arm's pendulum way while let go (gym_fit.swing_track), for the frame being posed
drop_now = [None]    # (the dropped bar's centre or None, the fingers' curl) for the frame being posed, with --drop


def _raw(p):
    return walk.kneel_at(clip, p) if floor else walk.mocap_at(clip, p, walk.Quaternion())


# --bridge from to (seconds into the clip): the take's trunk (and the head and arms on it) eased straight across that
# stretch, from its pose at from to its pose at to (Maru, 2026-12-09: the chunk press's second lean back at 7.5 s);
# with --bridge-all the whole pose (the hips bobbed there too: a slight jerk back was left with the trunk alone).
bridge = [float(v) for v in opt('--bridge', 2)] if '--bridge' in args else None


def raw_pose(p):
    X = _raw(p)
    if bridge:
        secs = frames / float(clip.get('fps', 30)) if isinstance(clip, dict) else 1.0
        t = (p % 1.0) * secs
        a, b = bridge
        if a < t < b:
            s = (t - a) / (b - a)
            s = s * s * (3 - 2 * s)
            (gym_fit.bridge_all if '--bridge-all' in args else gym_fit.bridge_trunk)(X, _raw(a / secs), _raw(b / secs), s)
    return X


def pose_at(p):
    global centre
    X = raw_pose(p)
    centre = None
    if plan is not None and fit == 'front_bar_palms':
        f = int(round(p * frames)) % frames
        dropped = drop_now[0]
        centre = gym_fit.hold_bar_palms(X, plan[f][0], plan[f][1], palms[f], gym_fit.BAR_HALF * per_cell,
                                        curl=dropped[1] if dropped else None, let_go=dropped[2] if dropped else 0.0,
                                        free=swing_now[0], rise=shifts[f])
        if dropped and dropped[0] is not None:
            centre = dropped[0]
    elif plan is not None and fit == 'front_bar_plain':
        push, up = plan[int(round(p * frames)) % frames]
        centre = gym_fit.hold_bar_plain(X, push, up)
    elif fit == 'rock_hold' and plan is not None:   # one spot on each side of the rock, its path blurred
        f = int(round(p * frames)) % frames
        if press_leans:
            gym_fit.lean_back(X, *press_leans[f])
        centre = plan[f]
        if press_turns:
            centre_turn[0] = press_turns[f]
            over = gym_fit.hold_rock(X, centre, per_cell, press_turns[f], gym_fit.PRESS_SPOT, gym_fit.PRESS_SPOT_FWD, along_arm=True)
            # The stone follows the hands (Maru): moved by the hands' mean miss, so a hand that couldn't reach its
            # spot takes the stone with it (each hand then off by half the two hands' difference only).
            shift = (gym_fit.MISSED['L'] + gym_fit.MISSED['R']) / 2
            centre = centre + shift
            over = max((gym_fit.MISSED[s] - shift).length for s in ('L', 'R'))
            if press_lifts[0] is not None:
                lift = press_lifts[0][f]
            else:
                lift = gym_fit.lift_off_arms(X, centre, press_turns[f], per_cell)
                lifts_found[f] = lift
            centre = centre + press_turns[f].col[2] * lift
            # Then pushed forward off the face, as little as clears it (found and smoothed as the lift is).
            if press_faces[0] is not None:
                away = press_faces[0][f]
            else:
                away = gym_fit.push_off_face(X, centre, press_turns[f], per_cell)
                faces_found[f] = away
            centre = centre + Vector((0, -away, 0))
            if away > 1e-5:
                # The hands reach out after it (a stone hugged at the chest: the arms are bent, there is room).
                over = gym_fit.hold_rock(X, centre, per_cell, press_turns[f], gym_fit.PRESS_SPOT,
                                         gym_fit.PRESS_SPOT_FWD, along_arm=True)
                if over > 0.005 * per_cell:
                    print('ROCK hands short of the pushed stone %.3f cells at %.2f' % (over / per_cell, p))
            if '--check-clear' in args:
                import numpy as np
                walk.apply_pose(X)
                bpy.context.view_layer.update()
                P = np.array([tuple(q) for q in gym_fit.body_points()])
                R3 = press_turns[f]
                q = (P - np.array(centre)) @ np.array(R3) / (np.array(gym_fit.ROCK_HALF) * per_cell)
                inside = np.sqrt(np.einsum('ij,ij->i', q, q))
                if inside.min() < 1.0:
                    print('ROCK into the body %.3f cells at %.2f' % ((1.0 - inside.min()) * gym_fit.ROCK_HALF[2], p))
        else:
            over = gym_fit.hold_rock(X, centre, per_cell)
        if over > 0.005 * per_cell:
            print('ROCK overreach %.3f cells at %.2f' % (over / per_cell, p))
    elif plan is not None:     # --fit front_bar: the planned, smoothed push (gym_fit.plan_bar)
        push, up = plan[int(round(p * frames)) % frames]
        centre = gym_fit.hold_bar(X, push, up, gym_fit.grip_half(per_cell), gym_fit.BAR_HALF * per_cell)
    elif fit:
        walk.apply_pose(X)
        bpy.context.view_layer.update()
        centre = gym_fit.fit(X, fit, per_cell)
    return X


def place(X):
    if not prop:
        return
    mid = centre if centre is not None else (palm(X, 'L') + palm(X, 'R')) / 2 + Vector((0, 0, lift * per_cell))
    if hang:
        sh = (X['upper_arm.L'] @ walk.head['upper_arm.L'] + X['upper_arm.R'] @ walk.head['upper_arm.R']) / 2
        up = (sh - mid).normalized()
        side = Vector((1, 0, 0))
        fwd = up.cross(side).normalized()
        side = fwd.cross(up).normalized()
        rot = Matrix((side, fwd, up)).transposed().to_4x4()
    elif centre_turn[0] is not None:
        rot = centre_turn[0].to_4x4()
    else:
        rot = Matrix.Identity(4)
    prop.matrix_world = Matrix.Translation(mid) @ rot


if fit in ('front_bar', 'front_bar_plain', 'front_bar_palms'):
    plan = gym_fit.plan_bar(raw_pose, frames, per_cell, reach=fit == 'front_bar')
press_leans = None
press_turns = None
press_lifts = [None]     # the stone's lift off the arms by frame, found then smoothed (below), for --press
lifts_found = {}
press_faces = [None]     # ... and its push forward off the face
faces_found = {}
if fit == 'rock_hold' and '--press' in args:   # --press: following the take's hands up over the head, leant back
    plan, press_turns, press_leans = gym_fit.rock_follow_plan(raw_pose, frames, per_cell)
elif fit == 'rock_hold' and '--press-front' in args:   # the earlier press: up in front of the face (rock_press_plan)
    plan, press_leans = gym_fit.rock_press_plan(raw_pose, frames, per_cell)
elif fit == 'rock_hold':
    # Leant back as the stone comes up (gym_fit.CARRY_LEAN), as the press is; --no-lean for the old upright carry.
    if '--no-lean' not in args:
        press_leans = [(gym_fit.CARRY_LEAN * u, gym_fit.CARRY_LOOK * u) for u in gym_fit._take_lift(raw_pose, frames)]
    plan = gym_fit.rock_centres(raw_pose, frames, per_cell, loop='--once' not in args, leans=press_leans)
if fit == 'front_bar_palms':
    palms = gym_fit.plan_palms(raw_pose, frames, plan, gym_fit.BAR_HALF * per_cell, per_cell)
    print('PALMS round the bar: %.0f .. %.0f degrees' % (min(a[0] for a in palms), max(a[0] for a in palms)))
    print('PLAN push (cells) max %.3f, lift max %.3f' % (max(a for a, _ in plan) / per_cell, max(b for _, b in plan) / per_cell))
    shifts = gym_fit.ground_shifts(raw_pose, frames, plan, palms, per_cell, draw_cell)
    print('SIZE %.2f: the bar moved %.3f .. %.3f cells near the floor' % (size, min(shifts) / draw_cell, max(shifts) / draw_cell))

if press_turns:
    # Each frame's lift off the arms found first, then max-held and blurred round the loop (found frame by frame it
    # jumped up to 0.05 cells between frames).
    for f in range(frames):
        pose_at(f / frames)
    v = [lifts_found.get(f, 0.0) for f in range(frames)]
    hold, blur = 4, 5
    v = [max(v[(i + k) % frames] for k in range(-hold, hold + 1)) for i in range(frames)]
    for _ in range(2):
        v = [sum(v[(i + k) % frames] for k in range(-blur, blur + 1)) / (2 * blur + 1) for i in range(frames)]
    press_lifts[0] = v
    print('ROCK lifted off the arms: most %.3f cells, mean %.3f' % (max(v) / per_cell, sum(v) / frames / per_cell))
    # The face push found again on the smoothed lift, then smoothed the same way.
    faces_found.clear()
    for f in range(frames):
        pose_at(f / frames)
    v = [faces_found.get(f, 0.0) for f in range(frames)]
    v = [max(v[(i + k) % frames] for k in range(-hold, hold + 1)) for i in range(frames)]
    for _ in range(2):
        v = [sum(v[(i + k) % frames] for k in range(-blur, blur + 1)) / (2 * blur + 1) for i in range(frames)]
    press_faces[0] = v
    print('ROCK face push by 0.33 s:', ' '.join('%.2f:%.3f' % (f / 30.0, v[f] / per_cell) for f in range(0, frames, 10)))
    print('ROCK pushed off the face: most %.3f cells, in %d of %d frames' % (max(v) / per_cell,
                                                                          sum(1 for x in v if x > 1e-4), frames))

# One camera framing for the whole clip, from the figure's and the prop's reach over it.
pts = []
for f in range(0, frames, max(1, frames // 12)):
    X = pose_at(f / frames)
    pts += [X[b] @ walk.head[b] for b in X if b in walk.head] + [X[b] @ walk.tail[b] for b in X if b in walk.tail]
    if prop:
        place(X)
        pts += [prop.matrix_world @ Vector(c) for c in prop.bound_box]
lo = Vector([min(q[k] for q in pts) for k in range(3)])
hi = Vector([max(q[k] for q in pts) for k in range(3)])
lo.z = 0
hi.z += height * 0.3     # the head's mesh reaches well past its bone
target = (lo + hi) / 2
span = max((hi - lo).length * 0.8, height * 1.2)
if '--close' in args:     # close on the hands, where they are on average over the clip
    hands = []
    for f in range(0, frames, max(1, frames // 12)):
        X = pose_at(f / frames)
        hands += [palm(X, 'L'), palm(X, 'R')]
    target = sum(hands, Vector()) / len(hands)
    span = height * 1.0
if '--close-on' in args:  # --close-on bone: close on that bone's average place over the clip
    nb = opt('--close-on')
    ps = [pose_at(f / frames)[nb] @ walk.head[nb] for f in range(0, frames, max(1, frames // 12))]
    target = sum(ps, Vector()) / len(ps)
    span = height * 0.8
if '--span' in args:      # --span s: the cameras' width in figure heights
    span = height * float(opt('--span'))
cams = []
# --cams yaw,yaw: the views' ways round from in front, in degrees (default 30,90; 135 is a back corner)
for yaw in [float(v) for v in (opt('--cams') or '30,90').split(',')]:
    cd = bpy.data.cameras.new('c%d' % yaw)
    cd.type = 'ORTHO'
    cd.ortho_scale = span
    c = bpy.data.objects.new('c%d' % yaw, cd)
    scene.collection.objects.link(c)
    a = math.radians(yaw)
    c.location = target + Vector((math.sin(a) * height * 4, -math.cos(a) * height * 4, height * 0.6))
    c.rotation_euler = (target - c.location).to_track_quat('-Z', 'Y').to_euler()
    cams.append(c)

# --retime "first:last:speed,..." (clip frames; last past the clip's end wraps): each stretch at its own speed
# (gym_fit.retime). --drop release grip (clip frames): the bar let go at release and taken hold of again at grip.
places = [float(f) for f in range(frames)]
if '--retime' in args:
    spans = [tuple(float(v) for v in part.split(':')) for part in opt('--retime').split(',')]
    places = gym_fit.retime(frames, spans)
    print('RETIME %d frames (%.2f s) from %d' % (len(places), len(places) / 30.0, frames))
drops = None
if '--drop' in args:
    release, grip = [float(v) for v in opt('--drop', 2)]
    def bar_at(f):
        X = raw_pose(f / frames)
        i = int(round(f)) % frames
        return gym_fit.hold_bar_palms(X, plan[i][0], plan[i][1], palms[i], gym_fit.BAR_HALF * per_cell, rise=shifts[i])
    bar_at.per_cell = draw_cell
    drops = gym_fit.drop_track(places, frames, release, grip, bar_at)
    # The arms' ways at the release, held: the pendulum's start.
    k0 = gym_fit.release_frame([d[2] for d in drops])
    X = raw_pose(places[k0] / frames)
    i = int(round(places[k0])) % frames
    gym_fit.hold_bar_palms(X, plan[i][0], plan[i][1], palms[i], gym_fit.BAR_HALF * per_cell, rise=shifts[i])
    d0 = {s: (palm(X, s) - X['shoulder.' + s] @ walk.head['upper_arm.' + s]).normalized() for s in ('L', 'R')}
    # ... and at the grip, held: where the swing reaches for at its end.
    lets = [d[2] for d in drops]
    kg = next(j % len(lets) for j in range(k0, k0 + len(lets)) if lets[j % len(lets)] <= 0.0)
    X = raw_pose(places[kg] / frames)
    i = int(round(places[kg])) % frames
    gym_fit.hold_bar_palms(X, plan[i][0], plan[i][1], palms[i], gym_fit.BAR_HALF * per_cell, rise=shifts[i])
    d_end = {s: (palm(X, s) - X['shoulder.' + s] @ walk.head['upper_arm.' + s]).normalized() for s in ('L', 'R')}
    swings = gym_fit.swing_track(lets, d0, d_end=d_end)
dump = open(opt('--dump'), 'w') if '--dump' in args else None   # --dump file: each frame's prop and key bones (cells)
dump_poses = [] if '--dump-poses' in args else None   # --dump-poses file.json: every frame's pose and prop, for the export
def clip_check(f):
    """--clip-check: how far the posed body goes into the prop this frame (each vertex's strongest group: hands and
    arms against the rest). Inside: behind every one of the prop's face planes (a boulder is near enough convex; a
    nearest-face test misjudged points near its edges, a ray's crossing count its flat-shaded doubled edges); depth: the
    distance to the nearest plane."""
    dg = bpy.context.evaluated_depsgraph_get()
    pm = prop.evaluated_get(dg).to_mesh()
    wv = [prop.matrix_world @ v.co for v in pm.vertices]
    polys = [list(pl.vertices) for pl in pm.polygons]
    prop.evaluated_get(dg).to_mesh_clear()
    # Measured against the stone's convex hull (some boulders are not quite convex: their bases come in 2 or 3 pieces).
    import bmesh
    bm = bmesh.new()
    for v in wv:
        bm.verts.new(v)
    bmesh.ops.convex_hull(bm, input=bm.verts[:])
    hull = [[v.co.copy() for v in fc.verts] for fc in bm.faces]
    bm.free()
    mid = sum(wv, Vector()) / len(wv)
    planes = []
    for fv in hull:
        a, b, c = fv[0], fv[1], fv[2]
        n = (b - a).cross(c - a)
        if n.length < 1e-12:
            continue
        n.normalize()
        if (a - mid).dot(n) < 0:
            n = -n          # (each plane's normal turned out from the middle)
        planes.append((np.array(a), np.array(n)))
    A = np.array([p for p, _ in planes])
    N = np.array([n for _, n in planes])
    arms = ('upper_arm', 'forearm', 'hand', 'thumb', 'arm_', 'elbow_', 'fore_', 'wrist_half', 'shoulder')
    worst = {'arms': [0, 0.0], 'body': [0, 0.0]}
    for o in body:
        names = {g.index: g.name for g in o.vertex_groups}
        me = o.evaluated_get(dg).to_mesh()
        P = np.array([tuple(o.matrix_world @ ve.co) for ve in me.vertices])
        o.evaluated_get(dg).to_mesh_clear()
        # signed distance to each plane (positive outside): inside if all negative
        d = np.einsum('vk,pk->vp', P, N) - np.einsum('pk,pk->p', A, N)[None, :]
        far = d.max(axis=1)
        for i in np.nonzero(far < 0)[0]:
            v = o.data.vertices[int(i)]
            g = max(v.groups, key=lambda g: g.weight) if v.groups else None
            part = 'arms' if g is not None and names[g.group].startswith(arms) else 'body'
            worst[part][0] += 1
            worst[part][1] = max(worst[part][1], -far[i] / per_cell)
    print('CLIP frame %d: arms %d verts in (deepest %.3f cells), body %d (deepest %.3f)'
          % (f, worst['arms'][0], worst['arms'][1], worst['body'][0], worst['body'][1]))


every = int(opt('--every', 1, '1'))   # --every k: render only every k-th frame (stills for a sheet)
for f, u in enumerate(places):
    if every > 1 and f % every:
        continue
    if dump:
        Xd = pose_at(u / frames)
        row = [f] + list(centre / per_cell if centre is not None else (0, 0, 0))
        for bn in ('spine', 'spine.003', 'spine.006', 'hand.L', 'hand.R'):
            row += list((Xd[bn] @ walk.head[bn]) / per_cell)
        dump.write(' '.join('%.5f' % v for v in row) + '\n')
        if '--dump-only' in args:
            continue
    drop_now[0] = drops[f] if drops else None
    swing_now[0] = swings[f] if drops else None
    X = pose_at(u / frames)
    walk.apply_pose(X)
    place(X)
    bpy.context.view_layer.update()
    if dump_poses is not None:
        # --dump-poses file.json: the frame's pose (each bone's armature-space placing, Blender units) and the prop's
        # placing of its own OBJ points (game units as Blender axes, (-x, z, y)) in Blender units, for the export
        # (anim_scripts/mocap/gym_export.py), in place of rendering.
        k = draw_cell * scale
        local = (prop.matrix_world @ Matrix.Diagonal((k, k, k, 1)) @ Matrix.Translation(-Vector((-anchor.x, anchor.z, anchor.y)))
                 if prop else None)
        dump_poses.append({'bones': {n: [round(v, 6) for row in M for v in row] for n, M in X.items()},
                           'prop': [round(v, 6) for row in local for v in row] if local is not None else None})
        continue
    if '--clip-check' in args and prop:
        clip_check(f)
        if '--no-render' in args:
            continue
    for i, c in enumerate(cams):
        scene.camera = c
        scene.render.filepath = os.path.join(out, 'v%d_%04d.png' % (i, f))
        bpy.ops.render.render(write_still=True)
if dump_poses is not None:
    import json
    with open(opt('--dump-poses'), 'w') as f:
        json.dump({'clip': name, 'fps': clip.get('fps', 30) if isinstance(clip, dict) else 30, 'prop': prop_path,
                   'loop': '--once' not in args, 'frames': dump_poses}, f)
    print('POSES %s %d frames written to %s' % (name, len(dump_poses), opt('--dump-poses')))
print('VIDEO %s %d frames at %d fps' % (name, frames, clip.get('fps', 30) if isinstance(clip, dict) else 30))
