"""Approach 1: the same weights under linear, dual-quaternion, half of each, and centre-of-rotation skinning."""
from sheet import *
b = Body(); n, R, rb = battery(b); p = Pose(b, R, rb); dn = [x for x, d in zip(b.bones, b.deform) if d]; W = b.W[:, [b.bi[x] for x in dn]]
q, t = p.arrays(dn); C = cor_centres(b.V, b.T, W)
L, D, K = lbs(b.V, W, q, t), dqs(b.V, W, q, t), cor(b.V, W, q, t, C)
VAR = [('linear (now)', L), ('dual quaternion', D), ('half linear, half dq', (L + D) / 2), ('centres of rotation', K)]
m = Meter(b.V, b.T); kinds = [kind_of(x) for x in n]
vol = [[m.vol(X[i]) for i in range(len(n))] for _, X in VAR]
bur = [[m.buried(X[i], b.head[VIEW[kinds[i]][0]]) for i in range(len(n))] for _, X in VAR]
print('%-22s' % 'pose' + ''.join('%26s' % v[0] for v in VAR))
for i, x in enumerate(n): print('%-22s' % x + ''.join('%13.2f%% vol %5.1f%% in' % (vol[k][i], bur[k][i]) for k in range(len(VAR))))
note = lambda k, i: 'volume %+.2f%%, buried %.0f%%' % (vol[k][i], bur[k][i])
for part, want in (('arm', ('arm',)), ('hip', ('hip', 'both')), ('wrist', ('wrist',)), ('trunk', ('trunk', 'waist', 'neck')), ('leg', ('ankle', 'knee'))):
    rows = [(x, kinds[i], i) for i, x in enumerate(n) if kinds[i] in want and x != 'rest']
    sheet('1_skinning_%s.png' % part, rows, [(l, X, b.T) for l, X in VAR], centre_of(p), note, 220)
