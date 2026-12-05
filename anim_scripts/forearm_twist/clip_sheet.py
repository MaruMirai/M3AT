"""Clip frames, as the body is and as the variants pose them: python3 clip_sheet.py <out.png> <clip:frame> ... (left arm).
With no frames named it picks the well used clips with the most roll on the left forearm."""
from variants import *
b = dump(BLV, 'v2.npz'); A = np.load(FD + '/all_v2.npz'); K = A['K']; kn = list(A['bones']); ki = {n: i for i, n in enumerate(kn)}; ci, fr, cn = A['clip'], A['frame'], [str(x) for x in A['clips']]
args = sys.argv[2:]
if not args:
    r = arm(b, 'L', *(K[:, ki[n], :, :3].astype(float) for n in ('blade.L', 'upper_arm.L', 'forearm.L', 'hand.L'))); tot = np.abs(r['T']); L = []
    for k, n in enumerate(cn):
        m = np.where(ci == k)[0]; L.append((np.median(tot[m]), n, fr[m[np.argsort(tot[m])[len(m) // 2]]], len(m)))
    print([(n, int(t)) for t, n, _, _ in sorted(L, reverse=True)[:60]])
    seen = set()
    for t, n, f, _ in sorted(L, reverse=True):
        fam = n.split('_')[0] + '_' + (n.split('_') + [''])[1][:5]
        if fam not in seen and len(args) < 9: seen.add(fam); args.append('%s:%d' % (n, f))
ids = [np.where((ci == cn.index(a.split(':')[0])) & (fr == int(a.split(':')[1])))[0][0] for a in args]; Kf = K[ids]
cols = [('now', A['X'][ids], b.T)] + [(k, (v := make(b, k)).pose(Kf, kn), v.T) for k in ('1', '1u', '2u')]
F = Kf[:, ki['fore_twist.L'], :, :3].astype(float); mid = np.einsum('pij,j->pi', Kf[:, ki['forearm.L']].astype(float), np.append(.75 * b.head['forearm.L'] + .25 * b.head['hand.L'], 1))
ax = axes(b, 'L')[1]
def frame(i):   # the pictures' axes: x along the posed forearm, y across it towards the viewer in front
    x = F[i] @ ax; y = np.array([0, 1, 0]) - x[1] * x; y /= np.linalg.norm(y); return np.stack([x, y, np.cross(x, y)], 1)
shots(sys.argv[1], [(args[i], [(X[i], T, mid[i], frame(i)) for _, X, T in cols]) for i in range(len(ids))], [c[0] for c in cols], [(0, 1, 0), (0, 0, -1), (0, -1, 0)], 6.0, 165)
