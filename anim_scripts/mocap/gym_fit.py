# Fitting a held gym prop (Rimbody's barbell, a stone chunk) to a mocap pose so it clears the body, then the hands onto
# it, for render_video.py (--fit). A prototype: not used by the export yet.
#
# The prop starts where the take's hands are (the middle of the palms) and is pushed out of the posed body mesh (the
# trunk, legs and head: every vertex whose strongest weight is on an arm bone is left out, as the arms are what hold it),
# a little at a time toward where the overlap is least, never sideways (it stays centred across the body). Then the
# palms are put on it by the rig's own arm IK (walk.keep_hands: the elbow the way the take points it, the hand turned as
# the take turns it): a rock's palms on its sides, sliding under it as it rises past the chest (pressed overhead); a
# bar's at a grip a little wider than the shoulders, on the bar's line.
# Sizes are in cells (the game's units) and turned into Blender units with per_cell.
import bpy, math, os
from mathutils import Vector
import walk

ARM_GROUPS = ('upper_arm', 'forearm', 'hand', 'thumb', 'arm_', 'elbow_', 'fore_', 'wrist_half', 'shoulder')
MARGIN = 0.012              # cells kept between the prop and the skin
GRIP_WIDE = 1.15            # a bar's grip: the shoulders' width times this
FRONT_GRIP = 1.6            # the deadlift's grip, wider (Maru, 2026-12-07: the arms spread out a little more)
BAR_HALF = 0.06             # cells: half the bar's thickness (Rimbody_Barbell.obj's shaft is 0.12 square)
FRONT_CURL = 0.35           # the deadlift's fingers curled this share of walk.FIST, slightly round the bar
BACK_GRIP = 1.7             # a back squat's grip, wider: the hands well out along the bar behind the neck
BACK_BAR = (0.04, 0.03)     # a back squat's bar started this far back and up from between the shoulders (cells)
_masks = {}


def _keep_mask(o):
    """The vertices of o that count as body (not arm), by their strongest weight."""
    if o.name in _masks:
        return _masks[o.name]
    names = {g.index: g.name for g in o.vertex_groups}
    keep = []
    for v in o.data.vertices:
        best, w = None, 0.0
        for g in v.groups:
            if g.weight > w and g.group in names and not names[g.group].startswith(('-', 'body', 'Scalp')):
                best, w = names[g.group], g.weight
        keep.append(best is None or not best.startswith(ARM_GROUPS))
    _masks[o.name] = keep
    return keep


LOWER_LEG = ('knee', 'shin', 'foot', 'toe', 'heel')   # groups whose points in front of the bar don't count (_front_need)
_lower_masks = {}


def _lower_mask(o):
    """Which of o's vertices are lower legs (by their strongest weight): see LOWER_LEG."""
    if o.name not in _lower_masks:
        names = {g.index: g.name for g in o.vertex_groups}
        out = []
        for v in o.data.vertices:
            best, w = '', 0.0
            for g in v.groups:
                if g.weight > w and g.group in names and not names[g.group].startswith(('-', 'body', 'Scalp')):
                    best, w = names[g.group], g.weight
            out.append(best.startswith(LOWER_LEG))
        _lower_masks[o.name] = out
    return _lower_masks[o.name]


def body_points(tagged=False):
    """The posed body's trunk, legs and head vertices (armature space = world here); tagged: (point, is lower leg)."""
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in walk.body_parts():
        e = o.evaluated_get(dg)
        me = e.to_mesh()
        keep = _keep_mask(o)
        lower = _lower_mask(o)
        M = o.matrix_world
        same = len(me.vertices) == len(keep)
        for i, v in enumerate(me.vertices):
            if not same or keep[i]:
                pts.append((M @ v.co, same and lower[i]) if tagged else M @ v.co)
        e.to_mesh_clear()
    return pts


def palm(X, side):
    b = 'hand.' + side
    return X[b] @ walk.head[b].lerp(walk.tail[b], 0.5)


def _depths(pts, C, shape, size):
    """Each overlapping point's (way to push C, depth) for the prop at C."""
    out = []
    if shape == 'rock':
        r = size
        for p in pts:
            q = Vector(((p.x - C.x) / r.x, (p.y - C.y) / r.y, (p.z - C.z) / r.z))
            s = q.length
            if s < 1.0:
                way = C - p
                way.x = 0.0
                if way.length < 1e-6:
                    way = Vector((0, -1, 0))
                out.append((way.normalized(), (1.0 - s) * min(r)))
    else:   # bar, bar_back: a cylinder along x, radius size.y, between the inner plates (half length size.x)
        for p in pts:
            if abs(p.x - C.x) > size.x:
                continue
            way = Vector((0.0, C.y - p.y, C.z - p.z))
            d = way.length
            if d < size.y:
                out.append(((way / d) if d > 1e-6 else Vector((0, -1, 0)), size.y - d))
    return out


def clear(pts, C, shape, size, steps=80, back=False):
    """C pushed until the prop clears pts (or steps run out); back: never forward (the figure faces -y)."""
    for _ in range(steps):
        hits = _depths(pts, C, shape, size)
        if not hits:
            break
        deepest = max(d for _, d in hits)
        way = sum((w * d for w, d in hits), Vector())
        if back:
            way.y = max(way.y, 0.0)
        if way.length < 1e-9:
            way = Vector((0, -1, 0))
        C = C + way.normalized() * max(deepest * 0.5, 1e-4)
    return C


def fit(X, shape, per_cell):
    """X (posed and applied) with the prop cleared and the hands on it; returns the prop's centre (armature space)."""
    if shape == 'rock':
        # IsoRim's boulder_1 at 0.8 x 1.15: half its width, depth and height, with the margin.
        size = Vector((0.27, 0.29, 0.205)) * per_cell + Vector((MARGIN,) * 3) * per_cell
    else:
        size = Vector((0.79, 0.065 + MARGIN, 0)) * per_cell     # the bar between the inner plates; its radius
    C = (palm(X, 'L') + palm(X, 'R')) / 2
    back = shape == 'bar_back'
    if back:
        # A back squat: the bar across the back of the shoulders, behind the neck, started there and only pushed back
        # or up (the take's hands are by the shoulders, so from them it was pushed out in front of the chest).
        shoulders = (X['upper_arm.L'] @ walk.head['upper_arm.L'] + X['upper_arm.R'] @ walk.head['upper_arm.R']) / 2
        C = shoulders + Vector((0, BACK_BAR[0], BACK_BAR[1])) * per_cell
    C = clear(body_points(), C, shape, size, back=back)
    targets = {}
    if shape == 'rock':
        chest = (X[walk.CHEST_BONE] @ walk.head[walk.CHEST_BONE]).z
        crown = (X[walk.HEAD] @ walk.tail[walk.HEAD]).z
        u = min(1.0, max(0.0, (C.z - chest) / max(crown - chest, 1e-6)))
        u = u * u * (3 - 2 * u)
        for side, sign in (('L', 1), ('R', -1)):
            beside = Vector((sign * size.x, 0, -0.15 * size.z))
            under = Vector((sign * 0.55 * size.x, 0, -0.95 * size.z))
            targets[side] = C + beside.lerp(under, u)
    else:
        half = abs((X['upper_arm.L'] @ walk.head['upper_arm.L']).x - (X['upper_arm.R'] @ walk.head['upper_arm.R']).x) / 2
        for side, sign in (('L', 1), ('R', -1)):
            targets[side] = Vector((C.x + sign * half * (BACK_GRIP if back else GRIP_WIDE), C.y, C.z))
    hands = walk.held_hands(X)
    for side in ('L', 'R'):
        M = walk.T(targets[side] - palm(X, side))
        hands[side] = {n: M @ m for n, m in hands[side].items()}
    walk.keep_hands(X, hands)
    return C


# A smoother fit for a bar held in front (the deadlift), made after the per-frame push above jumped and slid about
# (Maru, 2026-12-07). The bar stays where the take's hands put it, only moved straight forward by as much as it needs
# to clear the legs and trunk, and lifted to rest its plates on the floor when the hands go lower; both worked out for
# every frame first and then smoothed round the loop, so the move is gradual. The grip is one width for the whole clip.
PLATE_REST = 0.30 + 0.015   # cells: the bar's height with its plates (0.64 across) on the floor
SMOOTH_HOLD = 6             # frames each way a needed push is held for, before the blur, so the blur doesn't undercut it
SMOOTH_BLUR = 7             # frames each way of the box blur (run twice)


def _front_need(pts, C, r, half):
    """How far forward (cells of -y, Blender units) the bar at C must move to clear pts (points, or (point, lower leg)
    with body_points(tagged=True)). A lower leg's point already in front of the bar is passed over, as the crouch's
    knees come forward past it (Maru, 2026-12-07: the knees through the bar there are fine; pushing the bar out in front
    of them would look odd). Anything else in front counts: a fat belly or hip bulges past the bar's front, and passing
    those over left the bar inside Fat's hip at the top of the pull (0.06 cells short)."""
    need = 0.0
    for p in pts:
        lower = True
        if isinstance(p, tuple):
            p, lower = p
        if abs(p.x - C.x) > half:
            continue
        dz = p.z - C.z
        if abs(dz) >= r:
            continue
        # The bar clears p once it is at least sqrt(r^2 - dz^2) in front of it (smaller y), if p is behind the bar's
        # front at all (a point well in front, such as a hand's knuckle, is not the body's).
        allowed = p.y - (r * r - dz * dz) ** 0.5
        if p.y > C.y - r or not lower:
            need = max(need, C.y - allowed)
    return need


def _circular(values, w, op):
    n = len(values)
    return [op(values[(i + k) % n] for k in range(-w, w + 1)) for i in range(n)]


def _smoothed(vals):
    v = _circular(vals, SMOOTH_HOLD, max)
    for _ in range(2):
        v = _circular(v, SMOOTH_BLUR, lambda it: sum(it) / (2 * SMOOTH_BLUR + 1))
    return v


def _palm_targets(X, C, half, bar_half):
    """Each hand's palm place on the bar at C (its front face) and the fingers' way, by side."""
    out = {}
    for side, sign in (('L', 1), ('R', -1)):
        at = Vector((C.x + sign * half, C.y - bar_half, C.z))
        shoulder = X['shoulder.' + side] @ walk.head['upper_arm.' + side]
        out[side] = (at, (at - shoulder).normalized())
    return out


def _reach_lift(X, C, half, bar_half):
    """How far the bar at C must rise for both hands to reach their places on it (a straight arm swung forward rises)."""
    need = 0.0
    for side, sign in (('L', 1), ('R', -1)):
        ua, fa, hn = 'upper_arm.' + side, 'forearm.' + side, 'hand.' + side
        reach = (walk.tail[ua] - walk.head[ua]).length + (walk.tail[fa] - walk.head[fa]).length - 1e-3
        shoulder = X['shoulder.' + side] @ walk.head[ua]
        at, fingers = _palm_targets(X, C, half, bar_half)[side]
        n = Vector((0, 1, 0))
        f = (fingers - fingers.dot(n) * n).normalized()
        wrist = at - n * walk.HAND_HALF * walk.LEG - f * (walk.tail[hn] - walk.head[hn]).length * 0.5
        d = wrist - shoulder
        across = d.x * d.x + d.y * d.y
        if d.length > reach and across < reach * reach:
            need = max(need, (shoulder.z - (reach * reach - across) ** 0.5) - wrist.z)
    return need


def plan_bar(pose_at, frames, per_cell, reach=True):
    """For every frame, (forward push, lift) in Blender units, smoothed round the loop: the push to clear the legs and
    trunk; the lift to rest the plates on the floor, or for the hands to reach the bar pushed forward, whichever is more."""
    # (the plain fit cleared a bar 0.065 across from its middle, as it was made; front_bar the shaft's own 0.06)
    r = ((BAR_HALF if reach else 0.065) + MARGIN) * per_cell
    half_len = 0.79 * per_cell
    poses, push, floor = [], [], []
    for f in range(frames):
        X = pose_at(f / frames)
        walk.apply_pose(X)
        bpy.context.view_layer.update()
        C = (palm(X, 'L') + palm(X, 'R')) / 2
        poses.append((X, C))
        push.append(_front_need(body_points(tagged=True), C, r, half_len))
        floor.append(max(0.0, PLATE_REST * per_cell - C.z))
    push = _smoothed(push)
    if not reach:   # the plain fit (front_bar_plain): only the push and the plates on the floor
        return list(zip(push, _smoothed(floor)))
    grip, bar_half = grip_half(per_cell), BAR_HALF * per_cell
    lift = [max(fl, _reach_lift(X, C + Vector((0, -p, 0)), grip, bar_half)) for (X, C), p, fl in zip(poses, push, floor)]
    return list(zip(push, _smoothed(lift)))


def grip_half(per_cell):
    """Half the grip's width: the shoulders' width at rest times FRONT_GRIP."""
    return abs(walk.head['upper_arm.L'].x - walk.head['upper_arm.R'].x) / 2 * FRONT_GRIP


def hold_bar(X, push, lift, half, bar_half):
    """X with the hands on the bar moved by plan_bar's push and lift, at the grip half-width half; returns the bar's centre."""
    mid = (palm(X, 'L') + palm(X, 'R')) / 2
    C = mid + Vector((0, -push, lift))
    targets = _palm_targets(X, C, half, bar_half)
    for side, sign in (('L', 1), ('R', -1)):
        # Overhand: the palm flat on the bar's front face, facing back at it, the fingers down along the arm's line
        # (from the shoulder), then curled a little round under it. The elbow kept the way the take points it.
        shoulder = X['shoulder.' + side] @ walk.head['upper_arm.' + side]
        elbow = X['forearm.' + side] @ walk.head['forearm.' + side]
        at, fingers = targets[side]
        pole = X[walk.CHEST_BONE].to_3x3().inverted() @ (elbow - (shoulder + at) / 2)
        walk.hand_on(side, sign, at, fingers, Vector((0, 1, 0)), X, pole=pole)
        walk.close_hand(X, side, sign, FRONT_CURL)
    return C


def hold_bar_plain(X, push, lift):
    """The plain fit Maru preferred (2026-12-07, `deadlift_fix2.mp4`): the take's hands moved by the push and lift onto
    the bar, at GRIP_WIDE shoulder widths, by walk.keep_hands (the elbow as the take points it, the hand as it turns
    it); the bar's centre at the middle of the palms. Returns the bar's centre."""
    mid = (palm(X, 'L') + palm(X, 'R')) / 2
    C = mid + Vector((0, -push, lift))
    half = abs(walk.head['upper_arm.L'].x - walk.head['upper_arm.R'].x) / 2 * GRIP_WIDE
    hands = walk.held_hands(X)
    for side, sign in (('L', 1), ('R', -1)):
        target = Vector((C.x + sign * half, C.y, C.z))
        M = walk.T(target - palm(X, side))
        hands[side] = {n: M @ m for n, m in hands[side].items()}
    walk.keep_hands(X, hands)
    return C


# The plain fit's bar, untouched, with the palms laid on it (Maru, 2026-12-07: adjust the hands, not the bar, and keep
# the motion smooth, as the weight is heavy). Each palm lies flat on the bar's surface facing its middle, the fingers
# along the arm's line from the shoulder, curled FRONT_CURL round it, the elbow as the take points it. The palm's place
# goes round the bar from its front face (0 degrees, overhand with the palm facing back at it, the hand hanging in line
# with the arm) toward its top (90) only as far as a straight arm needs to reach it; that angle is worked out for every
# frame and smoothed round the loop, as the push is, so the hands move as evenly as the bar.
PALM_GRIP = 1.9             # shoulder widths (Maru, 2026-12-07: wider than the plain fit's 1.15, then 1.6, then 1.9)
ROUND_STEP = 2.0            # degrees: how finely the reachable angle round the bar is searched
SOFT_FROM = 0.96
PALM_ROUND = 90.0           # degrees round the bar from its front face the palms are kept at, the whole clip: on its top
                            # (Maru, 2026-12-07: they slid over the top and round to the front in the crouch); None
                            # goes round only as far as reach needs, frame by frame
LOWER_TO = 0.99            # the bar lowered (not below its plates on the floor) until the more bent arm's wrist is this
                            # share of its reach from the shoulder (Maru, 2026-12-07: the elbows still bent in the lift)
ELBOW_OUT_FROM = 0.04       # an arm's slack (1 - its wrist's distance over its reach) where the elbow starts to swing out
ELBOW_OUT_FULL = 0.20       # the slack where it is all the way out (the crouch: the arm bent with the palm on the bar)
ELBOW_BACK_WAY = (0.35, 1.0, 0.0)   # outside the crouch the elbow points this way (world: x out by the side's sign, y
                                     # back), the straight arm's own hinge: the take's way, eased, pointed in toward
                                     # the body, and read as the elbow popped inward (Maru, 2026-12-07)
ELBOW_OUT_WAY = (1.0, 0.0, 0.0)   # the chest's frame, x away from the body (times the side's sign): straight out
SHOULDER_TO = 0.99          # the shoulders are pulled down until the wrist is this share of the arm's reach away
SHOULDER_RAISE_MOST = 0.0   # degrees: the most a collarbone is turned up and back, away from the bar, to take up an arm's
                            # slack (Maru, 2026-12-07: still some bend rising off the floor, where the bar can't go lower)
SHOULDER_MOST = 30.0        # degrees: the most a collarbone is turned down             # share of an arm's reach past which the hand's distance from the shoulder is eased in


_shoulder_widths = {}


def shoulder_width_scale():
    """The body's shoulders' outer width (across the upper arms' vertices, from the shape keys as they are set, at rest)
    over the plain body's (Basis): the body types reshape the mesh, not the bones, so a Hulk's broad shoulders had the
    same grip as a Thin's (Maru, 2026-12-07: Hulk wanted a wider hold)."""
    import bpy
    o = bpy.data.objects.get('Body')
    if o is None or o.data.shape_keys is None:
        return 1.0
    keys = o.data.shape_keys.key_blocks
    state = tuple(round(k.value, 4) for k in keys)
    if state not in _shoulder_widths:
        names = {g.index: g.name for g in o.vertex_groups}
        side = {}
        for v in o.data.vertices:
            best, w = '', 0.0
            for g in v.groups:
                if g.weight > w and g.group in names and not names[g.group].startswith(('-', 'body', 'Scalp')):
                    best, w = names[g.group], g.weight
            # (the v2 body's upper arm is mostly weighted to its helper bones: the arm rings, mid and roll)
            if best.startswith(('upper_arm', 'arm_ring', 'arm_mid', 'arm_roll', 'shoulder')) and best[-2:] in ('.L', '.R'):
                side[v.index] = best[-1]
        base = keys[0]

        def width(with_keys):
            xs = {'L': [], 'R': []}
            for i, s_ in side.items():
                co = base.data[i].co.copy()
                if with_keys:
                    for k in keys[1:]:
                        if k.value and not k.mute:
                            co += (k.data[i].co - k.relative_key.data[i].co) * k.value
                xs[s_].append(co.x)
            return max(xs['L'] + xs['R']) - min(xs['L'] + xs['R'])
        _shoulder_widths[state] = width(True) / width(False)
    return _shoulder_widths[state]


def _palm_on(X, C, side, sign, deg, bar_half):
    """Where a palm goes on the bar at C at deg round it from the front face: (palm place, fingers' way, facing). The
    bar runs along x."""
    a = math.radians(deg)
    u = Vector((0, -math.cos(a), math.sin(a)))       # from the bar's middle out to its surface
    half = abs(walk.head['upper_arm.L'].x - walk.head['upper_arm.R'].x) / 2 * PALM_GRIP * shoulder_width_scale()
    at = Vector((C.x + sign * half, C.y, C.z)) + u * bar_half
    shoulder = X['shoulder.' + side] @ walk.head['upper_arm.' + side]
    # The fingers square across the bar (Maru, 2026-12-07): the arm's line from the shoulder with its part along the bar
    # taken out, so a wide grip's slant goes into the wrist, not into a hand turned across the bar.
    way = at - shoulder
    way.x = 0.0
    return at, way.normalized(), -u


def _shortfall(X, at, fingers, facing, side, signed=False):
    """How far past a straight arm's reach the wrist would have to be for the palm to lie at at (0 if it reaches; with
    signed, how far inside it, as a negative)."""
    ua, fa, hn = 'upper_arm.' + side, 'forearm.' + side, 'hand.' + side
    reach = (walk.tail[ua] - walk.head[ua]).length + (walk.tail[fa] - walk.head[fa]).length
    f = (fingers - fingers.dot(facing) * facing).normalized()
    wrist = at - facing * walk.HAND_HALF * walk.LEG - f * (walk.tail[hn] - walk.head[hn]).length * 0.5
    excess = (wrist - X['shoulder.' + side] @ walk.head[ua]).length - reach * SHOULDER_TO
    return excess if signed else max(0.0, excess)


def _lower_need(X, C, bar_half):
    """How far the bar at C would go down for the more bent arm (palm on the bar's top, PALM_ROUND) to be LOWER_TO of
    its reach, but not so far its plates go into the floor (PLATE_REST)."""
    deg = PALM_ROUND if PALM_ROUND is not None else 90.0
    need = 0.0
    for side, sign in (('L', 1), ('R', -1)):
        at, fingers, facing = _palm_on(X, C, side, sign, deg, bar_half)
        ua, fa, hn = 'upper_arm.' + side, 'forearm.' + side, 'hand.' + side
        reach = ((walk.tail[ua] - walk.head[ua]).length + (walk.tail[fa] - walk.head[fa]).length) * LOWER_TO
        f = (fingers - fingers.dot(facing) * facing).normalized()
        wrist = at - facing * walk.HAND_HALF * walk.LEG - f * (walk.tail[hn] - walk.head[hn]).length * 0.5
        d = wrist - X['shoulder.' + side] @ walk.head[ua]
        across = d.x * d.x + d.y * d.y
        if across < reach * reach:
            need = max(need, d.z + (reach * reach - across) ** 0.5)
    return max(0.0, min(need, C.z - PLATE_FLOOR[0]))


def _slack(X, at, fingers, facing, side):
    """1 - the wrist's distance from the shoulder over the arm's reach, for the palm at at: 0 straight, more bent."""
    ua, fa, hn = 'upper_arm.' + side, 'forearm.' + side, 'hand.' + side
    reach = (walk.tail[ua] - walk.head[ua]).length + (walk.tail[fa] - walk.head[fa]).length
    f = (fingers - fingers.dot(facing) * facing).normalized()
    wrist = at - facing * walk.HAND_HALF * walk.LEG - f * (walk.tail[hn] - walk.head[hn]).length * 0.5
    return 1.0 - (wrist - X['shoulder.' + side] @ walk.head[ua]).length / reach


def _drop_shoulder(X, side, at, drop):
    """The shoulder (the collarbone, with the arm under it) turned about its own head so the arm's root moves drop
    toward at: the weight pulling the shoulder down and forward; a negative drop moves it away (up and back), taking up
    a bent arm's slack."""
    if abs(drop) <= 1e-9:
        return
    sh, ua = 'shoulder.' + side, 'upper_arm.' + side
    pivot = X[sh] @ walk.head[sh]
    root = X[sh] @ walk.head[ua]
    arm = root - pivot
    way = at - root
    axis = arm.cross(way)
    if axis.length < 1e-9 or arm.length < 1e-9:
        return
    deg = math.degrees(max(-math.radians(SHOULDER_RAISE_MOST), min(drop / arm.length, math.radians(SHOULDER_MOST))))
    walk.turn_branch(X, sh, walk.about(pivot, axis.normalized(), deg))


def _reaches(X, at, fingers, facing, side):
    ua, fa, hn = 'upper_arm.' + side, 'forearm.' + side, 'hand.' + side
    reach = (walk.tail[ua] - walk.head[ua]).length + (walk.tail[fa] - walk.head[fa]).length - 1e-3
    f = (fingers - fingers.dot(facing) * facing).normalized()
    wrist = at - facing * walk.HAND_HALF * walk.LEG - f * (walk.tail[hn] - walk.head[hn]).length * 0.5
    return (wrist - X['shoulder.' + side] @ walk.head[ua]).length <= reach


def _blurred(vals, w=SMOOTH_BLUR):
    for _ in range(2):
        vals = _circular(vals, w, lambda it: sum(it) / (2 * w + 1))
    return vals


def _elbow_way(X, side, at):
    """The way the take points the elbow, from the middle of the shoulder-to-palm line, in the chest's frame (unit)."""
    shoulder = X['shoulder.' + side] @ walk.head['upper_arm.' + side]
    elbow = X['forearm.' + side] @ walk.head['forearm.' + side]
    return (X[walk.CHEST_BONE].to_3x3().inverted() @ (elbow - (shoulder + at) / 2)).normalized()


PLATE_FLOOR = [0.0]         # the bar's lowest centre height, Blender units (plan_palms sets it from the scale)


def plan_palms(pose_at, frames, plan, bar_half, per_cell=None):
    """For every frame, how far round the bar (degrees from its front face) the palms go, how far the bar is lowered
    (LOWER_TO), and the way each elbow points
    (the chest's frame, by side), both smoothed round the loop: a near-straight arm's elbow, taken frame by frame from
    the take, swung about (the right one 0.03 cells a frame at the top of the pull)."""
    degs, ways, drops = [], {'L': [], 'R': []}, {'L': [], 'R': []}
    lowers, rooms = [], []
    PLATE_FLOOR[0] = PLATE_REST * (per_cell if per_cell else bar_half / BAR_HALF)
    for f in range(frames):
        X = pose_at(f / frames)
        push, lift = plan[f]
        C = (palm(X, 'L') + palm(X, 'R')) / 2 + Vector((0, -push, lift))
        lowers.append(_lower_need(X, C, bar_half))
        rooms.append(max(0.0, C.z - PLATE_FLOOR[0]))
    # Blurred (not held at its most first, which would carry it into the crouch, where the plates are on the floor),
    # then kept off the floor again.
    lowers = [min(l, r) for l, r in zip(_blurred(lowers), rooms)]
    for f in range(frames):
        X = pose_at(f / frames)
        push, lift = plan[f]
        C = (palm(X, 'L') + palm(X, 'R')) / 2 + Vector((0, -push, lift - lowers[f]))
        need = 0.0
        for side, sign in (('L', 1), ('R', -1)):
            d = 0.0
            while d < 90.0 and not _reaches(X, *_palm_on(X, C, side, sign, d, bar_half), side):
                d += ROUND_STEP
            need = max(need, d)
        if PALM_ROUND is not None:
            need = PALM_ROUND
        for side, sign in (('L', 1), ('R', -1)):
            # The elbow: the take's way, swung out to the side as the arm's slack grows (the crouch).
            chest = X[walk.CHEST_BONE].to_3x3().inverted()
            take = (chest @ Vector((sign * ELBOW_BACK_WAY[0], ELBOW_BACK_WAY[1], ELBOW_BACK_WAY[2]))).normalized()
            slack = _slack(X, *_palm_on(X, C, side, sign, need, bar_half), side)
            w = min(1.0, max(0.0, (slack - ELBOW_OUT_FROM) / (ELBOW_OUT_FULL - ELBOW_OUT_FROM)))
            w = w * w * (3 - 2 * w)
            out = Vector((sign * ELBOW_OUT_WAY[0], ELBOW_OUT_WAY[1], ELBOW_OUT_WAY[2])).normalized()
            ways[side].append(take.lerp(out, w).normalized())
        degs.append(need)
        # How far short each straight arm still is, at that angle round the bar: its shoulder is pulled down that far,
        # each its own (the same drop for both, the right arm's, left the left arm bent at the top of the pull).
        for side, sign in (('L', 1), ('R', -1)):
            drops[side].append(_shortfall(X, *_palm_on(X, C, side, sign, need, bar_half), side, signed=True))
    poles = {}
    for side in ('L', 'R'):
        k = [_blurred([w[i] for w in ways[side]]) for i in range(3)]
        poles[side] = [Vector((k[0][f], k[1][f], k[2][f])) for f in range(frames)]
    # The pull down smoothed as the push is (held at its most first, so it is never short), the lift up only blurred.
    drops = {side: [a + b for a, b in zip(_smoothed([max(0.0, x) for x in v]), _blurred([min(0.0, x) for x in v]))]
             for side, v in drops.items()}
    return [(d, poles['L'][f], poles['R'][f], {'L': drops['L'][f], 'R': drops['R'][f]}, lowers[f]) for f, d in enumerate(_smoothed(degs))]


def _soft_reach(X, side, at, fingers, facing):
    """The palm's place eased toward the shoulder near the arm's full reach (soft IK): past SOFT_FROM of the reach, the
    wrist's distance d is taken as s + (r - s)(1 - e^(-(d - s)/(r - s))), which nears the reach r without getting there,
    so the elbow straightens gradually rather than snapping straight in the last few frames (the right elbow moved 0.03
    cells a frame at the top of the pull, twice the take's own)."""
    ua, fa, hn = 'upper_arm.' + side, 'forearm.' + side, 'hand.' + side
    reach = (walk.tail[ua] - walk.head[ua]).length + (walk.tail[fa] - walk.head[fa]).length
    f = (fingers - fingers.dot(facing) * facing).normalized()
    wrist = at - facing * walk.HAND_HALF * walk.LEG - f * (walk.tail[hn] - walk.head[hn]).length * 0.5
    shoulder = X['shoulder.' + side] @ walk.head[ua]
    d = (wrist - shoulder).length
    soft = SOFT_FROM * reach
    if d <= soft:
        return at
    eased = soft + (reach - soft) * (1.0 - math.exp(-(d - soft) / (reach - soft)))
    return at + (wrist - shoulder).normalized() * (eased - d)


def _measured_palm():
    """The right hand's palm facing at rest (armature space) as palm_point.py measured it on the v2 hand mesh, read
    from preview.py's PALM_FACING so the two stay in step. walk.HAND_PALM, which walk.hand_on lays a palm by, is about
    30 degrees off it, so a palm laid flat on the bar by it stood up on its side (Maru, 2026-12-07)."""
    import re
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'preview.py')
    m = re.search(r'^PALM_FACING = \(([^)]*)\)', open(path).read(), re.M)
    return Vector([float(v) for v in m.group(1).split(',')])


def hand_on_measured(side, sign, palm_at, fingers, facing, X, pole=None):
    """walk.hand_on with the palm's facing at rest as measured (_measured_palm), not walk.HAND_PALM: the palm at
    palm_at, facing facing, the fingers along fingers (made square to it). Returns the overreach."""
    hn = 'hand.' + side
    d0 = (walk.tail[hn] - walk.head[hn]).normalized()
    n0 = _measured_palm()
    n0.x *= -sign    # (measured on the right hand: the left's mirrored)
    n0 = (n0 - n0.dot(d0) * d0).normalized()
    f, n = walk.palm_axes(fingers, facing)
    R = walk.Matrix((f, n, f.cross(n))).transposed() @ walk.Matrix((d0, n0, d0.cross(n0)))
    turn = (X[walk.CHEST_BONE].to_quaternion().to_matrix().inverted() @ R).to_euler('XYZ')
    wrist = palm_at - n * walk.HAND_HALF * walk.LEG - f * (walk.tail[hn] - walk.head[hn]).length * 0.5
    return walk.arm_to(side, sign, wrist, X, pole=pole, turn=[math.degrees(a) for a in turn])


def hold_bar_palms(X, push, lift, palms, bar_half, curl=None, let_go=0.0, free=None, rise=0.0):
    """The plain fit's bar (hold_bar_plain's centre) with the palms laid on it deg round from its front face. Returns
    the bar's centre."""
    deg, poles, drop, lower = palms[0], {'L': palms[1], 'R': palms[2]}, palms[3], palms[4]
    C = (palm(X, 'L') + palm(X, 'R')) / 2 + Vector((0, -push, lift - lower + rise))
    for side, sign in (('L', 1), ('R', -1)):
        at, fingers, facing = _palm_on(X, C, side, sign, deg, bar_half)
        _drop_shoulder(X, side, at, drop[side] * (1.0 - let_go))   # (let go, the weight's pull is gone)
        at, fingers, facing = _palm_on(X, C, side, sign, deg, bar_half)   # (the fingers' way from the moved shoulder)
        if let_go > 0.0 and free and free.get(side) is not None:
            # Let go of the bar: the hand where the arm's pendulum swings it (swing_track), hanging in line with the
            # arm, palm in; blended from its place on the bar by let_go, its turn as one turn.
            shoulder = X['shoulder.' + side] @ walk.head['upper_arm.' + side]
            ua, fa = 'upper_arm.' + side, 'forearm.' + side
            reach = (walk.tail[ua] - walk.head[ua]).length + (walk.tail[fa] - walk.head[fa]).length
            way = free[side]
            hn = 'hand.' + side
            fl, nl = walk.palm_axes(way, Vector((-sign, 0, 0)))
            # the palm put so its wrist is SWING_REACH of the arm's reach out along the swing (the palm's place is
            # off the wrist by hand_on's own offsets, so a palm at reach left the wrist short and the elbow bent)
            loose = (shoulder + way * reach * SWING_REACH + nl * walk.HAND_HALF * walk.LEG
                     + fl * (walk.tail[hn] - walk.head[hn]).length * 0.5)
            q = _frame_of(fingers, facing).slerp(_frame_of(fl, nl), let_go).to_matrix()
            at = _soft_reach(X, side, at, fingers, facing).lerp(loose, let_go)   # (soft reach for the held part only)
            fingers, facing = q.col[0], q.col[1]
            pole = poles[side]
            hand_on_measured(side, sign, at, fingers, facing, X, pole=pole)
            walk.close_hand(X, side, sign, FRONT_CURL if curl is None else curl)
            continue
        at = _soft_reach(X, side, at, fingers, facing)
        pole = poles[side]
        hand_on_measured(side, sign, at, fingers, facing, X, pole=pole)
        walk.close_hand(X, side, sign, FRONT_CURL if curl is None else curl)
    # The thumbs opened away from the fingers as on the weapon grips (walk.THUMB_OPEN, over the curl's own turn). (Easing
    # them back to rest while let go was tried, 2026-12-07: the hanging hand's side and fingers brush the thigh as much,
    # 0.003 to 0.005 cells on every body type, so it was left as it was.)
    walk.open_thumbs(X)
    return C


# Retiming a loop (Maru, 2026-12-07: the 8.3 s rep sped up where it idles, the heavy pull kept slow): each stretch of
# clip frames played at its own speed, the speeds eased into each other over RETIME_EASE frames, then sampled at the
# clip's frame rate. A drop (drop_track): at the end of the hold the hands open and the bar falls freely to the floor
# with a small bounce, while the body follows it down at the lowering's pace and takes hold again at the bottom.
RETIME_EASE = 6             # clip frames each way the speeds are blurred over (twice)
CELL_METRES = 1.24          # metres a cell, for the bar's fall (the take's performer, 1.55 m, is the chibi's 1.25 cells)
DROP_BOUNCE = 0.03          # cells: how high the dropped bar bounces back, once (and a fifth of it again)
OPEN_FRAMES = 4             # output frames the hands take to open at the drop, and to close again at the grip
GRIP_FRAMES = 8
# Let go (Maru, 2026-12-07): each arm a damped pendulum from the shoulder (swing_track), started where it held the bar
# with a little flick back, the hand hanging in line with the forearm, palm in; it leaves the bar over SWING_IN and
# goes back to its place on it over SWING_BACK before the grip, the hand turned there as one turn (slerp). Until then
# the arms swung back a fixed SWING_DEG, eased, and the hand's facing was blended from down to in, bending the wrist.
SWING_IN = 0.25             # seconds the hands take to leave the bar (the hand turning from on the bar to hanging)
SWING_BACK = 0.5            # seconds before the grip the hands are back on the bar
ARM_METRES = 0.42           # the pendulum's length: the chibi's arm (0.34 cells) at CELL_METRES
SWING_DAMP = 0.3            # the pendulum's damping ratio: a couple of swings dying away
SWING_KICK = 1.5            # radians a second back at the release: the hands flicked off the bar
HANG_OUT = 0.15             # the hanging arm's lean out to its side (its direction's x share; 0.12 brushed the thighs)
RETURN_OUT = 0.15           # the arm's way's x share added out to its side midway through that reach (none at its ends):
                            # the hands come out round the thighs
RETURN_TIME = 1.0           # seconds before the hands are back on the bar that the swing starts reaching for it: turned
                            # toward the arm's way at the grip (Maru, 2026-12-07: the hands went through the thighs coming
                            # forward as the body bent down, 0.01 cells off them, blended straight from hanging to the bar)
SWING_REACH = 1.01          # the swinging wrist's distance from the shoulder, share of the arm's reach: just past it, so
                            # the arm hangs straight (Maru, 2026-12-07: no elbow bend in the swing; 0.95 bent it)
RELAX_CURL = 0.15           # the let-go fingers' curl (share of walk.FIST): relaxed, not flat


def _ease(u):
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def swing_track(lets, d0, fps=30, d_end=None):
    """For each output frame, each arm's way from its shoulder (world, unit, by side) while let go, or None while held:
    lets is drop_track's let-go weight per frame; d0 the arm's way at the release, by side. A pendulum in the body's
    fore-and-aft plane (angle back from straight down), damped, plus its lean out easing to HANG_OUT."""
    g = 9.81
    w0 = (g / ARM_METRES) ** 0.5
    out = [None] * len(lets)
    start = release_frame(lets)
    if start is None:
        return out
    state = {}
    for side, d in d0.items():
        h = max(1e-6, (d.y * d.y + d.z * d.z) ** 0.5)
        state[side] = [math.atan2(d.y, -d.z), SWING_KICK, d.x, 1 if side == 'L' else -1]
    end = start
    while lets[end % len(lets)] > 0.0 and end - start < len(lets):
        end += 1
    k = start
    t = 0.0
    while lets[k % len(lets)] > 0.0:
        ways = {}
        for side, st in state.items():
            th, om, x0, sign = st
            x = sign * HANG_OUT + (x0 - sign * HANG_OUT) * math.exp(-t / 0.25)
            h = (1 - x * x) ** 0.5
            ways[side] = Vector((x, math.sin(th) * h, -math.cos(th) * h))
            if d_end is not None:
                # reaching for the bar: turned toward the arm's way at the grip over the swing's last RETURN_TIME
                late = _ease(1.0 - (end - k) / fps / RETURN_TIME)
                ways[side] = ways[side].slerp(d_end[side], late) if late > 0.0 else ways[side]
                ways[side] = (ways[side] + Vector((sign * RETURN_OUT * math.sin(math.pi * late), 0, 0))).normalized()
            for _ in range(8):     # (integrated in eighths of a frame)
                dt = 1.0 / fps / 8
                om += (-w0 * w0 * math.sin(th) - 2 * SWING_DAMP * w0 * om) * dt
                th += om * dt
            st[0], st[1] = th, om
        out[k % len(lets)] = ways
        k += 1
        t += 1.0 / fps
        if k - start > len(lets):
            break
    return out


def release_frame(lets):
    """The output frame the hands come off the bar: the first let go after one held (the let-go stretch may wrap round
    the loop's end, so it is not simply the first let go)."""
    n = len(lets)
    return next((k for k in range(n) if lets[k] > 0.0 and lets[k - 1] <= 0.0), None)


def _frame_of(fingers, facing):
    """A hand's turn as a quaternion from its fingers' way and its palm's facing (made square)."""
    f, n = walk.palm_axes(fingers, facing)
    return walk.Matrix((f, n, f.cross(n))).transposed().to_quaternion()


def retime(frames, spans):
    """Clip frame places (floats) for each output frame: spans [(first, last, speed)] in clip frames (last past frames
    wraps round), the rest at 1."""
    speed = [1.0] * frames
    for a, b, s in spans:
        for f in range(int(a), int(b)):
            speed[f % frames] = s
    speed = _blurred(speed, RETIME_EASE)
    out, at = [], 0.0
    while at < frames - 1e-6:
        out.append(at)
        at += speed[int(at) % frames]
    return out


def drop_track(places, frames, release, grip, bar_at, fps=30):
    """For each output frame (its clip place, retime's), the dropped bar's centre (or None while it is held), the
    fingers' curl, and how far let go the arms are (0 holding .. 1 swung back, hands hanging naturally). release, grip: clip frames (grip past frames wraps); bar_at(clip frame) is the held bar's centre."""
    g = 9.81 / CELL_METRES
    start = next(k for k, u in enumerate(places) if u >= release)
    span = (grip - release)
    out = []
    top, land = bar_at(release), bar_at(grip % frames)
    h = max(0.0, top.z - land.z) / bar_at.per_cell
    t_fall = (2 * h / g) ** 0.5
    t_b = 2 * (2 * DROP_BOUNCE / g) ** 0.5
    t_b2 = t_b / 5 ** 0.5
    for k, u in enumerate(places):
        into = (u - release) % frames
        if into >= span:
            out.append((None, FRONT_CURL, 0.0))
            continue
        t = (k - start) % len(places) / fps
        if t < t_fall:
            z = top.z - 0.5 * g * t * t * bar_at.per_cell
            w = t / t_fall
            w = w * w * (3 - 2 * w)
        else:
            w, tb = 1.0, t - t_fall
            if tb < t_b:
                z = land.z + (g * t_b / 2 * tb - 0.5 * g * tb * tb) * bar_at.per_cell
            elif tb < t_b + t_b2:
                tb -= t_b
                z = land.z + (g * t_b2 / 2 * tb - 0.5 * g * tb * tb) * bar_at.per_cell
            else:
                z = land.z
        C = top.lerp(land, w)
        C.z = max(z, land.z)
        # the hands open as it goes and close round it again for the last GRIP_FRAMES before the grip
        # Let go: eased in over SWING_IN after the release, out over SWING_BACK before the grip (output time).
        to_grip = 0.0
        for j in range(k, len(places) + k):
            if (places[j % len(places)] - release) % frames >= span:
                to_grip = (j - k) / fps
                break
        go = _ease(t / SWING_IN) * _ease(to_grip / SWING_BACK)
        out.append((C, FRONT_CURL + (RELAX_CURL - FRONT_CURL) * go, go))
    return out


# Other pawn sizes (Maru, 2026-12-07: not by scaling the bar, nor bending the arms but at the pickup on the ground; by
# moving the bar's height). The figure moves as the standard fit has it, and the bar follows its hands, but near the
# floor the bar is the building's own size in the world, so its plates touch the floor at their own height: the bar is
# moved up or down there, by how near the floor the standard fit has it (GROUND_BAND), and the hands go to it.
GROUND_BAND = 0.12          # cells over its resting height within which the standard bar counts as at the floor


def ground_shifts(pose_at, frames, plan, palms, per_cell, draw_cell):
    """By clip frame, how far up the bar moves for a pawn drawn at draw_cell (Blender units a world cell) against the
    standard fit planned at per_cell: the difference of the two resting heights, in full at the floor and none above
    GROUND_BAND, smoothed round the loop."""
    rest_std, rest_own = PLATE_REST * per_cell, PLATE_REST * draw_cell
    w = []
    for f in range(frames):
        X = pose_at(f / frames)
        C = hold_bar_palms(X, plan[f][0], plan[f][1], palms[f], BAR_HALF * per_cell)
        w.append(1.0 - _ease((C.z - rest_std) / (GROUND_BAND * per_cell)))
    return [x * (rest_own - rest_std) for x in _blurred(w)]
