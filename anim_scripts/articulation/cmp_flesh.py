from sheet import *
b = Body(); n, R, rb = battery(b); p = Pose(b, R, rb); dn = [x for x, d in zip(b.bones, b.deform) if d]; W = b.W[:, [b.bi[x] for x in dn]]
q, t = p.arrays(dn); L = lbs(b.V, W, q, t); X = np.load(DATA + '/flesh_0.3.npz')['X']; m = Meter(b.V, b.T)
note = lambda k, i: 'volume %+.2f%%' % m.vol((L, X)[k][i]) + ('' if k == 0 else ', mean distance %.3f' % np.linalg.norm(X[i] - L[i], axis=1).mean())
for part, want in (('arm', ('arm',)), ('hip', ('hip', 'both')), ('trunk', ('trunk', 'waist', 'neck', 'ankle')), ('wrist', ('wrist',))):
    rows = [(x, kind_of(x), i) for i, x in enumerate(n) if kind_of(x) in want and x != 'rest']
    sheet('2_flesh_target_%s.png' % part, rows, [('linear (now)', L, b.T), ('flesh simulation (the target)', X, b.T)], centre_of(p), note, 250)
