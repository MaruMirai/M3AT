"""Scored once: the chosen weights (choose.py's) on final2, frames of clips neither test nor final has."""
from run_fit2_data import *
nf, Rf, rbf, Xf = load('final2', b); clip = lambda n: n.split(':')[-1].split('@')[0].split('~')[0]
used = {clip(x) for x in nc} | {clip(x) for x in load('final', b)[0]}; k = [i for i, x in enumerate(nf) if clip(x) not in used]; Rf, Xf = Rf[k], Xf[k]
print('final2:', len(nf), 'frames, kept', len(k), [str(nf[i]) for i in k]); v0 = volume(b.V, b.T); N = vert_normals(Xf, b.T)
def rep(label, X):
    show(label, scores(b, X, Xf)); print('    volume off by %.2f%%;  along the normal ' % np.abs(100 * (volume(X, b.T) - volume(Xf, b.T)) / v0).mean() + '  '.join('%s %.3f' % (r, np.abs(((X - Xf) * N).sum(2))[:, m].mean()) for r, m in regions(b).items()))
dn = [x for x, d in zip(b.bones, b.deform) if d]; W = b.W[:, [b.bi[x] for x in dn]]; q, t = Pose(b, Rf, rbf).arrays(dn)
rep('task 1 weights, linear', lbs(b.V, W, q, t)); rep('task 1 weights, dual quaternion', dqs(b.V, W, q, t))
f = np.load(DATA + '/chosen.npz'); push = Push(list(f['push']))
for n in push.names: push.theta[n] = f['th_' + n]
rig = Rig(b, EX + (push,), True); q, t = rig.pose(Rf, rbf).arrays(rig.names); rep('chosen: fitted, helper and push bones', lbs(b.V, f['W'], q, t)); rep('the same by dual quaternion', dqs(b.V, f['W'], q, t))
