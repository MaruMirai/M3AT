"""The data and the report that run_fit3.py and later runs share (from run_fit2.py), with the sunk distance too."""
from push import *
b = Body(); mi = mirror_map(b.V); nt, Rt, rb, Xt = load('train', b); n2, R2, rb2, X2 = load('collar', b); nc, Rc, rbc, Xc = load('test', b); assert rb == rb2
nt, Rt, Xt = nt + n2, np.concatenate([Rt, R2]), np.concatenate([Xt, X2]); v0 = volume(b.V, b.T)
Nc = vert_normals(Xc, b.T)
def sunk(c):
    """By region: the mean distance along the target's normal, and how far on average it sinks in (minus) or stands out."""
    d = ((c - Xc) * Nc).sum(2); print('   along the normal ' + '  '.join('%s %.3f (%+.3f)' % (r, np.abs(d[:, m]).mean(), d[:, m].mean()) for r, m in regions(b).items()))
def report(label, W, names, rig):
    p = rig.pose(Rt, rb); assert rig.names == list(names); a = lbs(b.V, W, *p.arrays(names)); p = rig.pose(Rc, rbc); c = lbs(b.V, W, *p.arrays(names))
    show(label, scores(b, c, Xc)); sunk(c); print('   train', {r: round(v[0], 3) for r, v in scores(b, a, Xt, nt).items()}, ' volume against the target, test: mean off by %.2f%%' % np.abs(100 * (volume(c, b.T) - volume(Xc, b.T)) / v0).mean(), ' helpers used', sum(1 for k, x in enumerate(names) if (x not in b.bi or is_helper(x)) and W[:, k].max() > 0.02), flush=True)
EX = (h_twist, h_spine, h_ends)
