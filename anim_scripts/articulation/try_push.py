from push import *
b = Body(); mi = mirror_map(b.V); nt, Rt, rb, Xt = load('train', b); nc, Rc, rbc, Xc = load('test', b)
Cc = buried_mask(b, Xc); print('targets buried: train %.1f%%, test %.1f%%' % (100 * (buried_mask(b, Xt) < 1).mean(), 100 * (Cc < 1).mean()))
ex = (h_twist, h_spine, h_ends)
for label, names, sm in (('no push bones', [], 0.0), ('push bones', None, 0.0), ('push bones, smoothed weights .1', None, 0.1), ('no push, smoothed .1', [], 0.1)):
    if names == []:
        class None_(Push):
            def __init__(s, n=None): s.names = []; s.theta = {}
    W, bn, push = (fit_push(b, Rt, rb, Xt, mi, ex, 6, smooth=sm) if names is None else (None, None, None))
    if W is None:
        # the same fit without push bones: one tiny unused push bone, so the code path and filter are the same
        W, bn, push = fit_push(b, Rt, rb, Xt, mi, ex, 3, names=['push_back'], smooth=sm, quiet=True)
        label += ' (but one, push_back)'
    rig = Rig(b, ex + (push,), True); p = rig.pose(Rt, rb); a = lbs(b.V, W, *p.arrays(bn)); p = rig.pose(Rc, rbc); c = lbs(b.V, W, *p.arrays(bn))
    show(label + ', train', scores(b, a, Xt, nt)); show('   TEST', scores(b, c, Xc))
    v0 = volume(b.V, b.T); print('   volume error to the target, battery hips:', np.round([100 * (volume(a[i], b.T) - volume(Xt[i], b.T)) / v0 for i in region_poses(nt[:35], 'hip')], 1), 'test mean |error| %.2f%%' % np.abs(100 * (volume(c, b.T) - volume(Xc, b.T)) / v0).mean())
    np.savez(DATA + '/try_%s.npz' % label.split(',')[0].replace(' ', '_') + ('_s' if sm else ''), W=W, names=np.array(bn), **{'th_' + n: push.theta[n] for n in push.names})
