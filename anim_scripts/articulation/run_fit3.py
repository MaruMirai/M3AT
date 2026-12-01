"""How much more the surface's own distance (along its normal) should count than a slide along it."""
from run_fit2_data import *
for nk in (1.0, 2.0, 4.0):
    W, names, push = fit_push(b, Rt, rb, Xt, mi, EX, 7, quiet=True, nk=nk); rig = Rig(b, EX + (push,), True); report('normals count %g' % nk, W, names, rig)
    np.savez(DATA + '/f3_nk%g.npz' % nk, W=W, names=np.array(names), push=np.array(push.names), **{'th_' + n: push.theta[n] for n in push.names})
dn = [x for x, d in zip(b.bones, b.deform) if d]; report('task 1 weights', b.W[:, [b.bi[x] for x in dn]], dn, Rig(b))
