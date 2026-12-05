"""Fat, Hulk, Female and the basic body: 70% shoulder | the first fitted ring | the driven bones (built files' dumps,
joints moved with the shape as in the game, the push at the basic body's size).  python shapes_hold.py"""
from hold2 import *
Q4 = ['front', 'up', 'back', 'under']; b0 = body(); arm0, fr0, up0 = frame(b0)
SH.VIEW['sh'] = ('upper_arm.L', 7.0, [(-0.35, 1, -0.15), (-0.5, -1, -0.25)])
def run(f, shape, held):
    b = body(f); b = b if shape == 'basic' else shaped(b, shape); n, R, rb = more_poses(b0); p = Pose(b, R, rb); dn = [x for x, d in zip(b.bones, b.deform) if d and not x.startswith('arm_ring')]
    W = b.W[:, [b.bi[x] for x in dn]]
    if held:
        h = Helpers(b, p); t = .3 + .3 * ramp(h.ang, 40, 100); q = h.swing(t, .5); k = 1 / np.maximum(np.cos(np.radians(h.ang * (1 - t))), .05) - 1
        a = np.radians(h.rolled(.5)) / 2; sd = np.einsum('pji,pj->pi', qmat(np.concatenate([np.cos(a)[:, None], np.sin(a)[:, None] * h.arm], 1)), h.side)
        for m, o in zip(Q4, (fr0 * RAD, up0 * RAD, -fr0 * RAD, -up0 * RAD)):
            s = sd @ o; h.add('arm_ring_%s.L' % m, q, push=sd * (s * np.where(s > 0, np.minimum(k, .8), np.minimum(k, .2)))[:, None])
        for m in Q4: dn.append('arm_ring_%s.L' % m); W = np.concatenate([W, b.W[:, [b.bi[dn[-1]]]]], 1)
    r = np.maximum(W.sum(1, keepdims=True), 1e-9)                 # the right ring's own bones aren't posed (its arm is at rest)
    still = W.sum(1) < .5; W = W / r; q, t_ = p.arrays(dn); X = lbs(b.V, W, q, t_); X[:, still] = b.V[still]
    return X, b, p, n
for shape in ('basic', 'Fat', 'Hulk', 'Female'):
    v = []
    for lab, f, held in (('70% shoulder', 'v2_after_70shoulder.npz', 0), ('fitted (1st)', 'v2_after.npz', 0), ('driven bones', 'v2_after_hold.npz', 1)):
        X, b, p, n = run(f, shape, held); v.append((shape + ', ' + lab, X, b.T)); m = SH.Meter(b.V, b.T)
        print('%-7s %-13s ' % (shape, lab) + '  '.join('%s vol %+.2f bur %.1f' % (x, m.vol(X[n.index(x)]), m.buried(X[n.index(x)], b.head[AX])) for x in ('down', 'forward 90', 'forward 120', 'across')), flush=True)
    SH.sheet(os.path.join(PREV, 'held_%s.png' % shape), [(x, 'sh', n.index(x)) for x in ('down', 'forward 60', 'forward 90', 'forward 120', 'across', 'side 140')], v, SH.centre_of(p), None, 190)
