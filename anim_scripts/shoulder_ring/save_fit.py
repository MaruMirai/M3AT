"""The chosen layout (full ring, armpit 0.4) and its weights, for build_ring.py.  python save_fit.py"""
from ring import *
b = body(); s = Score(b); bones = ['upper_arm.L', 'shoulder.L', 'spine.003', 'spine.002']
dist = [.5, .4, .45, .55, .7, .75, .7, .55]
V, T, W, ring = lay(b, dist); W = s.fit(V, T, W, ring, bones)
np.savez(os.path.join(SD, 'ring.npz'), P=V[ring], W=W[np.ix_(ring, [b.bi[n] for n in bones])], bones=bones, dist=dist, nV=len(b.V))
