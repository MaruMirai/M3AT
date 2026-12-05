"""Pops for either version, the last swing and all: how far what the arm hangs from (and the blade) turns against the
chest from frame to frame, over what the clip itself turns the collar bone, beside how far the arm turns. python3 pops.py"""
from blade import *
b = Body(os.path.join(RD, 'v2.npz')); R, ci, fi, names, bones = clips(); same = ci[1:] == ci[:-1]; ix = {n: k for k, n in enumerate(bones)}
def between(q): return angle(qmul(qconj(q[:-1]), q[1:]))
for v in 'AB':
    out = []; d = {s: [] for s in 'LR'}; Q_ = {s: [] for s in 'LR'}; C = {s: [] for s in 'LR'}
    for a in range(0, len(R), 3000):
        Rk = R[a:a + 3000].astype(float); p, inf = pose(b, Rk, bones, v); ch = matq(Rk[:, ix['spine.003']])
        for s in 'LR':
            Q_[s].append(qmul(qconj(ch), p.q['blade.' + s])); C[s].append(qmul(qconj(ch), matq(Rk[:, ix['shoulder.' + s]]))); d[s].append(arm_dir(b, Rk, bones, s))
    for s in 'LR':
        q, c, dd = (np.concatenate(x[s]) for x in (Q_, C, d)); t = np.degrees(np.arccos(np.clip((dd[1:] * dd[:-1]).sum(1), -1, 1)))
        j = np.maximum(between(q) - between(c), 0) * same; bad = np.where((j > 3) & (j > 1.1 * t))[0]
        print(v, s, 'steps over 3 degrees and over 1.1 of the arm\'s turn: %d' % len(bad), ['%s@%d blade %.0f arm %.0f' % (names[ci[k]], fi[k], j[k], t[k]) for k in bad[np.argsort(-(j - t)[bad])][:8]])
