"""Every clip frame: the old lift against versions A and B. How far the hands move, how much the two hands slip against
each other (each hand's own move, taken apart), which clips change, and pops (steps bigger than the arm's own turn)."""
from blade import *
import re, json
b = Body(os.path.join(RD, 'v2.npz')); R, ci, fi, names, bones = clips(); CH = 3000; C = 0.0422
out = {k: [] for k in ('old', 'A', 'B')}; ang = []; e_, gh, d_ = [], [], []
for a in range(0, len(R), CH):
    Rk = R[a:a + CH].astype(float); p0 = Pose(b, Rk, bones); po = Pose(b, lift(b, Rk, bones)[0], bones); pA, iA = pose(b, Rk, bones, 'A'); pB, iB = pose(b, Rk, bones, 'B')
    for k, p in (('old', po), ('A', pA), ('B', pB)): out[k].append(np.stack([p.x['hand.' + s] - p0.x['hand.' + s] for s in 'LR'], 1))
    ang.append(np.stack([np.stack([iA[s][n] for n in ('cu', 'cf', 'bu', 'bf')], 1) for s in 'LR'], 1))
    e_.append(np.stack([iA[s]['e'] for s in 'LR'], 1)); gh.append(np.stack([iA[s]['gh'] for s in 'LR'], 1)); d_.append(np.stack([arm_dir(b, Rk, bones, s) for s in 'LR'], 1))
ang, e, gh, d = (np.concatenate(x) for x in (ang, e_, gh, d_)); same = ci[1:] == ci[:-1]
print('frames', len(R), 'arm joint: most %.0f; frames with an arm over 120: before %d, with the turns and BASE %d' % (gh.max(), (e.max(1) > 120).sum(), (gh.max(1) > 120).sum()))
S = {}
for k, o in out.items():
    o = np.concatenate(o); h = np.linalg.norm(o, axis=2).max(1); sl = np.linalg.norm(o[:, 0] - o[:, 1], axis=1); S[k] = (h, sl)
    print('%-4s hand moves: frames over 0.001: %d; over 0.25 in %d clips, 0.5 in %d, 1 in %d; most %.2f (%.3f cells, %s); hands apart by: most %.2f (%s)' % (
        k, (h > 1e-3).sum(), len(set(ci[h > .25])), len(set(ci[h > .5])), len(set(ci[h > 1])), h.max(), h.max() * C, names[ci[h.argmax()]], sl.max(), names[ci[sl.argmax()]]))
for pat in (r'^(idle|walk|run\d*)$', r'^(aim|fire)_rifle$', r'^(aim|fire)_', r'^work_axe', r'^melee_down_(butt|jab)', r'^dress', r'^duck', r'^eat', r'^work_(harp|drum|piano)', r'^carr'):
    m = np.isin(ci, [i for i, n in enumerate(names) if re.search(pat, n)])
    if m.any(): print('%-26s most move old %.2f A %.2f B %.2f | most slip old %.2f A %.2f B %.2f | turn up A %.1f' % ((pat,) + tuple(S[k][0][m].max() for k in S) + tuple(S[k][1][m].max() for k in S) + ((ang[m][..., 0] + ang[m][..., 2]).max(),)))
for si, s in enumerate('LR'):
    t = np.degrees(np.arccos(np.clip((d[1:, si] * d[:-1, si]).sum(1), -1, 1))); j = np.linalg.norm(np.diff(ang[:, si], axis=0), axis=1) * same
    bad = (j > 3) & (j > t); print('pops', s, int(bad.sum()), sorted({names[ci[k]] for k in np.where(bad)[0]}), 'biggest step %.1f as the arm turns %.1f (%s)' % (j.max(), t[j.argmax()], names[ci[j.argmax()]]))
