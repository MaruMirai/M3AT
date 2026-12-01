"""The shoulder's share of a raise, done nearer a real shoulder than shoulder_lift/lift.py (which waits for 100 degrees,
then turns the collar bone alone up to 60). Here the collar bone and a shoulder-blade helper (blade.X) share the raise
all the way up. The arm keeps the direction the clip gives it, as in lift.py.
The body is modelled with its arms about 60 degrees up (the A-pose), so what a real shoulder has done by there (from
30: BASE, about 6 degrees) counts as already in the sculpt. The turns start at the rest raise and only add the rest of
it: nothing changes at rest or with the arms lower than that, and the arm's own joint is e - BASE - the turns.

From the arm's direction in the chest's frame (e, a, k as lift.py; f = asin(-y), how far in front, degrees):
  total up  = UP_GAIN * ramp(e - UP_FROM, UP_SOFT), at most UP_MOST, less what the clip's own collar bone does
  collar up = COLLAR_SHARE of it, at most COLLAR_MOST; the blade turns up by the rest, on top of the collar bone
  collar forward/back = lift.py's rule, unchanged; the blade adds BLADE_FWD * ramp(f - BLADE_FWD_FROM, BLADE_FWD_SOFT)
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
Q = dict(UP_GAIN=0.4, UP_FROM=60.0, UP_SOFT=10.0, UP_MOST=54.0, COLLAR_SHARE=0.4, COLLAR_MOST=22.0,
         BLADE_FWD=0.3, BLADE_FWD_FROM=30.0, BLADE_FWD_SOFT=40.0)
BASE = 0.4 * ramp(60.0 - 30.0, 30.0)   # what the sculpt's raise stands for: the same curve from 30
PIVOT = np.array([-0.25, 0.0, 0.45]); FULL, NONE = 0.9, 2.1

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
def angles(b, R, bones, s, q=Q):
    """Degrees: collar up, collar forward, blade up (on top of the collar's), blade forward (on top), and the raise e."""
    d = arm_dir(b, R, bones, s); e = elevation(d); f = np.degrees(np.arcsin(np.clip(-d[..., 1], -1, 1)))
    ou, of = collar_lift(b, R, bones, s)
    tot = np.maximum(0, np.minimum(q['UP_GAIN'] * ramp(e - q['UP_FROM'], q['UP_SOFT']), q['UP_MOST']) - np.maximum(ou, 0))
    cu = np.minimum(q['COLLAR_SHARE'] * tot, q['COLLAR_MOST'])
    w = L.wanted(d)[1]
    cf = np.where(w >= 0, np.maximum(0, w - np.maximum(of, 0)), np.minimum(0, w - np.minimum(of, 0)))
    return cu, cf, tot - cu, q['BLADE_FWD'] * ramp(f - q['BLADE_FWD_FROM'], q['BLADE_FWD_SOFT']), e
def pose(b, R, bones, version, q=Q):
    """version 'plain', 'A' or 'B' -> (Pose with blade.L/R, {side: angles})."""
    R = R.astype(float).copy(); ix = {n: k for k, n in enumerate(bones)}; inf, qb = {}, {}
    for s in 'LR':
        a = angles(b, R, bones, s, q); a = a if version != 'plain' else tuple(0 * x for x in a[:4]) + (a[4],)
        cu, cf, bu, bf, e = a; inf[s] = dict(cu=cu, cf=cf, bu=bu, bf=bf, e=e)
        ku, kf = collar_axes(b, s); Rc = R[:, ix['spine.003']]; Rt = np.transpose(Rc, (0, 2, 1)); own = R[:, ix['shoulder.' + s]].copy()
        turn = lambda f, u: Rc @ rot(kf, f) @ rot(ku, u) @ Rt @ own
        R[:, ix['shoulder.' + s]] = turn(cf, cu); qb[s] = matq(turn(cf + bf, cu + bu))
    p = Pose(b, R, bones)
    for s in 'LR':
        p.add('blade.' + s, qb[s], 'shoulder.' + s, pivot(b, s))
        J0 = p.x['upper_arm.' + s].copy(); J = p.at('blade.' + s, b.head['upper_arm.' + s]) if version == 'B' else J0
        for n in p.x:   # the arm keeps its turns, so it and its helpers only move
            if n.endswith('.' + s) and n.split('.')[0] in ARM: p.x[n] = p.x[n] + (J - J0)
        inf[s]['joint'] = J
        # the arm against the blade (or collar bone): how far it is raised on what carries it, BASE taken as already there
        inf[s]['gh'] = inf[s]['e'] - inf[s]['cu'] - inf[s]['bu'] - BASE
    return p, inf
ARM = ('upper_arm', 'forearm', 'hand', 'thumb', 'elbow_half', 'elbow_crease', 'elbow_ref', 'arm_half')
def skin(b, p):
    n, W = split(b); qq, t = p.arrays(n); return lbs(b.V, W, qq, t)
