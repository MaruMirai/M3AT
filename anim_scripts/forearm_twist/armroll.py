"""The arm's helper bones worked out in numpy from the rig's own bones (pose_all's K), as build_arm.py builds them:
  arm_roll     the upper arm rolled about its own line, so the elbow's modelled hinge lies across the bend the pose has.
               No joint moves. Faded in with the bend (there is no hinge to face when the arm is straight), and past 90
               degrees of roll fading out again to nothing at 180, so it never jumps as the bend passes the far side.
  fore_swing   the forearm's line with none of its roll: arm_roll turned the shortest way. What the elbow bends by.
  elbow_half / elbow_crease   half way from arm_roll to fore_swing, so the elbow folds as a hinge whatever the clip's roll.
  up           a share of the roll below that the upper arm's skin takes too, most with the elbow straight
  roll         what the forearm's skin takes, from fore_swing to the hand, shared along the forearm.
  wrist_mid    half way from the rolled forearm (all the roll) to the hand: the wrist's bend with none of its roll.
Degrees, Blender's world space. The right arm is the left's mirror."""
from common import *
SET = dict(bend0=15.0, bend1=50.0, full=90.0, share=1.0, up0=0.5, up1=0.2, up_from=15.0, up_to=75.0)
ROLL_A, ROLL_G = 148.0, 160.0   # the whole roll's range is ROLL_G - 360 to ROLL_G (the left's sense). Between the two it crosses over, and
# the wrist is wrung while it does (from 115 that wrung clips that stay there: toss, eat_sit), so it is kept narrow and where the clips hardly go (roll_hist.py)
SET.update(even=1.0, even_full=120.0)
def smooth(x, a, b): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
def axes(b, s):
    u = b.head['forearm.' + s] - b.head['upper_arm.' + s]; u /= np.linalg.norm(u); a = b.head['hand.' + s] - b.head['forearm.' + s]; a /= np.linalg.norm(a)
    inn = b.M[b.bi['elbow_crease.' + s]][:3, 2]; e = inn - (inn @ u) * u; e /= np.linalg.norm(e); return u, a, e, np.cross(u, e)
def rotv(ax, deg):
    h = np.radians(np.asarray(deg, float)) / 2; return qmat(np.concatenate([np.cos(h)[..., None], np.sin(h)[..., None] * ax], -1))
def arc(x, y):
    """The shortest turn from direction x to y, each [P, 3]."""
    c = np.cross(x, y); d = (x * y).sum(-1, keepdims=True); q = np.concatenate([1 + d, c], -1); n = np.linalg.norm(q, axis=-1, keepdims=True)
    return qmat(np.where(n < 1e-6, [0, 1, 0, 0], q / np.maximum(n, 1e-9)))
def tw(Ra, Rb, ax):
    """The roll of Rb on Ra about the rest line ax, degrees."""
    t = twist(matq(np.einsum('pji,pjk->pik', Ra, Rb)), ax)[1]; return np.degrees(2 * np.arctan2((t[:, 1:] * ax).sum(1), t[:, 0]))
def arm(b, s, BL, U, F, H, o=SET):
    """The turns (world, from rest) and the rolls for one side: BL, U, F, H the blade's, upper arm's, forearm's and hand's [P, 3, 3]."""
    u, a, e, k = axes(b, s); d = np.einsum('pji,pjk,k->pi', U, F, a); az = np.degrees(np.arctan2(d @ k, d @ e)); bend = np.degrees(np.arccos(np.clip(d @ u, -1, 1)))
    full = o['full']; m = np.abs(az); f = np.where(m <= full, az, np.sign(az) * full * (180 - m) / (180 - full)); phi = o['share'] * f * smooth(bend, o['bend0'], o['bend1'])
    A = U @ rotv(u, phi); S = arc(A @ a, F @ a) @ A; sg = 1 if s == 'L' else -1; rh = tw(F, H, a)
    # all the roll the skin takes from the forearm's line to the hand, as one angle. It has to jump by 360 somewhere
    # (ROLL_G); up to there the parts the rings take cross over to the other end's value, so they don't jump
    T = sg * ((sg * tw(S, F @ rotv(a, rh), a) - ROLL_G) % 360 + ROLL_G - 360); w = sg * T; f = sg * (np.minimum(w, ROLL_A) + (ROLL_G - 360 - ROLL_A) * smooth(w, ROLL_A, ROLL_G))
    # the upper arm takes up of that: up0 of it with the elbow straight, when its roll is free, easing to up1 once bent,
    # when more would turn the crease off the bend. With the elbow straight it also gives back half its own roll on the
    # shoulder, so the elbow sits half way along the whole twist from shoulder to hand; past even_full that fades to
    # nothing at 180, as the arm's roll jumps there. Rolling the elbow carries the forearm's line round by the same
    bs = smooth(bend, o['up_from'], o['up_to']); v = tw(BL, U, u); m = np.abs(v); ef = o['even_full']; hv = np.where(m <= ef, v, np.sign(v) * ef * (180 - m) / (180 - ef))
    up = f * (o['up0'] + (o['up1'] - o['up0']) * bs) - 0.5 * o['even'] * (1 - bs) * hv; A, S = A @ rotv(u, up), S @ rotv(a, up); left = f - up
    FT = F @ rotv(a, rh); Q = lambda x, y, t: qmat(slerp(matq(x), matq(y), t))
    return dict(arm_roll=A, fore_swing=S, elbow_half=Q(A, S, .5), fore_twist=FT, wrist_mid=Q(FT, H, .5), phi=phi, az=az, bend=bend, T=T, rh=rh, v=v, left=left, up=up, a=a, u=u)
