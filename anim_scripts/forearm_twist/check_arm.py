"""The built file against the numpy variant (posed in Blender on the test poses and clip frames, the left arm), and the
whole body's mirror: python3 check_arm.py <built.blend> [kind]"""
from variants import *
f = sys.argv[1]; b0 = dump(BLV, 'v2.npz'); v = make(b0, (sys.argv[2:] or ['1u'])[0]); b = dump(f, 'built.npz')
names, Rp, bones = poses(b0); RC, cb, ci, fr, cn = clips(); assert list(cb) == list(bones); pick = np.arange(0, len(RC), 23); R = np.concatenate([Rp, RC[pick]]); lab = names + ['%s:%d' % (cn[ci[i]], fr[i]) for i in pick]
X0, K0, kn0 = pose_all.run(BLV, R, bones); X1, K1, kn1 = pose_all.run(f, R, bones); Y = v.pose(K0, kn0)
n = len(b0.V); new = v.rings[0] + v.urings[0]; m = len(v.V) - n; order = list(range(n)) + list(range(n, n + m)); left = b0.V[:, 0] > 2.0
print('rest: the new vertices match', np.abs(b.V[n:n + m] - v.V[n:]).max(), '; triangles', len(b.T), '; most bones a vertex', (b.W > 1e-4).sum(1).max())
e = np.linalg.norm(X1[:, :n + m] - Y, axis=2); e[:, :n][:, ~left] = 0; w = e.max(1); print('Blender against numpy, the left arm: worst %.5f, over 0.001 in %d of %d poses' % (w.max(), (w > 1e-3).sum(), len(w)))
for i in np.argsort(-w)[:8]: print('   ', lab[i], round(float(w[i]), 4), 'vertex', int(e[i].argmax()))
# what isn't the arms must not have moved
keep = np.ones(n, bool); P = np.load(os.path.join(FD, 'arm.npz'))['P']
for p in np.concatenate([P, P * [-1, 1, 1]]): keep &= np.linalg.norm(b0.V - p, axis=1) > 1e-5
print('the %d untouched vertices: worst move %.6f' % (keep.sum(), np.abs(X1[:, :n][:, keep] - X0[:, keep]).max()))
# mirror: each pose and its mirror image
M = np.diag([-1.0, 1, 1]); fl = lambda s: s.replace('.L', '.#').replace('.R', '.L').replace('.#', '.R')
pm = [list(bones).index(fl(s)) for s in bones]; Rm = np.einsum('ij,pbjk,kl->pbil', M, R[:, pm], M); X2, _, _ = pose_all.run(f, Rm, bones)
mir = np.array([np.linalg.norm(b.V - p * [-1, 1, 1], axis=1).argmin() for p in b.V]); print('rest mirror', np.linalg.norm(b.V[mir] * [-1, 1, 1] - b.V, axis=1).max())
e = np.linalg.norm(X2[:, mir] * [-1, 1, 1] - X1, axis=2).max(1); print('posed mirror: worst %.5f, over 0.001 in %d poses' % (e.max(), (e > 1e-3).sum()), [(lab[i], round(float(e[i]), 3)) for i in np.argsort(-e)[:6]])
for k in b.keys:
    d = b.keys[k]; e = np.linalg.norm(d[mir] * [-1, 1, 1] - d, axis=1).max()
    if e > 0.005: print('   key', k, 'mirror', round(float(e), 3), 'new vertices', round(float(np.linalg.norm(d[mir] * [-1, 1, 1] - d, axis=1)[n:].max()), 4))
