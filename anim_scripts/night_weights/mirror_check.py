import numpy as np, re, sys
d = np.load(sys.argv[1]); V = d['V']; W = d['W']; g = list(d['groups'])
SIDE = re.compile(r'(?<=[._])([LR])(?=$|[._])')
flip = lambda n: SIDE.sub(lambda m: {'L': 'R', 'R': 'L'}[m.group(1)], n)
perm = [g.index(flip(n)) if flip(n) in g else -1 for n in g]
M = V * [-1, 1, 1]
mi = np.array([np.argmin(((V - m) ** 2).sum(1)) for m in M]); dist = np.linalg.norm(V[mi] - M, axis=1)
print('mirror vertex distance max %.5f' % dist.max())
Wf = W[:, perm]; diff = np.abs(W - Wf[mi]).max(1)
bad = np.where(diff > 1e-3)[0]
print('vertices whose weights differ from their mirror\'s (flipped):', len(bad))
wrongside = [i for i in range(len(V)) if V[i, 0] > 1e-4 and any(W[i, k] > 0 and n.endswith('.R') or ('.R.' in n and W[i, k] > 0) for k, n in enumerate(g))]
print('+x vertices with .R weight:', len(wrongside))
for i in bad[:10]: print(i, V[i].round(2), {g[k]: round(W[i, k], 3) for k in np.nonzero(W[i])[0]}, '| mirror', {g[k]: round(W[mi[i], k], 3) for k in np.nonzero(W[mi[i]])[0]})
