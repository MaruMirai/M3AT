"""The weights that go in the files: the chosen fit (f5_all), with task 1's on the feet and ankles (the fit didn't help there). -> chosen.npz (or: choose.py <fit> <out>)"""
from push import *
import sys
SRC, DST = (sys.argv[1:] + ['f5_all', 'chosen'])[:2] if len(sys.argv) > 2 else ('f5_all', 'chosen')
b = Body(); f = dict(np.load(DATA + '/%s.npz' % SRC)); names = list(f['names']); W = f['W'].copy(); low = b.V[:, 2] < 2.6
for i in np.where(low)[0]:
    W[i] = 0
    for k, x in enumerate(names):
        if x in b.bi and b.deform[b.bi[x]]: W[i, k] = b.W[i, b.bi[x]]
W /= W.sum(1, keepdims=True); f['W'] = W; np.savez(DATA + '/%s.npz' % DST, **f)
mi = mirror_map(b.V); cols = [names.index(other(x)) if other(x) in names else names.index(x) for x in names]
K = sorted(KEEP); W0 = np.stack([b.W[:, b.bi[x]] if x in b.bi and b.deform[b.bi[x]] else np.zeros(len(b.V)) for x in names], 1)
print('feet kept:', int(low.sum()), 'vertices; the locked rings differ by', np.abs(W[K] - W0[K]).max(), '; mirror error', np.abs(W[mi][:, cols] - W).max(), '; most bones a vertex', int((W > 0).sum(1).max()))
