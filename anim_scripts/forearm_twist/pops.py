"""Steps of the skin between clip frames, before and after, both arms: where the built file jumps and the old one doesn't.
python3 pops.py <all_old.npz> <all_new.npz>"""
from common import *
A, B = np.load(sys.argv[1]), np.load(sys.argv[2]); ci, fr, cn = A['clip'], A['frame'], [str(x) for x in A['clips']]; n = A['X'].shape[1]; same = ci[1:] == ci[:-1]
b = dump(BLV, 'v2.npz'); V = b.V; arms = np.abs(V[:, 0]) > 2.6
sa = np.linalg.norm(np.diff(A['X'][:, arms], axis=0), axis=2).max(1) * same; sb = np.linalg.norm(np.diff(B['X'][:, :n][:, arms], axis=0), axis=2).max(1) * same
g = sb - sa; print('steps that grow by over 0.3 / 0.6 / 1.0:', [int((g > t).sum()) for t in (.3, .6, 1.)], '; shrink by the same:', [int((g < -t).sum()) for t in (.3, .6, 1.)])
for i in np.argsort(-g)[:14]: print('   %s %d: %.2f -> %.2f' % (cn[ci[i]], fr[i], sa[i], sb[i]))
# the new rings against the skin either side of them (their own ends)
N = B['X'][:, n:]
for k, (nm, lo, hi) in enumerate((('forearm L', [300, 293, 294, 438, 439, 440, 298, 299], [308, 301, 302, 303, 304, 305, 306, 307]), ('upper arm L', [434, 409, 413, 429, 430, 431, 432, 433], [300, 293, 294, 295, 296, 297, 298, 299]))):
    for side in (0, 2):
        r = N[:, (k + side) * 8:(k + side) * 8 + 8]; v = lambda ids: B['X'][:, ids] if side == 0 else B['X'][:, [int(np.linalg.norm(V - V[i] * [-1, 1, 1], axis=1).argmin()) for i in ids]]
        st = lambda X: np.linalg.norm(np.diff(X, axis=0), axis=2).max(1) * same
        ring, ends = st(r), np.maximum(st(v(lo)), st(v(hi))); m = (ring > 0.5) & (ring > 1.5 * ends); print(nm if side == 0 else nm[:-1] + 'R', 'ring steps over 0.5 and 1.5 times its neighbours\':', int(m.sum()), [('%s %d' % (cn[ci[i]], fr[i]), round(float(ring[i]), 2), round(float(ends[i]), 2)) for i in np.where(m)[0][np.argsort(-(ring - ends)[m])][:8]])
