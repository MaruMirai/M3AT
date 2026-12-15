# Procedural Rimbody workouts (2026-12-08 night, a prototype: renders only, not exported, not in the game), and the plank
# and push-up laid on what the 2026-12-07 takes gave. Each clip is a function of t (0 .. 1 round its loop) returning the
# pose (walk.py's bone moves, armature space, the figure on the floor at the origin facing -y as walk's) and where each
# moving prop is, for render_gym.py to render with the Iso Rim - Rimbody Meshes pack's models. Everything here imports
# walk.py and changes nothing in it; what would move into walk.py for the game is listed in RIMBODY_TODO.md.
#
# Sizes are in cells (the game's units): CELL is Blender units a cell for the game's standard grown pawn (1.35 cells
# tall, walk.GAME_SCALE), as render_video.py --game-scale draws the deadlift. Props are placed in cells, Blender axes
# (x the figure's left, y behind it, z up); an OBJ's own (x, y, z) is Blender's (-x, z, y), as the exporter writes.
import bpy, math, os, sys
from mathutils import Vector, Matrix, Quaternion
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import walk
from walk import head, tail, LEG, HIPS, SPINE, CHEST_BONE, NECK, HEAD, FWD, T, rot, place, aim, about, turn_branch
import gym_fit

PACK = os.path.expanduser('~/.local/share/Steam/steamapps/workshop/content/294100/3852012310/Models')
UP = Vector((0, 0, 1))


def _cell():
    """Blender units a cell: the standing mesh's top is FIGURE_HEIGHT (1.25) model units, drawn GAME_SCALE times that."""
    body = walk.body_parts()
    walk.apply_pose(walk.stand_pose())
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    top = max((o.matrix_world @ v.co).z for o in body for v in o.evaluated_get(dg).to_mesh().vertices)
    return top / 1.25 / walk.GAME_SCALE


CELL = _cell()


def C(*v):
    """A place in cells as Blender units."""
    return Vector(v) * CELL


# ---- the body's skin, roughly: each vertex carried rigidly by its strongest bone, for clearances (the head on the
# floor, the knees under a bar). Good to a hundredth of a cell or so away from the joints.

def _skin_points():
    out = {}
    walk.apply_pose(walk.stand_pose())   # (the rest mesh is read unposed below: the shape keys' basis)
    for o in walk.body_parts():
        names = {g.index: g.name for g in o.vertex_groups}
        for v in o.data.vertices:
            best = max(((g.weight, names[g.group]) for g in v.groups if names[g.group] in walk.bones), default=None)
            if best is None:
                continue
            out.setdefault(best[1], []).append(o.matrix_world @ v.co)
    return out


SKIN = _skin_points()


def _mover(name, X):
    b = walk.bones[name]
    while b is not None and b.name not in X:
        b = b.parent
    return X[b.name] if b is not None else Matrix.Identity(4)


def skin(X, only=None, skip=()):
    """The skin's points posed by X (Blender units), from the bones whose names start with one of only (all if None),
    leaving out those starting with one of skip."""
    pts = []
    for name, vs in SKIN.items():
        if only is not None and not name.startswith(only):
            continue
        if skip and name.startswith(skip):
            continue
        M = _mover(name, X)
        pts += [M @ v for v in vs]
    return pts


def lowest(X, only=None, skip=()):
    return min(p.z for p in skin(X, only, skip))


# ---- small helpers

def ease(u):
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def wave(t, n=1, at=0.0):
    """0 .. 1 .. 0, n times round the loop."""
    return 0.5 - 0.5 * math.cos(2 * math.pi * n * (t - at))


def stance(breath=0.0, **params):
    """Standing still (walk's STILL), with these walk numbers changed."""
    X, _ = walk.posed_with(dict(walk.STILL, DROP=0.01, **params), 0.29, breath=breath)
    return X


def shoulder(X, side):
    return X['shoulder.' + side] @ head['upper_arm.' + side]


def reach_of(side='L'):
    ua, fa = 'upper_arm.' + side, 'forearm.' + side
    return (tail[ua] - head[ua]).length + (tail[fa] - head[fa]).length


def palm_down(X, side, at, fingers, pole, curl=0.0):
    """The palm laid flat at at (Blender units), facing the floor, the fingers along fingers. Returns the overreach."""
    sign = 1 if side == 'L' else -1
    over = gym_fit.hand_on_measured(side, sign, at, fingers, Vector((0, 0, -1)), X, pole=pole)
    if curl:
        walk.close_hand(X, side, sign, curl)
    return over


def grip(X, side, at, fingers, facing, pole, curl=0.6):
    """The palm at at facing facing (round a handle or a bar), the fingers along fingers, curled curl of walk.FIST.
    Returns the overreach."""
    sign = 1 if side == 'L' else -1
    over = gym_fit.hand_on_measured(side, sign, at, fingers, facing, X, pole=pole)
    walk.close_hand(X, side, sign, curl)
    return over


def elbow_bend(X, side):
    """The elbow's bend in degrees (0 straight)."""
    ua, fa = 'upper_arm.' + side, 'forearm.' + side
    a = X[ua].to_3x3() @ (tail[ua] - head[ua])
    b = X[fa].to_3x3() @ (tail[fa] - head[fa])
    return math.degrees(a.angle(b))


def foot_flat_to(X, side, ankle_pitch):
    """The foot turned about its ankle by ankle_pitch degrees about the figure's side line (+ toes up)."""
    ft = 'foot.' + side
    a = X[ft] @ head[ft]
    X[ft] = about(a, Vector((1, 0, 0)), ankle_pitch) @ X[ft]
    X['toe.' + side] = X[ft]
    X['heel.02.' + side] = X[ft]


# ===================================================================================== plank and push-ups
# Face down on the toes and hands (Rimbody_DoBodyWeightPlank, Rimbody_DoStrengthPushUps; on the exercise mat when
# there is one, 0.05 cells high). Built as a stiff board: the standing pose tipped forward about the balls of the feet
# until the shoulders are where the arms want them, the feet kept square to the shins (the heels up, the balls on the
# floor), the palms flat on the floor under the shoulders, a little forward and out, and the head lifted so its big
# sphere clears the floor and the face reads from above. The chibi's arms are short (0.31 cells from shoulder to palm,
# against a head 0.4 across), so only the straight-arm (high) plank works: on the forearms its head would be in the
# floor. The 2026-12-07 plank take (plank_02.csv) gives the hold's slow sag and its small shake (PLANK_TAKE); the
# push-up take (pushup_04.csv: one slow rep, the head, chest and left hand lost through it) gives nothing usable, so
# the push-up is procedural.

PLANK_HANDS_FWD = 0.03      # cells the palms are ahead of the shoulders (a real plank: under them or just ahead)
PLANK_HANDS_OUT = 0.03      # cells each palm is out past its shoulder
PLANK_REACH = 0.995         # the straight arm's wrist this share of its reach from the shoulder (Maru: arms straight)
PLANK_HEAD_UP = 32.0        # degrees the neck and head are turned up from the trunk's line (half each)
PLANK_ELBOW_WAY = (0.25, 1.0, 0.0)   # world (x by the side's sign): back along the body and a little out
PLANK_FINGERS = (0.25, -1.0, 0.0)    # the fingers' way on the floor: forward, turned a little out (x by side's sign)
PLANK_FEET_APART = 0.035    # cells each foot is in from the standing stance (feet nearly together)
FLOOR = [0.05]              # cells: the floor under the hands and toes (the exercise mat's top, 0.05)
PLANK_BREATHS = 3           # breaths a loop (a 6 s loop: one every 2 s, holding hard)
PLANK_SECONDS = 6.0


def _board(tilt, lift_head=PLANK_HEAD_UP, breath=0.0, sag=0.0, pike=0.0):
    """The stiff board: standing, tipped forward tilt degrees about the balls of the feet on the floor, sag degrees
    let down at the waist (hips toward the floor, + sags) and pike lifted at the hips. Returns the pose (arms left as
    they hang)."""
    X = stance(breath=breath, NARROW=1.0, LEAN=0.0, ARM=0.0)
    # The balls of the feet: the toe joints, at rest 0.037 cells up inside the shoe's sole.
    ball = (X['toe.L'] @ head['toe.L'] + X['toe.R'] @ head['toe.R']) / 2
    M = T(Vector((0, 0, FLOOR[0] * CELL))) @ about(ball, Vector((1, 0, 0)), tilt)
    X = walk.moved_all(M, X)
    # The feet: square to the shins as standing, which the tilt has already left them, so the balls stay down; turned a
    # touch further (heels up) so the soles' fronts and not the toe tips rest.
    # The waist: the trunk let down (sag) about the spine's base, the head and arms with it.
    if sag or pike:
        sp = X[SPINE] @ head[SPINE]
        turn_branch(X, SPINE, about(sp, Vector((1, 0, 0)), -(sag - pike)))
    # The head lifted from the trunk's line, half at the neck, half at the head.
    for bone in (NECK, HEAD):
        pv = X[bone] @ head[bone]
        turn_branch(X, bone, about(pv, Vector((1, 0, 0)), -lift_head * 0.5))
    for name, leader in walk.FOLLOW.items():
        X[name] = X[leader]
    return X


def _board_arms(X, palms=None, reach=PLANK_REACH):
    """The palms flat on the floor (palms: their places, else under the shoulders), the elbows back along the body.
    Returns (overreach, the palms' places)."""
    over = 0.0
    out = {}
    for side, sign in (('L', 1), ('R', -1)):
        sh = shoulder(X, side)
        at = palms[side] if palms else Vector((sh.x + sign * PLANK_HANDS_OUT * CELL, sh.y - PLANK_HANDS_FWD * CELL,
                                               FLOOR[0] * CELL))
        out[side] = at
        f = Vector((sign * PLANK_FINGERS[0], PLANK_FINGERS[1], PLANK_FINGERS[2]))
        pole = Vector((sign * PLANK_ELBOW_WAY[0], PLANK_ELBOW_WAY[1], PLANK_ELBOW_WAY[2]))
        pole = X[CHEST_BONE].to_3x3().inverted() @ pole      # arm_to takes the pole in the chest's frame
        over = max(over, palm_down(X, side, at, f, pole, curl=0.08))
    return over, out


def _wrist_share(X, side, at):
    """The wrist's distance from the shoulder over the arm's reach, for a palm flat at at."""
    hn = 'hand.' + side
    sign = 1 if side == 'L' else -1
    f = Vector((sign * PLANK_FINGERS[0], PLANK_FINGERS[1], 0)).normalized()
    wrist = at + UP * walk.HAND_HALF * LEG - f * (tail[hn] - head[hn]).length * 0.5
    return (wrist - shoulder(X, side)).length / reach_of(side)


def plank_tilt(share=PLANK_REACH, **board):
    """The board's tilt (degrees) that leaves the straight arms' wrists share of their reach from the shoulders."""
    lo, hi = 40.0, 89.0
    for _ in range(40):
        mid = (lo + hi) / 2
        X = _board(mid, **board)
        sh = shoulder(X, 'L')
        at = Vector((sh.x + PLANK_HANDS_OUT * CELL, sh.y - PLANK_HANDS_FWD * CELL, FLOOR[0] * CELL))
        if _wrist_share(X, 'L', at) > share:
            lo = mid      # too far: tip further toward the floor
        else:
            hi = mid
    return (lo + hi) / 2


# The hold from the take: plank_02.csv, the hips tracker's height (metres) over a 6 s stretch of the 90 s hold, less its
# straight-line drift, read by take_signal(); scaled to the chibi by PLANK_SHAKE_SCALE (the take's performer, 1.55 m, is
# 1.35 cells: a metre is 0.87 cells) and laid on as the waist's sag. Read in Blender from the CSV, once.
PLANK_TAKE = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'animDLs', 'mocap', '2026-12-07', 'plank_02.csv')
PLANK_TAKE_FROM = 40.0      # seconds into the take: well into the hold, before the tiring sag of the last 20 s
PLANK_SHAKE_SCALE = 1.0     # the take's hips move about 1 cm (rms) in the hold; grown this many times on the chibi
PLANK_SAG_DEG = 200.0       # degrees of sag at the waist a cell of the hips' drop (about 0.3 cells from the waist to the hips' tracker)
_take_cache = {}


def take_signal(path, part, start, seconds, fps=30):
    """A tracker's height (metres) at fps over seconds from start, the straight line through its ends taken out so the
    loop closes, and blended round the seam over 0.3 s."""
    key = (path, part, start, seconds)
    if key in _take_cache:
        return _take_cache[key]
    import numpy as np
    from take import read
    header, devices = read(path)
    serial = next(s for s, (k, p) in header['devices'].items() if p == part)
    t, xyz, q, ok = devices[serial]
    n = int(seconds * fps)
    ts = start + np.arange(n + 1) / fps
    y = np.interp(ts, t[ok], xyz[ok][:, 1])
    y = y - (y[0] + (y[-1] - y[0]) * np.arange(n + 1) / n)    # the drift out, so both ends are 0
    y = y[:n] - y[:n].mean()
    _take_cache[key] = list(y)
    return _take_cache[key]


def plank_at(t):
    """The plank held at t (0 .. 1 round the loop, PLANK_SECONDS long): the board on straight arms, breathing, with the
    take's small shake and drift at the waist. Returns (pose, props)."""
    shake = take_signal(PLANK_TAKE, 'hips', PLANK_TAKE_FROM, PLANK_SECONDS)
    f = t * len(shake)
    i = int(f) % len(shake)
    u = f - math.floor(f)
    h = shake[i] * (1 - u) + shake[(i + 1) % len(shake)] * u      # metres, + = the hips up
    sag = -h * 0.87 * PLANK_SHAKE_SCALE * PLANK_SAG_DEG     # degrees, + = the hips let down
    breath = wave(t, PLANK_BREATHS)
    tilt = PLANK_TILT[0]
    X = _board(tilt, breath=breath, sag=sag)
    _board_arms(X)
    return X, {}


PLANK_TILT = [None]


MAT_AT = [(0.0, -0.45, 0.0)]   # cells: the mat's middle, set between the toes and the palms by plank_setup


def plank_setup():
    PLANK_TILT[0] = plank_tilt()
    X = _board(PLANK_TILT[0])
    _, palms = _board_arms(X)
    toes = (X['toe.L'] @ head['toe.L']).y
    MAT_AT[0] = (0.0, (toes + palms['L'].y) / 2 / CELL, 0.0)
    shake = take_signal(PLANK_TAKE, 'hips', PLANK_TAKE_FROM, PLANK_SECONDS)
    print('GYM plank tilt %.1f degrees; the take\'s hips move %.1f mm either way (%.1f mm rms)'
          % (PLANK_TILT[0], 1000 * max(abs(v) for v in shake), 1000 * (sum(v * v for v in shake) / len(shake)) ** 0.5))


# ---- the plank from the take (2026-12-08, Maru: the feet and hips looked too still; use more of the take, and its
# start and end to get down and up; and the hands sometimes rose off the floor).
# The hold: plank_02.csv retargeted as it is (gym_plank_hold_clip.json: import_take.py ... plank_02.csv 12 90 --as
# gym_plank_hold --loop 7 12, 12.50 .. 19.70 s, ends 0.018 m apart) has the performer's whole motion but the chibi's
# hands short of the floor; so the board is kept and the take's motion laid over it as each bone's turn away from its
# own average over the loop (the hips' place too), PLANK_MOTION of it: the hips' sag, sway and roll, the spine, neck
# and head, and each foot's shift and turn about the ball of the foot. Then the balls of the feet are held on the floor
# (they may slide as the take's do, not lift), the palms pinned flat where the board put them, and wherever an arm
# would have to reach past PLANK_REACH (which lifted the hand before) the whole body is tipped down about the balls of
# the feet just enough, that tip planned for the whole loop and blurred round it so it is smooth.
# Getting down and up: the take's own start (gym_plank_in: 3.60 .. 8.40 s, --once; the hands land at about 5.2 s) and
# end (gym_plank_out: 92.00 .. 98.40 s, --once: down onto the knees at about 95 s, the hands up at 97.3, standing by
# 98.4), moved so the balls of the feet meet the board's, the hands put flat on the floor as the take's wands reach it
# (by the wands' own heights, as the chibi's retargeted hands stop short) and the shoulders tipped down to reach, and
# cross-faded into and out of the hold over PLANK_BLEND seconds.
PLANK_MOTION = 1.0          # share of the take's motion laid over the board
PLANK_BLEND = 1.2           # seconds the getting down and up take to fade into and out of the hold
PLANK_TOUCH = (0.20, 0.10)  # metres: the take's wand heights between which a hand counts as coming onto the floor
PLANK_FADE_IN = 6.2         # seconds into gym_plank_in by which the hold has taken over (the hands down at 5.2)
PLANK_FADE_OUT = 94.6       # seconds into the take when the hold starts giving way to the getting up
PLANK_TIP_MOST = 30.0       # degrees: the most the getting down or up is bent down at the hips to reach its planted hands
PLANK_CHEST_CLEAR = 0.02    # cells: ... no further than keeps its chest and head this far off the mat
PLANK_TIP_BLUR = 6          # frames each way the tip that keeps the hands down is blurred over (twice)
MOTION_CHAIN = (HIPS, SPINE, CHEST_BONE, NECK, HEAD)
_p2 = {}


def _order():
    if 'order' not in _p2:
        out = []
        def down(b):
            out.append(b.name)
            for c in b.children:
                down(c)
        for b in walk.bones:
            if b.parent is None:
                down(b)
        _p2['order'] = out
    return _p2['order']


def _q(M):
    return M.to_3x3().normalized().to_quaternion()


def _local(X, name):
    b = walk.bones[name]
    P = walk.posed_parent(b, X) if b.parent is not None else Matrix.Identity(4)
    return _q(P).conjugated() @ _q(X[name]) if b.parent is not None else _q(X[name])


def _mean_q(qs):
    ref = qs[0]
    acc = [0.0, 0.0, 0.0, 0.0]
    for q in qs:
        k = 1.0 if (q.w * ref.w + q.x * ref.x + q.y * ref.y + q.z * ref.z) >= 0 else -1.0
        for j, c in enumerate((q.w, q.x, q.y, q.z)):
            acc[j] += k * c
    length = math.sqrt(sum(c * c for c in acc))
    return Quaternion([c / length for c in acc])


def _ball_of(X, side):
    return X['toe.' + side] @ head['toe.' + side]


def _raw(name, t):
    clip = walk.clip_file(name) if name not in _p2 else _p2[name]
    _p2[name] = clip
    if name == 'gym_plank_hold':
        return walk.mocap_at(clip, t % 1.0, Quaternion())
    # A clip played once: mocap_at plays every clip round, so its last stretch would blend back toward the first
    # frame; held to the last frame instead.
    n = clip['frames']
    return walk.mocap_at(clip, min(max(t, 0.0), 1.0) * (n - 1) / n, Quaternion())


def _hold_means():
    """Each motion bone's average local turn, the hips' average place and each foot's average ball and turn over the
    hold loop."""
    if 'means' in _p2:
        return _p2['means']
    clip = walk.clip_file('gym_plank_hold')
    n = clip['frames']
    poses = [_raw('gym_plank_hold', f / n) for f in range(n)]
    means = {b: _mean_q([_local(X, b) for X in poses]) for b in MOTION_CHAIN}
    means['root_at'] = sum((X[HIPS] @ head[HIPS] for X in poses), Vector()) / n
    for s in 'LR':
        means['ball_' + s] = sum((_ball_of(X, s) for X in poses), Vector()) / n
        means['foot_' + s] = _mean_q([_q(X['foot.' + s]) for X in poses])
    _p2['means'] = means
    return means


def _with_motion(B, R, gain=PLANK_MOTION):
    """The board B with the raw hold pose R's motion (away from the loop's averages) laid over it."""
    m = _hold_means()
    D = {b: Quaternion().slerp(m[b].conjugated() @ _local(R, b), gain) for b in MOTION_CHAIN}
    X = {}
    for name in _order():
        if name not in B:
            continue
        b = walk.bones[name]
        if b.parent is None:
            # The root: the board's turn with the take's turn about the hips' joint laid on, moved as the take's hips move.
            Rq = _q(B[name]) @ D.get(name, Quaternion())
            pivot = B[name] @ head[name] + (R[name] @ head[name] - m['root_at']) * gain
            X[name] = place(pivot, Rq.to_matrix().to_4x4(), head[name])
            continue
        P_b = walk.posed_parent(b, B)
        P_x = walk.posed_parent(b, X)
        local = _q(P_b).conjugated() @ _q(B[name])
        if name in D:
            local = local @ D[name]
        Rq = _q(P_x) @ local
        X[name] = place(P_x @ head[name], Rq.to_matrix().to_4x4(), head[name])
    for name, leader in walk.FOLLOW.items():
        if leader in X:
            X[name] = X[leader]
    return X


def _pin_feet(X, B, R=None, gain=PLANK_MOTION):
    """Each leg put back so its ball of the foot is on the board's floor: where the board had it, shifted across the
    floor as the take's foot shifts (R, the raw hold pose), the foot turned as the take's turns about it."""
    m = _hold_means() if R is not None else None
    for side, sign in (('L', 1), ('R', -1)):
        ball = _ball_of(B, side)
        Rf = _q(B['foot.' + side])
        if R is not None:
            shift = (_ball_of(R, side) - m['ball_' + side]) * gain
            ball = ball + Vector((shift.x, shift.y, 0.0))
            Rf = Quaternion().slerp(_q(R['foot.' + side]) @ m['foot_' + side].conjugated(), gain) @ Rf
        ankle = ball - Rf.to_matrix() @ (head['toe.' + side] - head['foot.' + side])
        hip = X[HIPS] @ head['thigh.' + side]
        knee_b = B['shin.' + side] @ head['shin.' + side]
        pole = knee_b - (B[HIPS] @ head['thigh.' + side] + B['foot.' + side] @ head['foot.' + side]) / 2
        walk.leg_to(side, hip, ankle, pole, X, turn=Rf.to_matrix().to_4x4())


def _tip_needed(X, palms, balls, most=20.0):
    """Degrees the body must be tipped down about the balls of the feet so neither arm reaches past PLANK_REACH."""
    def worst(Y):
        return max(_wrist_share(Y, s, palms[s]) for s in 'LR')
    if worst(X) <= PLANK_REACH:
        return 0.0
    lo, hi = 0.0, most
    for _ in range(25):
        mid = (lo + hi) / 2
        Y = walk.moved_all(about(balls, Vector((1, 0, 0)), mid), X)
        if worst(Y) > PLANK_REACH:
            lo = mid
        else:
            hi = mid
    return hi


def _blur_signed(vals, w=PLANK_TIP_BLUR, loop=True):
    """_blur for values either way: the downward bends held as _blur holds them, the raises (negative) held the same
    way on their own, then added."""
    up = _blur([max(v, 0.0) for v in vals], w, loop)
    down = _blur([max(-v, 0.0) for v in vals], w, loop)
    return [a - b for a, b in zip(up, down)]


def _blur(vals, w=PLANK_TIP_BLUR, loop=True):
    n = len(vals)
    out = list(vals)
    for _ in range(2):
        held = [max(out[(i + k) % n] if loop else out[min(max(i + k, 0), n - 1)] for k in range(-w, w + 1)) for i in range(n)]
        out = [sum(held[(i + k) % n] if loop else held[min(max(i + k, 0), n - 1)] for k in range(-w, w + 1)) / (2 * w + 1)
               for i in range(n)]
    return out


def _palm_place(X, side, at, facing_down=1.0, R=None, way=None):
    """The palm put at at, flat on the floor (facing_down 1) or turned as the raw pose R holds the hand (0); the elbow
    toward way (world), else PLANK_ELBOW_WAY."""
    sign = 1 if side == 'L' else -1
    f = Vector((sign * PLANK_FINGERS[0], PLANK_FINGERS[1], PLANK_FINGERS[2]))
    pole = way if way is not None else Vector((sign * PLANK_ELBOW_WAY[0], PLANK_ELBOW_WAY[1], PLANK_ELBOW_WAY[2]))
    pole = X[CHEST_BONE].to_3x3().inverted() @ pole
    facing = Vector((0, 0, -1))
    if R is not None and facing_down < 1.0:
        hn = 'hand.' + side
        rf = R[hn].to_3x3().normalized()
        d0 = (tail[hn] - head[hn]).normalized()
        n0 = gym_fit._measured_palm()
        n0.x *= -sign
        f = (rf @ d0).lerp(f, facing_down)
        facing = (rf @ n0).lerp(facing, facing_down)
    gym_fit.hand_on_measured(side, sign, at, f, facing, X, pole=pole)
    walk.close_hand(X, side, sign, 0.08 * facing_down + 0.3 * (1 - facing_down))


def _blend(A, Bp, w):
    """Each bone's place and turn eased from pose A to pose Bp by w."""
    if w <= 0.0:
        return dict(A)
    if w >= 1.0:
        return dict(Bp)
    out = {}
    for k in A:
        if k not in Bp:
            out[k] = A[k]
            continue
        la, qa, _ = A[k].decompose()
        lb, qb, _ = Bp[k].decompose()
        out[k] = Matrix.Translation(la.lerp(lb, w)) @ qa.slerp(qb, w).to_matrix().to_4x4()
    return out


def plank2_setup():
    plank_setup()
    B = _board(PLANK_TILT[0], lift_head=PLANK_HEAD_UP)
    _, palms = _board_arms(B)
    _p2['board'] = B
    _p2['palms'] = palms
    _p2['balls'] = (_ball_of(B, 'L') + _ball_of(B, 'R')) / 2
    n = walk.clip_file('gym_plank_hold')['frames']
    _p2['n'] = n
    tips, raw_tips = [], []
    for f in range(n):
        X = _with_motion(B, _raw('gym_plank_hold', f / n))
        _pin_feet(X, B, _raw('gym_plank_hold', f / n))
        tips.append(_tip_needed(X, palms, _p2['balls']))
    _p2['tips'] = _blur(tips)
    print('GYM plank from the take: %d frames; tipped down up to %.1f degrees to keep the hands down (in %d frames)'
          % (n, max(tips), sum(1 for v in tips if v > 0)))
    # The getting down and up: each raw clip moved so the balls of its feet meet the board's where it joins the hold.
    # (gym_plank_out_long, 2026-12-10 night: the getting up taken on to 99.2 s, where the take is fully stood up; the
    # approved one stops at 98.4, still bent over, and the game then snapped it upright)
    long_out = os.path.exists(os.path.join(os.path.dirname(HERE), 'gym_plank_out_long_clip.json'))
    for name, at_end in (('gym_plank_in', True), ('gym_plank_out', False)) + ((('gym_plank_out_long', False),) if long_out else ()):
        clip = walk.clip_file(name)
        R = _raw(name, 0.9999 if at_end else 0.0)
        balls = (_ball_of(R, 'L') + _ball_of(R, 'R')) / 2
        _p2['shift_' + name] = _p2['balls'] - balls
        _p2['secs_' + name] = clip['frames'] / clip['fps']
        _p2['from_' + name] = clip['first'] / clip['fps']
        # The take's wand heights through it, for when each hand is on the floor.
        for s in 'LR':
            _p2['wand_%s_%s' % (name, s)] = _take_heights(PLANK_TAKE, 'hand_' + s, _p2['from_' + name],
                                                         _p2['secs_' + name])
        # The tip that brings the raw body's shoulders within reach of its planted hands (the retargeted plank stands
        # 0.2 .. 0.25 cells too high on its short arms), per frame where the hands are down, blurred (played once).
        m = clip['frames']
        tips, caps = [], []
        for f in range(m):
            X, _ = _transition(name, f / m, tip=0.0, hands=False)
            R = walk.moved_all(T(_p2['shift_' + name]), _raw(name, f / m))
            floor = {}
            for sd in 'LR':
                hn = 'hand.' + sd
                p_ = R[hn] @ head[hn].lerp(tail[hn], 0.5)
                floor[sd] = Vector((p_.x, p_.y, FLOOR[0] * CELL))
            need = _hinge_needed(X, floor)
            tips.append(max(need, 0.0) * _planted(name, f / m))
            caps.append(_hinge_cap(X))
        # Blurred for smoothness, then never past what keeps the chest and head off the mat (the cap wins), and
        # blurred lightly again so a cap's step is eased.
        tips = [min(a, c) for a, c in zip(_blur(tips, loop=False), caps)]
        tips = [min(a, c) for a, c in zip(_mean_blur(tips, 3), caps)]
        _p2['tips_' + name] = tips
        print('GYM %s: %.1f s, bent down at the hips up to %.1f degrees, raised up to %.1f' % (name, _p2['secs_' + name], max(tips), -min(tips)))


def _take_heights(path, part, start, seconds, fps=30):
    import numpy as np
    from take import read
    header, devices = read(path)
    serial = next(s for s, (k, p) in header['devices'].items() if p == part)
    t, xyz, q, ok = devices[serial]
    ts = start + np.arange(int(seconds * fps) + 1) / fps
    return list(np.interp(ts, t[ok], xyz[ok][:, 1]))


def _planted(name, t):
    """How far both hands are down on the floor at t through a getting down or up (0 up, 1 down), by the take's wands."""
    hs = [_p2['wand_%s_%s' % (name, s)] for s in 'LR']
    i = min(int(t * (len(hs[0]) - 1)), len(hs[0]) - 1)
    hi, lo = PLANK_TOUCH
    return min(ease((hi - h[i]) / (hi - lo)) for h in hs)


def plank2_at(t, tip=None):
    n = _p2['n']
    B = _p2['board']
    R = _raw('gym_plank_hold', t)
    X = _with_motion(B, R)
    f = t * n
    i = int(f) % n
    u = f - math.floor(f)
    tip = _p2['tips'][i] * (1 - u) + _p2['tips'][(i + 1) % n] * u if tip is None else tip
    if tip:
        X = walk.moved_all(about(_p2['balls'], Vector((1, 0, 0)), tip), X)
    _pin_feet(X, B, R)
    for s in 'LR':
        _palm_place(X, s, _p2['palms'][s])
    return X, {}


def _transition(name, t, tip=None, hands=True):
    """The getting down (gym_plank_in) or up (gym_plank_out) at t through it."""
    secs = _p2['secs_' + name]
    time = t * secs
    R = walk.moved_all(T(_p2['shift_' + name]), _raw(name, t))
    planted = _planted(name, t)
    if name == 'gym_plank_in':
        w = ease((time - (PLANK_FADE_IN - _p2['from_' + name] - PLANK_BLEND)) / PLANK_BLEND)
        H, _ = plank2_at(0.0)
    else:
        w = 1.0 - ease((time - (PLANK_FADE_OUT - _p2['from_' + name])) / PLANK_BLEND)
        H, _ = plank2_at(0.0)
    X = _blend(R, H, w)
    if tip is None:
        m = len(_p2['tips_' + name])
        k = min(int(t * m), m - 1)
        tip = _p2['tips_' + name][k] * (1 - w) + _extra_tip(name, t)   # (_extra_tip: getting up, the hands kept in reach)
    if tip:
        X = _hinged(X, tip)
        R = _hinged(R, tip)
    if name == 'gym_plank_out' and PLANK_OUT_LEFT_FOOT:
        # Getting up onto one knee, the left foot came down over toward the kneeling right knee (x -0.02, right of its
        # own hip at +0.04; Maru, 2026-12-12: less of a crossover): the left leg turned out about an upright through its
        # hip as the foot comes up and over (PLANK_OUT_FOOT_FROM .. _TO seconds), so it lands that much further left.
        k = ease((t * _p2['secs_' + name] - PLANK_OUT_FOOT_FROM) / (PLANK_OUT_FOOT_TO - PLANK_OUT_FOOT_FROM))
        if k > 0.0:
            # (by the leg's IK, the knee bent the take's way and the foot given back its own turn after, so nothing jumps
            # as it starts; turning the leg about the hip had flung the knee out where the foot passed under the hip)
            for Y in (X, R):
                hip = Y['thigh.L'] @ head['thigh.L']
                ankle = Y['foot.L'] @ head['foot.L']
                pole = Y['shin.L'] @ head['shin.L'] - hip
                pole = pole + Vector((pole.length * PLANK_OUT_KNEE_OUT * k, 0, 0))   # (the knee out over the foot too)
                feet = {b.name: Y[b.name].copy() for b in [walk.bones['foot.L']] + list(walk.bones['foot.L'].children_recursive) if b.name in Y}
                walk.leg_to('L', hip, ankle + Vector((PLANK_OUT_LEFT_FOOT * CELL * k, 0, 0)), pole, Y)
                at = Y['shin.L'] @ head['foot.L']
                was = feet['foot.L']
                move = Matrix.Translation(at - was @ head['foot.L'])
                for nm, M in feet.items():
                    Y[nm] = move @ M
    if name in _extra_drops:   # (getting up: the shoulders down where the bend can't keep the hands in reach, _plan_hands)
        drops, n = _extra_drops[name]
        f = min(max(t, 0.0), 1.0) * n
        i = min(int(f), n - 1)
        u = f - i
        for sd in 'LR':
            deg = drops[sd][i] * (1 - u) + drops[sd][i + 1] * u
            if deg > 1e-4:
                sh, ua = 'shoulder.' + sd, 'upper_arm.' + sd
                pivot = X[sh] @ head[sh]
                axis = (X[sh] @ head[ua] - pivot).cross(_p2['palms'][sd] - pivot)
                if axis.length > 1e-9:
                    turn_branch(X, sh, about(pivot, axis.normalized(), deg))
    if not hands:
        return X, {}
    if PLANK_HAND_STEPS:
        _stepped_hands(name, t, time, X, R, planted)
        return X, {}
    # The hands: as the take's while up; flat on the floor where they land (the take's palm moved down onto it), slid
    # along the floor toward under the shoulder if it is out of reach there (never lifted), and onto the hold's pinned
    # places as the hold takes over.
    if planted > 0.0:
        for s in 'LR':
            hn = 'hand.' + s
            raw_palm = R[hn] @ head[hn].lerp(tail[hn], 0.5)
            floor = Vector((raw_palm.x, raw_palm.y, FLOOR[0] * CELL))
            at = raw_palm.lerp(floor, planted).lerp(_p2['palms'][s], w)
            if planted >= 1.0:
                at = _within_reach(X, s, at)
            _palm_place(X, s, at, facing_down=planted, R=R)
    return X, {}


# Hands that stay where they are put (Maru, 2026-12-12: on the way down the palms slid forward along the mat, and on
# the way up both jumped off it before the body went down). Getting down, the take's hands come down while the chibi's
# shoulders are still too high for its short arms to reach the mat (0.40 cells up as the take's hands touch, 1.29 of
# the arm's reach), so the hands reach out through the air to the hold's places and touch down once, there, as those
# come in reach; they never slide. Getting up, the hold's places go out of reach only while the upper body rises before
# it goes down (2.7 to 3.5 s, up to 1.29 of the reach), so there the upper body is bent down at the hips as far as the
# arms need (_hinge_needed, blurred), and the hands stay on their places until they go out of reach for good, then go
# back to the take's hands, lifting PLANK_STEP_LIFT cells. Planned once a transition from the body without its hands
# (_transition(hands=False)). PLANK_HAND_STEPS False: the hands as before.
PLANK_HAND_STEPS = True
PLANK_REACH_IN = 0.6        # seconds the hands take reaching through the air to their places before touching down
PLANK_THROUGH_RIG = True     # hands placed through the rig's own helpers (_through_rig)
PLANK_RIG_PASSES = 4
PLANK_PLANT_AT = 0.5        # how far down the take's hands are (_planted) when they are planted on the hold's places
PLANK_STEP_LIFT = 0.05
PLANK_LEAVE = 0.35          # seconds a hand takes to go from its place back to the take's hand
PLANK_OUT_FREE = 3.6        # seconds into getting up after which the hands may leave (before it they are bent for)
_hand_plans = {}
_extra_tips = {}
_extra_drops = {}
PLANK_SHOULDER_MOST = 25.0  # degrees a collarbone may be turned down getting up
PLANK_OUT_LEFT_FOOT = 0.09  # cells the left foot lands further left getting up onto one knee (0: as the take)
PLANK_OUT_KNEE_OUT = 0.3    # the knee's aim leant that much (of its length) to the left with it
PLANK_OUT_FOOT_FROM, PLANK_OUT_FOOT_TO = 5.1, 5.5   # seconds it moves out over (the foot up and over to its place)


def _trans(name, t, hands=True):
    """The getting down or up named, at t through it: the plank's (_transition) or the push-up's (_push_transition)."""
    return _push_transition(t, hands=hands) if name == 'gym_pushup_in' else _transition(name, t, hands=hands)


def _places(name):
    """{side: palm place on the mat} the hands are planted on in the hold the transition named meets."""
    return {s: _pin['palm_' + s] for s in 'LR'} if name == 'gym_pushup_in' else _p2['palms']


def _reach_by_body(name, ts, n, frames, palms):
    """Over frames (indices of ts), the upper body bent down at the hips as far as the arms need to reach the hold's
    places (_hinge_needed, up to PLANK_TIP_MOST and the chest's clearance), then each collarbone turned down for what is
    still short (walk.drop_shoulder): both widened and blurred, so they come and go smoothly (_extra_tips,
    _extra_drops). Returns the bodies as they then are."""
    frames = set(frames)
    bodies = [_trans(name, t, hands=False)[0] for t in ts]
    reach = lambda k, side: _wrist_share(bodies[k], side, palms[side])
    extra = [max(0.0, _hinge_needed(bodies[k], palms)) if k in frames and max(reach(k, 'L'), reach(k, 'R')) > PLANK_REACH else 0.0
             for k in range(n + 1)]
    _hand_plans[name] = 'planning'
    total = [0.0] * (n + 1)
    for _ in range(3):   # (again from the bent body, for what the blur took off the top)
        wide = [max(extra[max(0, k - 6):k + 7]) for k in range(n + 1)]
        total = [a + b for a, b in zip(total, _mean_blur(wide, 6))]
        _extra_tips[name] = (total, n)
        bodies = [_trans(name, t, hands=False)[0] for t in ts]
        extra = [max(0.0, _hinge_needed(bodies[k], palms)) if k in frames and max(reach(k, 'L'), reach(k, 'R')) > PLANK_REACH
                 else 0.0 for k in range(n + 1)]
        if max(extra) < 0.2:
            break
    drops = {}
    for sd in 'LR':
        need = [0.0] * (n + 1)
        for k in frames:
            if _wrist_share(bodies[k], sd, palms[sd]) > PLANK_REACH:
                need[k] = walk.drop_shoulder(dict(bodies[k]), sd, palms[sd], PLANK_SHOULDER_MOST)[0] * 1.15
        wide = [max(need[max(0, k - 6):k + 7]) for k in range(n + 1)]
        drops[sd] = _mean_blur(wide, 6)
    _extra_drops[name] = (drops, n)
    bodies = [_trans(name, t, hands=False)[0] for t in ts]
    print('PLANK hands %s: upper body bent down at most %.1f degrees more, shoulders turned down at most L %.1f R %.1f; '
          'worst reach over those frames L %.3f R %.3f' % (name, max(total), max(drops['L']), max(drops['R']),
          max(_wrist_share(bodies[k], 'L', palms['L']) for k in frames), max(_wrist_share(bodies[k], 'R', palms['R']) for k in frames)))
    return bodies


def _plan_hands(name):
    """{side: {'touch' or 'leave': seconds}} and the upper body's extra bend and the shoulders' drops a frame
    (_extra_tips, _extra_drops) that keep the hands' places in reach while they are on them."""
    if name in _hand_plans:
        return _hand_plans[name]
    secs = _p2['secs_' + name]
    n = int(round(secs * 24))
    ts = [f / n for f in range(n + 1)]
    bodies = [_trans(name, t, hands=False)[0] for t in ts]
    palms = _places(name)
    reach = lambda k, side: _wrist_share(bodies[k], side, palms[side])
    plan = {}
    if name in ('gym_plank_in', 'gym_pushup_in'):   # (the push-up's getting down the same way, 2026-12-13: its hands slid forward)
        # Planted on the hold's places as soon as the take's hands come down (Maru, 2026-12-13: touching down later, once
        # in reach, the arms stayed bent and he floated): from then until the places are in reach of themselves, the
        # upper body bent down and the shoulders dropped to reach them.
        k0 = next(k for k in range(n + 1) if _planted(name, ts[k]) >= PLANK_PLANT_AT)
        kr = max(next((k for k in range(k0, n + 1) if reach(k, side) <= PLANK_REACH), n) for side in 'LR')
        if kr > k0:
            bodies = _reach_by_body(name, ts, n, range(k0, kr + 1), palms)
        # (crouched as the take's hands come down, the places are further ahead than the short arms reach however far he
        # bends, the chest's clearance off the mat stopping the bend: so down on them at the first frame they are in reach)
        kt = next((k for k in range(k0, n + 1) if max(_wrist_share(bodies[k], sd, palms[sd]) for sd in 'LR') <= 1.0), kr)
        for side in 'LR':
            plan[side] = {'touch': ts[kt] * secs, 'leave': None}
    else:
        free = int(PLANK_OUT_FREE / secs * n)
        bodies = _reach_by_body(name, ts, n, range(free), palms)
        for side in 'LR':
            kl = next((k for k in range(free, n + 1) if _wrist_share(bodies[k], side, palms[side]) > PLANK_REACH), n)
            plan[side] = {'touch': None, 'leave': ts[kl] * secs}
    for side in 'LR':
        print('PLANK hands %s %s: %s' % (name, side, plan[side]))
    _hand_plans[name] = plan
    return plan


def _extra_tip(name, t, table=None):
    e = (_extra_tips if table is None else table).get(name)
    if not e:
        return 0.0
    vals, n = e
    f = min(max(t, 0.0), 1.0) * n
    i = min(int(f), n - 1)
    u = f - i
    return vals[i] * (1 - u) + vals[i + 1] * u


def _stepped_hands(name, t, time, X, R, planted):
    plan = _plan_hands(name)
    wants = {}
    floor_z = FLOOR[0] * CELL
    for side in 'LR':
        hn = 'hand.' + side
        P = plan[side]
        place = _places(name)[side]
        raw_palm = R[hn] @ head[hn].lerp(tail[hn], 0.5)
        if P['touch'] is not None:
            if time >= P['touch']:
                at, down = place, 1.0
            else:
                u = (time - (P['touch'] - PLANK_REACH_IN)) / PLANK_REACH_IN
                if u <= 0.0:
                    continue
                u = ease(u)
                at = raw_palm.lerp(place, u)
                down = u
        else:
            if time <= P['leave']:
                at, down = place, 1.0
            else:
                u = min((time - P['leave']) / PLANK_LEAVE, 1.0)
                if u >= 1.0:
                    continue
                at = place.lerp(raw_palm, ease(u)) + Vector((0, 0, PLANK_STEP_LIFT * CELL * math.sin(math.pi * u)))
                down = 1.0 - ease(u)
        _palm_place(X, side, at, facing_down=down, R=R)
        wants[side] = (at, down)
    _through_rig(X, wants, R)


def _through_rig(X, wants, R):
    """The hands put where wanted on the rig itself (as the export and the game pose it): the v2 rig's helpers move the
    shoulder joint as the arm swings (the shoulder's lift and rhythm), which carried a hand planted on the mat 0.03 to
    0.05 cells up and down (Maru, 2026-12-13: he floated). Posed, the wrist's miss measured and the aim shifted by it,
    a few times over. wants: {side: (palm place, how flat on the floor)}."""
    if not PLANK_THROUGH_RIG or not wants or bpy.context.scene is None:
        return
    held = walk.HANDS_HELD
    walk.HANDS_HELD = walk.hands_held('gym_plank')
    try:
        shift = {sd: Vector() for sd in wants}
        goal = {sd: X['hand.' + sd] @ head['hand.' + sd] for sd in wants}   # (the wrist where the placing put it, before the rig)
        for _ in range(PLANK_RIG_PASSES):
            walk.apply_pose(X)
            bpy.context.view_layer.update()
            worst = 0.0
            for sd, (at, down) in wants.items():
                hn = 'hand.' + sd
                miss = goal[sd] - walk.arm.pose.bones[hn].head
                worst = max(worst, miss.length)
                shift[sd] += miss
                _palm_place(X, sd, at + shift[sd], facing_down=down, R=R)
            if worst < 0.001 * CELL:
                break
    finally:
        walk.HANDS_HELD = held


def _hinged(X, deg):
    """The upper body (from the waist up, arms and head with it) bent down deg degrees at the hips: the legs and feet
    stay where the take has them."""
    Y = dict(X)
    turn_branch(Y, SPINE, about(X[SPINE] @ head[SPINE], Vector((1, 0, 0)), deg))
    for name, leader in walk.FOLLOW.items():
        if leader in Y and leader != HIPS:
            Y[name] = Y[leader]
    return Y


def _hinge_needed(X, palms):
    """Degrees the upper body must bend down at the hips for both arms to reach their palms (PLANK_REACH), no further than
    PLANK_TIP_MOST nor than keeps the chest and head off the mat (PLANK_CHEST_CLEAR)."""
    def worst(Y):
        return max(_wrist_share(Y, s, palms[s]) for s in 'LR')
    def clear(Y):
        return lowest(Y, only=('spine.00', 'breast', 'shoulder')) / CELL - FLOOR[0]
    if clear(X) < PLANK_CHEST_CLEAR:
        # Lying down, the chibi's big head and chest would go into the mat: the upper body raised at the hips instead.
        lo, hi = -40.0, 0.0
        for _ in range(20):
            mid = (lo + hi) / 2
            if clear(_hinged(X, mid)) < PLANK_CHEST_CLEAR:
                hi = mid
            else:
                lo = mid
        return lo
    if worst(X) <= PLANK_REACH:
        return 0.0
    lo, hi = 0.0, PLANK_TIP_MOST
    for _ in range(20):
        mid = (lo + hi) / 2
        Y = _hinged(X, mid)
        if worst(Y) > PLANK_REACH and clear(Y) > PLANK_CHEST_CLEAR:
            lo = mid
        else:
            hi = mid
    return lo


def _hinge_cap(X):
    """The most the upper body may bend down at the hips (degrees; less than 0 means it must be raised) and keep its
    chest and head PLANK_CHEST_CLEAR off the mat."""
    def clear(Y):
        return lowest(Y, only=('spine.00', 'breast', 'shoulder')) / CELL - FLOOR[0]
    lo, hi = -40.0, PLANK_TIP_MOST
    if clear(_hinged(X, hi)) >= PLANK_CHEST_CLEAR:
        return hi
    for _ in range(20):
        mid = (lo + hi) / 2
        if clear(_hinged(X, mid)) >= PLANK_CHEST_CLEAR:
            lo = mid
        else:
            hi = mid
    return lo


def _mean_blur(vals, w):
    n = len(vals)
    return [sum(vals[min(max(i + k, 0), n - 1)] for k in range(-w, w + 1)) / (2 * w + 1) for i in range(n)]


def _within_reach(X, side, at):
    """A palm flat on the floor at at, slid along the floor toward the point under the shoulder until the arm reaches
    it (PLANK_REACH), so a planted hand never has to lift."""
    if _wrist_share(X, side, at) <= PLANK_REACH:
        return at
    sh = shoulder(X, side)
    under = Vector((sh.x, sh.y, at.z))
    lo, hi = 0.0, 1.0
    for _ in range(25):
        mid = (lo + hi) / 2
        if _wrist_share(X, side, at.lerp(under, mid)) > PLANK_REACH:
            lo = mid
        else:
            hi = mid
    return at.lerp(under, hi)


def plank_in_at(t):
    return _transition('gym_plank_in', t)


def plank_out_at(t):
    return _transition('gym_plank_out', t)


def plank_full_at(t):
    """Getting down, the hold once round, getting up: for the video."""
    a, h, b = _p2['secs_gym_plank_in'], _p2['n'] / 30.0, _p2['secs_gym_plank_out']
    s = t * (a + h + b)
    if s < a:
        return plank_in_at(s / a)
    if s < a + h:
        return plank2_at((s - a) / h)
    return plank_out_at((s - a - h) / b)


# ---- push-ups: the board let down on its toes and back up, the palms pinned where the top put them.
PUSH_SECONDS = 2.0          # a rep (Rimbody counts its own; ours needn't match)
PUSH_DOWN = (0.10, 0.55)    # the share of the loop the lowering takes (from, to)
PUSH_UP = (0.62, 0.95)      # ... and the press back up: quicker than the lowering, as one presses
PUSH_HEAD_CLEAR = 0.025     # cells between the head and the floor at the bottom (the depth is cut to keep it)
PUSH_ELBOW_WAY = (0.7, 1.0, 0.0)   # world (x by side): at the bottom the elbows go back and out (about 45 degrees)
PUSH_HEAD_DOWN_UP = 14.0    # degrees more lift of the head at the bottom, to keep the face off the floor
PUSH_DEPTH = [None]         # the bottom's tilt (degrees), worked out by push_setup


def _push_pose(depth, palms, sag=0.0):
    """The board depth of the way from the top (0) to the bottom (1), the palms pinned; sag degrees let down at the
    waist (- piked)."""
    top, bottom = PLANK_TILT[0], PUSH_DEPTH[0]
    tilt = top + (bottom - top) * depth
    X = _board(tilt, lift_head=PLANK_HEAD_UP + PUSH_HEAD_DOWN_UP * depth, sag=sag)
    over = 0.0
    for side, sign in (('L', 1), ('R', -1)):
        f = Vector((sign * PLANK_FINGERS[0], PLANK_FINGERS[1], PLANK_FINGERS[2]))
        way = Vector(PLANK_ELBOW_WAY).lerp(Vector(PUSH_ELBOW_WAY), depth)
        pole = X[CHEST_BONE].to_3x3().inverted() @ Vector((sign * way.x, way.y, way.z))
        over = max(over, palm_down(X, side, palms[side], f, pole, curl=0.08))
    return X, over


def push_setup():
    plank_setup()
    X = _board(PLANK_TILT[0])
    _, palms = _board_arms(X)
    PUSH_PALMS.clear()
    PUSH_PALMS.update(palms)
    # The bottom: tipped further until the head would come within PUSH_HEAD_CLEAR of the floor, or the chest would.
    lo, hi = PLANK_TILT[0], 89.0
    for _ in range(30):
        mid = (lo + hi) / 2
        PUSH_DEPTH[0] = mid
        Y, _ = _push_pose(1.0, palms)
        clear = min(lowest(Y, only=('spine.006', 'spine.005', 'spine.004')) / CELL,
                    lowest(Y, only=('spine.002', 'spine.003')) / CELL) - FLOOR[0]
        if clear > PUSH_HEAD_CLEAR:
            lo = mid
        else:
            hi = mid
    PUSH_DEPTH[0] = lo
    Y, over = _push_pose(1.0, palms)
    print('GYM push-up: top tilt %.1f, bottom %.1f degrees; elbows at the bottom %.0f/%.0f degrees, overreach %.4f'
          % (PLANK_TILT[0], lo, elbow_bend(Y, 'L'), elbow_bend(Y, 'R'), over / CELL))


PUSH_PALMS = {}


def push_depth(t):
    a0, a1 = PUSH_DOWN
    b0, b1 = PUSH_UP
    if t < a0:
        return 0.0
    if t < a1:
        return ease((t - a0) / (a1 - a0))
    if t < b0:
        return 1.0
    if t < b1:
        return 1.0 - ease((t - b0) / (b1 - b0))
    return 0.0


def pushup_at(t):
    X, _ = _push_pose(push_depth(t), PUSH_PALMS)
    return X, {}


# ---- the push-up from the take (2026-12-08, Maru: use the take's dip and play it back for the press). pushup_04.csv's
# one slow lowering (gym_pushup_dip_clip.json: import_take.py ... pushup_04.csv 6.0 10.0 --as gym_pushup_dip --once:
# the hips 0.61 m to 0.30 m; the head and chest trackers lost all through it and carried with the hips, so the trunk is
# the take's stiff line), played sped up for the lowering and backwards, quicker, for the press. The retargeted body
# can't be used as it is (its arms short of the floor: bent at the top, the head low), so the procedural push-up's fit
# is kept (the plank on straight arms at the top, the palms pinned, the bottom where the head and chest just clear the
# mat) and the take gives it: how far down the body has pitched at each moment (the line from the balls of the feet to
# the shoulders, scaled so the take's bottom is the chibi's bottom), so the pace and the easing are the take's; and the
# body's line, the bend at the hips (sag or pike) against the take's first frame, laid on at the waist.
PUSHT_DOWN = 1.6            # seconds the lowering takes (the take's took 4: played 2.5 times as fast)
PUSHT_UP = 1.0              # seconds the press takes (the lowering backwards, 4 times as fast)
PUSHT_TOP = 0.0             # seconds held at the top (Maru: none, a gradual slowing and speeding up instead)
PUSHT_BOTTOM = 0.12         # seconds held at the bottom
PUSHT_EASE = 1.0            # share of an ease in and out laid over the take's own pace at each end of a stroke (in full: the press slows to a stop at the top and the lowering speeds up out of it, with no hold)
PUSHT_SETTLE = 0.3          # share of the way down over which the take's bend at the hips fades in
PUSHT_LINE = 1.0            # share of the take's bend at the hips laid on
_pt = {}


def _take_line(u):
    """The take's dip at u: (the pitch of the line from the balls of the feet to the shoulders, degrees down from
    level... as an angle, the bend at the hips, degrees: + the hips let down below the line)."""
    R = _raw('gym_pushup_dip', u)
    balls = (_ball_of(R, 'L') + _ball_of(R, 'R')) / 2
    sh = (shoulder(R, 'L') + shoulder(R, 'R')) / 2
    hip = (R[HIPS] @ head['thigh.L'] + R[HIPS] @ head['thigh.R']) / 2
    line = sh - balls
    pitch = math.degrees(math.atan2(line.z, -line.y))
    a, c = balls - hip, sh - hip
    bend = 180.0 - math.degrees(a.angle(c))
    # Signed: the hips below the line from the balls to the shoulders sag (+), above it pike (-).
    t_ = (hip - balls).dot(line) / line.length_squared
    below = (balls + line * t_).z - hip.z
    return pitch, bend if below > 0 else -bend


def pusht_setup():
    push_setup()
    clip = walk.clip_file('gym_pushup_dip')
    m = clip['frames']
    lines = [_take_line(f / (m - 1)) for f in range(m)]
    p0, b0 = lines[0]
    bottom = min(p for p, _ in lines)
    # The depth: the pitch's drop from the first frame over its whole drop, held from going back up (the take's small
    # wobbles in the pitch would bob the body).
    depth, most = [], 0.0
    for p, _ in lines:
        most = max(most, (p0 - p) / (p0 - bottom))
        depth.append(most)
    # ... which leaves flat spots then steps where it wobbled (a hitch in the press at about 50 degrees of elbow): blurred,
    # the ends kept at 0 and 1.
    depth = _mean_blur(depth, 5)
    lo_, hi_ = depth[0], depth[-1]
    _pt['depth'] = [(v - lo_) / (hi_ - lo_) for v in depth]
    _pt['bend'] = _mean_blur([(b - b0) * PUSHT_LINE for _, b in lines], 3)
    # The elbow's angle by the board's depth (rising steeply out of the top, as a near-straight arm's does), to drive
    # the elbow rather than the body by the take's pace (_push_fit).
    ds = [k / 80 for k in range(81)]
    th, most = [], 0.0
    for d in ds:
        X, _ = _push_pose(d, PUSH_PALMS)
        most = max(most, elbow_bend(X, 'L'))
        th.append(most)
    _pt['elbow'] = (ds, th)
    print('GYM push-up from the take: the take pitched %.1f .. %.1f degrees; its bend at the hips %+.1f .. %+.1f degrees '
          'from its first frame' % (p0, bottom, min(_pt['bend']), max(_pt['bend'])))


def _push_fit(u):
    m = len(_pt['depth'])
    f = min(max(u, 0.0), 1.0) * (m - 1)
    i = min(int(f), m - 2)
    w = f - i
    depth = _pt['depth'][i] * (1 - w) + _pt['depth'][i + 1] * w
    bend = _pt['bend'][i] * (1 - w) + _pt['bend'][i + 1] * w
    # Near the top the arms are all but straight, where a straight arm's elbow swings far for a small move of the
    # shoulder (the bend grows as the square root of the slack): the elbow juddered 2, 12, 14, 9, 3, 11, 23 degrees over
    # the first frames (Maru). So the take's bend at the hips (its small wobbles moved the shoulders) fades in over the
    # first PUSHT_SETTLE of the way down, and the depth is eased out of the top (no speed there), so the elbow opens
    # steadily from straight.
    settle = ease(min(depth / PUSHT_SETTLE, 1.0))
    bend *= settle
    # The take's progress taken as the elbow's (its angle from the top's to the bottom's), and the depth found that
    # gives it: a near-straight arm's elbow swings fast for a little depth, so by depth the elbow snapped into and out
    # of the lockout (steps of 10 degrees a frame at the end of the press).
    # Found with the take's bend at the hips on (it moves the shoulders too), so the elbow is at its angle in every frame.
    ds, th = _pt['elbow']
    want = th[0] + (th[-1] - th[0]) * depth
    if depth <= 0.0:
        X, _ = _push_pose(0.0, PUSH_PALMS, sag=bend)
        return X
    lo, hi = 0.0, 1.0
    for _ in range(18):
        mid = (lo + hi) / 2
        X, _ = _push_pose(mid, PUSH_PALMS, sag=bend)
        if elbow_bend(X, 'L') < want:
            lo = mid
        else:
            hi = mid
    X, _ = _push_pose((lo + hi) / 2, PUSH_PALMS, sag=bend)
    return X


PUSHT_SECONDS = PUSHT_TOP + PUSHT_DOWN + PUSHT_BOTTOM + PUSHT_UP


def pusht_depth(t):
    """The take's dip's place (0 the top, 1 the bottom) at t round a rep."""
    s = t * PUSHT_SECONDS
    def eased(v):
        return v + (ease(v) - v) * PUSHT_EASE
    if s < PUSHT_TOP:
        return 0.0
    s -= PUSHT_TOP
    if s < PUSHT_DOWN:
        return eased(s / PUSHT_DOWN)
    s -= PUSHT_DOWN
    if s < PUSHT_BOTTOM:
        return 1.0
    s -= PUSHT_BOTTOM
    return 1.0 - eased(min(s / PUSHT_UP, 1.0))


def pusht_at(t):
    return _push_fit(pusht_depth(t)), {}




# ===================================================================================== treadmill
# Rimbody_Treadmill (treadmill_name, FaceOpposite: facing the console). The pack's model: belt top 0.114 cells, 1.8 long
# (OBJ z -0.9 .. 0.9), the side rails and console at its +z end. Turned so the console is in front (-y here); the figure
# runs on the spot on the belt, a little behind its middle, at a jog: the run blended TREAD_GAIT of the way from the
# walk (walk.set_gait), its planted feet sliding back at the belt's speed (walk.foot_path's stance), so the stride is the
# belt's. Nothing in walk.py changes: the game's run levels at that blend are the clip.
# Rimbody_Jogging needs no clip of its own: the pawn really runs about the map, and the game's walk-to-run blend by
# speed (WalkFigures.SpeedOf) plays the run level its speed calls for.
TREAD_GAIT = 0.55           # the jog: 0 walks, 1 runs
TREAD_CYCLE = 0.70          # seconds a stride (two steps: about 170 steps a minute)
TREAD_BELT = 0.114          # cells: the belt's top
TREAD_AT = 0.08             # cells: the figure behind the belt's middle (+y), clear of the rails' front ends
TREAD_CYCLES = 3            # strides a loop


def treadmill_at(t):
    saved = {k: getattr(walk, k) for k in walk.RUN}
    walk.set_gait(TREAD_GAIT)
    try:
        X, _ = walk.pose_at((t * TREAD_CYCLES) % 1.0)
    finally:
        for k, v in saved.items():
            setattr(walk, k, v)
    X = walk.moved_all(T(Vector((0, TREAD_AT * CELL, TREAD_BELT * CELL))), X)
    return X, {}


def treadmill_setup():
    saved = {k: getattr(walk, k) for k in walk.RUN}
    walk.set_gait(TREAD_GAIT)
    speed = walk.ground_per_cycle() / CELL / TREAD_CYCLE
    for k, v in saved.items():
        setattr(walk, k, v)
    print('GYM treadmill: the belt at %.2f cells a second (the stride %.2f cells)' % (speed, speed * TREAD_CYCLE))


# ===================================================================================== dumbbells
# Rimbody_Dumbbells and Rimbody_Halteres (bicepcurl_name: one arm at a time; overheadshoulderpress_name: both), upper
# body over the standing idle. The pack's dumbbells model is a pair lying crossed (a handle and two heads each); one
# weight is cut out of it (dumbbell_obj) and put in each fist, the handle through the fist across the palm.
# Its size: one weight of the pack's is 0.75 cells end to end (heads 0.24 cells), twice the chibi's shoulders' width,
# drawn as a carried item at 0.8 of that. DUMBBELL_SCALE makes it a chibi's dumbbell (Maru's call: it is easy to change,
# and unlike the barbell's it fits no building).
DUMBBELL_SCALE = 1.0          # was 0.45 (2026-12-08 night); Maru: full size, as the barbell
DUMBBELL_HANDLE_THIN = 1.0  # (Maru, 2026-12-08: don't shrink the handles; was 0.45) the handle's thickness against the pack's (its heads kept): at full size the pack's handle is
                            # 0.064 cells across, thicker than the chibi's whole fist, so the fingers lay on its side and it
                            # read as leaving the hand (Maru, 2026-12-08); at 0.45 the fist closes round it
DUMBBELL_HANDLE_R = 0.032 * DUMBBELL_HANDLE_THIN   # cells: the handle's half thickness at full size
FIST_PALM = 0.010           # cells from the hand bone's line (at 0.6 of it) out to the palm's skin
FIST_FINGERS = 0.024        # cells along the fingers from that point to the curled fingers' inner face
DUMBBELL_PARTS = (0, 2, 3)  # the handle and heads of one weight, by piece (pieces() numbers them by size, then place)
CURL_SECONDS = 3.2          # a loop: the left arm's curl, then the right's
CURL_DOWN = 8.0             # degrees: the hanging forearm forward of straight down
CURL_UP = 125.0             # degrees at the top (was 138, the forearm up to the shoulder: the full-size weight went into the head)
CURL_ELBOW = (0.08, -0.02)  # cells: the elbow out from under the shoulder and a little forward (was 0.02 out: the full-size weights met)
CURL_OUT = 45.0             # degrees the forearm leans out from the side all through the curl (weights 0.17 cells apart at
                            # the least, was touching; 0.013 into the head at the top, was 0.06)
CURL_LEAN = 3.0             # degrees the trunk sways back as a weight comes up
CURL_CURL = 0.75            # the fist round the handle (share of walk.FIST)
CURL_TURN = 0.35            # share of the lift over which the palm turns from facing in to facing up
CURL_TURN_FROM = 35.0       # degrees of the lift before the palm starts turning: the weight clear of the legs first (Maru,
                            # 2026-12-08: turned beside them, it went 0.028 cells into the thigh; now 0.016 clear)
PRESS_SECONDS = 2.4         # a rep
PRESS_BOTTOM = (0.30, -0.16, 0.80)   # cells from the figure's middle at the floor to the wrist at the bottom (x out by side)
PRESS_TOP = (0.42, -0.20, 0.98)      # ... at the top: up and out past the big head (the arms can't go straight up over it)
PRESS_TURN = 0.0            # degrees the palms are turned from facing in (+ toward facing back)
PRESS_ARC = 0.08            # cells the path bows out past the straight line, most halfway up (out and around the head)
_dumbbell = [None]


def pieces(verts, faces, mats, keep):
    """The faces of the connected pieces keep (numbered by size, largest first, ties by their lowest vertex index)."""
    par = list(range(len(verts)))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for f in faces:
        for v in f[1:]:
            par[find(v)] = find(f[0])
    sizes = {}
    for v in range(len(verts)):
        if any(v in f for f in faces[:0]):
            pass
        sizes.setdefault(find(v), []).append(v)
    used = {find(f[0]) for f in faces}
    order = sorted(used, key=lambda r: (-len(sizes[r]), min(sizes[r])))
    roots = {order[k] for k in keep}
    out = [(f, m) for f, m in zip(faces, mats) if find(f[0]) in roots]
    return [f for f, _ in out], [m for _, m in out]


def dumbbell_obj():
    """One weight out of the pack's pair as an OBJ (written once into the night's preview folder): its handle along x,
    centred on the handle, game units (+y up). Returns the path."""
    if _dumbbell[0]:
        return _dumbbell[0]
    src = os.path.join(PACK, 'Rimbody_Dumbbells.obj')
    verts, faces, mats, cur = [], [], [], None
    for line in open(src):
        t = line.split()
        if not t:
            continue
        if t[0] == 'v':
            verts.append(Vector([float(x) for x in t[1:4]]))
        elif t[0] == 'usemtl':
            cur = t[1]
        elif t[0] == 'f':
            faces.append([int(x.split('/')[0]) - 1 for x in t[1:]])
            mats.append(cur)
    # The handle (stuff) running from -x-z to +x+z and the two heads at those ends.
    par = list(range(len(verts)))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for f in faces:
        for v in f[1:]:
            par[find(v)] = find(f[0])
    groups = {}
    for f, m in zip(faces, mats):
        groups.setdefault(find(f[0]), [set(), m])[0].update(f)
    def mid(vs):
        return sum((verts[v] for v in vs), Vector()) / len(vs)
    handles = [r for r, (vs, m) in groups.items() if m == 'stuff']
    # The handle whose ends are +x+z and -x-z: its points' x and z go together.
    def along(r):
        vs = groups[r][0]
        c = mid(vs)
        return sum((verts[v].x - c.x) * (verts[v].z - c.z) for v in vs)
    handle = max(handles, key=along)
    hc = mid(groups[handle][0])
    heads = [r for r, (vs, m) in groups.items() if m != 'stuff'
             and abs((mid(vs) - hc).x - (mid(vs) - hc).z) < 0.1 and abs(mid(vs).y - hc.y) < 0.06]
    keep = {handle, *heads}
    R = Matrix.Rotation(math.radians(45), 3, 'Y')     # +x+z onto +x
    used = sorted({v for r in keep for v in groups[r][0]})
    index = {v: i + 1 for i, v in enumerate(used)}
    folder = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'previews', 'night_2026-12-08', '2_rimbody', 'props')
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, 'dumbbell_one.obj' if DUMBBELL_HANDLE_THIN == 1.0 else 'dumbbell_one_thin%02d.obj' % round(DUMBBELL_HANDLE_THIN * 100))
    with open(path, 'w') as f:
        f.write('# One weight cut out of the Rimbody meshes pack\'s Rimbody_Dumbbells.obj (a crossed pair), handle along x,'
                ' centred on it (gym_procedural.dumbbell_obj)\n')
        hv = groups[handle][0]
        for v in used:
            p = R @ (verts[v] - hc)
            if v in hv:     # the handle thinned about its own line to fit a chibi's fist (DUMBBELL_HANDLE_THIN)
                p = Vector((p.x, p.y * DUMBBELL_HANDLE_THIN, p.z * DUMBBELL_HANDLE_THIN))
            f.write('v %.5f %.5f %.5f\n' % tuple(p))
        cur = None
        for face, m in zip(faces, mats):
            if find(face[0]) not in keep:
                continue
            if m != cur:
                f.write('usemtl %s\n' % m)
                cur = m
            f.write('f %s\n' % ' '.join(str(index[v]) for v in face))
    print('GYM one dumbbell: %d heads, handle %.2f cells long' % (len(heads), max(abs((R @ (verts[v] - hc)).x) for v in groups[handle][0]) * 2))
    _dumbbell[0] = path
    return path


def live_hand(X, hn):
    """The hand as the rig really poses it (rest to posed, armature space): walk.apply_pose caps the collars and holds
    the arms to a real arm's joints, and the rig's drivers lift a raised shoulder, so a raised hand ends up as much as
    0.09 cells from where X put it (the pressed dumbbells left the hands, Maru 2026-12-08). Leaves X applied."""
    walk.apply_pose(X)
    bpy.context.view_layer.update()
    pb = walk.arm.pose.bones[hn]
    return walk.arm.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted()


def _in_fist(X, side, along=None):
    """Where the handle held in a fist is (cells) and its turn: across the palm, a little out from it toward the
    curled fingers. along: the handle's way (else across the palm, thumb side to little finger)."""
    hn = 'hand.' + side
    sign = 1 if side == 'L' else -1
    d0 = (tail[hn] - head[hn]).normalized()
    n0 = gym_fit._measured_palm()
    n0.x *= -sign
    n0 = (n0 - n0.dot(d0) * d0).normalized()
    H = live_hand(X, hn)
    R = H.to_3x3().normalized()
    fingers, facing = R @ d0, R @ n0
    palm = H @ head[hn].lerp(tail[hn], 0.6)
    # The handle laid on the palm's skin (FIST_PALM out from the bone, measured by slicing the posed hand across the
    # handle), its own radius further out, and back from the curled fingers' inner face by most of that radius, so a
    # thick handle sits against the palm with the fingers round its front, not over them.
    r = DUMBBELL_HANDLE_R * DUMBBELL_SCALE
    centre = palm + facing * (FIST_PALM + r) * CELL + fingers * (FIST_FINGERS - 0.8 * r) * CELL
    x = along if along is not None else fingers.cross(facing).normalized()
    y = facing - facing.dot(x) * x
    y.normalize()
    M = Matrix((x, y.cross(x) * -1, y)).transposed()   # columns: handle (x), up (z) ... any square frame with x on the handle
    # The OBJ's +y (up) is Blender's +z: the dumbbell's heads are boxes, any roll about the handle reads the same.
    out = M.to_4x4()
    out.translation = centre / CELL
    return out @ Matrix.Scale(DUMBBELL_SCALE, 4)


def _arm_circle(X, side, deg):
    """The curling arm: the elbow under the shoulder at the side, the forearm turned deg up from hanging (about the
    figure's side line), the palm facing the way the forearm turns (up, then back toward the shoulder)."""
    sign = 1 if side == 'L' else -1
    sh = shoulder(X, side)
    ua, fa, hn = 'upper_arm.' + side, 'forearm.' + side, 'hand.' + side
    la, lf = (tail[ua] - head[ua]).length, (tail[fa] - head[fa]).length
    elbow = sh + Vector((sign * CURL_ELBOW[0] * CELL, CURL_ELBOW[1] * CELL, 0))
    elbow.z = sh.z - math.sqrt(max(0.0, la * la - (elbow - sh).xy.length_squared))
    a = math.radians(deg)
    # Down, turning forward and up, and leant out from the side by CURL_OUT all the way (out at the bottom and out
    # round the top), so the full-size weights clear the thighs and each other (Maru, 2026-12-08: they clipped).
    way = Vector((sign * math.tan(math.radians(CURL_OUT)), -math.sin(a), -math.cos(a))).normalized()
    up_facing = Vector((0, -math.cos(a), math.sin(a)))   # forward at the bottom, up then back at the top
    # A supinating curl: hanging, the palm faces in (the handle front to back, clear of the thigh), turning palm up
    # over the first CURL_TURN of the lift.
    turn_from = CURL_DOWN + CURL_TURN_FROM
    u = min(1.0, max(0.0, (deg - turn_from) / ((CURL_UP - CURL_DOWN) * CURL_TURN)))
    inward = Vector((-sign, 0, 0))
    facing = inward.lerp(up_facing, ease(u))
    facing = (facing - facing.dot(way) * way).normalized()
    wrist = elbow + way * lf * 0.995
    f = way
    palm = wrist + facing * walk.HAND_HALF * LEG + f * (tail[hn] - head[hn]).length * 0.5
    pole = X[CHEST_BONE].to_3x3().inverted() @ Vector((sign * 0.2, 0.6, -1.0))
    gym_fit.hand_on_measured(side, sign, palm, f, facing, X, pole=pole)
    walk.close_hand(X, side, sign, CURL_CURL)


def curl_lift(u):
    """0 .. 1 .. 0 over one curl: up in 40% of it, a short squeeze, down slower."""
    if u < 0.08:
        return 0.0
    if u < 0.42:
        return ease((u - 0.08) / 0.34)
    if u < 0.5:
        return 1.0
    if u < 0.92:
        return 1.0 - ease((u - 0.5) / 0.42)
    return 0.0


def curl_at(t):
    lifts = {'L': curl_lift((t * 2) if t < 0.5 else 0.0), 'R': curl_lift((t * 2 - 1) if t >= 0.5 else 0.0)}
    X, _ = walk.stand_at(t)
    lean = CURL_LEAN * max(lifts.values())
    turn_branch(X, SPINE, about(X[SPINE] @ head[SPINE], Vector((1, 0, 0)), -lean))
    for name, leader in walk.FOLLOW.items():
        X[name] = X[leader]
    moving = {}
    for side in ('L', 'R'):
        _arm_circle(X, side, CURL_DOWN + (CURL_UP - CURL_DOWN) * lifts[side])
    for side in ('L', 'R'):     # (after both arms: the posed rig's hands are read, with the whole pose set)
        moving['db' + side] = (dumbbell_obj(), _in_fist(X, side))
    return X, moving


def press_at(t):
    u = curl_lift(t)
    X, _ = walk.stand_at(t)
    moving = {}
    for side, sign in (('L', 1), ('R', -1)):
        b, top = Vector(PRESS_BOTTOM), Vector(PRESS_TOP)
        w = b.lerp(top, u) + Vector((PRESS_ARC * math.sin(math.pi * u), 0, 0))
        wrist = C(sign * w.x, w.y, w.z)
        hn = 'hand.' + side
        # Palms in (a neutral grip: the handles front to back, clear of the head), the fingers up.
        # The palm turned PRESS_TURN about the upright (+ back): the handle's back end out from the big head, its
        # front end ahead of the face.
        a = math.radians(PRESS_TURN)
        facing = Vector((-sign * math.cos(a), math.sin(a), 0))
        f = Vector((0, 0, 1))
        palm = wrist + facing * walk.HAND_HALF * LEG + f * (tail[hn] - head[hn]).length * 0.5
        pole = X[CHEST_BONE].to_3x3().inverted() @ Vector((sign * 1.0, 0.3, -0.6))
        gym_fit.hand_on_measured(side, sign, palm, f, facing, X, pole=pole)
        walk.close_hand(X, side, sign, CURL_CURL)
    for side in ('L', 'R'):     # (after both arms: the posed rig's hands are read, with the whole pose set)
        moving['db' + side] = (dumbbell_obj(), _in_fist(X, side))
    return X, moving


# ===================================================================================== weight bench
# Rimbody_WeightBench (benchpress_name, LyingFrontSame). The pack's bench: pad top 0.668 cells, running OBJ z -0.505 ..
# 0.897, the uprights' hooks at z 0.06 .. 0.125 (the bar's line) from 0.87 to 1.32 high; the pack draws the barbell
# (Rimbody_Barbell.obj, its shaft 0.30 over its origin) at 1.10 resting and up to 1.40, a shaft at 1.40 .. 1.70, which a
# chibi lying on the pad (its shoulders about 0.77 up, its arms 0.31 long) can't reach. So we draw the bar: from on the
# chest to the arms straight (BENCH_REACH of the reach), the hands round it, as the TODO planned (the pack's draw skipped
# while our figure lies there). Lying on the back, head toward the uprights (+y here, the model's +z), the shoulders a
# little past the bar's line so it comes down on the lower chest; the knees up and the feet flat on the pad, as the legs
# (0.52) can't reach the floor from the pad's 0.67.
BENCH_TOP = 0.668           # cells: the pad's top
BENCH_BAR_Y = 0.093         # cells: the bar's line (the hooks), along the bench
BENCH_SHOULDERS = 0.09      # cells: the shoulder joints this far past the bar's line, toward the head
BENCH_GRIP = 1.7            # shoulder widths between the hands (a medium bench grip)
BENCH_REACH = 0.995         # the arms at the top: the wrist this share of the reach from the shoulder (straight)
BENCH_TOUCH = 0.012         # cells: the bar's shaft just over the chest at the bottom
BENCH_FEET = (0.25, 0.22)   # cells: the ankles out from the middle and ahead of the hip joints, on the floor
BENCH_PAD = ((-0.47, 0.365), (0.80, 0.668))   # (along, height) cells: the incline pad's top at its two ends
BENCH_SECONDS = 2.6
BENCH_DOWN = (0.12, 0.52)   # the lowering, slow
BENCH_UP = (0.58, 0.88)     # the press, quicker
BENCH_CURL = 0.55
BAR_SHAFT = 0.06            # cells: half the shaft's thickness
BAR_OBJ = os.path.join(PACK, 'Rimbody_Barbell.obj')
_bench = {}


def pad_top(y):
    """The incline pad's top (cells) at y cells along the bench (the model's z): 0.365 at -0.47 up to 0.668 at 0.80."""
    return BENCH_PAD[0][1] + (y - BENCH_PAD[0][0]) * (BENCH_PAD[1][1] - BENCH_PAD[0][1]) / (BENCH_PAD[1][0] - BENCH_PAD[0][0])


def _lying(nod=0.0):
    """Lying back on the incline pad, head up toward +y: the standing pose turned back to the pad's slope, set so its
    back (arms, head and legs left out) rests on the pad, the shoulders BENCH_SHOULDERS past the bar's line. nod: the
    chin let down toward the chest (degrees), so the big head's back doesn't sink through the pad."""
    slope = math.degrees(math.atan2(BENCH_PAD[1][1] - BENCH_PAD[0][1], BENCH_PAD[1][0] - BENCH_PAD[0][0]))
    X = stance(NARROW=0.8, LEAN=0.0, ARM=0.0)
    X = walk.moved_all(about(Vector((0, 0, 0)), Vector((1, 0, 0)), -(90.0 - slope)), X)
    for bone in (NECK, HEAD):
        turn_branch(X, bone, about(X[bone] @ head[bone], Vector((1, 0, 0)), nod * 0.5))
    for name, leader in walk.FOLLOW.items():
        X[name] = X[leader]
    for _ in range(3):
        sh = (shoulder(X, 'L') + shoulder(X, 'R')) / 2
        X = walk.moved_all(T(Vector((0, (BENCH_BAR_Y + BENCH_SHOULDERS) * CELL - sh.y, 0))), X)
        back = skin(X, skip=('upper_arm', 'forearm', 'hand', 'thumb', 'f_', 'palm', 'spine.006', 'spine.005', 'thigh',
                             'shin', 'foot', 'toe', 'heel'))
        gap = min(p.z / CELL - pad_top(p.y / CELL) for p in back)
        X = walk.moved_all(T(Vector((0, 0, -gap * CELL))), X)
    return X


def _head_gap(X):
    return min(p.z / CELL - pad_top(p.y / CELL) for p in skin(X, only=('spine.006',)))


def _bench_legs(X):
    """The feet flat on the floor either side of the pad, ahead of the hips."""
    for side, sign in (('L', 1), ('R', -1)):
        hip = X[HIPS] @ head['thigh.' + side]
        ankle = Vector((sign * BENCH_FEET[0] * CELL, hip.y - BENCH_FEET[1] * CELL, 0.053 * CELL))
        walk.leg_to(side, hip, ankle, Vector((sign * 0.3, -1.0, 0.6)), X)


def _bench_hands(X, bar):
    """The hands round the bar whose shaft's middle is at bar (Blender units). Returns the overreach."""
    half = BENCH_GRIP * abs(shoulder(X, 'L').x - shoulder(X, 'R').x) / 2
    over = 0.0
    for side, sign in (('L', 1), ('R', -1)):
        at = bar + Vector((sign * half, 0, -(BAR_SHAFT + 0.01) * CELL))     # the palm under the shaft, facing up
        pole = X[CHEST_BONE].to_3x3().inverted() @ Vector((sign * 1.0, -0.3, -1.0))   # the elbows out and down
        over = max(over, grip(X, side, at, Vector((0, 1, 0.3)), Vector((0, -0.25, 1)).normalized(), pole, BENCH_CURL))
    return over


def bench_setup():
    # The nod that lifts the head's back to the back's own level on the pad.
    best = 0.0
    for nod in range(0, 50, 2):
        X = _lying(nod)
        if _head_gap(X) >= -0.005:
            best = nod
            break
        best = nod
    _bench['nod'] = best
    X = _lying(best)
    half = BENCH_GRIP * abs(shoulder(X, 'L').x - shoulder(X, 'R').x) / 2
    # The bottom: the shaft's underside BENCH_TOUCH over the chest's skin under it.
    chest = [p for p in skin(X, only=('spine.002', 'spine.003', 'spine.001', 'breast', 'shoulder'))
             if abs(p.y - BENCH_BAR_Y * CELL) < 0.03 * CELL and abs(p.x) < half]
    low = max(p.z for p in chest) / CELL + BAR_SHAFT + BENCH_TOUCH
    # The top: the arms straight over the shoulders' line.
    reach = reach_of('L')
    # Raised a step at a time until the wrists are BENCH_REACH of the reach from the shoulders.
    hi = low
    for _ in range(40):
        Y = _lying(best)
        bar = Vector((0, BENCH_BAR_Y * CELL, hi * CELL))
        _bench_hands(Y, bar)
        w = Y['hand.L'] @ head['hand.L']
        if (w - shoulder(Y, 'L')).length / reach < BENCH_REACH:
            hi += 0.005
        else:
            break
    _bench['low'], _bench['high'] = low, hi
    print('GYM bench: nod %d degrees, the bar from %.3f to %.3f cells (shaft middle), a %.3f stroke; grip %.3f cells either side'
          % (best, low, hi, hi - low, half / CELL))


def bench_depth(t):
    a0, a1 = BENCH_DOWN
    b0, b1 = BENCH_UP
    if t < a0:
        return 0.0
    if t < a1:
        return ease((t - a0) / (a1 - a0))
    if t < b0:
        return 1.0
    if t < b1:
        return 1.0 - ease((t - b0) / (b1 - b0))
    return 0.0


def bench_at(t):
    X = _lying(_bench['nod'])
    d = bench_depth(t)
    z = _bench['high'] + (_bench['low'] - _bench['high']) * d
    bar = Vector((0, BENCH_BAR_Y * CELL, z * CELL))
    # A breath with the rep: in on the way down, out on the press (the chest lifting a touch).
    _bench_legs(X)
    _bench_hands(X, bar)
    M = Matrix.Translation(bar / CELL) @ Matrix.Translation(Vector((0, 0, -0.30)))
    return X, {'bar': (BAR_OBJ, M)}


# ---- the bench press from the take (2026-12-08 evening, Maru: set it on the weight bench, the start kept as the way
# into the loop): gym_bench (benchbarbell_05.csv, 10.50 .. 16.10 s, one rep) and gym_bench_in (4.5 .. 10.5 s, standing,
# walking up, sitting and lying back, ending on the loop's first frame). The performer lay on something flat with the
# feet up on it; the head and hips trackers were lost against it (carried with the chest). Laid on the pack's incline
# by one rigid turn and move for the whole loop: turned so the trunk (hips to neck) runs up the pad's slope toward the
# uprights, the chest facing up, the shoulders BENCH_SHOULDERS past the bar's line, the hips over the middle, lowered
# until the back rests on the pad in every frame; the head tipped forward if it would sink into the pad; the feet flat
# on the floor either side (_bench_legs). The bar follows the hands, its shaft in both palms. The way in is turned the
# same way about the upright, and laid onto the incline by how far the trunk has tipped back from upright; the bar
# waits on the rack's lowest hooks until the hands come up to it.
BENCH_TAKE_SHOULDERS = 0.0  # cells the shoulders are past the bar's line (Maru, 2026-12-09: the body shifted down the bench
                            # so the shoulders sit under the bar and the arms push straight out; was BENCH_SHOULDERS 0.09)
RACK_Z = 0.95               # cells: the bar's shaft middle resting on the rack's lowest hooks (0.865 .. 0.951)
BENCH_TAKE_SAMPLES = 24     # frames of the loop the placing is worked out over
BENCH_TAKE_CURL = 0.6       # the fingers round the shaft (share of walk.FIST)
BENCH_TAKE_TAKE = 0.6       # seconds over which the bar comes off the hooks into the hands at the end of the way in
BENCH_ARMS_AT = 3.0         # seconds into the way in when the hands start up to the racked bar (lying by then)
BENCH_ARMS_SECONDS = 0.8    # seconds they take to get there
_bench_take = {}


def _trunk_frame(X):
    """The trunk's way (hips to neck) and the chest's front, unit, armature space."""
    a = (X[NECK] @ head[NECK] - X[HIPS] @ head[HIPS]).normalized()
    f = X[CHEST_BONE].to_3x3().normalized() @ Vector((0, -1, 0))
    f = (f - f.dot(a) * a).normalized()
    return a, f


def _frame_turn(a, f, A, F):
    """The turn taking the frame (a, f) onto (A, F)."""
    src = Matrix((a, f, a.cross(f))).transposed()
    dst = Matrix((A, F, A.cross(F))).transposed()
    return dst @ src.transposed()


def bench_take_setup():
    clip = _take_clip('gym_bench')
    n = BENCH_TAKE_SAMPLES
    poses = [walk.mocap_at(clip, i / n, Quaternion()) for i in range(n)]
    a = sum((_trunk_frame(X)[0] for X in poses), Vector()).normalized()
    f = sum((_trunk_frame(X)[1] for X in poses), Vector()).normalized()
    f = (f - f.dot(a) * a).normalized()
    s = math.atan2(BENCH_PAD[1][1] - BENCH_PAD[0][1], BENCH_PAD[1][0] - BENCH_PAD[0][0])
    A = Vector((0, math.cos(s), math.sin(s)))
    F = Vector((0, -math.sin(s), math.cos(s)))
    R = _frame_turn(a, f, A, F)
    # The turn about the upright alone (the trunk's way flattened onto +y), for the way in.
    ah = Vector((a.x, a.y, 0)).normalized()
    yaw = -math.degrees(math.atan2(-ah.x, ah.y))     # (the turn taking ah onto +y; the other sign spun the way in round)
    Ry = Matrix.Rotation(math.radians(yaw), 3, 'Z')
    M = R.to_4x4()
    placed = [walk.moved_all(M, X) for X in poses]
    sh = sum(((shoulder(X, 'L') + shoulder(X, 'R')) / 2 for X in placed), Vector()) / n
    hips = sum((X[HIPS] @ head[HIPS] for X in placed), Vector()) / n
    move = Vector((-hips.x, (BENCH_BAR_Y + BENCH_TAKE_SHOULDERS) * CELL - sh.y, 0))
    skip = ('upper_arm', 'forearm', 'hand', 'thumb', 'f_', 'palm', 'spine.006', 'spine.005', 'thigh', 'shin', 'foot',
            'toe', 'heel')
    gap = min(min(p.z / CELL - pad_top(p.y / CELL) for p in skin(walk.moved_all(T(move), X), skip=skip)) for X in placed)
    move.z = -gap * CELL
    M = T(move) @ M
    # The nod that keeps the head's back off the pad.
    nod = 0
    for nod in range(0, 50, 2):
        worst = 0.0
        for X in poses[::4]:
            Y = walk.moved_all(M, X)
            for bone in (NECK, HEAD):
                turn_branch(Y, bone, about(Y[bone] @ head[bone], Vector((1, 0, 0)), nod * 0.5))
            worst = min(worst, _head_gap(Y))
        if worst >= -0.005:
            break
    # The way in's own ground place: the loop's import re-centres its hips' path, so the two clips sit apart on the
    # ground (0.8 cells) though their poses meet; the way in is moved across to end where the loop starts.
    a = _take_clip('gym_bench_in')
    Xa = walk.mocap_at(a, (a['frames'] - 1) / a['frames'], Quaternion())
    d = poses[0][HIPS] @ head[HIPS] - Xa[HIPS] @ head[HIPS]
    d.z = 0.0
    _bench_take.update(M=M, R=R, Ry=Ry, nod=nod, in_move=T(d))
    X = walk.moved_all(M, poses[0])
    bar = _bar_in_hands(X)[0] / CELL
    print('GYM bench take: turned %.0f degrees about the upright; lowered %.3f cells onto the pad; nod %d; the bar at '
          'the loop\'s start %.3f up (the hooks %.2f)' % (yaw, gap, nod, bar.z, RACK_Z))


def _bar_in_hands(X):
    """The bar's shaft middle (Blender units) and its way, from the two palms: each palm's place for a handle of the
    shaft's thickness (as _in_fist), averaged; the way from the right hand's to the left's."""
    r = BAR_SHAFT
    at = {}
    for side, sign in (('L', 1), ('R', -1)):
        hn = 'hand.' + side
        d0 = (tail[hn] - head[hn]).normalized()
        n0 = gym_fit._measured_palm()
        n0.x *= -sign
        n0 = (n0 - n0.dot(d0) * d0).normalized()
        R3 = X[hn].to_3x3().normalized()
        palm = X[hn] @ head[hn].lerp(tail[hn], 0.6)
        at[side] = palm + R3 @ n0 * (FIST_PALM + r) * CELL + R3 @ d0 * (FIST_FINGERS - 0.8 * r) * CELL
    way = at['L'] - at['R']
    return (at['L'] + at['R']) / 2, way.normalized()


def _bar_matrix(centre, way):
    x = way.normalized()
    z = Vector((0, 0, 1)) - x * x.z
    z.normalize()
    R3 = Matrix((x, z.cross(x), z)).transposed()
    return Matrix.Translation(centre / CELL) @ R3.to_4x4() @ Matrix.Translation(Vector((0, 0, -0.30)))


def _on_bench(X, w=1.0):
    """X laid on the bench by w of the placing (1: the loop's; the turn about the upright is always taken whole)."""
    M = _bench_take['M']
    if w >= 1.0:
        Y = walk.moved_all(M, X)
    else:
        Ry, R = _bench_take['Ry'], _bench_take['R']
        rest = (R @ Ry.inverted()).to_quaternion()
        Rw = Quaternion().slerp(rest, w).to_matrix() @ Ry
        full = walk.moved_all(M, X)
        part = walk.moved_all(Rw.to_4x4(), X)
        # Put where the full placing puts it in plan, and that far down only by w.
        hp_full, hp_part = full[HIPS] @ head[HIPS], part[HIPS] @ head[HIPS]
        d = hp_full - hp_part
        d.z *= w
        Y = walk.moved_all(T(d), part)
    nod = _bench_take['nod'] * w
    for bone in (NECK, HEAD):
        turn_branch(Y, bone, about(Y[bone] @ head[bone], Vector((1, 0, 0)), nod * 0.5))
    return Y


def _bench_take_limbs(X, w=1.0):
    """The feet planted on the floor by w (else as the take has them), the fingers round the bar."""
    if w > 0:
        take_ankles = {s: X['foot.' + s] @ head['foot.' + s] for s in ('L', 'R')}
        for side, sign in (('L', 1), ('R', -1)):
            hip = X[HIPS] @ head['thigh.' + side]
            floor = Vector((sign * BENCH_FEET[0] * CELL, hip.y - BENCH_FEET[1] * CELL, 0.053 * CELL))
            ankle = take_ankles[side].lerp(floor, w)
            walk.leg_to(side, hip, ankle, Vector((sign * 0.3, -1.0, 0.6)), X)


BENCH_BAR_FRAMES = 48       # the bar's path is worked out on this many frames round the loop
BENCH_BAR_BLUR = 4          # frames each way of its blur (twice)


def _bench_bar_plan():
    """The bar's path round the loop (Maru, 2026-12-08: level and smooth, as the deadlift's): the take's hands' bar
    middle each frame, centred across the bench (x 0) and kept level (it lies along x), its height and place along
    the bench blurred round the loop; and the grip's half width, the take's mean."""
    n = BENCH_BAR_FRAMES
    clip = _take_clip('gym_bench')
    cs, halves = [], []
    for i in range(n):
        X = _on_bench(walk.mocap_at(clip, i / n, Quaternion()))
        c, way = _bar_in_hands(X)
        cs.append(Vector((0.0, c.y, c.z)))
        halves.append(abs((X['hand.L'] @ head['hand.L']).x - (X['hand.R'] @ head['hand.R']).x) / 2)
    for _ in range(2):
        cs = [sum((cs[(i + k) % n] for k in range(-BENCH_BAR_BLUR, BENCH_BAR_BLUR + 1)), Vector()) / (2 * BENCH_BAR_BLUR + 1)
              for i in range(n)]
    _bench_take['half'] = sum(halves) / n
    # Magnified to a full press (Maru, 2026-12-09): the take's stroke on the chibi is short (0.07 cells, its arms never
    # straighten), so the bottom is kept and the rest stretched until the arms are straight at the top
    # (BENCH_REACH of the reach from the shoulders).
    lo = min(c.z for c in cs)
    hi = max(c.z for c in cs)
    X = _on_bench(walk.mocap_at(clip, 0.0, Quaternion()))
    top = max(cs, key=lambda c: c.z)
    z = top.z
    slope0 = math.atan2(BENCH_PAD[1][1] - BENCH_PAD[0][1], BENCH_PAD[1][0] - BENCH_PAD[0][0])
    sh0 = (shoulder(X, 'L') + shoulder(X, 'R')) / 2
    for _ in range(80):
        Y = {k: m.copy() for k, m in X.items()}
        _bench_take_hands(Y, Vector((0, sh0.y - (z - sh0.z) * math.tan(slope0), z)))
        w = Y['hand.L'] @ head['hand.L']
        if (w - shoulder(Y, 'L')).length / reach_of('L') >= BENCH_REACH:
            break
        z += 0.005 * CELL
    k = (z - lo) / max(hi - lo, 1e-6)
    # Straight out from the shoulders: along the pad's upright line through their middle (its slope's normal), so
    # the arms push square to the body (they had pushed 16 to 25 degrees toward the feet).
    slope = math.atan2(BENCH_PAD[1][1] - BENCH_PAD[0][1], BENCH_PAD[1][0] - BENCH_PAD[0][0])
    shs = [(shoulder(Y, 'L') + shoulder(Y, 'R')) / 2 for Y in (_on_bench(walk.mocap_at(clip, i / n, Quaternion()))
                                                             for i in range(0, n, 6))]
    sh = sum(shs, Vector()) / len(shs)
    out = []
    for c in cs:
        zz = lo + (c.z - lo) * k
        out.append(Vector((0.0, sh.y - (zz - sh.z) * math.tan(slope), zz)))
    cs = out
    _bench_take['magnify'] = k
    _bench_take['bar'] = cs
    print('GYM bench take bar: %.3f .. %.3f cells up (shaft middle), the take stroke magnified %.1f times; grip %.3f '
          'either side' % (min(c.z for c in cs) / CELL, max(c.z for c in cs) / CELL, k, _bench_take['half'] / CELL))


def _bench_bar_at(t):
    if 'bar' not in _bench_take:
        _bench_bar_plan()
    cs = _bench_take['bar']
    n = len(cs)
    u = (t % 1.0) * n
    i = int(u)
    return cs[i % n].lerp(cs[(i + 1) % n], u - i)


def _bench_take_hands(X, bar):
    """Each palm under the level bar at the take's grip width, facing up into it, the fingers round it."""
    half = _bench_take['half']
    over = 0.0
    for side, sign in (('L', 1), ('R', -1)):
        at = bar + Vector((sign * half, 0, -(BAR_SHAFT + 0.01) * CELL))
        pole = X[CHEST_BONE].to_3x3().inverted() @ Vector((sign * 1.0, -0.3, -1.0))
        over = max(over, grip(X, side, at, Vector((0, 1, 0.3)), Vector((0, -0.25, 1)).normalized(), pole, BENCH_TAKE_CURL))
    return over


PAD_HALF = 0.155            # cells: the pad's half width
PAD_FOOT_X = 0.09           # cells: the ankles at most this far out (the feet on the pad, its edge 0.155)
PAD_TOE_ROOM = 0.02         # cells: the toes kept this far up from the pad's low end
BENCH_FIRST_FOOT = 0.02     # cells up the pad from its low end the first foot's ankle lands, till the other leg comes on
PAD_SOLE = 0.053            # cells: the ankle joint over the sole (the floor's, BENCH_FEET)


def _feet_on_pad(X, w=1.0):
    """Each foot flat on the incline pad (by w), at the take's place as far as the pad allows, the knee up."""
    slope = math.degrees(math.atan2(BENCH_PAD[1][1] - BENCH_PAD[0][1], BENCH_PAD[1][0] - BENCH_PAD[0][0]))
    for side, sign in (('L', 1), ('R', -1)):
        hip = X[HIPS] @ head['thigh.' + side]
        take = X['foot.' + side] @ head['foot.' + side]
        toe = (head['toe.' + side] - head['foot.' + side]).length
        x = max(-PAD_FOOT_X * CELL, min(PAD_FOOT_X * CELL, take.x))
        y = max(take.y, (BENCH_PAD[0][0] + PAD_TOE_ROOM) * CELL + toe)
        z = (pad_top(y / CELL) + PAD_SOLE) * CELL
        ankle = take.lerp(Vector((x, y, z)), w)
        walk.leg_to(side, hip, ankle, Vector((sign * 0.15, -0.2, 1.0)), X, pitch=slope * w)


BENCH_SIT_DROP = 0.18        # cells the hips come down from standing by when the body counts as sat (the legs planted)
BENCH_STEP_MOST = 0.10       # cells: the walking feet kept this low (the take stepped up onto its bed)
BENCH_ONTO_LIFT = 0.15       # cells: the take's foot this high counts as its leg going up onto the bed (left 0.7 s, right 1.4)
BENCH_ONTO_LEAD = 0.1        # seconds before that the leg starts up (from the floor where the take had it)
BENCH_ONTO_SECONDS = 0.7     # seconds each leg takes from the floor straight onto the pad
BENCH_ONTO_CLEAR = 0.04      # cells the foot is lifted over the pad's top on its way across
BENCH_SWING_SECONDS = 1.0    # (the old floor-then-swing way in; kept for --set comparisons, no longer used)
BENCH_FRONT_FEET = (0.09, 0.30)


def _facing(X):
    """The trunk's forward, flattened (armature space), and its left, from the hip joints and the neck."""
    lr = X[HIPS] @ head['thigh.L'] - X[HIPS] @ head['thigh.R']
    up = X[NECK] @ head[NECK] - X[HIPS] @ head[HIPS]
    f = lr.cross(up)
    f.z = 0.0
    f = f.normalized() if f.length > 1e-6 else Vector((0, -1, 0))
    return f, Vector((-f.y, f.x, 0.0))


def _lead_in_legs(X, onto, starts):
    """The way in's legs. Walking: the take's own, but where its foot rises over BENCH_STEP_MOST (the take stepped up
    onto what it lay on) the leg IK keeps it low, the knee and foot turned with the body (a fixed world pole had
    turned a knee backwards while the body faced across, Maru 2026-12-09). Then (onto, per side 0 .. 1) each foot goes
    straight from where the walk left it onto the pad, lifted over its top on the way (Maru: no stop on the floor
    first, no jump up onto it)."""
    slope = math.degrees(math.atan2(BENCH_PAD[1][1] - BENCH_PAD[0][1], BENCH_PAD[1][0] - BENCH_PAD[0][0]))
    f, left = _facing(X)
    yaw = math.atan2(f.x, -f.y)      # the turn about the upright taking -y (the rest foot's way) onto f
    for side, sign in (('L', 1), ('R', -1)):
        u = onto[side]
        hip = X[HIPS] @ head['thigh.' + side]
        take = X['foot.' + side] @ head['foot.' + side]
        if u <= 0.0 and take.z <= BENCH_STEP_MOST * CELL:
            continue     # (walking: the take's own leg)
        start = starts[side] if u > 0.0 else Vector((take.x, take.y, min(take.z, BENCH_STEP_MOST * CELL)))
        toe = (head['toe.' + side] - head['foot.' + side]).length
        px = max(-PAD_FOOT_X * CELL, min(PAD_FOOT_X * CELL, take.x))
        low = (BENCH_PAD[0][0] + PAD_TOE_ROOM) * CELL + toe
        py = max(take.y, low)
        # The first leg up lands at the pad's low end while the body comes on, and moves up to its place as the other
        # leg swings on (Maru, 2026-12-12: set high on the pad at once, the left knee folded to 150 degrees into the chest).
        other = 'R' if side == 'L' else 'L'
        if _bench_take['onto_at'][side] < _bench_take['onto_at'][other]:
            first = (BENCH_PAD[0][0] + BENCH_FIRST_FOOT) * CELL   # (its ankle at the pad's very end, the toes over it)
            py = first + (py - first) * ease(onto[other])
        pad = Vector((px, py, (pad_top(py / CELL) + PAD_SOLE) * CELL))
        # Up first, then across: the foot clears the pad's edge before it comes over it.
        rise, across = ease(min(1.0, u / 0.6)), ease(max(0.0, (u - 0.25) / 0.75))
        ankle = Vector((start.x + (pad.x - start.x) * across, start.y + (pad.y - start.y) * across,
                        start.z + (pad.z - start.z) * rise + BENCH_ONTO_CLEAR * CELL * math.sin(math.pi * u)))
        walking = f + left * (sign * 0.25) + Vector((0, 0, 0.4))
        pole = walking.lerp(Vector((sign * 0.15, -0.2, 1.0)), u)
        turn = Matrix.Rotation(yaw * (1.0 - u), 4, 'Z')
        walk.leg_to(side, hip, ankle, pole, X, pitch=slope * u, turn=turn)


def bench_take_at(t):
    X = _on_bench(walk.mocap_at(_take_clip('gym_bench'), t, Quaternion()))
    # (the take's own legs, knees up; planted on the floor they went through the bench, Maru 2026-12-09; then the feet
    # put flat on the pad, as on the bench he lay on)
    _feet_on_pad(X)
    bar = _bench_bar_at(t)
    _bench_take_hands(X, bar)
    return X, {'bar': (BAR_OBJ, _bar_matrix(bar, Vector((1, 0, 0))))}


def _lying_share(X):
    """How far the trunk has tipped back from upright, 0 (upright, or leant under 25 degrees) .. 1 (70 or more)."""
    a = (X[NECK] @ head[NECK] - X[HIPS] @ head[HIPS]).normalized()
    tip = math.degrees(math.acos(max(-1.0, min(1.0, a.z))))
    return ease((tip - 25.0) / 45.0)


def _bench_in_base(t):
    """The way in at t (share of it) as the take has it, placed onto the bench by how far it lies, before the legs."""
    clip = _take_clip('gym_bench_in')
    # (held at its last frame at the end: mocap_at plays every clip round, so t = 1, the export's last frame of a
    # one-shot, was the take's first again, standing: a flash upright before the loop. 2026-12-10)
    t = min(max(t, 0.0), 1.0) * (clip['frames'] - 1) / clip['frames']
    X0 = walk.moved_all(_bench_take['in_move'], walk.mocap_at(clip, t, Quaternion()))
    w = _lying_share(X0)
    seconds = _take_seconds('gym_bench_in')
    # The last stretch is the loop's start: the placing taken whole by then so the two meet.
    end = max(0.0, min(1.0, (t * seconds - (seconds - 1.0)) / 0.8))
    return _on_bench(X0, max(w, ease(end)))


def bench_in_take_at(t):
    clip = _take_clip('gym_bench_in')
    seconds = _take_seconds('gym_bench_in')
    X = _bench_in_base(t)
    # Each leg goes onto the pad when the take lifts it onto its bed (it lifts the left, then the right; the walk's
    # step cap had held those lifts at the floor, so the feet stopped there and then jumped up): from where the foot
    # left the floor straight onto the pad, not out round the pad's end as the take's foot went.
    if 'onto_at' not in _bench_take:
        n = clip['frames']
        _bench_take['onto_at'], _bench_take['onto_from'] = {}, {}
        for side in ('L', 'R'):
            at = seconds * 0.5
            for fr in range(n):
                Xf = _bench_in_base(fr / n)
                if (Xf['foot.' + side] @ head['foot.' + side]).z >= BENCH_ONTO_LIFT * CELL and fr / n * seconds > 0.4:
                    at = max(0.0, fr / n * seconds - BENCH_ONTO_LEAD)
                    break
            a = _bench_in_base(at / seconds)['foot.' + side] @ head['foot.' + side]
            _bench_take['onto_at'][side] = at
            _bench_take['onto_from'][side] = Vector((a.x, a.y, min(a.z, BENCH_STEP_MOST * CELL)))
        print('GYM bench way in: legs onto the pad from %.2f s (left), %.2f s (right)' % (
            _bench_take['onto_at']['L'], _bench_take['onto_at']['R']))
    onto = {sd: ease((t * seconds - _bench_take['onto_at'][sd]) / BENCH_ONTO_SECONDS) for sd in ('L', 'R')}
    _lead_in_legs(X, onto, _bench_take['onto_from'])
    # The wrists (Maru, 2026-12-12: an awkward hand bend as the take reaches down for the bench and sits): a hand the take
    # bends further than BENCH_WRIST_MOST off its forearm is turned back toward the forearm's line, about the wrist.
    for side, sign in (('L', 1), ('R', -1)):
        _untwist_forearm(X, side, BENCH_FORE_TWIST_MOST)
        _soften_wrist(X, side, sign, BENCH_WRIST_MOST)
        _ease_hand(X, side, BENCH_HAND_MOST)
    # The hands (Maru, 2026-12-09: once lying, straight up to the bar, without the take's fidgeting): from
    # BENCH_ARMS_AT they go up onto the racked bar over BENCH_ARMS_SECONDS, closing round it, and hold it there until
    # it comes off the hooks.
    reach = ease((t * seconds - BENCH_ARMS_AT) / BENCH_ARMS_SECONDS)
    curl = BENCH_TAKE_CURL * ease((t * seconds - (BENCH_ARMS_AT + BENCH_ARMS_SECONDS - 0.3)) / 0.3)
    for side, sign in (('L', 1), ('R', -1)):
        walk.close_hand(X, side, sign, curl)
    rack = Vector((0, BENCH_BAR_Y * CELL, RACK_Z * CELL))
    start = _bench_bar_at(0.0)
    k = ease((t * seconds - (seconds - BENCH_TAKE_TAKE)) / BENCH_TAKE_TAKE)
    bar = rack.lerp(start, k)
    if reach > 0:
        Y = {kk: m.copy() for kk, m in X.items()}
        _bench_take_hands(Y, bar)
        # Each arm bone's turn on its parent blended down the arm from the shoulder (2026-12-12: blended each in the
        # world, the left hand spun up to 172 degrees about its forearm on the way up to the bar).
        for side in ('L', 'R'):
            _blend_arm_local(X, Y, side, reach)
    return X, {'bar': (BAR_OBJ, _bar_matrix(bar, Vector((1, 0, 0))))}


BENCH_WRIST_MOST = 35.0     # degrees a hand may bend off its forearm in the bench's way in (either way)


BENCH_FORE_TWIST_MOST = 40.0   # degrees the forearm may be twisted about itself on the upper arm (the take: up to 102)
BENCH_HAND_MOST = 30.0         # degrees the hand may be turned on its forearm, every way together (twist too)


def _rest_q(b):
    return walk.bones[b].matrix_local.to_quaternion()


def _twist_split(q):
    """(swing, twist angle in degrees, signed) of q about its own y (a bone's length)."""
    tw = Quaternion((q.w, 0.0, q.y, 0.0))
    if tw.magnitude < 1e-9:
        return q, 0.0
    tw.normalize()
    ang = 2.0 * math.degrees(math.atan2(tw.y, tw.w))
    ang = (ang + 180.0) % 360.0 - 180.0
    return q @ tw.inverted(), ang


def _set_local(X, b, parent_world, q_local):
    """Bone b (and what hangs on it) turned about its head so its turn in its parent's frame (rest frames) is q_local."""
    old = X[b].to_quaternion() @ _rest_q(b)
    new = parent_world @ q_local
    delta = new @ old.inverted()
    p = X[b] @ head[b]
    turn_branch(X, b, Matrix.Translation(p) @ delta.to_matrix().to_4x4() @ Matrix.Translation(-p))


def _untwist_forearm(X, side, most):
    """The forearm's twist about itself on the upper arm (the take's, pinching the skin at the elbow) cut to most degrees;
    the hand turns with it."""
    ua, fa = 'upper_arm.' + side, 'forearm.' + side
    pw = X[ua].to_quaternion() @ _rest_q(ua)
    q = pw.inverted() @ (X[fa].to_quaternion() @ _rest_q(fa))
    swing, ang = _twist_split(q)
    if abs(ang) <= most:
        return
    keep = math.copysign(most, ang)
    _set_local(X, fa, pw, swing @ Quaternion((0, 1, 0), math.radians(keep)))


def _ease_hand(X, side, most):
    """The hand's whole turn on its forearm (bends and twist) scaled down to most degrees."""
    fa, hn = 'forearm.' + side, 'hand.' + side
    pw = X[fa].to_quaternion() @ _rest_q(fa)
    q = pw.inverted() @ (X[hn].to_quaternion() @ _rest_q(hn))
    ang = math.degrees(q.angle)
    if ang > 180.0:
        ang = 360.0 - ang
    if ang <= most:
        return
    _set_local(X, hn, pw, Quaternion().slerp(q, most / ang))


def _soften_wrist(X, side, sign, most):
    """The hand's turn off its forearm scaled down (about the wrist, the fingers with it) until neither of its bends
    (walk.wrist_bend: toward the palm or back, toward the thumb or away) is past most degrees."""
    b = max(abs(v) for v in walk.wrist_bend(X, side, sign))
    if b <= most:
        return
    hn, fa = 'hand.' + side, 'forearm.' + side
    qf = X[fa].to_quaternion()
    q = X[hn].to_quaternion() @ qf.inverted()   # the hand's turn off the forearm's
    lo, hi = 0.0, 1.0
    p = X[hn] @ head[hn]
    base = {k: X[k].copy() for k in X}
    for _ in range(18):   # the most of that turn that keeps within most
        mid = (lo + hi) / 2
        Y = dict(base)
        delta = (Quaternion().slerp(q, mid) @ qf) @ X[hn].to_quaternion().inverted()
        turn_branch(Y, hn, T(p) @ delta.to_matrix().to_4x4() @ T(-p))
        if max(abs(v) for v in walk.wrist_bend(Y, side, sign)) <= most:
            lo = mid
        else:
            hi = mid
    delta = (Quaternion().slerp(q, lo) @ qf) @ X[hn].to_quaternion().inverted()
    turn_branch(X, hn, T(p) @ delta.to_matrix().to_4x4() @ T(-p))


def _blend_arm_local(X, Y, side, w):
    """X's arm (upper arm down to the fingers) eased toward Y's by w, each bone's turn on its parent slerped (the
    shorter way), the joints chained from the shoulder (X's)."""
    chain = [b for b in [walk.bones['upper_arm.' + side]] + list(walk.bones['upper_arm.' + side].children_recursive)
             if b.name in X and b.name in Y and b.parent.name in X]
    chain.sort(key=lambda b: len(b.parent_recursive))
    new = {}
    for b in chain:
        pn = b.parent.name
        px, py = X[pn].to_quaternion(), Y[pn].to_quaternion()
        qa = px.inverted() @ X[b.name].to_quaternion()
        qb = py.inverted() @ Y[b.name].to_quaternion()
        if qa.dot(qb) < 0.0:
            qb = -qb
        pw = new[pn] if pn in new else X[pn]
        q = pw.to_quaternion() @ qa.slerp(qb, w)
        at = pw @ head[b.name]
        new[b.name] = Matrix.Translation(at) @ q.to_matrix().to_4x4() @ Matrix.Translation(-head[b.name])
    X.update(new)


def _blend_local(A, B, w):
    """Pose A eased toward B by w down the skeleton: the root's place and turn, then each bone's turn on its parent,
    the joints chained (blended each in the world, an arm came apart: the wrist 2.8 arm lengths off the shoulder)."""
    if w <= 0.0:
        return dict(A)
    if w >= 1.0:
        return dict(B)
    order = sorted((b for b in walk.bones if b.name in A and b.name in B), key=lambda b: len(b.parent_recursive))
    out = {}
    for b in order:
        nm = b.name
        if b.parent is None or b.parent.name not in out:
            la, qa, _ = A[nm].decompose()
            lb, qb, _ = B[nm].decompose()
            if qa.dot(qb) < 0:
                qb = -qb
            out[nm] = Matrix.Translation(la.lerp(lb, w)) @ qa.slerp(qb, w).to_matrix().to_4x4()
            continue
        pn = b.parent.name
        qa = A[pn].to_quaternion().inverted() @ A[nm].to_quaternion()
        qb = B[pn].to_quaternion().inverted() @ B[nm].to_quaternion()
        if qa.dot(qb) < 0:
            qb = -qb
        q = out[pn].to_quaternion() @ qa.slerp(qb, w)
        at = out[pn] @ head[nm]
        out[nm] = Matrix.Translation(at) @ q.to_matrix().to_4x4() @ Matrix.Translation(-head[nm])
    for nm in A:
        if nm not in out:
            out[nm] = A[nm]
    return out


def _lerp_matrix(A, B, w):
    """Between two placings (turn by slerp, place by lerp)."""
    qa, qb = A.to_quaternion(), B.to_quaternion()
    M = qa.slerp(qb, w).to_matrix().to_4x4()
    M.translation = A.translation.lerp(B.translation, w)
    return M


# ===================================================================================== exercise bike
# Rimbody_ExerciseBike (cycling_name, FaceOpposite: facing the handlebars). The pack's model, turned so the bars are in
# front (-y here): the seat's top 0.807 cells, 0.28 .. 0.66 behind the middle; the crank 0.347 behind and 0.362 up, its
# pedals 0.058 from it (a small circle: the model's own) and 0.19 .. 0.29 out either side; the bars' near grips about
# 0.07 .. 0.14 ahead, 0.86 .. 0.92 up, 0.11 .. 0.19 out. Sat on the seat's front over the crank (the chibi's legs,
# 0.52, only reach the pedals from there, and then only with the toes pointed: the ankle's pitch is found each frame
# so the leg reaches, as a rider ankles), the trunk leant forward until the hands reach the grips. The model's pedals
# don't turn: the feet meet them once a turn.
BIKE_SEAT = (0.33, 0.807)   # cells: where the seat is sat on (behind the middle, its top)
BIKE_CRANK = (0.347, 0.362, 0.058)   # cells: the crank (behind, up) and the pedals' radius
BIKE_PEDAL_X = 0.13         # cells: the balls of the feet out from the middle (the pedals are 0.19 .. 0.29 out; Maru,
                            # 2026-12-09: the feet inward, a little clipping fine; was 0.21, then 0.17)
BIKE_PEDAL_TOP = 0.02       # cells: the ball of the foot over the pedal's middle (half its thickness)
BIKE_GRIP = (0.15, -0.10, 0.93)   # cells: the palms on the grips' tops (out, ahead, up)
BIKE_REACH = 0.94           # the arms' wrists this share of their reach from the shoulders (a rider's soft elbows)
BIKE_HEAD_UP = -5.0         # degrees the head is lifted against the lean (Maru, 2026-12-09: looking down a little; was 25,
                            # looking ahead over the bars)
BIKE_KNEE_OUT = 0.0         # the knees' way out to the side, of their way forward (Maru, 2026-12-09: turned in a little;
                            # was 0.35)
BIKE_LEAN_LESS = 12.0       # degrees less lean than reaching the grips needs, the hands falling a little short of them
                            # (Maru, 2026-12-09: lean less even if they don't quite reach; 48 of 60)
BIKE_SECONDS = 0.9          # a turn of the cranks (about 65 a minute)
BIKE_TURNS = 3              # turns a loop
BIKE_ROCK = 1.5             # degrees the hips rock side to side with the pushing leg
BIKE_ANKLE = (10.0, 8.0)    # degrees: the toes' pitch down at least, and its swing round the turn (most at the push)
_bike = {}


def _bike_trunk(lean, rock=0.0, breath=0.0):
    X = stance(breath=breath, NARROW=0.8, LEAN=0.0, ARM=0.0)
    # Leant forward at the hips (a third) and the waist (the rest), rocked a little about the forward line.
    hp = X[HIPS] @ head[HIPS]
    X = walk.moved_all(about(hp, Vector((0, 1, 0)), rock) @ about(hp, Vector((1, 0, 0)), lean / 3), X)
    turn_branch(X, SPINE, about(X[SPINE] @ head[SPINE], Vector((1, 0, 0)), lean * 2 / 3))
    for bone in (NECK, HEAD):
        turn_branch(X, bone, about(X[bone] @ head[bone], Vector((1, 0, 0)), -(lean * 0.8 + BIKE_HEAD_UP) * 0.5))
    for name, leader in walk.FOLLOW.items():
        X[name] = X[leader]
    # Set on the seat: the hip joints' middle over the seat's place, the seat's skin on its top.
    hips = (X[HIPS] @ head['thigh.L'] + X[HIPS] @ head['thigh.R']) / 2
    X = walk.moved_all(T(Vector((0, BIKE_SEAT[0] * CELL, 0)) - Vector((hips.x, hips.y, 0))), X)
    seat = [p for p in skin(X, only=('spine', 'pelvis')) if abs(p.y / CELL - BIKE_SEAT[0]) < 0.12]
    X = walk.moved_all(T(Vector((0, 0, BIKE_SEAT[1] * CELL - min(p.z for p in seat)))), X)
    return X


def _bike_arms(X):
    over = 0.0
    for side, sign in (('L', 1), ('R', -1)):
        at = C(sign * BIKE_GRIP[0], BIKE_GRIP[1], BIKE_GRIP[2])
        pole = X[CHEST_BONE].to_3x3().inverted() @ Vector((sign * 0.8, 0.5, -0.6))
        over = max(over, grip(X, side, at, Vector((sign * 0.25, -1, -0.2)), Vector((0, 0, -1)), pole, 0.6))
    return over


def bike_setup():
    lo, hi = 0.0, 80.0
    for _ in range(30):
        mid = (lo + hi) / 2
        X = _bike_trunk(mid)
        at = C(BIKE_GRIP[0], BIKE_GRIP[1], BIKE_GRIP[2])
        wrist = at + UP * walk.HAND_HALF * LEG
        if (wrist - shoulder(X, 'L')).length / reach_of() > BIKE_REACH:
            lo = mid
        else:
            hi = mid
    _bike['lean'] = lo - BIKE_LEAN_LESS
    print('GYM bike: leant %.1f degrees (%.1f reaches the grips)' % (lo - BIKE_LEAN_LESS, lo))


def _pedal_leg(X, side, phase):
    """The leg on its pedal at crank phase (radians from the top, turning forward): the ball of the foot on the pedal,
    the toes pitched down enough that the leg reaches."""
    sign = 1 if side == 'L' else -1
    cy, cz, r = BIKE_CRANK
    pedal = C(sign * BIKE_PEDAL_X, cy - r * math.sin(phase), cz + r * math.cos(phase) + BIKE_PEDAL_TOP)
    toe_off = head['toe.' + side] - head['foot.' + side]
    hip = X[HIPS] @ head['thigh.' + side]
    pitch = BIKE_ANKLE[0] + BIKE_ANKLE[1] * (0.5 - 0.5 * math.cos(phase))   # most pointed through the push (the bottom)
    for _ in range(60):
        ankle = pedal - (rot((1, 0, 0), pitch).to_3x3() @ toe_off)
        if (ankle - hip).length <= 0.99 * LEG or pitch > 75:
            break
        pitch += 1.0
    walk.leg_to(side, hip, ankle, Vector((sign * BIKE_KNEE_OUT, -1.0, 0.3)), X, pitch=pitch)
    return pitch


def bike_at(t):
    phase = 2 * math.pi * BIKE_TURNS * t
    X = _bike_trunk(_bike['lean'], rock=BIKE_ROCK * math.sin(phase), breath=wave(t, BIKE_TURNS))
    _pedal_leg(X, 'L', phase)
    _pedal_leg(X, 'R', phase + math.pi)
    _bike_arms(X)
    return X, {}


# ===================================================================================== pull-up bars
# Rimbody_PullupBars (pullups_name, FaceOpposite). The pack's frame: two rails along its length (3 cells) at the
# model's z -0.38 and 0.36, their middles 1.555 cells up (boxes 0.145 tall, 0.125 deep), and five crossbars between them
# at the same height, one over the middle. The chibi's head reaches above its own hands as it hangs (its top 0.5 over
# the shoulders, the arms 0.31), so hung under any bar it would have the bar through its head; and the middle crossbar
# is over where Rimbody stands the pawn. So it hangs from a rail from outside the frame, facing in, the rail in front of
# its face: the hands on the rail's top a little wider than the shoulders, the body hung behind and leant back a
# little, pulled up until the arms are folded (the face kept off the rail by the head tipped back), the legs bent at
# the knees and swinging a little. Dips (dips_name) are left: their bars would be two crossbars 0.59 apart, wider than
# the chibi's reach across, and a straight-bar dip on a rail would take the thighs through it.
PULL_BAR = (-0.30, 1.555, 0.0625)   # cells: the rail ahead of the figure's place, its middle's height, half its depth
PULL_GRIP = 0.27            # cells: each hand out from the middle
PULL_BACK = (0.13, 0.20)    # cells: the shoulders' middle behind the rail's middle at the hang and at the top
PULL_TOP = 0.13             # cells: the shoulders under the rail's middle at the top
PULL_REACH = 0.99           # the hang: the wrists this share of the reach (straight arms)
PULL_TILT = (6.0, 14.0)     # degrees the body is leant back at the hang and at the top
PULL_HEAD = (5.0, 22.0)     # degrees the head is tipped back at the hang and at the top
PULL_KNEES = 55.0           # degrees the knees are bent
PULL_SECONDS = 2.4
PULL_UP = (0.10, 0.42)      # the pull
PULL_DOWN = (0.55, 0.92)    # the lowering
PULL_SWING = 4.0            # degrees the legs swing at the hips, once a rep (PULL_SMOOTH off)
# (Maru, 2026-12-09: a more natural, smooth motion.) PULL_SMOOTH: no dead stops (the pull slows into the top and the
# lowering speeds out of it, as the approved push-up), the legs and head following the body a little late: the knees
# tuck and the thighs come forward as it rises, the legs swing as a pendulum from the body's own movement.
PULL_SMOOTH = True
PULL_UP2 = (0.0, 0.40)      # the pull (share of the loop)
PULL_DOWN2 = (0.45, 0.97)   # the lowering, slower
PULL_LAG = 0.12             # seconds the legs and head trail the body by
PULL_TUCK = (12.0, 15.0)    # degrees more the thighs come forward and the knees bend at the top
PULL_SWING2 = 6.0           # degrees of leg swing at the pull's fastest (the legs trail the body)
_pull = {}


def _hung(d, t, late=None, swing=None):
    """The body hung at depth d (0 the hang, 1 the top), without its arms. late: the depth the legs and head follow
    (d when None); swing: the legs' swing (degrees, + forward; the old once-a-rep sine when None)."""
    X = stance(NARROW=0.8, LEAN=0.0, ARM=0.0)
    late = d if late is None else late
    tuck = (PULL_TUCK[0] * late, PULL_TUCK[1] * late) if PULL_SMOOTH else (0.0, 0.0)
    # Knees bent, the shins back; swinging a little.
    swing = PULL_SWING * math.sin(2 * math.pi * t) if swing is None else swing
    for side in ('L', 'R'):
        th, sh_ = 'thigh.' + side, 'shin.' + side
        turn_branch(X, th, about(X[th] @ head[th], Vector((1, 0, 0)), -PULL_KNEES * 0.35 - tuck[0] - swing))
        turn_branch(X, sh_, about(X[sh_] @ head[sh_], Vector((1, 0, 0)), PULL_KNEES + tuck[1]))
    mid = (shoulder(X, 'L') + shoulder(X, 'R')) / 2
    tilt = PULL_TILT[0] + (PULL_TILT[1] - PULL_TILT[0]) * d
    X = walk.moved_all(about(mid, Vector((1, 0, 0)), -tilt), X)
    for bone in (NECK, HEAD):
        turn_branch(X, bone, about(X[bone] @ head[bone], Vector((1, 0, 0)),
                                   -(PULL_HEAD[0] + (PULL_HEAD[1] - PULL_HEAD[0]) * late) * 0.5))
    for name, leader in walk.FOLLOW.items():
        X[name] = X[leader]
    back = PULL_BACK[0] + (PULL_BACK[1] - PULL_BACK[0]) * d
    below = _pull['hang'] + (PULL_TOP - _pull['hang']) * d
    mid = (shoulder(X, 'L') + shoulder(X, 'R')) / 2
    target = C(0.0, PULL_BAR[0] + back, PULL_BAR[1] - below)
    return walk.moved_all(T(target - mid), X)


def _pull_hands(X):
    over = 0.0
    bar_y, bar_z, half = PULL_BAR
    for side, sign in (('L', 1), ('R', -1)):
        centre = C(sign * PULL_GRIP, bar_y, bar_z)
        sh = shoulder(X, side)
        way = (sh - centre)
        way.x = 0
        way.normalize()
        at = centre + way * (half + 0.012) * CELL           # the palm on the rail's side toward the shoulder
        facing = -way
        fingers = Vector((0, -1, 0)).cross(Vector((1, 0, 0))) * 0 + Vector((0, -way.z, way.y)) * -1   # over the top
        pole = X[CHEST_BONE].to_3x3().inverted() @ Vector((sign * 1.0, 0.4, -0.6))
        over = max(over, grip(X, side, at, fingers, facing, pole, 0.75))
    return over


def pull_setup():
    # How far under the rail the shoulders hang with the arms straight (PULL_REACH), at PULL_BACK[0] behind it.
    _pull['hang'] = 0.25
    lo, hi = 0.05, 0.5
    for _ in range(30):
        _pull['hang'] = (lo + hi) / 2
        X = _hung(0.0, 0.0)
        _pull_hands(X)
        w = X['hand.L'] @ head['hand.L']
        if (w - shoulder(X, 'L')).length / reach_of() > PULL_REACH:
            hi = _pull['hang']
        else:
            lo = _pull['hang']
    X = _hung(0.0, 0.0)
    feet = min((X['toe.' + s] @ head['toe.' + s]).z for s in 'LR') / CELL
    Y = _hung(1.0, 0.0)
    _pull_hands(Y)
    print('GYM pull-up: the shoulders %.3f under the rail hanging, %.3f at the top; the toes %.2f cells off the floor;'
          ' elbows at the top %.0f/%.0f degrees' % (_pull['hang'], PULL_TOP, feet, elbow_bend(Y, 'L'), elbow_bend(Y, 'R')))


def pull_depth(t):
    a0, a1 = PULL_UP2 if PULL_SMOOTH else PULL_UP
    b0, b1 = PULL_DOWN2 if PULL_SMOOTH else PULL_DOWN
    t = t % 1.0
    if t < a0:
        return 0.0
    if t < a1:
        return ease((t - a0) / (a1 - a0))
    if t < b0:
        return 1.0
    if t < b1:
        return 1.0 - ease((t - b0) / (b1 - b0))
    return 0.0


def pullup_at(t):
    if not PULL_SMOOTH:
        X = _hung(pull_depth(t), t)
        _pull_hands(X)
        return X, {}
    lag = PULL_LAG / PULL_SECONDS
    d, late = pull_depth(t), pull_depth(t - lag)
    # The legs hang from the hips as a pendulum: as the body rises (the shoulders going back from the rail) they are
    # left behind, swung forward, and catch up as it slows; lowering, the other way. The gap between the body's depth
    # and the legs' late one gives it (most about 0.17 at the pull's fastest).
    swing = PULL_SWING2 * (d - late) / 0.17
    X = _hung(d, t, late=late, swing=swing)
    _pull_hands(X)
    return X, {}


# ---- the way onto the rail and off it (Maru, 2026-12-09: a jump and grab, and a drop off). The pawn stands on the
# floor at its place (the standing pose's feet, A0); the loop hangs it from the rail with the toes 0.55 cells up.
# In: stand, crouch (arms back), jump (the legs straighten by the IK to planted feet, so the feet leave the floor
# themselves), the arms swinging forward and up onto the rail, caught with the arms a little bent, a dip below the
# hang and a swing that dies away, eased into the loop's first frame. Out: let go, fall (the knees letting down to
# land), land on A0 bending to take it, and stand.
PULL_IN_SECONDS = 1.9
PULL_IN_TIMES = (0.30, 0.62, 0.86)   # seconds: the crouch starts, the push off, the catch
PULL_CROUCH = (0.10, 12.0)  # cells the shoulders go down crouching, degrees the trunk leans forward
PULL_CATCH_HIGH = 0.05      # cells the shoulders are over the hang when the hands catch (the arms a little bent)
PULL_IN_SWING = (8.0, 0.9, 0.45)   # degrees of swing after the catch, its period and decay (seconds)
PULL_IN_DIP = (0.5, 0.2)    # period and decay (seconds) of the shoulders' bounce after the catch
PULL_BACKSWING = -50.0      # degrees the arms swing back crouching (0 hanging, + forward)
PULL_JUMP_TOES = 35.0       # degrees the toes point as the feet push off
PULL_OUT_SECONDS = 1.8
PULL_LET_GO = 0.12          # seconds into the drop when the hands open
PULL_FALL = 7.0             # cells a second squared: the fall (a cell about 1.4 m against the chibi)
PULL_LAND_KNEES = 15.0      # degrees the knees are bent touching down
PULL_LAND = (0.12, 10.0, 0.45)   # the landing's crouch: cells down, degrees forward, seconds to stand again
PULL_DRIFT = 0.15           # share of the way back to the standing place the fall itself covers (0 straight down)
PULL_STEP = (0.30, 0.15, 0.28, 0.04)   # after landing: seconds to the first step back, the second after it, each
                                       # step's length, the foot's lift (cells)
_pull_way = {}


def _pull_body(mid_at, tilt, knees, head_tip):
    """The hanging body's build anywhere: the standing pose, knees bent knees (the thighs forward a third of it),
    leant back tilt (degrees, - forward) about the shoulders' middle, the head tipped back head_tip, moved so the
    shoulders' middle is at mid_at (Blender units)."""
    X = stance(NARROW=0.8, LEAN=0.0, ARM=0.0)
    for side in ('L', 'R'):
        th, sh_ = 'thigh.' + side, 'shin.' + side
        turn_branch(X, th, about(X[th] @ head[th], Vector((1, 0, 0)), -knees * 0.35))
        turn_branch(X, sh_, about(X[sh_] @ head[sh_], Vector((1, 0, 0)), knees))
    mid = (shoulder(X, 'L') + shoulder(X, 'R')) / 2
    X = walk.moved_all(about(mid, Vector((1, 0, 0)), -tilt), X)
    for bone in (NECK, HEAD):
        turn_branch(X, bone, about(X[bone] @ head[bone], Vector((1, 0, 0)), -head_tip * 0.5))
    for name, leader in walk.FOLLOW.items():
        X[name] = X[leader]
    mid = (shoulder(X, 'L') + shoulder(X, 'R')) / 2
    return walk.moved_all(T(mid_at - mid), X)


def _plant_feet(X, feet, pitch=0.0):
    """Both legs by the IK to the ankles feet (planted; out of reach, the leg straight and the foot off the floor)."""
    for side, sign in (('L', 1), ('R', -1)):
        walk.leg_to(side, X[HIPS] @ head['thigh.' + side], feet[side], Vector((sign * 0.1, -1.0, 0.2)), X, pitch=pitch)


def _rail_grip(X, side):
    """The palm's place and turn on the rail, as _pull_hands takes them."""
    sign = 1 if side == 'L' else -1
    bar_y, bar_z, half = PULL_BAR
    centre = C(sign * PULL_GRIP, bar_y, bar_z)
    way = shoulder(X, side) - centre
    way.x = 0
    way.normalize()
    return centre + way * (half + 0.012) * CELL, Vector((0, way.z, -way.y)), -way


def _swing_arm(X, side, dir_or_at, share, curl, mid=False):
    """One arm reaching along a way from its shoulder (a unit Vector) or to a point, the palm turned toward the rail
    grip's by share; the fingers curled curl."""
    sign = 1 if side == 'L' else -1
    sh = shoulder(X, side)
    g_at, g_fingers, g_facing = _rail_grip(X, side)
    if dir_or_at.length < 1.5:     # a way
        at = sh + dir_or_at * reach_of(side) * 0.93
    else:
        at = dir_or_at
    a = (at - sh).normalized()
    facing = Vector((0, -1, 0)) - Vector((0, -1, 0)).dot(a) * a
    facing = facing.normalized() if facing.length > 1e-4 else Vector((0, 0, 1))
    fingers = a.lerp(g_fingers, share).normalized()
    facing = facing.lerp(g_facing, share).normalized()
    pole = X[CHEST_BONE].to_3x3().inverted() @ Vector((sign * 1.0, 0.4, -0.6))
    want = at.copy()
    for _ in range(3 if mid else 1):
        gym_fit.hand_on_measured(side, sign, at, fingers, facing, X, pole=pole)
        if mid:     # at is for the hand bone's middle (gym_fit.palm), as the standing pose's is measured
            at = at + (want - gym_fit.palm(X, side))
    walk.close_hand(X, side, sign, curl)


def _arm_way(deg, out=0.15):
    """A way from the shoulder in the side plane: 0 straight down, + forward (-y), 180 straight up."""
    a = math.radians(deg)
    return Vector((0, -math.sin(a), -math.cos(a)))


def _blend_arms(X, Y, w):
    """X's arms (in place) eased toward Y's by w, bone by bone (both from the same shoulders: they stay joined)."""
    for name in Y:
        if name.startswith(('upper_arm', 'forearm', 'hand', 'thumb', 'f_', 'palm')) and name in X:
            X[name] = _lerp_matrix(X[name], Y[name], w)
    # Bones Y has and X hadn't (the fingers close_hand set) carried with their hand.
    for name in Y:
        if name not in X:
            hn = 'hand.' + ('L' if '.L' in name else 'R')
            X[name] = X[hn] @ Y[hn].inverted() @ Y[name] if hn in X and hn in Y else Y[name]


def pull_way_setup():
    pull_setup()
    X0 = _pull_body(Vector(), 0.0, 0.0, 0.0)
    S = stance(NARROW=0.8, LEAN=0.0, ARM=0.0)
    _pull_way['S'] = S
    _pull_way['A0'] = {sd: S['foot.' + sd] @ head['foot.' + sd] for sd in 'LR'}
    _pull_way['mid0'] = (shoulder(S, 'L') + shoulder(S, 'R')) / 2
    # The standing hands' palms from their shoulders: where the swung arms start from and come back to.
    _pull_way['palm0'] = {sd: gym_fit.palm(S, sd) - shoulder(S, sd) for sd in 'LR'}
    H, _ = pullup_at(0.0)
    _pull_way['H'] = H
    _pull_way['midH'] = (shoulder(H, 'L') + shoulder(H, 'R')) / 2
    # Where the shoulders are when the feet touch down (Maru, 2026-12-09: the drop went too diagonally, landing on the
    # standing feet 0.24 cells back): straight under the hang, the falling body (knees PULL_LAND_KNEES, upright) set
    # so its ankles are on the floor; where its feet land (Lf) they step back to the standing ones after.
    B = _pull_body(Vector(), PULL_TILT[0], PULL_LAND_KNEES, PULL_HEAD[0])
    ank = sum((B['foot.' + sd] @ head['foot.' + sd] for sd in 'LR'), Vector()) / 2
    a0 = (_pull_way['A0']['L'] + _pull_way['A0']['R']) / 2
    mH = _pull_way['midH']
    _pull_way['midLand'] = Vector((mH.x + PULL_DRIFT * (a0.x - ank.x - mH.x), mH.y + PULL_DRIFT * (a0.y - ank.y - mH.y),
                                   a0.z - ank.z))
    B = _pull_body(_pull_way['midLand'], 0.0, PULL_LAND_KNEES, 0.0)
    _pull_way['Lf'] = {sd: B['foot.' + sd] @ head['foot.' + sd] for sd in 'LR'}
    for sd in 'LR':
        _pull_way['Lf'][sd].z = _pull_way['A0'][sd].z
    fall = (_pull_way['midH'].z - _pull_way['midLand'].z) / CELL
    _pull_way['fall'] = math.sqrt(2 * fall / PULL_FALL)
    print('GYM pull-up way: the shoulders %.2f cells up standing, %.2f hanging; the drop falls %.2f cells in %.2f s'
          % (_pull_way['mid0'].z / CELL, _pull_way['midH'].z / CELL, fall, _pull_way['fall']))


def pullup_in_at(t):
    s = t * PULL_IN_SECONDS
    c0, c1, c2 = PULL_IN_TIMES
    m0, mH = _pull_way['mid0'], _pull_way['midH']
    crouch = m0 + Vector((0, 0.02 * CELL, -PULL_CROUCH[0] * CELL))
    catch = mH + Vector((0, 0, PULL_CATCH_HIGH * CELL))
    if s < c1:      # standing, then crouching
        u = ease((s - c0) / (c1 - c0))
        mid, tilt, tip = m0.lerp(crouch, u), -PULL_CROUCH[1] * u, -5.0 * u
        knees, pitch = 0.0, 0.0
    elif s < c2:    # the jump: rising, slowing to the catch
        u = (s - c1) / (c2 - c1)
        up = 1 - (1 - u) ** 2
        mid = Vector((crouch.x + (catch.x - crouch.x) * u, crouch.y + (catch.y - crouch.y) * u,
                      crouch.z + (catch.z - crouch.z) * up))
        tilt = -PULL_CROUCH[1] + (PULL_TILT[0] + PULL_CROUCH[1]) * ease(u)
        tip = -5.0 + (PULL_HEAD[1] + 5.0) * ease(u)
        knees, pitch = PULL_KNEES * 0.4 * ease((u - 0.5) / 0.5), PULL_JUMP_TOES * ease(u / 0.4)
    else:           # caught: a dip below the hang and a swing, dying away
        v = s - c2
        bounce = math.exp(-v / PULL_IN_DIP[1]) * math.cos(2 * math.pi * v / PULL_IN_DIP[0])
        mid = mH + Vector((0, 0, PULL_CATCH_HIGH * CELL * bounce))
        tilt = PULL_TILT[0] + PULL_IN_SWING[0] * math.exp(-v / PULL_IN_SWING[2]) * math.sin(2 * math.pi * v / PULL_IN_SWING[1])
        tip = PULL_HEAD[1] + (PULL_HEAD[0] - PULL_HEAD[1]) * ease(v / 0.5)
        knees, pitch = PULL_KNEES * (0.4 + 0.6 * ease(v / 0.4)), 0.0
    X = _pull_body(mid, tilt, knees, tip)
    if s < c2:
        feet = dict(_pull_way['A0'])
        _plant_feet(X, feet, pitch) if s < c1 + 0.5 * (c2 - c1) else None
    # The arms: the standing pose's until the crouch; swung back by the push off; forward and up onto the rail by the
    # catch; on it after.
    if s >= c2:
        _pull_hands(X)
    else:
        # (by the IK from the first frame, the palms where the standing pose has them: blending bone by bone from
        # the standing arms pulled the wrist off the arm, the elbows sitting differently)
        if s < c1:
            u = ease((s - c0) / (c1 - c0))
            for side in ('L', 'R'):
                back = _arm_way(PULL_BACKSWING) * reach_of(side) * 0.93
                _swing_arm(X, side, shoulder(X, side) + _pull_way['palm0'][side].lerp(back, u), 0.0, 0.2, mid=True)
        else:
            u = ease((s - c1) / (c2 - c1))
            for side in ('L', 'R'):
                g_at = _rail_grip(X, side)[0]
                way = (g_at - shoulder(X, side)).normalized()
                # Forward through the side plane (down, ahead, up), not the short way round behind.
                deg = math.degrees(math.atan2(-way.y, -way.z))
                d = _arm_way(PULL_BACKSWING + (deg - PULL_BACKSWING) * u)
                d.x = way.x * u
                aim_at = shoulder(X, side) + d.normalized() * reach_of(side) * 0.93
                late = ease((u - 0.6) / 0.4)
                _swing_arm(X, side, aim_at.lerp(g_at, late), late, 0.2 + (0.75 - 0.2) * late)
    # The last stretch eased into the loop's first frame exactly.
    w = ease((s - (PULL_IN_SECONDS - 0.5)) / 0.5)
    if w > 0:
        gym_fit.bridge_all(X, {k: m.copy() for k, m in X.items()}, _pull_way['H'], w)
    return X, {}


def pullup_out_at(t):
    s = t * PULL_OUT_SECONDS
    fall = _pull_way['fall']
    land = PULL_LET_GO + fall
    mH, mL, m0 = _pull_way['midH'], _pull_way['midLand'], _pull_way['mid0']
    if s < PULL_LET_GO:
        X, _ = pullup_at(0.0)
        return X, {}
    if s < land:     # falling
        v = s - PULL_LET_GO
        u = v / fall
        mid = Vector((mH.x + (mL.x - mH.x) * ease(u), mH.y + (mL.y - mH.y) * ease(u),
                      mH.z - 0.5 * PULL_FALL * CELL * v * v))
        X = _pull_body(mid, PULL_TILT[0] * (1 - u), PULL_KNEES + (PULL_LAND_KNEES - PULL_KNEES) * ease(u),
                       PULL_HEAD[0] * (1 - u))
        for side in ('L', 'R'):
            _swing_arm(X, side, _arm_way(175.0 - 125.0 * ease(u)), 0.0, 0.75 * (1 - ease(v / 0.1)))
        return X, {}
    # Landed: down into a crouch and up again; then a step back with each foot onto the standing place (A0), the
    # body going back over them; the arms from forward to hanging.
    v = s - land
    dip = math.sin(math.pi * min(1.0, v / PULL_LAND[2]))
    rise = ease(v / PULL_LAND[2])
    f0, gap, dur, lift = PULL_STEP
    back = ease((v - f0) / (gap + dur))
    up = mL.lerp(Vector((mL.x, mL.y, m0.z)), rise)
    mid = up.lerp(Vector((m0.x, m0.y, up.z)), back) + Vector((0, 0, -PULL_LAND[0] * CELL * dip))
    X = _pull_body(mid, -PULL_LAND[1] * dip, 0.0, -4.0 * dip)
    feet = {}
    for i, sd in enumerate(('L', 'R')):
        u = ease((v - f0 - i * gap) / dur)
        feet[sd] = _pull_way['Lf'][sd].lerp(_pull_way['A0'][sd], u) + Vector((0, 0, lift * CELL * math.sin(math.pi * u)))
    _plant_feet(X, feet)
    for side in ('L', 'R'):
        fwd = _arm_way(50.0) * reach_of(side) * 0.93
        _swing_arm(X, side, shoulder(X, side) + fwd.lerp(_pull_way['palm0'][side], rise), 0.0, 0.1, mid=True)
    # The end: the standing pose exactly.
    w = ease((s - (PULL_OUT_SECONDS - 0.3)) / 0.3)
    if w > 0:
        gym_fit.bridge_all(X, {k: m.copy() for k, m in X.items()}, _pull_way['S'], w)
    return X, {}


# ===================================================================================== exercise ball
# Rimbody_ExerciseBall (sbll_name, LyingFrontSame: as the bench press, lying face up). The pack's ball: 0.327 cells
# across the middle, its top 0.643. Crunches lying back over it: the small of the back on the ball's top, the feet flat
# on the floor ahead (the legs reach from there), the hands on the chest, the upper trunk curled up and let back down,
# and a slow wobble side to side as the ball is balanced on.
BALL_R = 0.327
BALL_AT = 0.0               # cells: the ball's middle along y (under the figure's place)
BALL_BACK = 0.30            # cells: the hips' joints this far ahead of the ball's middle (was 0.16, the hips on its top;
                            # Maru 2026-12-08: slid down the ball so the back rests on it)
BALL_LIE = 55.0             # degrees the body lies back from upright (with the drape, the back along the ball's top)
BALL_CRUNCH = 32.0          # degrees the upper trunk curls up at the top of a crunch
BALL_DRAPE = 35.0           # degrees the back arches back over the ball at the recline (the crunch curls up from there)
BALL_FEET = (0.14, 0.30)    # cells: the ankles out from the middle and ahead of the hip joints, on the floor
BALL_SECONDS = 2.8
BALL_UP = (0.10, 0.40)
BALL_DOWN = (0.55, 0.90)
BALL_WOBBLE = 3.0           # degrees of side to side roll, once a loop
_ball = {}


def _on_ball(curl, roll, lift=None):
    """lift: the body's height (Blender units) as found before, instead of fitting the back onto the ball."""
    X = stance(NARROW=0.8, LEAN=0.0, ARM=0.0)
    hp = X[HIPS] @ head[HIPS]
    X = walk.moved_all(about(hp, Vector((0, 1, 0)), roll) @ about(hp, Vector((1, 0, 0)), -BALL_LIE), X)
    for bone, share in ((SPINE, 0.45), (CHEST_BONE, 0.35)):
        turn_branch(X, bone, about(X[bone] @ head[bone], Vector((1, 0, 0)), curl * share))
    for bone in (NECK, HEAD):
        turn_branch(X, bone, about(X[bone] @ head[bone], Vector((1, 0, 0)), (12.0 + curl * 0.4) * 0.5))
    for name, leader in walk.FOLLOW.items():
        X[name] = X[leader]
    hips = (X[HIPS] @ head['thigh.L'] + X[HIPS] @ head['thigh.R']) / 2
    X = walk.moved_all(T(Vector((-hips.x, (BALL_AT - BALL_BACK) * CELL - hips.y, 0))), X)
    if lift is not None:
        return walk.moved_all(T(Vector((0, 0, lift))), X)
    # Up or down until the back just rests on the ball (its nearest skin point at the ball's radius).
    centre = C(0, BALL_AT, BALL_R)
    back = skin(X, only=('spine', 'spine.001', 'spine.002', 'spine.003', 'pelvis'))
    lo, hi = -0.5 * CELL, 1.0 * CELL
    for _ in range(30):
        mid = (lo + hi) / 2
        d = min((p + Vector((0, 0, mid)) - centre).length for p in back)
        if d < BALL_R * CELL:
            lo = mid
        else:
            hi = mid
    _ball['lift'] = hi
    return walk.moved_all(T(Vector((0, 0, hi))), X)


def _ball_back_gap(X):
    """The back's nearest skin to the ball's surface (cells; < 0 inside)."""
    centre = C(0, BALL_AT, BALL_R)
    back = skin(X, only=('spine', 'pelvis'))
    return min((p - centre).length for p in back) / CELL - BALL_R


def _ball_limbs(X):
    for side, sign in (('L', 1), ('R', -1)):
        hip = X[HIPS] @ head['thigh.' + side]
        ankle = Vector((sign * BALL_FEET[0] * CELL, hip.y - BALL_FEET[1] * CELL, 0.053 * CELL))
        walk.leg_to(side, hip, ankle, Vector((sign * 0.2, -0.3, 1.0)), X)
    # The hands on the chest, each on its own side, the fingers toward the middle.
    ch = X[CHEST_BONE]
    R = ch.to_3x3().normalized()
    for side, sign in (('L', 1), ('R', -1)):
        rest = head[CHEST_BONE] + Vector((sign * 0.06, 0, 0.06)) * CELL
        front = min((v for v in SKIN.get('spine.002', []) + SKIN.get('spine.003', [])
                     if abs(v.x - rest.x) < 0.03 * CELL and abs(v.z - rest.z) < 0.03 * CELL), key=lambda v: v.y,
                    default=rest - Vector((0, 0.12 * CELL, 0)))
        at = ch @ (front - Vector((0, 0.015 * CELL, 0)))
        facing = R @ Vector((0, 1, 0))
        fingers = R @ Vector((-sign, 0, 0.6))
        pole = Vector((sign * 1.0, 0.3, -0.5))
        grip(X, side, at, fingers, facing, pole, 0.25)


def ball_at(t):
    a0, a1 = BALL_UP
    b0, b1 = BALL_DOWN
    u = 0.0 if t < a0 else ease((t - a0) / (a1 - a0)) if t < a1 else 1.0 if t < b0 else \
        1.0 - ease((t - b0) / (b1 - b0)) if t < b1 else 0.0
    roll = BALL_WOBBLE * math.sin(2 * math.pi * t)
    # The hips stay where the crunch sits them on the ball (Maru, 2026-12-08: fitted afresh each frame, the hips and
    # legs were pulled up as the back came down); the back arches back toward BALL_DRAPE only as far as the ball lets
    # it, so it settles on the ball.
    if 'hips' not in _ball:
        _on_ball(BALL_CRUNCH - BALL_DRAPE, 0.0)
        _ball['hips'] = _ball['lift']
    curl = BALL_CRUNCH * u - BALL_DRAPE
    X = _on_ball(curl, roll, _ball['hips'])
    while _ball_back_gap(X) < -0.003 and curl < BALL_CRUNCH:
        curl += 1.0
        X = _on_ball(curl, roll, _ball['hips'])
    _ball_limbs(X)
    # The ball rolls a little under the wobble (turned about the forward line through its middle's foot).
    M = Matrix.Translation(Vector((0, BALL_AT, 0))) @ Matrix.Rotation(math.radians(roll * 0.5), 4, 'Y')
    return X, {'ball': (os.path.join(PACK, 'Rimbody_ExerciseBall.obj'), M)}


# ===================================================================================== spinning dummy
# Rimbody_SpinningDummy (reactivetraining_name, Center). The pack's dummy: a post 0.34 across up to 1.63, two arm bars
# across it at 0.88 .. 1.03 and 1.36 .. 1.51 and a leg bar at 0.46 .. 0.61. Our bare-fist strikes (walk.strike_at,
# melee_fist_R then melee_fist_L, as the game plays them) aimed at the lower arm, which is at the chibi's punching
# height; the dummy set so the fist's furthest reach meets the arm's near face, and turned a little by each blow
# (sprung back by the next), so it reads as the spinning dummy. The game would draw the dummy itself to turn it.
DUMMY_CLIPS = ('melee_fist_R', 'melee_fist_L')
DUMMY_STRIKE = 0.55         # seconds a blow
DUMMY_REST = 1.0            # seconds of guard between blows (Maru, 2026-12-09: strikes less often; was 0.25)
# (Maru, 2026-12-09: a slight bob and weave; then faster and subtler, more like an idle.) All through, the hips sway
# side to side (DUMMY_SWAY_HZ), dipping as they cross the middle, leant a little into each side; the feet stay planted
# (leg IK). Through each blow it eases to DUMMY_SWAY_STRIKE of itself, so the fist still meets the dummy.
DUMMY_WEAVE = 0.02          # cells the hips go out to each side
DUMMY_BOB = 0.012           # cells the hips go down as they cross the middle
DUMMY_ROLL = 3.0            # degrees the body leans into the side (about the hips: the head goes further)
DUMMY_SWAY_HZ = 1.3         # side to side and back a second (rounded to a whole number round the loop)
DUMMY_SWAY_STRIKE = 0.3     # share of the sway kept at a blow's reach
DUMMY_SPIN = 14.0           # degrees a blow turns the dummy (each the other way)
DUMMY_TOUCH = 0.01          # cells the fist reaches into the dummy's near face (a hit)
DUMMY_YAW = 90.0            # degrees the dummy is turned at rest: its leg bar across, not into the shins (the most
                            # clearance from the body over the blows of 0 .. 170 tried, 0.04 cells)
DUMMY_FACE = 0.17           # cells from the dummy's middle to the face the fists meet (the post's, at their height)
_dummy = {}


def _fist_branch(side):
    """The hand's own bones under it (fingers, thumb), parents first."""
    return sorted(walk.bones['hand.' + side].children_recursive, key=lambda b: len(b.parent_recursive))


def _hold_fist(X, side, hand_on_arm, fingers):
    """The hand turned on its forearm by hand_on_arm and each finger on the hand as given (turns, armature space), the
    wrist kept where it is."""
    hn = 'hand.' + side
    p = X[hn] @ head[hn]
    hq = X['forearm.' + side].to_quaternion() @ hand_on_arm
    X[hn] = Matrix.Translation(p) @ hq.to_matrix().to_4x4() @ Matrix.Translation(-head[hn])
    for b in _fist_branch(side):
        if b.name not in fingers or b.parent.name not in X:
            continue
        at = X[b.parent.name] @ head[b.name]
        X[b.name] = Matrix.Translation(at) @ (hq @ fingers[b.name]).to_matrix().to_4x4() @ Matrix.Translation(-head[b.name])


def _dummy_blow(t):
    """(clip, t within its blow or None between blows) for t round the loop."""
    span = DUMMY_STRIKE + DUMMY_REST
    k = int(t * len(DUMMY_CLIPS))
    u = (t * len(DUMMY_CLIPS) - k) * span
    return DUMMY_CLIPS[k], (u / DUMMY_STRIKE if u < DUMMY_STRIKE else None), k


def dummy_setup():
    # Where each blow's fist reaches furthest forward, and when.
    reach = []
    for clip in DUMMY_CLIPS:
        side = clip[-1]
        best = None
        for i in range(41):
            X, _ = walk.strike_at(i / 40, clip)
            fist = X['hand.' + side] @ tail['hand.' + side]
            if best is None or fist.y < best[0].y:
                best = (fist, i / 40)
        reach.append(best)
    _dummy['hits'] = [r[1] for r in reach]
    # Each hand's fist as it lands its own blow (its turn on the forearm, and every finger's on the hand), held all
    # through (Maru, 2026-12-12: during the right hand's blow the left wrist hung oddly down).
    _dummy['fist'] = {}
    for clip, (fist, u) in zip(DUMMY_CLIPS, reach):
        side = clip[-1]
        X, _ = walk.strike_at(u, clip)
        hq = X['hand.' + side].to_quaternion()
        _dummy['fist'][side] = (X['forearm.' + side].to_quaternion().inverted() @ hq,
                                {b.name: hq.inverted() @ X[b.name].to_quaternion() for b in _fist_branch(side) if b.name in X})
    front = min(r[0].y for r in reach) / CELL
    # The arm bar's near face: the post's middle 0.17 behind it (the bars' half depth is about 0.075 past the post).
    _dummy['at'] = front + DUMMY_TOUCH - DUMMY_FACE
    print('GYM dummy: the fists reach %.3f ahead at %s of the blows, %.2f / %.2f up; the dummy %.3f ahead'
          % (-front, ', '.join('%.2f' % r[1] for r in reach), reach[0][0].z / CELL, reach[1][0].z / CELL, -_dummy['at']))


def _bob_weave(X, t, k, u):
    """The idle sway over the strike pose X (k the blow, u its progress or None in the guard after it)."""
    span = DUMMY_STRIKE + DUMMY_REST
    n = len(DUMMY_CLIPS)
    keep = 1.0 if u is None else 1.0 - (1.0 - DUMMY_SWAY_STRIKE) * math.sin(math.pi * min(1.0, max(0.0, u)))
    a = 2 * math.pi * max(1, round(DUMMY_SWAY_HZ * n * span)) * t
    side = DUMMY_WEAVE * math.sin(a) * keep
    down = DUMMY_BOB * math.cos(a) ** 2 * keep
    roll = DUMMY_ROLL * math.sin(a) * keep
    hips = X[HIPS] @ head[HIPS]
    M = T(Vector((side * CELL, 0, -down * CELL))) @ about(hips, Vector((0, 1, 0)), roll)
    Y = walk.moved_all(M, X)
    for sd, sign in (('L', 1), ('R', -1)):
        ft = 'foot.' + sd
        hip0, knee0 = X[HIPS] @ head['thigh.' + sd], X['shin.' + sd] @ head['shin.' + sd]
        ankle = X[ft] @ head[ft]
        pole = knee0 - (hip0 + ankle) / 2
        walk.leg_to(sd, Y[HIPS] @ head['thigh.' + sd], ankle, pole, Y, turn=X[ft].to_3x3().to_4x4())
        for b in ('toe.', 'heel.02.'):
            if b + sd in X:
                Y[b + sd] = X[b + sd]
    return Y


def dummy_at(t):
    clip, u, k = _dummy_blow(t)
    if u is None:
        X, _ = walk.strike_at(0.0, clip)
    else:
        X, _ = walk.strike_at(u, clip)
    X = _bob_weave(X, t, k, u)
    for side in 'LR':
        _hold_fist(X, side, *_dummy['fist'][side])
    # The dummy's turn: kicked at each hit, easing back toward its rest before the next.
    spin = 0.0
    n = len(DUMMY_CLIPS)
    for j in range(n):
        hit = (j + _dummy['hits'][j] * DUMMY_STRIKE / (DUMMY_STRIKE + DUMMY_REST)) / n
        since = (t - hit) % 1.0
        sign = 1 if j % 2 == 0 else -1
        spin += sign * DUMMY_SPIN * math.exp(-since * 6.0) * math.sin(min(since * 40.0, math.pi / 2)) \
            * (1 if since < 1.0 / n + 0.2 else 0.0)
    M = Matrix.Translation(Vector((0, _dummy['at'], 0))) @ Matrix.Rotation(math.radians(DUMMY_YAW + spin), 4, 'Z')
    return X, {'dummy': (os.path.join(PACK, 'Rimbody_SpinningDummy.obj'), M)}


# ===================================================================================== the deadlift touch-up
# (Maru, 2026-12-12: the hands float a little off the bar, the right higher than the left at the top.) The deadlift is
# the pose dump of render_video.py's fit (Models/unused/gym_dumps/deadlift.json); played through here (DEADLIFT_TOUCH)
# by both the export (gym_export's dump clips) and the renders (CLIPS['deadlift']): the arms held to the rig's limits
# first (as walk.apply_pose will: the export did it after the fit, moving the hands off the bar as the dumbbells' were),
# then, while both hands are on the bar, the right wrist brought down to the left's height (IK, the elbow its own way,
# the hand's turn kept), and the bar raised to the palms (DEADLIFT_TOUCH_GAP cells between palm and shaft), eased in
# by its height off the floor (it stays on the floor at the pickup).
DEADLIFT_TOUCH = True
DEADLIFT_SHAFT = (0.3035, 0.069)   # the barbell OBJ's shaft: its middle's height and half thickness (model units)
DEADLIFT_TOUCH_GAP = -0.005        # cells from the palm's surface to the shaft's (as the pickup holds it: pressed a little in)
DEADLIFT_ON = 0.06                 # cells: palms within this of the shaft count as on it (not the drop, the swing)
_deadlift = {}


def _shaft_gap(X, side, M):
    """How far the palm's middle is off the shaft's surface (Blender units), and the shaft's up way."""
    hn = 'hand.' + side
    palm = X[hn] @ head[hn].lerp(tail[hn], 0.5)
    mid = M @ Vector((0.0, 0.0, DEADLIFT_SHAFT[0]))
    along = (M.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
    d = palm - mid
    d = d - along * d.dot(along)
    r = DEADLIFT_SHAFT[1] * M.to_3x3().to_scale().x
    return d.length - r - walk.HAND_HALF * walk.LEG


def deadlift_touch(X, M):
    """The dump's pose X and bar placing M (Blender units) touched up as above; returns them."""
    X = dict(X)
    if walk.COLLAR_CAP:
        walk.cap_collars(X)
    if walk.ARM_LIMITS:
        walk.limit_arms(X, None)
    if M is None or not DEADLIFT_TOUCH:
        return X, M
    gl, gr = _shaft_gap(X, 'L', M), _shaft_gap(X, 'R', M)
    on = DEADLIFT_ON * CELL
    if max(gl, gr) > on:
        return X, M
    k = ease(min(1.0, (on - max(gl, gr)) / (0.3 * on)))   # (whole once both are near it)
    hn = 'hand.R'
    wl = X['hand.L'] @ head['hand.L']
    wr = X[hn] @ head[hn]
    for _ in range(4):   # (the rig's arm limits run again as the pose is set, and can lift it back: repeated till it stays)
        wr = X[hn] @ head[hn]
        over = _shaft_gap(X, 'R', M) - _shaft_gap(X, 'L', M)   # the right palm as far onto the bar as the left's
        if over <= 0.001 * CELL:
            break
        want = wr.z - over
        branch = [walk.bones[hn]] + list(walk.bones[hn].children_recursive)
        keep = {b.name: X[b.name].copy() for b in branch if b.name in X}
        elbow = X['forearm.R'] @ head['forearm.R']
        sh = X['upper_arm.R'] @ head['upper_arm.R']
        u = (wr - sh).normalized()
        pole = (elbow - sh) - u * (elbow - sh).dot(u)
        pole = X[CHEST_BONE].to_3x3().inverted() @ pole.normalized()
        target = Vector((wr.x, wr.y, wr.z + (want - wr.z) * k))
        walk.arm_to('R', -1, target, X, pole=pole)
        move = Matrix.Translation((X['forearm.R'] @ head[hn]) - wr)
        for nm, Mb in keep.items():
            X[nm] = move @ Mb
        if walk.ARM_LIMITS:
            walk.limit_arms(X, None)
    low = _deadlift.get('low')
    lift = 1.0 if low is None else ease(min(max((M.translation.z - low) / (0.05 * CELL), 0.0), 1.0))
    g = max(_shaft_gap(X, 'L', M), _shaft_gap(X, 'R', M)) - DEADLIFT_TOUCH_GAP * CELL   # (the higher palm onto it)
    if g > 0.0:
        M = Matrix.Translation(Vector((0.0, 0.0, g * k * lift))) @ M
    return X, M


def dump_clip(stem, slot, model):
    """(at, seconds): a pose dump played as a CLIPS entry, the deadlift touched up; props in cells."""
    import json
    with open(os.path.join(os.path.dirname(os.path.dirname(HERE)), 'Models', 'unused', 'gym_dumps', stem + '.json')) as f:
        d = json.load(f)
    poses = [{b: Matrix([v[0:4], v[4:8], v[8:12], v[12:16]]) for b, v in fr['bones'].items()} for fr in d['frames']]
    props = [Matrix([fr['prop'][0:4], fr['prop'][4:8], fr['prop'][8:12], fr['prop'][12:16]]) if fr['prop'] else None for fr in d['frames']]
    n = len(poses)
    if stem == 'deadlift':
        _deadlift['low'] = min(p.translation.z for p in props if p is not None)
    S = Matrix.Diagonal((CELL, CELL, CELL, 1)).inverted()

    def at(t):
        i = min(n - 1, int(round(t * n))) % n
        X, M = (deadlift_touch(poses[i], props[i]) if stem == 'deadlift' else (poses[i], props[i]))
        return X, ({slot: (model, S @ M)} if M is not None else {})
    return at, n / float(d.get('fps', 30))


# ===================================================================================== the back squat's lead-in
# (Maru, 2026-12-12: Rimbody's barbell lies on the floor and is lifted for the squats; the deadlift's lift is the better
# one, then the squat take, sped up, so the squats start sooner.) The deadlift (its touched-up dump) from standing after
# its drop (SQIN_DL_FROM) round to the top of its pull (SQIN_DL_TO, frames of the 30 fps dump, SQIN_DL_SPEED times
# faster); merged over SQIN_MERGE seconds into the squat take (bbsq_02, anim_scripts/gym_squat_in_raw_clip.json, which
# starts 5 s into it) at SQIN_TAKE_FROM s, played to SQIN_TAKE_TO s at the speeds in SQIN_TAKE_SPEED (the long hold at the
# chest fastest), the body moved where it meets the deadlift; then eased into the squat loop's first frame (pose and bar)
# over SQIN_INTO seconds. The bar: the deadlift's, then between the palms (the arms held to the rig's limits first), then
# the loop's, each eased into the next.
SQIN_DL_FROM, SQIN_DL_TO, SQIN_DL_SPEED = 150, 112, 1.25
SQIN_MERGE = 0.5
SQIN_TAKE_FROM, SQIN_TAKE_TO = 8.0, 20.0
SQIN_TAKE_SPEED = ((8.0, 9.0, 1.0), (9.0, 17.0, 5.0), (17.0, 20.0, 1.2))   # (from, to, times faster) in take seconds: the standing with the bar at the hips (9-17) fastest
SQIN_INTO = 0.8
SQIN_TAKE_START = 5.0       # take seconds where gym_squat_in_raw begins
_dumps = {}


def _dump(stem):
    if stem not in _dumps:
        import json
        with open(os.path.join(os.path.dirname(os.path.dirname(HERE)), 'Models', 'unused', 'gym_dumps', stem + '.json')) as f:
            d = json.load(f)
        poses = [{b: Matrix([v[0:4], v[4:8], v[8:12], v[12:16]]) for b, v in fr['bones'].items()} for fr in d['frames']]
        props = [Matrix([fr['prop'][0:4], fr['prop'][4:8], fr['prop'][8:12], fr['prop'][12:16]]) if fr['prop'] else None
                 for fr in d['frames']]
        _dumps[stem] = (poses, props, float(d.get('fps', 30)))
    return _dumps[stem]


def _take_secs(a, b):
    """Seconds the retimed take plays from take time a to b."""
    out = 0.0
    for f0, f1, k in SQIN_TAKE_SPEED:
        lo, hi = max(a, f0), min(b, f1)
        if hi > lo:
            out += (hi - lo) / k
    return out


def _take_time(sec):
    """The take time sec seconds into the retimed take (from SQIN_TAKE_FROM)."""
    t = SQIN_TAKE_FROM
    for f0, f1, k in SQIN_TAKE_SPEED:
        span = (f1 - f0) / k
        if sec <= span:
            return f0 + sec * k
        sec -= span
        t = f1
    return t + sec


def _palm_bar(X, scale):
    """The barbell against the palms (Blender units): each palm's own facing (gym_fit's measured palm) puts the shaft's
    middle its half thickness and the hand's off the palm, under an overhand grip, on top in the chest hold; the bar
    through the two such points' middle, along them, level."""
    r = DEADLIFT_SHAFT[1] * scale + walk.HAND_HALF * walk.LEG
    pts = []
    for side, sign in (('L', 1), ('R', -1)):
        hn = 'hand.' + side
        n0 = gym_fit._measured_palm()
        n0.x *= -sign
        facing = (X[hn].to_3x3().normalized() @ n0).normalized()
        pts.append(X[hn] @ head[hn].lerp(tail[hn], 0.5) + facing * r)
    mid = (pts[0] + pts[1]) / 2
    ax = pts[1] - pts[0]
    ax.z = 0.0
    ax = -(ax.normalized() if ax.length > 1e-6 else Vector((-1.0, 0.0, 0.0)))
    up = Vector((0.0, 0.0, 1.0))
    R = Matrix((ax, up.cross(ax), up)).transposed()
    return Matrix.Translation(mid - (R @ Vector((0.0, 0.0, DEADLIFT_SHAFT[0] * scale)))) @ R.to_4x4() @ Matrix.Scale(scale, 4)


def _blend_m(A, B, w):
    la, qa, sa = A.decompose()
    lb, qb, sb = B.decompose()
    return Matrix.LocRotScale(la.lerp(lb, w), qa.slerp(qb, w), sa.lerp(sb, w))


def _squat_in_parts():
    poses, props, fps = _dump('deadlift')
    n = len(poses)
    _deadlift['low'] = min(p.translation.z for p in props if p is not None)
    dl_frames = list(range(SQIN_DL_FROM, n)) + list(range(0, SQIN_DL_TO + 1))
    dl_secs = len(dl_frames) / fps / SQIN_DL_SPEED
    take_secs = _take_secs(SQIN_TAKE_FROM, SQIN_TAKE_TO)
    return poses, props, fps, dl_frames, dl_secs, take_secs


def squat_in_seconds():
    _, _, _, _, dl_secs, take_secs = _squat_in_parts()
    return dl_secs + take_secs + SQIN_INTO


def _squat_take_pose(T):
    clip = _take_clip('gym_squat_in_raw')
    p = (T - SQIN_TAKE_START) * clip.get('fps', 30) / clip['frames']
    X = walk.mocap_at(clip, min(max(p, 0.0), 0.9999), Quaternion())
    if walk.COLLAR_CAP:
        walk.cap_collars(X)
    if walk.ARM_LIMITS:
        walk.limit_arms(X, None)
    return X


def squat_in_at(t):
    poses, props, fps, dl_frames, dl_secs, take_secs = _squat_in_parts()
    total = dl_secs + take_secs + SQIN_INTO
    sec = min(max(t, 0.0), 0.9999) * total
    scale = props[0].to_3x3().to_scale().x
    # the deadlift part (its last frame held through the merge)
    k = min(sec, dl_secs) / dl_secs * (len(dl_frames) - 1)
    i = int(k)
    fi = dl_frames[i]
    XD, MD = deadlift_touch(poses[fi], props[fi])
    # where the take is moved to meet it: its hips over the deadlift's at the merge's start (level only)
    if 'sqin_shift' not in _deadlift:
        last = dl_frames[-1]
        XL, _ = deadlift_touch(poses[last], props[last])
        XT = _squat_take_pose(SQIN_TAKE_FROM)
        d = XL[HIPS] @ head[HIPS] - XT[HIPS] @ head[HIPS]
        _deadlift['sqin_shift'] = Vector((d.x, d.y, 0.0))
    shift = T(_deadlift['sqin_shift'])
    if sec <= dl_secs - SQIN_MERGE:
        return XD, {'bar': (BAR_OBJ, Matrix.Diagonal((CELL, CELL, CELL, 1)).inverted() @ MD)}
    ts = max(0.0, sec - (dl_secs - SQIN_MERGE))
    XT = walk.moved_all(shift, _squat_take_pose(_take_time(min(ts, take_secs))))
    MT = _palm_bar(XT, scale)
    # (in the merges the bar is put against the blended hands, the deadlift's or the loop's own placing's difference from
    # that eased in or out: blended apart, the hands left it for a moment)
    if ts < SQIN_MERGE:
        w = ease(ts / SQIN_MERGE)
        X = _blend(XD, XT, w)
        M = _blend_m(MD, _palm_bar(XD, scale), w)   # (the deadlift's bar eased onto the palm rule's...)
        M = Matrix.Translation(_palm_bar(X, scale).translation - _palm_bar(XD, scale).translation) @ M if w > 0 else M
        M = _blend_m(M, _palm_bar(X, scale), w)
    else:
        X, M = XT, MT
    into = sec - (dl_secs - SQIN_MERGE + take_secs)
    if into > 0.0:
        sp, sm, _ = _dump('squat')
        w = ease(min(into / SQIN_INTO, 1.0))
        X = _blend(X, sp[0], w)
        M = _blend_m(_palm_bar(X, scale), Matrix.Translation(_palm_bar(X, scale).translation - _palm_bar(sp[0], scale).translation) @ sm[0], w)
    return X, {'bar': (BAR_OBJ, Matrix.Diagonal((CELL, CELL, CELL, 1)).inverted() @ M)}


# ---- the lead-in made as the deadlift was (Maru, 2026-12-12, on the first: a lot of shake from the take's hands, the bar
# leaving them past the neck and sitting in the head, the grip narrowed to the take's): planned for every frame first
# (SQ2_FPS), each part smoothed. The deadlift to the top of its pull (where the bar stops rising); the take's body from
# SQIN_TAKE_FROM (merged as before, retimed by SQIN_TAKE_SPEED), each bone's turn smoothed over SQ2_BODY_SMOOTH frames
# each way; the bar's path planned in the chest's frame: hanging as at the deadlift's top, then over the take's over-the-
# head stretch (SQ2_OVER, paced by how far along its own path the take's hands are) up a curve in front of the face, over
# the head at the arms' reach and down onto the back where the squat loop holds it, smoothed; the head tucked forward
# as far as the bar needs to clear it (SQ2_HEAD_CLEAR), smoothed; the hands put on the bar (gym_fit.hand_on_measured),
# at the deadlift's width, widening to the loop's as it comes down onto the back, the palms going round from over the
# bar (the deadlift's grip) by its front to under it (pressing) and on to the loop's; then eased into the loop.
SQ2_FPS = 30
SQ2_FROM, SQ2_TO = 9.0, 22.5  # take seconds: standing with the bar at the hips (its own pickup over) .. the bar on the back
SQ2_SPEED = ((9.0, 12.5, 5.0),    # standing, the bar at the hips
             (12.5, 17.5, 2.0),   # the slow raise to the shoulders
             (17.5, 18.0, 1.0),   # the press overhead
             (18.0, 21.0, 10.0),  # held overhead (Maru, 2026-12-12: shorter; was 4x)
             (21.0, 22.5, 1.0))   # lowered onto the back
# Speed variants to compare (Maru, 2026-12-12), picked by M3AT_SQ2_SPEED=middle|brisk|relaxed|pick (the default): the
# deadlift's speed, each take stretch's, and the ease into the loop (seconds).
SQ2_VARIANTS = {
    'middle': (1.25, SQ2_SPEED, 0.8),   # (the first, 10.3 s)
    'brisk': (1.5, ((9.0, 12.5, 8.0), (12.5, 17.5, 3.0), (17.5, 18.0, 1.2), (18.0, 21.0, 15.0), (21.0, 22.5, 1.3)), 0.6),
    'relaxed': (1.0, ((9.0, 12.5, 4.0), (12.5, 17.5, 1.5), (17.5, 18.0, 1.0), (18.0, 21.0, 6.0), (21.0, 22.5, 0.9)), 1.0),
    # Maru's pick, 2026-12-13: brisk, but slower from the chest to overhead
    'pick': (1.5, ((9.0, 12.5, 8.0), (12.5, 15.0, 3.5), (15.0, 17.5, 1.6), (17.5, 18.0, 0.7), (18.0, 21.0, 12.0), (21.0, 22.5, 1.3)), 0.6),
}
SQ2_VARIANT = os.environ.get('M3AT_SQ2_SPEED', 'pick')
SQIN_DL_SPEED, SQ2_SPEED, SQ2_INTO = SQ2_VARIANTS[SQ2_VARIANT]
SQ2_PALMS = ((12.5, 16.0), (16.0, 17.5), (21.0, 22.5))   # take seconds the palms go round: over -> the body's side, -> under, under -> the loop's
SQ2_BODY_SMOOTH = 6           # frames each way the take's body turns are smoothed (a gaussian, sigma a third of it)
SQ2_BAR_SMOOTH = 8            # frames each way the bar's path is smoothed
SQ2_HEAD_CLEAR = 0.03         # cells between the bar's surface and the head
SQ2_BODY_GAP = 0.02           # cells between the bar's surface and the body's front on its way up
SQ2_TUCK_MOST = 70.0          # degrees the head may be tucked forward under the bar
SQ2_REACH = 0.97              # share of the arm's reach the bar's top is planned at
SQ2_TURN = float(os.environ.get('M3AT_SQ2_TURN', '-1'))   # the hands turned over on the back, the fingers going by the inside (-1; by the outside, 1, the forearm winds past walk.limit_arms' most and the right hand ended half a turn off the loop's)
SQ2_CURL = 0.6                # the fists round the bar (of walk.FIST)
_sq2 = {}


def _gauss_weights(w):
    import math as _m
    sig = max(w / 3.0, 1e-3)
    return [_m.exp(-0.5 * (k / sig) ** 2) for k in range(-w, w + 1)]


def _smooth_poses(seq, w):
    """Each bone's turn (and the root's place) averaged over w frames each way, then the bones chained again from the
    root (as apply_pose will: turns only)."""
    if w <= 0:
        return seq
    g = _gauss_weights(w)
    n = len(seq)
    names = [b.name for b in sorted(walk.bones, key=lambda b: len(b.parent_recursive)) if b.name in seq[0]]
    out = []
    for i in range(n):
        X = {}
        for nm in names:
            q0 = seq[i][nm].to_quaternion()
            acc = Vector((0.0, 0.0, 0.0, 0.0))
            for k, wt in zip(range(-w, w + 1), g):
                q = seq[min(max(i + k, 0), n - 1)][nm].to_quaternion()
                if q.dot(q0) < 0.0:
                    q = -q
                acc += Vector((q.w, q.x, q.y, q.z)) * wt
            q = Quaternion(acc).normalized()
            b = walk.bones[nm]
            if b.parent is None or b.parent.name not in X:
                loc = sum((seq[min(max(i + k, 0), n - 1)][nm] @ head[nm] * wt for k, wt in zip(range(-w, w + 1), g)), Vector()) / sum(g)
            else:
                loc = X[b.parent.name] @ head[nm]
            X[nm] = Matrix.Translation(loc) @ q.to_matrix().to_4x4() @ Matrix.Translation(-head[nm])
        for nm in seq[i]:
            if nm not in X:
                X[nm] = seq[i][nm]
        out.append(X)
    return out


def _smooth_points(pts, w):
    g = _gauss_weights(w)
    n = len(pts)
    return [sum((pts[min(max(i + k, 0), n - 1)] * wt for k, wt in zip(range(-w, w + 1), g)), Vector()) / sum(g) for i in range(n)]


def _chest_frame(X):
    b = walk.bones[CHEST_BONE]
    return X[CHEST_BONE] @ b.matrix_local


def _bar_m(center, axis_x, scale):
    """A barbell placing (Blender units) with its shaft's middle at center, along axis_x (level)."""
    ax = Vector((axis_x.x, axis_x.y, 0.0)).normalized()
    up = Vector((0.0, 0.0, 1.0))
    R = Matrix((ax, up.cross(ax), up)).transposed()
    return Matrix.Translation(center - R @ Vector((0.0, 0.0, DEADLIFT_SHAFT[0] * scale))) @ R.to_4x4() @ Matrix.Scale(scale, 4)


def _bar_center(M):
    return M @ Vector((0.0, 0.0, DEADLIFT_SHAFT[0]))


def _bar_axis(M):
    return (M.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()


def _catmull(P, u):
    """A Catmull-Rom curve through the points P (ends doubled) at u (0 .. 1 by segments)."""
    m = len(P) - 1
    x = min(max(u, 0.0), 1.0) * m
    i = min(int(x), m - 1)
    t = x - i
    p0, p1, p2, p3 = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, m)]
    return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t * t * t)


def _sq2_head_points():
    if 'head_pts' not in _sq2:
        ob = bpy.data.objects['Head']
        M = walk.arm.matrix_world.inverted() @ ob.matrix_world
        _sq2['head_pts'] = [M @ v.co for v in ob.data.vertices]   # rest, armature space (rides spine.006)
    return _sq2['head_pts']


def _tuck(X, deg):
    """The head (spine.006 and what hangs on it) tucked forward deg degrees about its joint, about the chest's across."""
    if abs(deg) < 1e-4:
        return X
    Y = dict(X)
    hb = 'spine.006'
    pivot = X[hb] @ head[hb]
    ax = (_chest_frame(X).to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
    turn_branch(Y, hb, about(pivot, ax, deg * _sq2['tuck_sign']))
    return Y


def _sq2_head_gap(X, center, axis, r):
    """The bar's surface's nearest to the head (Blender units)."""
    M = X['spine.006']
    best = 1e9
    for v in _sq2_head_points()[::2]:
        p = M @ v
        d = p - center
        d = d - axis * d.dot(axis)
        best = min(best, d.length - r)
    return best


def _hands_on_bar(X, center, axis, width, contact, scale, ways=None):
    """Both palms on the bar at width (Blender units between the palms' middles), each on the contact side (a way
    from the shaft's middle, square to it), the fist closed round it. ways: {side: the fingers' way across the palm}."""
    r = DEADLIFT_SHAFT[1] * scale   # (hand_on_measured takes the palm's surface: on the shaft's)
    miss = 0.0
    for side, sign in (('L', 1), ('R', -1)):
        along = axis if (axis.x > 0) == (sign > 0) else -axis   # (the left hand at +x)
        at = center + along * width / 2 + contact * r
        facing = -contact
        sh = X['upper_arm.' + side] @ head['upper_arm.' + side]
        arm = at - sh
        fingers = arm - axis * arm.dot(axis) - facing * arm.dot(facing)
        if fingers.length < 1e-6:
            fingers = facing.cross(axis)
        if ways:
            fingers = ways[side]
        pole_w = Vector((sign * 1.0, 0.4, -0.3)).lerp(Vector((sign * 1.0, 0.1, 0.4)), min(max((at.z - sh.z) / (0.2 * CELL), 0.0), 1.0))
        pole = X[CHEST_BONE].to_3x3().inverted() @ pole_w
        for _ in range(2):
            gym_fit.hand_on_measured(side, sign, at, fingers.normalized(), facing, X, pole=pole)
            if walk.ARM_LIMITS:
                walk.limit_arms(X, None)
        miss = max(miss, gym_fit.MISSED.get(side, Vector()).length)
        walk.close_hand(X, side, sign, SQ2_CURL)
    return miss


def _sq2_take_secs():
    return sum((f1 - f0) / k for f0, f1, k in SQ2_SPEED)


def _sq2_take_time(sec):
    """The take time sec seconds into the retimed take (SQ2_SPEED)."""
    for f0, f1, k in SQ2_SPEED:
        span = (f1 - f0) / k
        if sec <= span:
            return f0 + sec * k
        sec -= span
    return SQ2_TO


def _sq2_take_secs_to(Tq):
    """Seconds the retimed take (SQ2_SPEED) takes from its start to take time Tq."""
    out = 0.0
    for f0, f1, k in SQ2_SPEED:
        lo, hi = f0, min(f1, Tq)
        if hi > lo:
            out += (hi - lo) / k
    return out


def _sq2_timing():
    poses, props, fps = _dump('deadlift')
    n = len(poses)
    zs = [p.translation.z for p in props]
    top = max(zs[:n // 2 + n // 4])
    f_top = next(k for k in range(n) if zs[k] >= top - 0.003 * CELL)   # (the deadlift until its bar stops rising)
    dl_frames = list(range(SQIN_DL_FROM, n)) + list(range(0, f_top + 1))
    a = len(dl_frames) / fps / SQIN_DL_SPEED
    return dl_frames, a, _sq2_take_secs()


def squat_in2_second_of(Tq):
    """The lead-in's second at which the take is at Tq (take seconds), whatever the speeds (SQ2_VARIANT)."""
    return _sq2_timing()[1] + _sq2_take_secs_to(Tq)


def squat_in2_seconds():
    _, a, b = _sq2_timing()
    return a + b + SQ2_INTO


def _smooth_between(want, weight, lo, hi, fixed, lam=1000.0):
    """The smoothest line (least change of acceleration) near want by weight, held between lo and hi each frame and
    going on from the fixed values before it. (ADMM on the box: plain numpy, Blender has no solver.)"""
    import numpy as np
    m, n = len(fixed), len(want)
    w = np.array([1e5] * m + list(weight))
    y0 = np.array(list(fixed) + list(want))
    lo_, hi_ = np.array(list(fixed) + list(lo)), np.array(list(fixed) + list(hi))
    D = np.diff(np.eye(m + n), 3, axis=0)
    P = lam * D.T @ D + np.diag(w)
    rho = 1.0
    inv = np.linalg.inv(P + rho * np.eye(m + n))
    z, u = np.clip(y0, lo_, hi_), np.zeros(m + n)
    for _ in range(4000):
        x = inv @ (w * y0 + rho * (z - u))
        z = np.clip(x + u, lo_, hi_)
        u += x - z
    return list(x[m:])


def _steady_bar(body, centers, contacts, widths, us, skins, before, ax0, ax1, end, r_bar, arm, r_off):
    """The planned bar without its wobble (Maru, 2026-12-13): it had turned with the chest (4 degrees one way, then 5 to 7
    the other, the long bar's plates swinging nearly 0.2 cells) and gone forward and back twice on its way up. Held square
    to the deadlift's way till it comes down behind, then eased to the loop's; across, straight to the loop's place; its
    height never falling on the way up; and forward and back the smoothest line between how far forward the arms reach
    and how far back the body and face let it (where the two cross, the hands stay on it)."""
    import numpy as np
    n = len(body)
    if ax0.dot(ax1) < 0:
        ax1 = -ax1
    top = next(i for i in range(n) if us[i] >= 0.75)
    down = max(i for i in range(n) if us[i] <= 0.75)
    axes = [ax0.lerp(ax1, ease((i - down) / max(n - 1 - down, 1))).normalized() for i in range(n)]
    contacts = [(c - a * c.dot(a)).normalized() for c, a in zip(contacts, axes)]
    C = CELL
    xs = [before[-1].x + (end.x - before[-1].x) * ease(i / max(n - 1, 1)) for i in range(n)]
    zs, run = [], before[-1].z
    for i in range(n):
        run = max(run, centers[i].z) if i <= top else centers[i].z
        zs.append(run)
    big = [9e3] * n
    zs = [v * C for v in _smooth_between([z / C for z in zs], [1.0] * n, [-v for v in big], big, [b.z / C for b in before], 300.0)]
    grid = [v * 0.004 for v in range(-125, 76)]   # cells, forward (-) to back
    lo, hi, crossed = [], [], 0
    for i, X in enumerate(body):
        a = axes[i]
        sh = {sd: X['upper_arm.' + sd] @ head['upper_arm.' + sd] for sd in 'LR'}
        can = []
        for g in grid:
            c = Vector((xs[i], g * C, zs[i]))
            if all((c + (a if (a.x > 0) == (sg > 0) else -a) * widths[i] / 2 + contacts[i] * r_off - sh[sd]).length <= arm
                   for sd, sg in (('L', 1), ('R', -1))):
                can.append(g)
        y = centers[i].y / C
        l_, h_ = (can[0], can[-1]) if can else (y, y)
        if us[i] < 0.5:   # (up the front: clear of the body and the face)
            pts = list(skins.get(i, [])) + [X['spine.006'] @ v for v in _sq2_head_points()]
            q = np.array([tuple(p) for p in pts]) / C
            q = q[np.abs(q[:, 0] - xs[i] / C) < 0.25]
            dz = q[:, 2] - zs[i] / C
            need = r_bar / C + SQ2_BODY_GAP
            near = np.abs(dz) < need
            if near.any():   # (the furthest back that clears every point in front of it)
                front = float((q[near, 1] - np.sqrt(need ** 2 - dz[near] ** 2)).min())
                if front < l_:
                    crossed += 1
                h_ = max(l_, min(h_, front))
        elif us[i] >= 0.75 and i > down:
            l_, h_ = min(y, h_) - 0.004, max(y, l_) + 0.004   # (down behind: as planned)
        lo.append(l_); hi.append(h_)
    # (never forward again once it is out: each frame's limits drawn in by the later frames' back limit and the earlier
    # ones' forward limit, from the furthest out on, where they leave room)
    out = min(range(top), key=lambda i: centers[i].y if us[i] < 0.1 else 9e9)
    h2, l2 = list(hi), list(lo)
    for i in range(down - 1, out - 1, -1):
        h2[i] = min(h2[i], h2[i + 1])
    for i in range(out + 1, down + 1):
        l2[i] = max(l2[i], l2[i - 1])
    tight = sum(1 for i in range(out, down + 1) if l2[i] > h2[i])
    for i in range(out, down + 1):
        if l2[i] <= h2[i]:
            lo[i], hi[i] = l2[i], h2[i]
    print('GYM squat lead-in: no room to keep it from going forward again in %d frames' % tight)
    want = [c.y / C for c in centers]
    weight = [0.0005 if i <= down else 1.0 for i in range(n)]
    ys = _smooth_between(want, weight, lo, hi, [b.y / C for b in before])
    print('GYM squat lead-in: the bar steadied; the arms short of clearing the body in %d frames; off its limits at most %.3f cells'
          % (crossed, max(max(l_ - y, y - h_, 0.0) for y, l_, h_ in zip(ys, lo, hi))))
    return [Vector((x, y * C, z)) for x, y, z in zip(xs, ys, zs)], axes, contacts


def _sq2_build():
    poses, props, fps = _dump('deadlift')
    _deadlift['low'] = min(p.translation.z for p in props if p is not None)
    dl_frames, A, B = _sq2_timing()
    total = A + B + SQ2_INTO
    N = int(round(total * SQ2_FPS))
    scale = props[0].to_3x3().to_scale().x
    r_bar = DEADLIFT_SHAFT[1] * scale
    r_off = r_bar + walk.HAND_HALF * walk.LEG
    loopP, loopM, _ = _dump('squat')
    L0, M0 = loopP[0], loopM[0]
    _sq2['tuck_sign'] = 1.0
    t1 = _tuck(L0, 20.0)
    _sq2['tuck_sign'] = 1.0 if (t1['spine.006'] @ tail['spine.006']).y < (L0['spine.006'] @ tail['spine.006']).y else -1.0

    def dl_at(sec):
        x = min(sec * fps * SQIN_DL_SPEED, len(dl_frames) - 1)
        i = int(x)
        j = min(i + 1, len(dl_frames) - 1)
        Xa, Ma = deadlift_touch(poses[dl_frames[i]], props[dl_frames[i]])
        Xb, Mb = deadlift_touch(poses[dl_frames[j]], props[dl_frames[j]])
        return _blend(Xa, Xb, x - i), _blend_m(Ma, Mb, x - i)
    XD, MD = dl_at(A)
    XT0 = _squat_take_pose(SQ2_FROM)
    d = XD[HIPS] @ head[HIPS] - XT0[HIPS] @ head[HIPS]
    shift = T(Vector((d.x, d.y, 0.0)))
    secs = [k / SQ2_FPS for k in range(N + 1)]
    kA = next(k for k, s_ in enumerate(secs) if s_ >= A)
    Ts = [_sq2_take_time(secs[k] - A) for k in range(kA, N + 1)]
    # the deadlift's top held through the standing (the take stands with its belly forward of the bar's line), merged
    # into the take over SQIN_MERGE seconds as its raise starts (SQ2_PALMS[0][0])
    raw = []
    t_raise = A + _sq2_take_secs_to(SQ2_PALMS[0][0])
    XR = _squat_take_pose(SQ2_PALMS[0][0])
    dd = XD[HIPS] @ head[HIPS] - XR[HIPS] @ head[HIPS]
    shift = T(Vector((dd.x, dd.y, 0.0)))
    for k, Tk in zip(range(kA, N + 1), Ts):
        XT = walk.moved_all(shift, _squat_take_pose(Tk))
        w = ease((secs[k] - t_raise) / SQIN_MERGE)
        raw.append(_blend_local(XD, XT, w))
    body = _smooth_poses(raw, SQ2_BODY_SMOOTH)
    pl = lambda X, s_: X['hand.' + s_] @ head['hand.' + s_].lerp(tail['hand.' + s_], 0.5)
    width0 = (pl(XD, 'L') - pl(XD, 'R')).length
    width1 = (pl(L0, 'L') - pl(L0, 'R')).length
    ax0, ax1 = _bar_axis(MD), _bar_axis(M0)
    def side_of(X, M, ax):
        c = (pl(X, 'L') + pl(X, 'R')) / 2 - _bar_center(M)
        return (c - ax * c.dot(ax)).normalized()
    contact0, contact1 = side_of(XD, MD, ax0), side_of(L0, M0, ax1)
    # each frame's palms' way round the bar (in the chest's frame, so it turns with the body), and the grip's width
    def contact_at(X, Tk):
        F3 = _chest_frame(X).to_3x3()
        fwd = F3 @ Vector((0.0, 0.0, 1.0))
        if fwd.y > 0:
            fwd = -fwd
        fwd = fwd.normalized()
        back_ = Vector((-fwd.x, -fwd.y, 0.0)).normalized()
        down = (Vector((0.0, 0.0, -0.87)) + back_ * 0.5).normalized()   # (under the bar and a little behind it, as a pressing palm)
        mix = lambda a_, b_, w: a_.lerp(b_, w).normalized()
        (p0, p1), (p2, p3), (p4, p5) = SQ2_PALMS
        if Tk < p0:
            return contact0
        back = -fwd   # (from hanging under the palm to resting on it the wrist turns by the body's side of the bar)
        if Tk < p1:
            return mix(contact0, back, ease((Tk - p0) / (p1 - p0)))
        if Tk < p3:
            return mix(back, down, ease((Tk - p2) / (p3 - p2)))
        if Tk < p4:
            return down
        return mix(down, contact1, ease((Tk - p4) / (p5 - p4)))
    contacts = [contact_at(X, Tk) for X, Tk in zip(body, Ts)]
    widths = [width0 + (width1 - width0) * ease((Tk - SQ2_PALMS[2][0]) / (SQ2_PALMS[2][1] - SQ2_PALMS[2][0])) for Tk in Ts]
    # The bar's way (Maru, 2026-12-12: up the front, over the top, down behind onto the back; on the take's palms it went
    # up through the body): a curve in a frame at the shoulders' middle, level, facing where the chest faces (across,
    # forward, up): from where the deadlift's top hangs it, up the front clear of the chest, past the face as far forward
    # as the arms reach, straight up to the arms' full reach over the shoulders, then back and down to where the squat
    # loop holds it on the back. Along it at the take's pace, stage by stage (SQ2_STAGES: the take's palms' rise within
    # each, smoothed and never going back); held to what the arms reach (the top is planned at full reach).
    reach = (walk.tail['upper_arm.L'] - walk.head['upper_arm.L']).length + (walk.tail['forearm.L'] - walk.head['forearm.L']).length
    hl = (walk.tail['hand.L'] - walk.head['hand.L']).length
    hh = walk.HAND_HALF * walk.LEG

    def frame_of(X):
        sm = (X['upper_arm.L'] @ head['upper_arm.L'] + X['upper_arm.R'] @ head['upper_arm.R']) / 2
        F3 = _chest_frame(X).to_3x3()
        fwd = F3 @ Vector((0.0, 0.0, 1.0))
        if fwd.y > 0:
            fwd = -fwd
        fwd.z = 0.0
        fwd.normalize()
        up = Vector((0.0, 0.0, 1.0))
        acr = fwd.cross(up).normalized()
        return Matrix((acr, fwd, up)).transposed(), sm   # (local (across, forward, up) -> world)

    def to_local(X, p):
        R, o = frame_of(X)
        return R.transposed() @ (p - o)

    def to_world(X, q):
        R, o = frame_of(X)
        return o + R @ q
    # the body's front at the shoulders and the face's, from the squat loop's standing first frame
    R0, o0 = frame_of(L0)
    dg = bpy.context.evaluated_depsgraph_get()
    bod = bpy.data.objects['Body']
    Mb = walk.arm.matrix_world.inverted() @ bod.matrix_world
    chest_front = max(((R0.transposed() @ (Mb @ v.co - o0)).y for v in bod.data.vertices
                       if abs((R0.transposed() @ (Mb @ v.co - o0)).z) < 0.06 * CELL), default=0.1 * CELL)
    face = [R0.transposed() @ (L0['spine.006'] @ v - o0) for v in _sq2_head_points()]
    face_front = max(q.y for q in face)
    gap = r_bar + 0.02 * CELL
    shx = abs(to_local(L0, L0['upper_arm.L'] @ head['upper_arm.L']).x)
    dx = max(width0 / 2 - shx, 0.0)
    top = math.sqrt(max(reach * reach - dx * dx, 0.0)) + hh + r_bar
    P0 = to_local(XD, _bar_center(MD))
    P1 = Vector((0.0, chest_front + gap, 0.0))
    P2 = Vector((0.0, face_front + gap, top * 0.55))
    P3 = Vector((0.0, 0.02 * CELL, top))
    P4 = to_local(L0, _bar_center(M0))
    path = [P0, P1, P2, P3, P4]
    # pacing: the take's palms' rise within each stage
    mids = _smooth_points([(pl(X, 'L') + pl(X, 'R')) / 2 for X in raw], SQ2_BAR_SMOOTH)
    def stage_progress(i0, i1, lo_hi=None):
        zs = [mids[i].z for i in range(i0, i1 + 1)]
        if lo_hi == 'down':
            zs = [-z for z in zs]
        run, out = zs[0], []
        for z in zs:
            run = max(run, z)
            out.append(run)
        a_, b_ = out[0], out[-1]
        return [(v - a_) / (b_ - a_) if b_ - a_ > 1e-9 else 1.0 for v in out]
    idx = lambda Tq: min(range(len(Ts)), key=lambda i: abs(Ts[i] - Tq))
    (s0, s1), (s2, s3), (s4, s5) = (12.5, 17.5), (17.5, 18.0), (21.0, 22.5)
    us = [0.0] * len(Ts)
    for (t0, t1, u0, u1, mode) in ((s0, s1, 0.0, 0.5, None), (s2, s3, 0.5, 0.75, None), (s4, s5, 0.75, 1.0, 'down')):
        i0, i1 = idx(t0), idx(t1)
        pr = stage_progress(i0, i1, mode)
        for j, i in enumerate(range(i0, i1 + 1)):
            us[i] = u0 + (u1 - u0) * pr[j]
    for i, Tq in enumerate(Ts):
        if s3 <= Tq < s4:
            us[i] = 0.75
        elif Tq >= s5:
            us[i] = 1.0
    # the body's front at each height (cells up from the shoulders, by 0.02), across the grip's middle: the bar kept
    # SQ2_BODY_GAP in front of it all the way up (Maru, 2026-12-12: from the hang to the chest it cut into the belly)
    prof = {}
    for v in bod.data.vertices:
        q = R0.transposed() @ (Mb @ v.co - o0)
        if abs(q.x) < width0 / 2:
            k = int(round(q.z / (0.02 * CELL)))
            prof[k] = max(prof.get(k, -9.0), q.y)
    for v in face:
        k = int(round(v.z / (0.02 * CELL)))
        prof[k] = max(prof.get(k, -9.0), v.y)
    def front_at(z):
        k = int(round(z / (0.02 * CELL)))
        return max(prof.get(j, -9.0) for j in range(k - 2, k + 3))
    centers = []
    for i, X in enumerate(body):
        q = _catmull(path, us[i])
        if 0.0 < us[i] < 0.6:   # (up the front, till over the top)
            q = Vector((q.x, max(q.y, front_at(q.z) + r_bar + SQ2_BODY_GAP * CELL), q.z))
        cen = to_world(X, q)
        sm = frame_of(X)[1]
        ax = (_chest_frame(X).to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
        def ok(cc):
            for sd, sg in (('L', 1), ('R', -1)):
                along = ax if (ax.x > 0) == (sg > 0) else -ax
                palm = cc + along * widths[i] / 2 + contacts[i] * r_bar
                wrist = palm + contacts[i] * hh
                if (wrist - X['upper_arm.' + sd] @ head['upper_arm.' + sd]).length > reach + 0.5 * hl:
                    return False
            return True
        if not ok(cen):
            lo, hi = 0.0, 1.0
            for _ in range(20):
                m = (lo + hi) / 2
                if ok(cen.lerp(sm, m)):
                    hi = m
                else:
                    lo = m
            cen = cen.lerp(sm, hi)
        centers.append(cen)
    # the posed body (arms left out) kept SQ2_BODY_GAP off the bar till over the top: the bar pushed forward (level) by
    # what it lacks, the pushes widened and smoothed (the rest profile above misses the take's belly leaning in)
    pushes = [0.0] * len(body)
    skins = {}   # (frame: the posed skin without the arms, for _steady_bar)
    bodob = bpy.data.objects['Body']
    gn = {g.index: g.name for g in bodob.vertex_groups}
    armw = ('upper_arm', 'forearm', 'hand', 'f_', 'thumb', 'palm', 'elbow', 'wrist', 'fore_', 'arm_', 'shoulder')
    skip = {v.index for v in bodob.data.vertices if sum(g.weight for g in v.groups if any(a_ in gn[g.group] for a_ in armw)) > 0.3}
    Mw = walk.arm.matrix_world.inverted() @ bodob.matrix_world
    for i, X in enumerate(body):
        if us[i] >= 0.6 or secs[kA + i] - A < SQIN_MERGE * 0.5:
            continue
        walk.apply_pose(X)
        bpy.context.view_layer.update()
        me = bodob.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        skins[i] = [Mw @ v.co for v in me.vertices if v.index not in skip]
        ax = (_chest_frame(X).to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
        worst = 9.0
        for v in me.vertices:
            if v.index in skip:
                continue
            d = Mw @ v.co - centers[i]
            along = d.dot(ax)
            if abs(along) > 0.25 * CELL:
                continue
            worst = min(worst, (d - ax * along).length - r_bar)
        pushes[i] = max(0.0, SQ2_BODY_GAP * CELL - worst)
    pushes = [max(pushes[max(0, i - 8):i + 9]) for i in range(len(pushes))]
    pushes = [v.x for v in _smooth_points([Vector((p_, 0, 0)) for p_ in pushes], 8)]
    def reachable(X, i, cc):
        ax = (_chest_frame(X).to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized()
        for sd, sg in (('L', 1), ('R', -1)):
            along = ax if (ax.x > 0) == (sg > 0) else -ax
            wrist = cc + along * widths[i] / 2 + contacts[i] * (r_bar + hh)
            if (wrist - X['upper_arm.' + sd] @ head['upper_arm.' + sd]).length > reach + 0.5 * hl:
                return False
        return True
    lifts = [0.0] * len(body)
    for i, X in enumerate(body):
        if pushes[i] > 0.0:
            centers[i] = centers[i] + frame_of(X)[0] @ Vector((0.0, pushes[i] * 1.1, 0.0))
            # (pushed out of the straight arms' reach: raised till they reach it, the arms swung forward)
            if not reachable(X, i, centers[i]):
                if reachable(X, i, centers[i] + Vector((0.0, 0.0, 0.3 * CELL))):
                    lo, hi = 0.0, 0.3 * CELL
                    for _ in range(20):
                        m = (lo + hi) / 2
                        if reachable(X, i, centers[i] + Vector((0.0, 0.0, m))):
                            hi = m
                        else:
                            lo = m
                    lifts[i] = hi
                else:   # (no height reaches it: back toward the shoulders till the hands do; they stay on it)
                    sm = frame_of(X)[1]
                    lo, hi = 0.0, 1.0
                    for _ in range(20):
                        m = (lo + hi) / 2
                        if reachable(X, i, centers[i].lerp(sm, m)):
                            hi = m
                        else:
                            lo = m
                    centers[i] = centers[i].lerp(sm, hi)
    lifts = [max(lifts[max(0, i - 8):i + 9]) for i in range(len(lifts))]
    lifts = [v.x for v in _smooth_points([Vector((l_, 0, 0)) for l_ in lifts], 8)]
    centers = [c_ + Vector((0.0, 0.0, l_)) for c_, l_ in zip(centers, lifts)]
    centers = _smooth_points(centers, SQ2_BAR_SMOOTH)
    print('GYM squat lead-in v2: the bar pushed off the body up to %.3f cells, raised to the arms up to %.3f' % (max(pushes) / CELL, max(lifts) / CELL))
    centers, axes, contacts = _steady_bar(body, centers, contacts, widths, us, skins, [_bar_center(dl_at(secs[k])[1]) for k in range(kA - 4, kA)],
                                          ax0, ax1, _bar_center(M0), r_bar, reach + 0.5 * hl, r_bar + hh)
    # the head's tuck, as far as the bar needs (up to SQ2_TUCK_MOST), widened and smoothed
    tucks = []
    for i, X in enumerate(body):
        need = 0.0
        if _sq2_head_gap(X, centers[i], axes[i], r_bar) < SQ2_HEAD_CLEAR * CELL:
            for deg in range(5, int(SQ2_TUCK_MOST) + 1, 5):
                need = deg
                if _sq2_head_gap(_tuck(X, deg), centers[i], axes[i], r_bar) >= SQ2_HEAD_CLEAR * CELL:
                    break
        tucks.append(float(need))
    tucks = [max(tucks[max(0, i - 6):i + 7]) for i in range(len(tucks))]
    tucks = [v.x for v in _smooth_points([Vector((t_, 0, 0)) for t_ in tucks], 8)]
    # The fingers' way over the bar (2026-12-13: left to the arm's line they wandered round it, and the last frame turned
    # them 170 degrees to the loop's grip, which is the other way round): square to the bar and the palm's way, round it
    # with the palm as the deadlift's overhand grip has them; then, as the bar comes down onto the back and the hands
    # slide wider, each hand turned over in its palm, the fingers going by its outside, to the loop's.
    hand_way = lambda X, sd: (X['hand.' + sd] @ tail['hand.' + sd] - X['hand.' + sd] @ head['hand.' + sd]).normalized()
    grip = 1.0 if (hand_way(XD, 'L') + hand_way(XD, 'R')).dot(ax0.cross(contact0)) > 0 else -1.0
    def ways_at(c, ax, w):
        out = {}
        for sd, sg in (('L', 1), ('R', -1)):
            f0 = (ax * grip).cross(c).normalized()
            if w > 0.0:
                f1 = hand_way(L0, sd)
                f1 = (f1 - c * f1.dot(c)).normalized()
                a_ = math.degrees(math.atan2(f0.cross(f1).dot(c), f0.dot(f1))) % 360.0   # (about the palm's way, one way round)
                if (Quaternion(c, math.radians(a_ / 2)) @ f0).x * sg * SQ2_TURN < 0:
                    a_ -= 360.0
                f0 = Quaternion(c, math.radians(a_ * w)) @ f0
            out[sd] = f0
        return out
    overs = [ease((Tk - SQ2_PALMS[2][0]) / (SQ2_PALMS[2][1] - SQ2_PALMS[2][0])) for Tk in Ts]
    frames = [dl_at(secs[k]) for k in range(0, kA)]
    worst, worst_head = 0.0, 1e9
    for i, k in enumerate(range(kA, N + 1)):
        X = _tuck(body[i], tucks[i])
        worst_head = min(worst_head, _sq2_head_gap(X, centers[i], axes[i], r_bar))
        worst = max(worst, _hands_on_bar(X, centers[i], axes[i], widths[i], contacts[i], scale, ways_at(contacts[i], axes[i], overs[i])))
        M = _bar_m(centers[i], axes[i], scale)
        into = secs[k] - (A + B)
        if into > 0.0:
            # eased into the loop's first frame down the skeleton, the bar with it, the hands kept on it till the end
            w = ease(min(into / SQ2_INTO, 1.0))
            X, M = _blend_local(X, L0, w), _blend_m(M, M0, w)
            if w < 1.0:
                cc = (contacts[i].lerp(contact1, w)).normalized()
                _hands_on_bar(X, _bar_center(M), _bar_axis(M), widths[i] + (width1 - widths[i]) * w, cc, scale, ways_at(cc, _bar_axis(M), 1.0))
                X = _blend_local(X, L0, ease((w - 0.5) / 0.5))   # (the last of it to the loop's own hands)
        frames.append((X, M))
    print('GYM squat lead-in v2: %.2f s (deadlift %.2f, the take %.2f, into %.2f); head tucked up to %.0f degrees; the bar\'s '
          'surface %.3f cells off the head at the nearest; wrists up to %.3f cells short; grip %.3f -> %.3f cells'
          % (total, A, B, SQ2_INTO, max(tucks), worst_head / CELL, worst / CELL, width0 / CELL, width1 / CELL))
    _sq2['frames'] = frames


def squat_in2_at(t):
    if 'frames' not in _sq2:
        _sq2_build()
    fr = _sq2['frames']
    x = min(max(t, 0.0), 1.0) * (len(fr) - 1)
    i = int(x)
    X, M = fr[i]
    if x - i > 1e-3 and i + 1 < len(fr):   # (between the planned frames: the export bakes at 24 a second, not SQ2_FPS)
        X, M = _blend_local(X, fr[i + 1][0], x - i), _blend_m(M, fr[i + 1][1], x - i)
    return X, {'bar': (BAR_OBJ, Matrix.Diagonal((CELL, CELL, CELL, 1)).inverted() @ M)}


# ===================================================================================== the clip table
# name: (pose function, seconds, setup, props). props: [(OBJ path, place in cells (Blender axes), yaw degrees about up,
# scale)] for the fixed ones; a pose function's second result names moving ones by key, {key: (OBJ, Matrix in cells)}.
MAT = os.path.join(PACK, 'Rimbody_ExerciseMat.obj')
# ---- the 2026-12-08 evening dumbbell takes, played as they are with a weight in each fist (to judge the takes before
# fitting them): gym_curl (dumbellcurls_02.csv, 11.03 .. 15.30 s) and gym_dbpress (dumbellcurls_03.csv, 7.57 .. 12.30 s).
_takes = {}


def _take_clip(name):
    if name not in _takes:
        _takes[name] = walk.clip_file(name)
    return _takes[name]


def _take_seconds(name):
    c = _take_clip(name)
    return c['frames'] / float(c.get('fps', 30))


# Fitting the curl (Maru, 2026-12-08, approved): the elbows opened just enough that the weight clears the face (the
# press's hands rolled about the forearm to clear the head were tried and undone: the turn looked unusual). Worked out for
# every frame (TAKE_FIX_FRAMES round the loop), max-held and blurred round the loop so it eases in and out, and laid on
# by the take's phase.
TAKE_FIX_FRAMES = 64
TAKE_FIX_HOLD = 3           # frames each way a needed change is held for before the blur (of TAKE_FIX_FRAMES)
TAKE_FIX_BLUR = 4           # frames each way of the blur (twice)
TAKE_HEAD_CLEAR = 0.01      # cells kept between the weight and the head
_take_fix = {}


def _head_points(X):
    """The neck and head's skin (cells): the body points above the shoulders."""
    sh = (shoulder(X, 'L') + shoulder(X, 'R')) / 2
    return [p / CELL for p in gym_fit.body_points() if p.z > sh.z]


def _head_depth(M, pts):
    return max((_db_depth(M, p) for p in pts), default=-1.0)


def _open_elbow(X, side, deg):
    """The forearm (and hand) turned deg about the elbow's hinge, opening the bend (deg > 0)."""
    ua, fa = 'upper_arm.' + side, 'forearm.' + side
    sh, el = X[ua] @ head[ua], X[fa] @ head[fa]
    wr = X['hand.' + side] @ head['hand.' + side]
    u, f = (el - sh).normalized(), (wr - el).normalized()
    n = u.cross(f)
    if n.length < 1e-6:
        return
    turn_branch(X, fa, about(el, n.normalized(), -deg))


TAKE_SMOOTH = {'gym_curl': 5}   # frames each way the arms' turns are averaged over (triangular): the take's elbow snapped
                                # 14 degrees in a frame halfway through each curl (Maru, 2026-12-09: a juddery snap); the
                                # largest change of the forearm's turn a frame 8.2 degrees, 0.9 smoothed (3 left 1.7)


def _press_take_setup():
    # The hands turned past the rig's hand-roll limit (walk.HAND_ROLL_MOST, 95 from the A-pose) to keep the handles
    # front to back: posed as held hands are (walk.limit_arms leaves their roll and wrist bend alone; a weapon's clips do
    # it by HELD_CLIPS, so the exported press clip will need its name there). Not True: that also opens the thumbs.
    walk.HANDS_HELD = 'weights'


def _take_raw(name, t):
    clip = _take_clip(name)
    X = walk.mocap_at(clip, t, Quaternion())
    k = TAKE_SMOOTH.get(name, 0)
    if k:
        n = clip['frames']
        Xs, ws = [X], [k + 1.0]
        for d in range(1, k + 1):
            for sg in (-1, 1):
                Xs.append(walk.mocap_at(clip, (t + sg * d / n) % 1.0, Quaternion()))
                ws.append(k + 1.0 - d)
        X = gym_fit.smooth_arms(Xs, ws)
    return X


# The press from the take (Maru, 2026-12-09): the hands spread apart a little as they rise, and the wrists turn thumb
# outward with the height, to take the weights' top ends away from the head. Both grow with how far up the hands are
# between the take's lowest and highest (the mean wrist height over the shoulders).
PRESS_TAKE_SPREAD = 20.0    # degrees each upper arm is swung out about the forward line at the top
PRESS_TAKE_THUMB = 35.0     # degrees each hand is rolled thumb outward about the forearm at the top
PRESS_TAKE_FULL = 0.5       # share of the way up by which they are in full
PRESS_TAKE_THUMB_SIGN = 1.0 # which way of the roll is thumb outward (set by measuring the weight's clearance)
_press_take = {}


def _press_height(X):
    return sum(((X['hand.' + s] @ head['hand.' + s]).z - shoulder(X, s).z for s in ('L', 'R')), 0.0) / 2


def _press_share(X):
    if 'range' not in _press_take:
        clip = _take_clip('gym_dbpress')
        hs = [_press_height(walk.mocap_at(clip, i / 48, Quaternion())) for i in range(48)]
        _press_take['range'] = (min(hs), max(hs))
    lo, hi = _press_take['range']
    # In full by PRESS_TAKE_FULL of the way up: the weights pass beside the head on the way (the top alone was cleared
    # with it grown only by the top).
    return ease((_press_height(X) - lo) / max(hi - lo, 1e-6) / PRESS_TAKE_FULL)


PRESS_TAKE_ALIGN_ROUNDS = 4
PRESS_TAKE_ALIGN = True     # (Maru, 2026-12-09: more thumb-out turn, the weights kept roughly parallel with the way the
                            # body faces the whole time) each hand rolled about its forearm, every frame, to the turn that
                            # lays the handle nearest front to back


def _align_roll(X, side, R=None, at=None, end=None):
    """Degrees about the forearm that lay the handle (across the palm) front to back, the palm facing in toward the
    body's middle (a neutral grip: one turn, so it never swaps as the handle passes across). R, at: the hand's turn and
    the forearm's line to measure from (the rig's posed hand, as limit_arms turns it), else X's."""
    sign = 1 if side == 'L' else -1
    hn, fa = 'hand.' + side, 'forearm.' + side
    a = at if at is not None else (X[hn] @ head[hn] - X[fa] @ head[fa]).normalized()
    d0 = (tail[hn] - head[hn]).normalized()
    n0 = gym_fit._measured_palm()
    n0.x *= -sign
    n0 = (n0 - n0.dot(d0) * d0).normalized()
    R = R if R is not None else X[hn].to_3x3().normalized()
    palm = R @ n0
    handle = (R @ d0).cross(palm)
    fwd = X[CHEST_BONE].to_3x3().normalized() @ Vector((0, -1, 0))
    inward = X[CHEST_BONE].to_3x3().normalized() @ Vector((-sign, 0, 0))
    hp = handle - handle.dot(a) * a
    fp = fwd - fwd.dot(a) * a
    if hp.length < 1e-6 or fp.length < 1e-6:
        return 0.0
    hp.normalize()
    fp.normalize()
    if end == 'least':
        cands = [math.degrees(math.atan2(hp.cross(f).dot(a), hp.dot(f))) for f in (fp, -fp)]
        return min(cands, key=abs)
    best = None
    for f in ((fp, -fp) if end is None else (fp * end,)):
        ang = math.degrees(math.atan2(hp.cross(f).dot(a), hp.dot(f)))
        facing_in = (Matrix.Rotation(math.radians(ang), 3, a) @ palm).dot(inward)
        if best is None or facing_in > best[1]:
            best = (ang, facing_in)
    return best[0]


def _align_hands(X, ends=None):
    """Each hand rolled until, as the rig poses it, its handle lies front to back (a few rounds: the rig's elbow hinge
    turns the hand too); ends: the handle's end to bring forward by side (+1 or -1), else the palm-in one. Returns
    each side's whole roll."""
    total = {'L': 0.0, 'R': 0.0}
    for _ in range(PRESS_TAKE_ALIGN_ROUNDS):
        rolls = {}
        for side in ('L', 'R'):
            H = live_hand(X, 'hand.' + side)
            pb = walk.arm.pose.bones['forearm.' + side]
            F = walk.arm.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted()
            at = (H @ head['hand.' + side] - F @ head['forearm.' + side]).normalized()
            rolls[side] = _align_roll(X, side, H.to_3x3().normalized(), at, ends[side] if ends else None)
        for side in ('L', 'R'):
            _roll_hand(X, side, rolls[side])
            total[side] += rolls[side]
        if max(abs(r) for r in rolls.values()) < 1.0:
            break
    return total


PRESS_ALIGN_FRAMES = 48
PRESS_ALIGN_BLUR = 2        # frames each way (of PRESS_ALIGN_FRAMES) the roll is blurred over, twice


def _press_align_plan():
    """Each hand's roll round the loop: the least roll that lays the handle front to back (as the rig poses the hand),
    by how far that is possible: a handle lies across the forearm, so where the forearm itself points forward (the
    bottom of the press) it can't, and the roll fades out (PRESS_ALIGN_FROM .. _FULL of the forward line's part across
    the forearm); blurred round the loop. The least roll swaps ends only where the handle is across the forward line,
    which is where it has faded out."""
    n = PRESS_ALIGN_FRAMES
    plan = {'L': [], 'R': []}
    for i in range(n):
        X = _press_base(i / n)
        total = _align_hands(X, {'L': 'least', 'R': 'least'})
        for side in ('L', 'R'):
            pb = walk.arm.pose.bones['forearm.' + side]
            H = live_hand(X, 'hand.' + side)
            F = walk.arm.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted()
            at = (H @ head['hand.' + side] - F @ head['forearm.' + side]).normalized()
            fwd = X[CHEST_BONE].to_3x3().normalized() @ Vector((0, -1, 0))
            across = (fwd - fwd.dot(at) * at).length
            w = ease((across - PRESS_ALIGN_FROM) / (PRESS_ALIGN_FULL - PRESS_ALIGN_FROM))
            plan[side].append(total[side] * w)
    for side in ('L', 'R'):
        seq = plan[side]
        for _ in range(2):
            seq = [sum(seq[(i + d) % n] for d in range(-PRESS_ALIGN_BLUR, PRESS_ALIGN_BLUR + 1)) / (2 * PRESS_ALIGN_BLUR + 1)
                   for i in range(n)]
        plan[side] = seq
    _press_take['align'] = plan
    print('GYM press align: L roll %.0f .. %.0f, R %.0f .. %.0f degrees' % (min(plan['L']), max(plan['L']),
                                                                          min(plan['R']), max(plan['R'])))


PRESS_ALIGN_FROM = 0.45     # the forward line's part across the forearm below which the handle isn't turned
PRESS_ALIGN_FULL = 0.75     # ... and from which it is turned in full


PRESS_TAKE_BACK = 20.0      # degrees each arm is swung back about the shoulder at the top (Maru, 2026-12-09: the arms
                            # angled too far forward in the push: pushed more vertically)


def _back_arm(X, side, deg):
    """The whole arm swung back (deg > 0) about the shoulder joint's across line."""
    sh = shoulder(X, side)
    turn_branch(X, 'upper_arm.' + side, about(sh, Vector((1, 0, 0)), -deg))


def _press_base(t):
    X = _take_raw('gym_dbpress', t)
    h = _press_share(X)
    for side in ('L', 'R'):
        _spread_arm(X, side, PRESS_TAKE_SPREAD * h)
        _back_arm(X, side, PRESS_TAKE_BACK * h)
    return X


def _spread_arm(X, side, deg):
    """The whole arm swung out from the body about the forward line through the shoulder joint."""
    sign = 1 if side == 'L' else -1
    sh = shoulder(X, side)
    turn_branch(X, 'upper_arm.' + side, about(sh, Vector((0, 1, 0)), sign * deg))


def _roll_hand(X, side, deg):
    """The hand (and fingers) rolled deg about the forearm's line through the wrist."""
    fa, hn = 'forearm.' + side, 'hand.' + side
    el, wr = X[fa] @ head[fa], X[hn] @ head[hn]
    turn_branch(X, hn, about(wr, (wr - el).normalized(), deg))


def _take_pose(name, t, fix=None):
    X = _take_raw(name, t)
    if name == 'gym_dbpress':
        h = _press_share(X)
        for side, sign in (('L', 1), ('R', -1)):
            _spread_arm(X, side, PRESS_TAKE_SPREAD * h)
            _back_arm(X, side, PRESS_TAKE_BACK * h)
            if not PRESS_TAKE_ALIGN:
                _roll_hand(X, side, sign * PRESS_TAKE_THUMB_SIGN * PRESS_TAKE_THUMB * h)
        if PRESS_TAKE_ALIGN:
            if 'align' not in _press_take:
                _press_align_plan()
            plan = _press_take['align']
            n = len(plan['L'])
            u = (t % 1.0) * n
            i = int(u)
            for side in ('L', 'R'):
                a, b = plan[side][i % n], plan[side][(i + 1) % n]
                b += 360.0 * round((a - b) / 360.0)
                _roll_hand(X, side, a + (b - a) * (u - i))
    for side, sign in (('L', 1), ('R', -1)):
        if fix:
            _open_elbow(X, side, fix[side])
        walk.close_hand(X, side, sign, CURL_CURL)
    # The arms held to the rig's limits before the weights are put in the fists: walk.apply_pose (and so the export and
    # the game) caps the collars and limits the arms, which at the press's top pulled the hands up to 0.1 cells short of
    # the weights, placed from the pose before (Maru, 2026-12-12: the weights leaving the hands).
    if walk.COLLAR_CAP:
        walk.cap_collars(X)
    if walk.ARM_LIMITS:
        walk.limit_arms(X, None)
    moving = {side: _in_fist(X, side) for side in ('L', 'R')}
    return X, moving


def _take_fix_plan(name):
    """Each side's change (degrees) by fix frame, max-held and blurred round the loop."""
    n = TAKE_FIX_FRAMES
    need = {'L': [0.0] * n, 'R': [0.0] * n}
    left = {'L': [], 'R': []}     # what each side's best change still left in the head (cells)
    for i in range(n):
        t = i / n
        for side in ('L', 'R'):
            other = 'R' if side == 'L' else 'L'
            tries = range(0, 91, 3)
            best = None
            for d in tries:
                fix = {side: d, other: 0.0}
                X, M = _take_pose(name, t, fix)
                depth = _head_depth(M[side], _head_points(X))
                if best is None or depth < best[1]:
                    best = (d, depth)
                if depth <= -TAKE_HEAD_CLEAR:
                    best = (d, depth)
                    break
            need[side][i] = best[0]
            left[side].append(best[1])
    out = {}
    for side in ('L', 'R'):
        v = need[side]
        # (a signed roll: held by the largest turn either way)
        v = [max((v[(i + k) % n] for k in range(-TAKE_FIX_HOLD, TAKE_FIX_HOLD + 1)), key=abs) for i in range(n)]
        for _ in range(2):
            v = [sum(v[(i + k) % n] for k in range(-TAKE_FIX_BLUR, TAKE_FIX_BLUR + 1)) / (2 * TAKE_FIX_BLUR + 1)
                 for i in range(n)]
        out[side] = v
        print('TAKEFIX %s %s: most %.0f degrees, changed in %d of %d frames; still in the head in %d (most %.3f cells)'
              % (name, side, max(v, key=abs), sum(1 for x in need[side] if x), n,
                 sum(1 for d in left[side] if d > 0), max(left[side])))
    return out


def dumbbell_take_at(name, fitted=False, share=1.0):
    """share: how much of the fit's elbow opening (the Humanoid's curl takes half: its smaller head needs less, but the
    whole take's swing touched it; Maru, 2026-12-12)."""
    def at(t):
        fix = None
        if fitted:
            if name not in _take_fix:
                _take_fix[name] = _take_fix_plan(name)
            plan = _take_fix[name]
            u = (t % 1.0) * TAKE_FIX_FRAMES
            i = int(u)
            a = u - i
            fix = {s: share * (plan[s][i % TAKE_FIX_FRAMES] * (1 - a) + plan[s][(i + 1) % TAKE_FIX_FRAMES] * a) for s in ('L', 'R')}
        X, M = _take_pose(name, t, fix)
        return X, {'db' + s: (dumbbell_obj(), M[s]) for s in ('L', 'R')}
    return at


CLIPS = {
    'curl_take': (dumbbell_take_at('gym_curl'), _take_seconds('gym_curl'), None, []),
    'press_take': (dumbbell_take_at('gym_dbpress'), _take_seconds('gym_dbpress'), _press_take_setup, []),
    'curl_fit': (dumbbell_take_at('gym_curl', True), _take_seconds('gym_curl'), None, []),
    'curl_half': (dumbbell_take_at('gym_curl', True, 0.5), _take_seconds('gym_curl'), None, []),   # (the Humanoid's)
    'bench_take': (bench_take_at, _take_seconds('gym_bench'), bench_take_setup,
                   [(os.path.join(PACK, 'Rimbody_WeightBench.obj'), (0.0, 0.0, 0.0), 0.0, 1.0)]),
    'bench_in_take': (bench_in_take_at, _take_seconds('gym_bench_in'), bench_take_setup,
                      [(os.path.join(PACK, 'Rimbody_WeightBench.obj'), (0.0, 0.0, 0.0), 0.0, 1.0)]),
    'plank_v1': (plank_at, PLANK_SECONDS, plank_setup, [(MAT, lambda: MAT_AT[0], 0.0, 1.0)]),
    'plank': (plank2_at, 7.2, plank2_setup, [(MAT, lambda: MAT_AT[0], 0.0, 1.0)]),
    'plank_in': (plank_in_at, 4.8, plank2_setup, [(MAT, lambda: MAT_AT[0], 0.0, 1.0)]),
    'plank_out': (plank_out_at, 6.4, plank2_setup, [(MAT, lambda: MAT_AT[0], 0.0, 1.0)]),
    'plank_full': (plank_full_at, 4.8 + 7.2 + 6.4, plank2_setup, [(MAT, lambda: MAT_AT[0], 0.0, 1.0)]),
    'pushup_v1': (pushup_at, PUSH_SECONDS, push_setup, [(MAT, lambda: MAT_AT[0], 0.0, 1.0)]),
    'pushup': (pusht_at, PUSHT_SECONDS, pusht_setup, [(MAT, lambda: MAT_AT[0], 0.0, 1.0)]),
    'treadmill': (treadmill_at, TREAD_CYCLE * TREAD_CYCLES, treadmill_setup,
                  [(os.path.join(PACK, 'Rimbody_Treadmill.obj'), (0.0, 0.0, 0.0), 180.0, 1.0)]),
    'bench': (bench_at, BENCH_SECONDS, bench_setup, [(os.path.join(PACK, 'Rimbody_WeightBench.obj'), (0.0, 0.0, 0.0), 0.0, 1.0)]),
    'bike': (bike_at, BIKE_SECONDS * BIKE_TURNS, bike_setup, [(os.path.join(PACK, 'Rimbody_ExerciseBike.obj'), (0.0, 0.0, 0.0), 180.0, 1.0)]),
    'pullup_in': (pullup_in_at, PULL_IN_SECONDS, pull_way_setup, [(os.path.join(PACK, 'Rimbody_PullupBars.obj'), (0.0, PULL_BAR[0] - 0.36, 0.0), 0.0, 1.0)]),
    'pullup_out': (pullup_out_at, PULL_OUT_SECONDS, pull_way_setup, [(os.path.join(PACK, 'Rimbody_PullupBars.obj'), (0.0, PULL_BAR[0] - 0.36, 0.0), 0.0, 1.0)]),
    'pullup': (pullup_at, PULL_SECONDS, pull_setup, [(os.path.join(PACK, 'Rimbody_PullupBars.obj'), (0.0, PULL_BAR[0] - 0.36, 0.0), 0.0, 1.0)]),
    'ball': (ball_at, BALL_SECONDS, None, []),
    'dummy': (dummy_at, (DUMMY_STRIKE + DUMMY_REST) * len(DUMMY_CLIPS), dummy_setup, []),
    'curl': (curl_at, CURL_SECONDS, dumbbell_obj, []),
    'press': (press_at, PRESS_SECONDS, dumbbell_obj, []),
}


# ---- clearance of the held dumbbells: from each other and from the body (arms left out), cells; for tuning.
def _db_solids():
    """The weight's parts in its own frame (OBJ units, handle along x): (x from, x to, radius) each."""
    return [(-0.33, -0.19, 0.106), (-0.22, 0.22, DUMBBELL_HANDLE_R), (0.19, 0.33, 0.106)]


def _db_depth(M, p):
    """How far the point p (cells, Blender axes) is inside the weight placed by M (cells): > 0 inside."""
    q = M.inverted() @ p
    # (the OBJ's x is the handle; render_gym turns OBJ (x, y, z) into Blender (-x, z, y): the handle stays along x)
    best = -1.0
    for x0, x1, r in _db_solids():
        sc = DUMBBELL_SCALE
        dx = max(x0 * sc - q.x, q.x - x1 * sc)
        dr = math.hypot(q.y, q.z) - r * sc
        best = max(best, -max(dx, dr))
    return best


def db_clearance(X, moving, below=None):
    """(gap between the two weights, deepest body point inside either), cells. below: only body points lower than
    this (cells), e.g. the legs."""
    import itertools
    ML, MR = moving['dbL'][1], moving['dbR'][1]
    def surface(M, n=10):
        pts = []
        for x0, x1, r in _db_solids():
            for i in range(n + 1):
                x = (x0 + (x1 - x0) * i / n) * DUMBBELL_SCALE
                for k in range(12):
                    a = 2 * math.pi * k / 12
                    pts.append(M @ Vector((x, r * DUMBBELL_SCALE * math.cos(a), r * DUMBBELL_SCALE * math.sin(a))))
        return pts
    gap = -max(_db_depth(MR, p) for p in surface(ML))
    body = [p / CELL for p in gym_fit.body_points()]
    if below is not None:
        body = [p for p in body if p.z < below]
    deep = max(max(_db_depth(ML, p), _db_depth(MR, p)) for p in body)
    return gap, deep


# ===================================================================================== 2026-12-10 night (Maru's notes on
# the gymvideos autotest): getting on the bike, the bench and bike from either side (mirrored lead-ins), a longer ball
# crunch with a shake at the top, and the push-up's getting down from its take. Exported only with M3AT_GYM_NIGHT=1
# (gym_export.py) until Maru has judged them; not yet approved.

MIRROR = Matrix.Scale(-1.0, 4, Vector((1, 0, 0)))


def mirrored(at, seconds, blend=0.5):
    """A lead-in played on the other side (left for right across the figure's middle, x = 0, which is the machine's
    middle in these clips: the bench and bike stand on it), its last blend seconds eased back into the unmirrored
    one's end, so it meets the loop's first frame (the loops aren't mirrored). The props are mirrored with it (each
    placing taken through the mirror on both sides, which keeps it a turn: the bench's bar is the same either way)."""
    def f(t):
        X, props = at(t)
        Xm = walk.mirror_pose(X)
        pm = {k: (v[0], MIRROR @ v[1] @ MIRROR) for k, v in props.items()}
        w = ease((t * seconds - (seconds - blend)) / blend)
        if w > 0:
            gym_fit.bridge_all(Xm, {k: m.copy() for k, m in Xm.items()}, X, w)
            pm = {k: (props[k][0], _lerp_matrix(pm[k][1], props[k][1], w)) for k in pm}
        return Xm, pm
    return f


# ---- getting on the bike (gym_bike_in, then gym_bike). The seat's top (0.807 cells) is over the chibi's hips (0.52),
# so it gets on as onto a horse from a stirrup: from beside the bike on its left (+x), the hands onto the grips, the
# left foot up onto the left pedal (at the top of its turn, where gym_bike starts it), up onto it, the right leg swung
# back and over behind the seat, sat down, the right foot onto its pedal; the last stretch eased into gym_bike's first
# frame. The mirror (gym_bike_in_m) gets on from the right.
BIKE_IN_SECONDS = 2.8
BIKE_IN_STAND = (0.44, 0.26)    # cells: where it stands beside the bike (out to its left, along it), facing as on it
BIKE_IN_TIMES = (0.25, 0.70, 1.05, 1.70, 2.20)   # seconds: hands go out; left foot on its pedal; up and the right leg
                                                 # swung over; sat; settled (then eased into the loop)
BIKE_IN_UP = 0.10               # cells the hips rise over their seated height as the leg goes over
BIKE_IN_OVER = ((0.10, 0.80, 0.80), (-0.22, 0.66, 0.70))   # cells: the right ankle's way over behind the seat (x, y, z)
BIKE_IN_LIFT = 0.10             # cells the left foot's arc rises above the pedal on its way up
_bin = {}


def _pedal_ankle(side, phase, pitch=None):
    sign = 1 if side == 'L' else -1
    cy, cz, r = BIKE_CRANK
    pedal = C(sign * BIKE_PEDAL_X, cy - r * math.sin(phase), cz + r * math.cos(phase) + BIKE_PEDAL_TOP)
    toe_off = head['toe.' + side] - head['foot.' + side]
    p = BIKE_ANKLE[0] if pitch is None else pitch
    return pedal - (rot((1, 0, 0), p).to_3x3() @ toe_off), p


def _hip_mid(X):
    return (X[HIPS] @ head['thigh.L'] + X[HIPS] @ head['thigh.R']) / 2


def bike_in_setup():
    bike_setup()
    F, _ = bike_at(0.0)
    S = walk.moved_all(T(C(BIKE_IN_STAND[0], BIKE_IN_STAND[1], 0.0)), stance(NARROW=0.8, LEAN=0.0, ARM=0.0))
    _bin['F'], _bin['S'] = F, S
    _bin['hips_seat'], _bin['hips_stand'] = _hip_mid(F), _hip_mid(S)
    _bin['feet'] = {s: S['foot.' + s] @ head['foot.' + s] for s in 'LR'}
    print('GYM bike way in: from (%.2f, %.2f) cells, hips %.2f up to the seat\'s %.2f' % (
        BIKE_IN_STAND[0], BIKE_IN_STAND[1], _bin['hips_stand'].z / CELL, _bin['hips_seat'].z / CELL))


def _bezier(pts, u):
    while len(pts) > 1:
        pts = [a.lerp(b, u) for a, b in zip(pts, pts[1:])]
    return pts[0]


def bike_in_at(t):
    s = t * BIKE_IN_SECONDS
    t0, t1, t2, t3, t4 = BIKE_IN_TIMES
    hs, hz = _bin['hips_stand'], _bin['hips_seat']
    up = Vector((hz.x + 0.5 * (hs.x - hz.x), hz.y, hz.z + BIKE_IN_UP * CELL))   # over the left pedal, risen
    # The hips' way: standing, a little toward the bike as the foot goes up, up over the left pedal, down onto the seat.
    if s < t1:
        u = ease((s - t0) / (t1 - t0))
        hips = hs.lerp(hs.lerp(up, 0.25), u)
    elif s < t2:
        u = ease((s - t1) / (t2 - t1))
        hips = hs.lerp(up, 0.25).lerp(up, u)
    elif s < t3:
        u = ease((s - t2) / (t3 - t2))
        hips = up.lerp(hz, u)
    else:
        hips = hz
    lean = _bike['lean'] * ease((s - t0) / (t3 - t0))
    X = _bike_trunk(lean)
    X = walk.moved_all(T(hips - _hip_mid(X)), X)
    # The legs. Left: on the floor, then up onto its pedal in an arc, then on it.
    pedL, pitchL = _pedal_ankle('L', 0.0)
    a0 = _bin['feet']['L']
    if s < t0 + 0.15:
        ankL, pL = a0, 0.0
    elif s < t1:
        u = ease((s - t0 - 0.15) / (t1 - t0 - 0.15))
        mid = a0.lerp(pedL, 0.5) + Vector((0, 0, BIKE_IN_LIFT * CELL))
        ankL, pL = _bezier([a0, mid, pedL], u), pitchL * u
    else:
        ankL, pL = pedL, pitchL
    walk.leg_to('L', X[HIPS] @ head['thigh.L'], ankL, Vector((0.25, -1.0, 0.2)), X, pitch=pL)
    # Right: on the floor until the push up, then back and over behind the seat and down onto its pedal (the bottom of
    # its turn), the knee bent out of the way.
    pedR, pitchR = _pedal_ankle('R', math.pi)
    b0 = _bin['feet']['R']
    over1, over2 = (C(*p) for p in BIKE_IN_OVER)
    if s < t1 + 0.1:
        ankR, pR = b0, 0.0
        poleR = Vector((-0.1, -1.0, 0.2))
    elif s < t3:
        u = ease((s - t1 - 0.1) / (t3 - t1 - 0.1))
        ankR = _bezier([b0, b0 + Vector((0, 0.25 * CELL, 0.25 * CELL)), over1, over2, pedR], u)
        pR = 30.0 * math.sin(math.pi * u) + pitchR * u
        poleR = Vector((-0.6 * math.sin(math.pi * u), -1.0, 0.2))
    else:
        ankR, pR, poleR = pedR, pitchR, Vector((0.0, -1.0, 0.3))
    walk.leg_to('R', X[HIPS] @ head['thigh.R'], ankR, poleR, X, pitch=pR)
    # The arms: hanging as it stands, then onto the grips.
    Y = {k: m.copy() for k, m in X.items()}
    _bike_arms(Y)
    w = ease((s - t0) / (t1 - t0))
    Sx = walk.moved_all(T(hips - hs), _bin['S'])
    for name in Sx:
        if name.startswith(('upper_arm', 'forearm', 'hand', 'thumb', 'f_', 'palm')) and name in X:
            X[name] = Sx[name]
    _blend_arms(X, Y, w)
    # The last stretch eased into the loop's first frame.
    k = ease((s - t4) / (BIKE_IN_SECONDS - t4))
    if k > 0:
        gym_fit.bridge_all(X, {kk: m.copy() for kk, m in X.items()}, _bin['F'], k)
    return X, {}


# ---- the ball (gym_ball): the crunch longer, and held at the top a moment with a slight shake (straining), BALL2_*.
BALL2_SECONDS = 4.2
BALL2_UP = (0.06, 0.32)         # the curl up, slower than the first one's
BALL2_DOWN = (0.62, 0.88)       # and back down after the hold
BALL2_SHAKE = 0.0               # degrees of shake in the curl at the top (was 1.4; Maru, 2026-12-13: keep the slower crunch, no trembles)
BALL2_SHAKE_HZ = (7.0, 11.3)    # its two frequencies (a tremble, not a wobble)


def ball2_at(t):
    a0, a1 = BALL2_UP
    b0, b1 = BALL2_DOWN
    u = 0.0 if t < a0 else ease((t - a0) / (a1 - a0)) if t < a1 else 1.0 if t < b0 else \
        1.0 - ease((t - b0) / (b1 - b0)) if t < b1 else 0.0
    roll = BALL_WOBBLE * math.sin(2 * math.pi * t)
    if 'hips' not in _ball:
        _on_ball(BALL_CRUNCH - BALL_DRAPE, 0.0)
        _ball['hips'] = _ball['lift']
    # The shake: only while held at the top, faded in and out over 0.25 s at its ends.
    s = t * BALL2_SECONDS
    hold0, hold1 = a1 * BALL2_SECONDS, b0 * BALL2_SECONDS
    env = ease((s - hold0) / 0.25) * ease((hold1 - s) / 0.25)
    shake = env * BALL2_SHAKE * (0.6 * math.sin(2 * math.pi * BALL2_SHAKE_HZ[0] * s)
                                 + 0.4 * math.sin(2 * math.pi * BALL2_SHAKE_HZ[1] * s + 1.3))
    curl = BALL_CRUNCH * u - BALL_DRAPE + shake
    X = _on_ball(curl, roll + 0.3 * shake, _ball['hips'])
    while _ball_back_gap(X) < -0.003 and curl < BALL_CRUNCH + BALL2_SHAKE:
        curl += 1.0
        X = _on_ball(curl, roll + 0.3 * shake, _ball['hips'])
    _ball_limbs(X)
    M = Matrix.Translation(Vector((0, BALL_AT, 0))) @ Matrix.Rotation(math.radians(roll * 0.5), 4, 'Y')
    return X, {'ball': (os.path.join(PACK, 'Rimbody_ExerciseBall.obj'), M)}


# ---- the push-up's getting down (gym_pushup_in, then gym_pushup), from the take it was recorded in: pushup_04's
# start (gym_pushup_in_clip.json: import_take.py ... pushup_04.csv 3.5 6.25 --as gym_pushup_in --once: standing,
# hands down at 5.25 s, feet stepped back by 5.75), as the plank's getting down is made from its take (_transition):
# moved so its balls of the feet meet the push-up's top's, the hands flat on the mat as the take's wands reach it,
# the upper body bent at the hips to reach them, and faded into the push-up's first frame over its last
# PUSHIN_BLEND seconds.
PUSH_TAKE = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'animDLs', 'mocap', '2026-12-07', 'pushup_04.csv')
PUSHIN_BLEND = 0.7
PUSHIN_ARMS_IN = 0.35        # seconds the arms take to ease from the take's onto the placed ones as the reach starts


def pushup_in_setup():
    pusht_setup()
    plank2_setup()   # (its board and floor; _palm_place and the hinge use them)
    H, _ = pusht_at(0.0)
    _pin['H'] = H
    name = 'gym_pushup_in'
    clip = walk.clip_file(name)
    R = _raw(name, 0.9999)
    balls = (_ball_of(R, 'L') + _ball_of(R, 'R')) / 2
    hb = (_ball_of(H, 'L') + _ball_of(H, 'R')) / 2
    _p2['shift_' + name] = hb - balls
    _p2['secs_' + name] = clip['frames'] / clip['fps']
    _p2['from_' + name] = clip['first'] / clip['fps']
    for s in 'LR':
        _p2['wand_%s_%s' % (name, s)] = _take_heights(PUSH_TAKE, 'hand_' + s, _p2['from_' + name], _p2['secs_' + name])
        hn = 'hand.' + s
        _pin['palm_' + s] = H[hn] @ head[hn].lerp(tail[hn], 0.5)
    m = clip['frames']
    tips, caps = [], []
    for f in range(m):
        X, _ = _push_transition(f / m, tip=0.0, hands=False)
        Rf = walk.moved_all(T(_p2['shift_' + name]), _raw(name, f / m))
        floor = {}
        for sd in 'LR':
            hn = 'hand.' + sd
            p_ = Rf[hn] @ head[hn].lerp(tail[hn], 0.5)
            floor[sd] = Vector((p_.x, p_.y, FLOOR[0] * CELL))
        need = _hinge_needed(X, floor)
        tips.append(max(need, 0.0) * _planted(name, f / m))
        caps.append(_hinge_cap(X))
    tips = [min(a, c) for a, c in zip(_blur(tips, loop=False), caps)]
    tips = [min(a, c) for a, c in zip(_mean_blur(tips, 3), caps)]
    _pin['tips'] = tips
    print('GYM push-up way in: %.2f s from the take, bent down at the hips up to %.1f degrees' % (_p2['secs_' + name], max(tips)))


_pin = {}


def _push_transition(t, tip=None, hands=True):
    name = 'gym_pushup_in'
    secs = _p2['secs_' + name]
    time = t * secs
    R = walk.moved_all(T(_p2['shift_' + name]), _raw(name, t))
    planted = _planted(name, t)
    w = ease((time - (secs - PUSHIN_BLEND)) / PUSHIN_BLEND)
    X = _blend(R, _pin['H'], w)
    if tip is None:
        m = len(_pin['tips'])
        tip = _pin['tips'][min(int(t * m), m - 1)] * (1 - w) + _extra_tip(name, t)
    if tip:
        X = _hinged(X, tip)
        R = _hinged(R, tip)
    if name == 'gym_plank_out' and PLANK_OUT_LEFT_FOOT:
        # Getting up onto one knee, the left foot came down over toward the kneeling right knee (x -0.02, right of its
        # own hip at +0.04; Maru, 2026-12-12: less of a crossover): the left leg turned out about an upright through its
        # hip as the foot comes up and over (PLANK_OUT_FOOT_FROM .. _TO seconds), so it lands that much further left.
        k = ease((t * _p2['secs_' + name] - PLANK_OUT_FOOT_FROM) / (PLANK_OUT_FOOT_TO - PLANK_OUT_FOOT_FROM))
        if k > 0.0:
            # (by the leg's IK, the knee bent the take's way and the foot given back its own turn after, so nothing jumps
            # as it starts; turning the leg about the hip had flung the knee out where the foot passed under the hip)
            for Y in (X, R):
                hip = Y['thigh.L'] @ head['thigh.L']
                ankle = Y['foot.L'] @ head['foot.L']
                pole = Y['shin.L'] @ head['shin.L'] - hip
                pole = pole + Vector((pole.length * PLANK_OUT_KNEE_OUT * k, 0, 0))   # (the knee out over the foot too)
                feet = {b.name: Y[b.name].copy() for b in [walk.bones['foot.L']] + list(walk.bones['foot.L'].children_recursive) if b.name in Y}
                walk.leg_to('L', hip, ankle + Vector((PLANK_OUT_LEFT_FOOT * CELL * k, 0, 0)), pole, Y)
                at = Y['shin.L'] @ head['foot.L']
                was = feet['foot.L']
                move = Matrix.Translation(at - was @ head['foot.L'])
                for nm, M in feet.items():
                    Y[nm] = move @ M
    if name in _extra_drops:   # (getting up: the shoulders down where the bend can't keep the hands in reach, _plan_hands)
        drops, n = _extra_drops[name]
        f = min(max(t, 0.0), 1.0) * n
        i = min(int(f), n - 1)
        u = f - i
        for sd in 'LR':
            deg = drops[sd][i] * (1 - u) + drops[sd][i + 1] * u
            if deg > 1e-4:
                sh, ua = 'shoulder.' + sd, 'upper_arm.' + sd
                pivot = X[sh] @ head[sh]
                axis = (X[sh] @ head[ua] - pivot).cross(_places(name)[sd] - pivot)
                if axis.length > 1e-9:
                    turn_branch(X, sh, about(pivot, axis.normalized(), deg))
    if not hands:
        return X, {}
    if w >= 1.0:
        return _pin['H'], {}
    if PLANK_HAND_STEPS:
        # (planted once on the push-up's places as the take's hands come down, as the plank's getting down is: placed on
        # the floor under the take's hands, they slid forward along the mat to them; Maru, 2026-12-13)
        take = {k: m.copy() for k, m in X.items()}
        _stepped_hands(name, t, time, X, R, planted)
        # Eased, not switched (Maru, 2026-12-13: a snap of the hands from bent to straight): as the reach starts, the
        # arms from the take's toward the placed ones over PUSHIN_ARMS_IN (the arm's solve otherwise jumped up to 56
        # degrees in a frame there); over the last PUSHIN_BLEND, onto the push-up's own arms (50 at the last frame).
        touch = min(P['touch'] for P in _plan_hands(name).values())
        k = ease((time - (touch - PLANK_REACH_IN)) / PUSHIN_ARMS_IN)
        if k < 1.0:
            _blend_arms(X, take, 1.0 - k)
        if w > 0.0:
            _blend_arms(X, _pin['H'], w)
        return X, {}
    if planted > 0.0:
        for s in 'LR':
            hn = 'hand.' + s
            raw_palm = R[hn] @ head[hn].lerp(tail[hn], 0.5)
            floor = Vector((raw_palm.x, raw_palm.y, FLOOR[0] * CELL))
            at = raw_palm.lerp(floor, planted).lerp(_pin['palm_' + s], w)
            if planted >= 1.0:
                at = _within_reach(X, s, at)
            _palm_place(X, s, at, facing_down=planted, R=R)
    if w >= 1.0:
        return _pin['H'], {}
    return X, {}


def pushup_in_at(t):
    return _push_transition(t)


def pushup_full_at(t):
    """Getting down, then two reps: for the video."""
    a = _p2['secs_gym_pushup_in']
    s = t * (a + 2 * PUSHT_SECONDS)
    if s < a:
        return pushup_in_at(s / a)
    return pusht_at(((s - a) / PUSHT_SECONDS) % 1.0)


def _bench_in_secs():
    return _take_seconds('gym_bench_in')


CLIPS['squat_in'] = (squat_in2_at, squat_in2_seconds(), None, [])
CLIPS['squat_in_v1'] = (squat_in_at, squat_in_seconds(), None, [])
CLIPS['deadlift'] = dump_clip('deadlift', 'bar', os.path.join(PACK, 'Rimbody_Barbell.obj')) + (None, [])   # (the export's own, touched up)
CLIPS.update({
    'bike_in': (bike_in_at, BIKE_IN_SECONDS, bike_in_setup,
                [(os.path.join(PACK, 'Rimbody_ExerciseBike.obj'), (0.0, 0.0, 0.0), 180.0, 1.0)]),
    'bike_in_m': (mirrored(bike_in_at, BIKE_IN_SECONDS), BIKE_IN_SECONDS, bike_in_setup,
                  [(os.path.join(PACK, 'Rimbody_ExerciseBike.obj'), (0.0, 0.0, 0.0), 180.0, 1.0)]),
    'bench_in_m': (mirrored(bench_in_take_at, _take_seconds('gym_bench_in'), blend=0.8), _take_seconds('gym_bench_in'),
                   bench_take_setup, [(os.path.join(PACK, 'Rimbody_WeightBench.obj'), (0.0, 0.0, 0.0), 0.0, 1.0)]),
    'ball2': (ball2_at, BALL2_SECONDS, None, []),
    'plank_out_long': (lambda t: _transition('gym_plank_out_long', t), _take_seconds('gym_plank_out_long'), plank2_setup,
                       [(MAT, lambda: MAT_AT[0], 0.0, 1.0)]),
    'pushup_in': (pushup_in_at, _take_seconds('gym_pushup_in'), pushup_in_setup, [(MAT, lambda: MAT_AT[0], 0.0, 1.0)]),
    'pushup_full': (pushup_full_at, _take_seconds('gym_pushup_in') + 2 * PUSHT_SECONDS, pushup_in_setup,
                    [(MAT, lambda: MAT_AT[0], 0.0, 1.0)]),
})

