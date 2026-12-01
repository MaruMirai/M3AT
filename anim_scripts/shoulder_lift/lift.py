"""The shoulder lift: the arm keeps the direction the clip gives it, and the collar bone (`shoulder`) turns up, and
forward or back, to supply the part of a raise past what the arm's own joint can really do.

Measured in the chest's frame (spine.003) from the arm's direction d (x outwards, -y forward, z up), in degrees:
  e = acos(-z), 0 hanging to 180 straight up;  a = asin(-x), how far across the midline;  k = asin(y), how far behind.
  up      = UP_GAIN * ramp(e - UP_FROM, UP_SOFT), at most UP_MOST
  forward = FWD_GAIN * ramp(a - FWD_FROM, FWD_SOFT), at most FWD_MOST, faded out as the arm goes behind (k -20 to 20)
          - BACK_GAIN * ramp(k - BACK_FROM, BACK_SOFT), at most BACK_MOST
ramp(x, w) is 0 below 0, x*x/(2w) up to w, then x - w/2: no kink where it starts. Each of e, a and k is continuous for
every direction. (The first version used the plane's compass angle, which flips from 180 to -180 with the arm straight
across: the collar bone popped 22 degrees as the arm turned 9.5 in melee_jab_heavy. jumps.py checks for that.)
What the clip already does with the collar bone counts: only what the curve asks past it is added, so a clip that lifts
it itself (lying with an arm under the head) is left alone.
The upper arm keeps its turn in the world (so its local turn on the collar bone goes back by the same), the forearm and
hand keep theirs: the whole arm moves with the shoulder joint. That move is the hand's drift."""
from common import *
P = dict(UP_GAIN=1.0, UP_FROM=100.0, UP_SOFT=40.0, UP_MOST=60.0,
         FWD_GAIN=0.35, FWD_FROM=20.0, FWD_SOFT=40.0, FWD_MOST=15.0,
         BACK_GAIN=0.25, BACK_FROM=30.0, BACK_SOFT=40.0, BACK_MOST=12.0)
# P is "only the excess past 120 degrees at the arm's own joint": nothing under 100, eased in to 140, then degree for
# degree. RHYTHM is a steady share of the raise from 80 instead: more lift in ordinary poses, and 128 is left at 170.
EXCESS = P
RHYTHM = dict(P, UP_GAIN=0.6, UP_FROM=80.0, UP_SOFT=40.0, UP_MOST=50.0)
# Tried and dropped: making a forward raise's share of the up turn about the chest's sideways axis (the collar bone
# pitching, its tip staying put): the shoulder then doesn't rise and the fold stays (previews, tried_pitch.png).
def ramp(x, w):
    x = np.maximum(x, 0); return np.where(x < w, x * x / (2 * w), x - w / 2)
def wanted(d, p=P):
    """The collar bone's turns up and forward asked for by the arm's direction d [P, 3] (chest frame, +x outwards)."""
    e = elevation(d); a = np.degrees(np.arcsin(np.clip(-d[..., 0], -1, 1))); k = np.degrees(np.arcsin(np.clip(d[..., 1], -1, 1)))
    up = np.minimum(p['UP_GAIN'] * ramp(e - p['UP_FROM'], p['UP_SOFT']), p['UP_MOST'])
    t = np.clip((20 - k) / 40, 0, 1); t = t * t * (3 - 2 * t)
    return up, np.minimum(p['FWD_GAIN'] * ramp(a - p['FWD_FROM'], p['FWD_SOFT']), p['FWD_MOST']) * t \
        - np.minimum(p['BACK_GAIN'] * ramp(k - p['BACK_FROM'], p['BACK_SOFT']), p['BACK_MOST'])
def rot(axis, deg):
    """[P] angles about [3] or [P, 3] axes -> [P, 3, 3]."""
    axis = unit(np.broadcast_to(axis, (len(deg), 3)).astype(float)); a = np.radians(deg)[:, None, None]
    K = np.zeros((len(deg), 3, 3)); x, y, z = axis.T
    K[:, 0, 1], K[:, 0, 2], K[:, 1, 0], K[:, 1, 2], K[:, 2, 0], K[:, 2, 1] = -z, y, z, -x, -y, x
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K
def collar_axes(b, s):
    """The collar bone's lift axis (turning about it by + raises the tip) and forward axis, in the chest's rest frame."""
    c0 = unit(b.tail['shoulder.' + s] - b.head['shoulder.' + s]); h = unit(c0 * [1, 1, 0])
    return np.cross(h, [0, 0, 1.0]), np.array([0, 0, -1.0 if s == 'L' else 1.0])
def lift(b, R, bones, p=P, sides='LR', scale=1.0, reaim=None, follow=None, own=True):
    """R [P, bones, 3, 3] world turns -> lifted copy, and per side: up and forward added, and the hand's drift.
    scale: [P] or a number, how much of the lift each pose takes (0 .. 1). reaim: [P] bool, poses whose wrist is put
    back where the clip had it by re-aiming the upper arm and forearm (the hand keeps its turn). follow ('L' or 'R'):
    the holding hand, left to drift; only the other arm is re-aimed, so its wrist moves by the holding hand's drift and
    the two hands stay as they were to each other. own: take off what the clip itself does with the collar bone (the
    .blend doesn't: there the lift goes on top of how the collar bone is posed)."""
    R = R.copy(); ix = {n: k for k, n in enumerate(bones)}; info = {}
    p0 = Pose(b, R, bones)
    for s in sides:
        d = arm_dir(b, R, bones, s); e, pl = elevation(d), plane(d)
        up_t, fwd_t = wanted(d, p)
        own_up, own_fwd = collar_lift(b, R, bones, s)
        if not own: own_up, own_fwd = 0 * own_up, 0 * own_fwd
        up = np.maximum(0, up_t - np.maximum(own_up, 0)) * scale
        fwd = np.where(fwd_t >= 0, np.maximum(0, fwd_t - np.maximum(own_fwd, 0)), np.minimum(0, fwd_t - np.minimum(own_fwd, 0))) * scale
        ku, kf = collar_axes(b, s)
        Rc = R[:, ix['spine.003']].astype(float)
        T = Rc @ rot(kf, fwd) @ rot(ku, up) @ np.transpose(Rc, (0, 2, 1))
        R[:, ix['shoulder.' + s]] = T @ R[:, ix['shoulder.' + s]]
        info[s] = dict(e=e, plane=pl, up=up, fwd=fwd)
    p1 = Pose(b, R, bones)
    for s in sides:
        info[s]['drift'] = p1.x['hand.' + s] - p0.x['hand.' + s]
        info[s]['elbow'] = np.zeros(len(R))
    if follow is not None: reaim = np.ones(len(R), bool)
    if reaim is not None and reaim.any():
        base = {s: np.linalg.norm(info[s]['drift'] - (info[follow]['drift'] if follow else 0), axis=1) for s in sides}
        for s in sides:
            if s == follow: continue
            k = reaim & (base[s] > 1e-6)
            if not k.any(): continue
            up_, fo, ha = ('upper_arm.' + s, 'forearm.' + s, 'hand.' + s)
            S1, E0, W0 = p1.x[up_][k], p1.x[fo][k], p0.x[ha][k] + (info[follow]['drift'][k] if follow else 0); Wd = p1.x[ha][k]
            L1, L2 = np.linalg.norm(E0 - S1, axis=1), np.linalg.norm(Wd - E0, axis=1)
            D = W0 - S1; reach = np.clip(np.linalg.norm(D, axis=1), np.abs(L1 - L2) + 1e-3, L1 + L2 - 1e-3); dir_ = unit(D)
            ca = np.clip((L1**2 + reach**2 - L2**2) / (2 * L1 * reach), -1, 1)
            pole = E0 - S1; pole = unit(pole - (pole * dir_).sum(1, keepdims=True) * dir_)
            E1 = S1 + dir_ * (L1 * ca)[:, None] + pole * (L1 * np.sqrt(1 - ca**2))[:, None]; W1 = S1 + dir_ * reach[:, None]
            qu = rot_between(unit(E0 - S1), unit(E1 - S1)); qf = rot_between(unit(Wd - E0), unit(W1 - E1))
            R[k, ix[up_]] = qu @ R[k, ix[up_]]; R[k, ix[fo]] = qf @ R[k, ix[fo]]
            info[s]['elbow'][k] = np.linalg.norm(E1 - E0, axis=1)
        p2 = Pose(b, R, bones)
        for s in sides: info[s]['drift'] = p2.x['hand.' + s] - p0.x['hand.' + s]
    return R, info
def rot_between(a, c):
    """The shortest turn taking unit a to unit c, [P, 3] -> [P, 3, 3]."""
    ax = np.cross(a, c); sn = np.linalg.norm(ax, axis=1); cs = (a * c).sum(1)
    ang = np.degrees(np.arctan2(sn, cs)); ax = np.where(sn[:, None] > 1e-9, ax, [1, 0, 0])
    return rot(ax, ang)
