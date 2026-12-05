"""The shoulder's share of a raise, done nearer a real shoulder than shoulder_lift/lift.py (which waits for 100 degrees,
then turns the collar bone alone up to 60). Here the collar bone and a shoulder-blade helper (blade.X) share the raise
all the way up. The arm keeps the direction the clip gives it, as in lift.py.
The body is modelled with its arms about 60 degrees up (the A-pose), so what a real shoulder has done by there (from
30: BASE, about 6 degrees) counts as already in the sculpt. The turns start at the rest raise and only add the rest of
it: nothing changes at rest or with the arms lower than that, and the arm's own joint is e - BASE - the turns.

From the arm's direction in the chest's frame (e, a, k as lift.py; g = asin(d . REACH), how far the arm
reaches forward or across: REACH is level, 30 degrees past straight forward, so forward 90 and across both read 60):
  raise r   = e, but going on past 180 as the arm leans in over the head (e itself falls again there, and so did the
              lift, just where the joint bends most): e + 2a, faded in as the arm nears straight up
  shared    = UP_GAIN * ramp(r - UP_FROM, UP_SOFT)
  excess    = ramp(the joint's angle - (LIMIT - LIMIT_SOFT / 2), LIMIT_SOFT): eases in, then every further degree goes
              to the shoulder bone itself (Maru, 2026-12-01). The angle held is the arm's on the COLLAR BONE
              (r - BASE less its turn), the bend that is seen, in both versions. (hold3's B held the arm's angle on the
              blade, and gave the blade 0.6 of the excess: a helper no one sees, so the bend went on growing, from 59
              at a side raise of 150 to 76 at 180, while that angle stood at 109)
  up        = shared + excess, at most UP_MOST, less what the clip's own collar bone does. The collar bone takes
              COLLAR_SHARE of the shared part and all the excess; the blade the rest of the shared part
  B only, last: the true angle between the arm and the blade (the blade's down, BASE round from the chest's, to the
  arm), whatever way the arm is raised and however the collar bone is posed. Past LAST_LIMIT (eased over LAST_SOFT) the blade
  swings towards the arm by the excess. An up turn alone does little for a forward raise, and this is what holds there.
  collar forward/back = lift.py's rule (its own copy of the numbers here), or REACH_GAIN * ramp(g - REACH_FROM, REACH_SOFT)
  if more (0 by default; SOONER sets it); the blade adds BLADE_FWD * ramp(g - BLADE_FWD_FROM, BLADE_FWD_SOFT); the clip's
  own forward turn is taken off their sum
  (sliding forward round the ribs; a first version by how far in front the arm is stopped as the arm crossed the body)
The blade turns about its own joint with the collar bone (PIVOT from the arm's joint: outwards, back, up; body units).
  version A: the blade only turns skin; the arm's joint stays on the collar bone.
  version B: the arm's joint rides the blade, and the arm moves with it.
The blade's skin: the part of each vertex's `shoulder` weight near the arm's joint (FULL to NONE units away), so it needs
no vertex numbers and works on any of the v2 meshes. The numbers are guesses to tune by eye: the 2:1 to 2.3:1 sharing
and an arm joint near 120 at the top are the targets."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'shoulder_lift'))
import lift as L
from lift import *
RD = os.path.join(ROOT, 'Models/unused/shoulder_rhythm_data'); OUTP = os.path.join(ROOT, 'previews/shoulder_rhythm')
Q = dict(UP_GAIN=0.4, UP_FROM=60.0, UP_SOFT=10.0, UP_MOST=90.0, COLLAR_SHARE=0.4,
         LIMIT=90.0, LIMIT_SOFT=30.0, LAST_LIMIT=110.0, LAST_SOFT=8.0,
         BLADE_FWD=0.5, BLADE_FWD_FROM=10.0, BLADE_FWD_SOFT=40.0,
         FWD_GAIN=L.P['FWD_GAIN'], FWD_FROM=L.P['FWD_FROM'], FWD_SOFT=L.P['FWD_SOFT'], FWD_MOST=L.P['FWD_MOST'],
         BACK_GAIN=L.P['BACK_GAIN'], BACK_FROM=L.P['BACK_FROM'], BACK_SOFT=L.P['BACK_SOFT'], BACK_MOST=L.P['BACK_MOST'],
         REACH_GAIN=0.0, REACH_FROM=10.0, REACH_SOFT=30.0, BLADE_FWD_MOST=90.0)
# Forward sooner (2026-12-02, Maru: the forward turn "only activates with very extreme reaches"): the collar bone also
# turns forward by the reach g (not only once the arm is past the midline), and the blade's forward starts sooner.
SOONER = dict(Q, REACH_GAIN=0.25, REACH_FROM=10.0, REACH_SOFT=30.0, BLADE_FWD_FROM=5.0, BLADE_FWD_SOFT=30.0, BLADE_FWD_MOST=25.0)
REACH = np.array([-0.5, -np.sqrt(0.75), 0.0])
BASE = 0.4 * ramp(60.0 - 30.0, 30.0)   # what the sculpt's raise stands for: the same curve from 30
PIVOT = np.array([-0.25, 0.0, 0.45]); FULL, NONE = 0.9, 2.1

def down0(s): t = np.radians(BASE); return np.array([np.sin(t) * (1 if s == 'L' else -1), 0, -np.cos(t)])
def rot_about(ax, deg):
    n = np.linalg.norm(ax, axis=1, keepdims=True); return rot(np.where(n > 1e-9, ax, [1.0, 0, 0]), deg)
def pivot(b, s): return b.head['upper_arm.' + s] + PIVOT * [1 if s == 'L' else -1, 1, 1]
def split(b):
    """The body's weights with a blade column a side: (names, W [V, B])."""
    names = [n for n, d in zip(b.bones, b.deform) if d]; W = b.W[:, [b.bi[n] for n in names]].copy()
    for s in 'LR':
        d = np.linalg.norm(getattr(b, 'V0', b.V) - getattr(b, 'joint0', b.head)['upper_arm.' + s], axis=1)
        t = np.clip((NONE - d) / (NONE - FULL), 0, 1); t = t * t * (3 - 2 * t); k = names.index('shoulder.' + s)
        W = np.concatenate([W, (W[:, k] * t)[:, None]], 1); W[:, k] *= 1 - t; names = names + ['blade.' + s]
    return names, W
def in_shape(b0, key):
    b = shaped(b0, key); b.joint0 = b0.head; return b   # the blade's skin is picked on the basic body, as in the .blend
def raised(d, e):
    a = np.degrees(np.arcsin(np.clip(-d[..., 0], -1, 1))); h = np.clip((d[..., 2] - 0.5) / 0.45, 0, 1)
    return e + 2 * np.maximum(a, 0) * h * h * (3 - 2 * h)
def angles(b, R, bones, s, q=Q, own=True, version='B'):
    """Degrees: collar up, collar forward, blade up (on top of the collar's), blade forward (on top), and the raise e."""
    d = arm_dir(b, R, bones, s); e = elevation(d); g = np.degrees(np.arcsin(np.clip(d @ REACH, -1, 1)))
    ou, of = collar_lift(b, R, bones, s)
    if not own: ou, of = 0 * ou, 0 * of   # the .blend adds to a posed collar bone and takes nothing off
    r = raised(d, e); sh = q['UP_GAIN'] * ramp(r - q['UP_FROM'], q['UP_SOFT'])
    ex = ramp(r - BASE - q['COLLAR_SHARE'] * sh - (q['LIMIT'] - q['LIMIT_SOFT'] / 2), q['LIMIT_SOFT'])
    tot = np.minimum(sh + ex, q['UP_MOST']); cu = np.minimum(q['COLLAR_SHARE'] * sh + ex, tot)
    f = np.maximum(0, tot - np.maximum(ou, 0)) / np.maximum(tot, 1e-9); tot, cu = tot * f, cu * f   # the clip's own lift comes off both alike
    # Forward: the collar bone's ask (across the midline as lift.py, or by the reach, whichever is more) and the blade's
    # make one forward total, and the clip's own forward turn comes off it, both alike, as with the up turn. (Before
    # 2026-12-02 only the collar bone's part was taken off, so the blade's stacked on clips that turn the collar bone
    # forward themselves: up to 82 in all in work_stir_crouch.) The back turn takes off the clip's own back turn.
    ac = np.degrees(np.arcsin(np.clip(-d[..., 0], -1, 1))); kb = np.degrees(np.arcsin(np.clip(d[..., 1], -1, 1)))
    t = np.clip((20 - kb) / 40, 0, 1); t = t * t * (3 - 2 * t)
    fc = np.minimum(np.maximum(q['FWD_GAIN'] * ramp(ac - q['FWD_FROM'], q['FWD_SOFT']), q['REACH_GAIN'] * ramp(g - q['REACH_FROM'], q['REACH_SOFT'])), q['FWD_MOST']) * t
    bk = np.minimum(q['BACK_GAIN'] * ramp(kb - q['BACK_FROM'], q['BACK_SOFT']), q['BACK_MOST'])
    bf = np.minimum(q['BLADE_FWD'] * ramp(g - q['BLADE_FWD_FROM'], q['BLADE_FWD_SOFT']), q['BLADE_FWD_MOST'])
    F = fc + bf; sf = np.maximum(0, F - np.maximum(of, 0)) / np.maximum(F, 1e-9)
    cf = fc * sf - np.maximum(0, bk - np.maximum(-of, 0)); bf = bf * sf
    return cu, cf, tot - cu, bf, e
def pose(b, R, bones, version, q=Q, own=True):
    """version 'plain', 'A' or 'B' -> (Pose with blade.L/R, {side: angles})."""
    R = R.astype(float).copy(); ix = {n: k for k, n in enumerate(bones)}; inf, qb = {}, {}
    for s in 'LR':
        a = angles(b, R, bones, s, q, own, version); a = a if version != 'plain' else tuple(0 * x for x in a[:4]) + (a[4],)
        cu, cf, bu, bf, e = a; inf[s] = dict(cu=cu, cf=cf, bu=bu, bf=bf, e=e)
        ku, kf = collar_axes(b, s); Rc = R[:, ix['spine.003']]; Rt = np.transpose(Rc, (0, 2, 1)); own0 = R[:, ix['shoulder.' + s]].copy()
        turn = lambda f, u: Rc @ rot(kf, f) @ rot(ku, u) @ Rt @ own0
        R[:, ix['shoulder.' + s]] = turn(cf, cu); Rb = turn(cf + bf, cu + bu)
        d = np.einsum('pij,j->pi', R[:, ix['upper_arm.' + s]], unit(b.head['forearm.' + s] - b.head['upper_arm.' + s]))
        dn = np.einsum('pij,j->pi', Rb, down0(s)); ph = np.degrees(np.arccos(np.clip((d * dn).sum(1), -1, 1)))
        if version == 'B':   # the last of it: the blade swings towards the arm
            x2 = ramp(ph - (q['LAST_LIMIT'] - q['LAST_SOFT'] / 2), q['LAST_SOFT']); Rb = rot_about(np.cross(dn, d), x2) @ Rb
        else: x2 = 0 * ph
        inf[s]['last'] = x2; qb[s] = matq(Rb); inf[s]['d'] = d
    p = Pose(b, R, bones)
    for s in 'LR':
        p.add('blade.' + s, qb[s], 'shoulder.' + s, pivot(b, s))
        J0 = p.x['upper_arm.' + s].copy(); J = p.at('blade.' + s, b.head['upper_arm.' + s]) if version == 'B' else J0
        for n in p.x:   # the arm keeps its turns, so it and its helpers only move
            if n.split('.')[0] in ARM and n.split('.')[1] == s:   # (the fingers are hand.L.001, .002)
                p.x[n] = p.x[n] + (J - J0)
        inf[s]['joint'] = J
        # the true angle of the arm on what it hangs from (the blade in B, the collar bone otherwise), BASE taken as there
        dn = np.einsum('pij,j->pi', qmat(p.q[('blade.' if version == 'B' else 'shoulder.') + s]), down0(s))
        inf[s]['gh'] = np.degrees(np.arccos(np.clip((inf[s]['d'] * dn).sum(1), -1, 1)))
        # the bend that is seen: the arm against the line of the collar bone, 0 straight on
        c = qmat(p.q['shoulder.' + s]) @ unit(b.tail['shoulder.' + s] - b.head['shoulder.' + s]); inf[s]['seen'] = np.degrees(np.arccos(np.clip((c * inf[s]['d']).sum(1), -1, 1)))
    return p, inf
ARM = ('upper_arm', 'forearm', 'hand', 'thumb', 'elbow_half', 'elbow_crease', 'elbow_ref', 'arm_half')
def skin(b, p):
    n, W = split(b); qq, t = p.arrays(n); return lbs(b.V, W, qq, t)
