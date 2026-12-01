"""The lift as the C# would do it (SkinnedFigure.Chain, on the local turns, just before its Place), written here in the
game's model space (x mirrored, y up, the figure facing +z, as anim.txt) and compared with lift.py on every clip frame.
Only the shoulder's and upper arm's own turns on their parents and rest heads are used: no bone has to be placed first.
Checks the maths, not C#: nothing was compiled or timed."""
from lift import *
sys.path.insert(0, os.path.join(ROOT, 'anim_scripts/night_weights'))
from animread import G
def aa(deg, axis):   # Quaternion.AngleAxis, as a matrix
    return rot(np.asarray(axis, float), deg)
def lift_local(qs, qa, head, side, p=P):
    """qs, qa [P,3,3]: the shoulder's turn on the chest and the upper arm's on the shoulder; head: rest heads, game space."""
    o = -1.0 if side == 'L' else 1.0   # outwards is -x on the figure's left
    arm = unit(head['forearm.' + side] - head['upper_arm.' + side]); collar = unit(head['upper_arm.' + side] - head['shoulder.' + side])
    d = np.einsum('pij,pjk,k->pi', qs, qa, arm); c = np.einsum('pij,j->pi', qs, collar); deg = np.degrees
    e, a, k = deg(np.arccos(np.clip(-d[:, 1], -1, 1))), deg(np.arcsin(np.clip(-o * d[:, 0], -1, 1))), deg(np.arcsin(np.clip(-d[:, 2], -1, 1)))
    up = np.minimum(p['UP_GAIN'] * ramp(e - p['UP_FROM'], p['UP_SOFT']), p['UP_MOST']); t = np.clip((20 - k) / 40, 0, 1)
    fwd = np.minimum(p['FWD_GAIN'] * ramp(a - p['FWD_FROM'], p['FWD_SOFT']), p['FWD_MOST']) * t * t * (3 - 2 * t) - np.minimum(p['BACK_GAIN'] * ramp(k - p['BACK_FROM'], p['BACK_SOFT']), p['BACK_MOST'])
    ownup = deg(np.arcsin(np.clip(c[:, 1], -1, 1)) - np.arcsin(collar[1])); ownf = deg(np.arctan2(c[:, 2], o * c[:, 0]) - np.arctan2(collar[2], o * collar[0]))
    up = np.maximum(0, up - np.maximum(ownup, 0)); fwd = np.where(fwd >= 0, np.maximum(0, fwd - np.maximum(ownf, 0)), np.minimum(0, fwd - np.minimum(ownf, 0)))
    flat = unit(collar * [1, 0, 1]); T = aa(fwd, [0, -o, 0]) @ aa(up, np.cross(flat, [0, 1.0, 0]))
    qs2 = T @ qs; return qs2, np.transpose(qs2, (0, 2, 1)) @ qs @ qa
b = body(); R, ci, fi, names, bones = clips(); R = R.astype(float); ix = {n: k for k, n in enumerate(bones)}
Rl, _ = lift(b, R, bones); g = lambda M: G @ M @ G.T; tr = lambda M: np.transpose(M, (0, 2, 1)); head = {n: G @ h for n, h in b.head.items()}
for s in 'LR':
    ch, sh, ua = (g(R[:, ix[n]]) for n in ('spine.003', 'shoulder.' + s, 'upper_arm.' + s))
    qs, qa = lift_local(tr(ch) @ sh, tr(sh) @ ua, head, s)
    ang = lambda A, B: np.degrees(np.linalg.norm(A - B, axis=(1, 2)) / np.sqrt(2))
    moved = ang(g(Rl[:, ix['shoulder.' + s]]), sh)
    print('%s, %d frames (the lift turns the collar bone up to %.1f): the local form against lift.py, collar bone off by at most %.3f degrees (mean where lifted %.3f); upper arm turned in the world by %.5f'
          % (s, len(R), moved.max(), ang(ch @ qs, g(Rl[:, ix['shoulder.' + s]])).max(), ang(ch @ qs, g(Rl[:, ix['shoulder.' + s]]))[moved > 0.5].mean(), ang(ch @ qs @ qa, ua).max()))
