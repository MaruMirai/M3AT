"""Compares rigs, each with weights fitted to the same flesh targets (train), on clip frames never fitted to (test).
Each number: mean / 95th percentile distance from the flesh target, cells, over the region's vertices (locked elbow and
knee rings left out). Writes the fitted weights to Models/unused/articulation_data/fit_<name>.npz."""
import sys
from fit import *
b = Body(); mi = mirror_map(b.V); nt, Rt, rb, Xt = load('train', b); nc, Rc, rbc, Xc = load('test', b)
assert nt[:35] == battery(b)[0]
RIGS = [('weights only, no hip/shoulder halves', 'bare', (), False), ('+ hip and shoulder halves', 'halves', (), True),
        ('+ twist helpers', 'twist', (h_twist,), True), ('+ trunk and neck halves', 'spine', (h_twist, h_spine), True),
        ('+ wrist and ankle halves', 'all', (h_twist, h_spine, h_ends), True)]
def go(method, W, q, t):
    if method == 'lbs': return lbs(b.V, W, q, t)
    if method == 'dqs': return dqs(b.V, W, q, t)
    return cor(b.V, W, q, t, cor_centres(b.V, b.T, W))
res = {}
print('== not refitted (task 1 weights)')
for meth, lab in (('lbs', 'linear'), ('dqs', 'dual quaternion'), ('cor', 'centres of rotation')):
    dn = [x for x, d in zip(b.bones, b.deform) if d]; W = b.W[:, [b.bi[x] for x in dn]]
    a = go(meth, W, *Pose(b, Rt, rb).arrays(dn)); c = go(meth, W, *Pose(b, Rc, rbc).arrays(dn))
    show(lab + ', train', scores(b, a, Xt, nt)); show(lab + ', TEST', scores(b, c, Xc))
print('== weights fitted')
for label, key, extra, half in RIGS:
    rig = Rig(b, extra, half); W, names = fit(rig, Rt, rb, Xt, mi)
    p = rig.pose(Rt, rb); a = lbs(b.V, W, *p.arrays(names)); p = rig.pose(Rc, rbc); q, t = p.arrays(names)
    show(label + ', train', scores(b, a, Xt, nt)); show('   TEST', scores(b, lbs(b.V, W, q, t), Xc))
    if key in ('bare', 'all'):
        show('   TEST, same weights by dq', scores(b, go('dqs', W, q, t), Xc)); show('   TEST, same weights by centres', scores(b, go('cor', W, q, t), Xc))
    print('   most bones a vertex', (W > 0).sum(1).max())
    np.savez(os.path.join(DATA, 'fit_%s.npz' % key), W=W, names=np.array(names))
