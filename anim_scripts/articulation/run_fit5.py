"""The chosen fit again with the cross-legged poses in the training, with and without the hips' push bones. Compared on
test (seen before; the choice between these two is made on it) and by its worst 5%.  -> f5_all.npz, f5_nohip.npz"""
import run_fit2_data as d
from run_fit2_data import *
ns, Rs_, rbs, Xs = load('sit', b); assert rbs == rb
d.nt = nt + ns; d.Rt = np.concatenate([Rt, Rs_]); d.Xt = np.concatenate([Xt, Xs]); low = (b.V[:, 2] < 15.9) & (np.abs(b.V[:, 0]) < 4.0)
def rep(label, f_):
    W, names, push = f_; rig = Rig(b, EX + (push,), True); p = rig.pose(Rc, rbc); c = lbs(b.V, W, *p.arrays(names)); show(label, scores(b, c, Xc))
    k = [i for i, x in enumerate(nc) if x.split('@')[0] in ('work_play', 'work_visit', 'work_meditate', 'work_research_floor')]; m = regions(b)['hip']
    e = np.linalg.norm(c[k][:, m] - Xc[k][:, m], axis=2); print('   cross-legged hips %.3f, worst 5%% %.3f, worst %.2f; volume off by %.2f%%' % (e.mean(), np.percentile(e, 95), e.max(), np.abs(100 * (volume(c, b.T) - volume(Xc, b.T)) / volume(b.V, b.T)).mean()), flush=True)
f = np.load(DATA + '/f4.npz'); pu = Push(list(f['push']))
for k in pu.names: pu.theta[k] = f['th_' + k]
rep('before (f4)', (f['W'], list(f['names']), pu))
for key, pn in (('f5_all', None), ('f5_nohip', ['push_delt', 'push_pit', 'push_belly', 'push_back'])):
    r = fit_push(b, d.Rt, rb, d.Xt, mi, EX, 8, quiet=True, names=pn, nk=np.where(low, 2.0, 1.0)); rep(key, r); W, names, push = r
    np.savez(DATA + '/%s.npz' % key, W=W, names=np.array(names), push=np.array(push.names), **{'th_' + n: push.theta[n] for n in push.names})
