"""The forward turn on every clip frame: now (Q) against SOONER, both with the clip's own turns taken off (as the game
would). How far the hands move, how far two hands slip against each other, which clips change most.
  python3 fwd_clips.py"""
from blade import *
import re
b = Body(os.path.join(RD, 'v2.npz')); R, ci, fi, names, bones = clips(); CH = 3000; C = 0.0422
H = {k: [] for k in ('now', 'sooner')}; F = {k: [] for k in H}
for a in range(0, len(R), CH):
    Rk = R[a:a + CH].astype(float); p0 = Pose(b, Rk, bones)
    for k, q in (('now', Q), ('sooner', SOONER)):
        p, inf = pose(b, Rk, bones, 'B', q=q); H[k].append(np.stack([p.x['hand.' + s] - p0.x['hand.' + s] for s in 'LR'], 1))
        F[k].append(np.stack([inf[s]['cf'] + inf[s]['bf'] for s in 'LR'], 1))
S = {}
for k in H:
    o = np.concatenate(H[k]); f = np.concatenate(F[k]); h = np.linalg.norm(o, axis=2).max(1); sl = np.linalg.norm(o[:, 0] - o[:, 1], axis=1); S[k] = (h, sl, f.max(1))
    print('%-6s forward turn over 5 in %d frames (%d clips), most %.1f; hands move over 0.25 in %d clips, over 1 in %d, most %.2f (%s); slip most %.2f (%s)' % (
        k, (f.max(1) > 5).sum(), len(set(ci[f.max(1) > 5])), f.max(), len(set(ci[h > .25])), len(set(ci[h > 1])), h.max(), names[ci[h.argmax()]], sl.max(), names[ci[sl.argmax()]]))
for pat in (r'^(idle|walk|run\d*)$', r'^(aim|fire)_rifle$', r'^(aim|fire)_', r'^work_axe', r'^melee_', r'^work_', r'^eat', r'^carr', r'^dress'):
    m = np.isin(ci, [i for i, n in enumerate(names) if re.search(pat, n)])
    if m.any(): print('%-24s fwd turn most now %5.1f sooner %5.1f | hand move now %.2f sooner %.2f | slip now %.2f sooner %.2f' % ((pat,) + tuple(S[k][2][m].max() for k in S) + tuple(S[k][0][m].max() for k in S) + tuple(S[k][1][m].max() for k in S)))
d = {}
for k in range(len(R)): pass
gain = S['sooner'][2] - S['now'][2]; per = {}
for i in np.argsort(-gain):
    c = names[ci[i]]
    if c not in per: per[c] = (round(float(S['now'][2][i]), 1), round(float(S['sooner'][2][i]), 1), round(float(S['sooner'][0][i]), 2))
    if len(per) >= 25: break
print('clips gaining most forward turn (now, sooner, hand move sooner):', per)
