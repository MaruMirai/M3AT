"""Renders of clip frames on a v2 file's weights (posed by the bones saved in all_thumb.npz, from `thumb_weights.py
prep`, so the rig must match): the whole figure from the front, then each hand close. And the thumb opened: an extra
turn of thumb.X away from the curled fingers, about its own head, so a grip's C has a way through.
  python3 clip_renders.py body <dump name> <out.png> [clip:frame ...]
  python3 clip_renders.py open <dump name> <out.png> <degrees,...> [clip:frame ...]"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../forearm_twist'))
from common import *
A = np.load(os.path.join(FD, 'all_thumb.npz')); K, kn = A['K'].astype(float), list(A['bones']); ki = {n: i for i, n in enumerate(kn)}; ci, fr, cn = A['clip'], A['frame'], [str(x) for x in A['clips']]
def pick(want):
    ids, names = [], []
    for w in want:
        c, f = w.split(':')
        if c not in cn: print('no clip', c); continue
        k = np.where(ci == cn.index(c))[0]; k = k[np.abs(fr[k] - int(f)).argmin()]; ids.append(k); names.append('%s:%d' % (c, fr[k]))
    return ids, names
def skin(b, Ks):
    W = np.nan_to_num(b.W); return np.einsum('vb,pbij,vj->pvi', W, Ks[:, [ki[n] for n in b.bones]], np.c_[b.V, np.ones(len(b.V))], optimize=True)
def rot(axis, deg):
    a = axis / np.linalg.norm(axis); t = np.radians(deg); C = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]]); return np.eye(3) + np.sin(t) * C + (1 - np.cos(t)) * C @ C
def opened(b, Ks, deg):
    """The thumb's fold across the palm (walk.py close_hand: about the hand's own line, FIST's 40 at its root) undone by
    deg, about thumb.X's head."""
    Ks = Ks.copy()
    for s_, sx in (('L', 1), ('R', -1)):
        h = b.head['thumb.' + s_]; d0 = b.tail['hand.' + s_] - b.head['hand.' + s_]; Rr = rot(d0 * sx, -deg); M = np.eye(4); M[:3, :3] = Rr; M[:3, 3] = h - Rr @ h
        for n in kn:
            if n.startswith('thumb.' + s_): Ks[:, ki[n]] = Ks[:, ki[n]] @ M
    return Ks
if __name__ == '__main__':
    mode, dn, out = sys.argv[1:4]; b = Body(os.path.join(FD, dn)); rest = sys.argv[5:] if mode == 'open' else sys.argv[4:]
    want = rest or ['drafted_rifle:12', 'aim_pistol:3', 'melee_slash_1h:5', 'work_axe:25', 'shield:31', 'melee_fist_L:6', 'work_research:60', 'carry_item:11', 'eat_stand:10', 'walk:3']
    ids, names = pick(want); Ks = K[ids]; F = b.V[:, 0] * 0 == 0
    hl, hr = b.V[:, 0] > 6.6, b.V[:, 0] < -6.6; TL, TR = b.T[hl[b.T].all(1)], b.T[hr[b.T].all(1)]
    cen = lambda s: np.einsum('pij,j->pi', Ks[:, ki['hand.' + s]], np.append((b.head['hand.%s.001' % s] * 2 + b.head['hand.' + s]) / 3, 1))
    if mode == 'body':
        X = skin(b, Ks); mid = X.mean(1)
        rows = [(n, [(X[i], b.T, mid[i], None), (X[i], TL, cen('L')[i], None), (X[i], TR, cen('R')[i], None)]) for i, n in enumerate(names)]
        # the whole figure at its own scale: shots() takes one scale, so the body and the hands go in two sheets side by side
        shots(out.replace('.png', '_body.png'), [(n, [c[0]]) for n, c in rows], ['figure'], [(0, 1, 0), (-1, 1, 0)], 24, 300)
        shots(out.replace('.png', '_hands.png'), [(n, c[1:]) for n, c in rows], ['left hand', 'right hand'], [(0, -1, 0), (1, 0, 0), (-1, 0, 0), (0, 0, -1)], 2.4, 200)
    else:
        degs = [float(x) for x in sys.argv[4].split(',')]; X = {d: skin(b, opened(b, Ks, d) if d else Ks) for d in degs}
        # the hand held still (every bone relative to it), seen down the knuckles' hinge (the handle's way through the
        # fist), from the fingertips' end, and from the thumb's side
        rows = []
        for i, n in enumerate(names):
            for s_, T in (('L', TL), ('R', TR)):
                H = np.r_[Ks[i, ki['hand.' + s_]], [[0, 0, 0, 1]]]; Hi = np.linalg.inv(H)
                ax = b.head['hand.%s.001' % s_] - b.head['hand.' + s_]; ax /= np.linalg.norm(ax); c0 = (b.head['hand.%s.001' % s_] * 2 + b.head['hand.' + s_]) / 3
                hinge = np.cross(ax, [0, 0, 1.0]); hinge /= np.linalg.norm(hinge); up = np.cross(hinge, ax)
                cells = []
                for d in degs:
                    Kd = opened(b, Ks[i:i + 1], d) if d else Ks[i:i + 1]; Kd = np.einsum('ij,pbjk->pbik', Hi[:3], np.concatenate([Kd, np.tile([0, 0, 0, 1.0], Kd.shape[:2] + (1, 1))], 2))
                    cells.append((skin(b, Kd)[0], T, c0, np.stack([hinge, ax, up], 1)))
                rows.append(('%s %s' % (n, s_), cells))
        shots(out, rows, ['thumb fold undone by %g' % d for d in degs], [(1, 0, 0), (-1, 0, 0), (0, -1, 0)], 2.4, 200)
