"""The fits with the collar bone poses in: which helpers earn their place, on test (clip frames never fitted to)."""
from push import *
b = Body(); mi = mirror_map(b.V); nt, Rt, rb, Xt = load('train', b); n2, R2, rb2, X2 = load('collar', b); nc, Rc, rbc, Xc = load('test', b); assert rb == rb2
nt, Rt, Xt = nt + n2, np.concatenate([Rt, R2]), np.concatenate([Xt, X2]); v0 = volume(b.V, b.T)
def report(label, W, names, rig):
    p = rig.pose(Rt, rb); assert rig.names == list(names); a = lbs(b.V, W, *p.arrays(names)); p = rig.pose(Rc, rbc); c = lbs(b.V, W, *p.arrays(names))
    show(label, scores(b, c, Xc)); print('   train', {r: round(v[0], 3) for r, v in scores(b, a, Xt, nt).items()}, ' volume against the target, test: mean off by %.2f%%' % np.abs(100 * (volume(c, b.T) - volume(Xc, b.T)) / v0).mean(), ' helpers used', sum(1 for k, x in enumerate(names) if (x not in b.bi or is_helper(x)) and W[:, k].max() > 0.02), flush=True)
dn = [x for x, d in zip(b.bones, b.deform) if d]; report('task 1 weights (nothing fitted)', b.W[:, [b.bi[x] for x in dn]], dn, Rig(b))
for label, key, ex, half in (('weights only, none of the new helpers', 'f2_bare', (), False), ('+ twist helpers', 'f2_twist', (h_twist,), True), ('+ twist and trunk, wrist, ankle halves', 'f2_all', (h_twist, h_spine, h_ends), True),
                             ('+ quarters', 'f2_q', (h_twist, h_spine, h_ends, h_quarters), True)):
    rig = Rig(b, ex, half); W, names = fit(rig, Rt, rb, Xt, mi); report(label, W, names, rig); np.savez(DATA + '/%s.npz' % key, W=W, names=np.array(names))
for label, key, ex, pn in (('+ shoulder push bones only', 'f2_push_sh', (h_twist, h_spine, h_ends), ['push_delt', 'push_pit']), ('+ all push bones', 'f2_push', (h_twist, h_spine, h_ends), None),
                           ('+ all push bones and quarters', 'f2_pushq', (h_twist, h_spine, h_ends, h_quarters), None)):
    W, names, push = fit_push(b, Rt, rb, Xt, mi, ex, 8, names=pn, quiet=True); rig = Rig(b, ex + (push,), True); report(label, W, names, rig)
    np.savez(DATA + '/%s.npz' % key, W=W, names=np.array(names), push=np.array(push.names), **{'th_' + n: push.theta[n] for n in push.names})
