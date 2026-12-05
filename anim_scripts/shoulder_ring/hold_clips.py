"""The chosen design on the clips' own frames (left arm), none used to choose it: how far the arm swings against the
shoulder bone, the least widths, and the ring's biggest jump between neighbouring frames.  python hold_clips.py"""
from hold2 import *
b = body(); d = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz')); R, ci, fi, names, bones = d['R'], d['clip'], d['frame'], list(d['names']), list(d['bones'])
I = np.repeat(np.eye(3)[None], len(bones), 0)[None]
L = Lab(b, (['x'] * len(R), R.astype(float), bones)); p, h = L.pose(None)
print('%d frames, swing degrees: median %.0f, 95%% %.0f, 99%% %.0f, most %.0f; over 150: %d, over 170: %d' % (len(R), *np.percentile(h.ang, [50, 95, 99, 100]), (h.ang > 150).sum(), (h.ang > 170).sum()))
for n in sorted({names[c] for c in ci[h.ang > 150]}): print('   over 150:', n, int(((h.ang > 150) & (ci == names.index(n))).sum()))
F = dict(t1=.6, roll=.5); V, T, W, ex, r, mk = design(L, **F)
p2, h2 = L.pose(mk); bq, bt = p2.arrays(['r%d' % k for k in range(4)])   # only the ring: the whole body in every frame runs out of memory
X = lbs(V[r], np.stack([ex['r%d' % k][r] for k in range(4)], 1), bq, bt); q = qmat(p2.q[SH_]); Y = np.einsum('pvi,pij->pvj', X - p2.x[SH_][:, None], q)
same = (ci[1:] == ci[:-1]) & (fi[1:] == fi[:-1] + 1); J = np.linalg.norm(Y[1:] - Y[:-1], axis=2).max(1) * same
arm = np.linalg.norm(np.einsum('pji,pjk,k->pi', q, qmat(p2.q[AX]), h.arm)[1:] - np.einsum('pji,pjk,k->pi', q, qmat(p2.q[AX]), h.arm)[:-1], axis=1) * 57.3
print('roll degrees: 95%% %.0f, 99%% %.0f; over 90 in %.1f%% of frames' % (*np.percentile(np.abs(h.roll), [95, 99]), 100 * (np.abs(h.roll) > 90).mean()))
print('jumps over 0.8 with the arm turning under 15 degrees:', int(((J > .8) & (arm < 15)).sum()), '; most the ring moved with the arm turning under 5:', round(float(J[arm < 5].max()), 2))
print('ring jumps between neighbouring frames, biggest:'); [print('   %s@%d: %.2f (arm turned %.0f, swing %.0f, roll %.0f to %.0f)' % (names[ci[i]], fi[i], J[i], arm[i], h.ang[i], h.roll[i], h.roll[i + 1])) for i in np.argsort(-J)[:6]]
rng = np.random.default_rng(3); bent = np.where((h.ang > 60) & (h.ang < 150))[0]; pick = np.sort(rng.choice(bent, min(250, len(bent)), replace=False))
L2 = Lab(b, (['rest'] + ['%s@%d' % (names[ci[i]], fi[i]) for i in pick], np.concatenate([I, R[pick]]).astype(float), bones)); vs = variants(L2)
for lab, v in (('old fan', vs['old fan']), ('70% shoulder', vs['70% shoulder']), ('fitted (1st)', vs['fitted (1st)']), ('F', design(L2, **F))):
    V, T, W, ex, r, mk = v; p, h3 = L2.pose(mk); w = L2.widths(L2.skin(V, W, ex, p), T, r, p); f = 100 * np.nanmin(w / w[0], 1)[1:]
    print('%-14s %d frames bent 60-150: least width median %.0f%%, worst tenth under %.0f%%, worst %.0f%% (%s)' % (lab, len(f), np.median(f), np.percentile(f, 10), f.min(), L2.names[1 + int(f.argmin())]), flush=True)
