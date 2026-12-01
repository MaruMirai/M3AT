from ring import *
import sheet as SH
b = body(); s = Score(b); B4 = ['upper_arm.L', 'shoulder.L', 'spine.003', 'spine.002']
m = SH.Meter(b.V, b.T)
SH.VIEW['sh'] = ('upper_arm.L', 5.4, [(-0.35, 1, -0.15), (-0.5, -1, -0.25)])
SH.VIEW['top'] = ('upper_arm.L', 5.4, [(0, 0.35, -1), (-1, 0.35, -0.1)])
def fitted(V, T, W, ring):
    W2 = s.fit(V, T, W, ring, B4)
    for r, a in zip(ring, ARMHOLE): print('  ', r, 'over', a, V[r].round(2), {n: round(float(W2[r, b.bi[n]]), 2) for n in B4 if W2[r, b.bi[n]] > 0})
    return W2
out = [('now', b.V, b.T, b.W)]
W2 = s.fit(b.V, b.T, b.W, FAN, B4); out.append(('fan kept, reweighted', b.V, b.T, W2))
for lab, d, sh in (('full ring, armpit 0.25', [.3, .25, .3, .45, .6, .65, .6, .45], ()), ('full ring, armpit 0.4', [.5, .4, .45, .55, .7, .75, .7, .55], ()),
                   ('full ring but for the armpit (27)', [.5, .4, .45, .55, .7, .75, .7, .55], (27,))):
    V, T, W, ring = lay(b, d, sh); print(lab); rr = [r for r in ring if r not in sh]
    if not sh: W = fitted(V, T, W, ring)
    else: W = s.fit(V, T, W, rr, B4)
    out.append((lab, V, T, W))
v = [(l, s.posed(V, W), T) for l, V, T, W in out]
for l, X, T in v: print('%-36s tris %d  volume %% (down f90 across side90): %s' % (l, len(T), ' '.join('%+.2f' % (100 * (volume(X[s.names.index(n)], T) / volume(X[0], T) - 1)) for n in ('down', 'forward 90', 'across', 'side 90'))))
for kind in ('sh', 'top'):
    rows = [(n, kind, s.names.index(n)) for n in ('rest', 'down', 'forward 60', 'forward 90', 'across', 'forward out 45', 'side 90', 'back 40')]
    SH.sheet(os.path.join(PREV, 'layouts_%s.png' % kind), rows, v, SH.centre_of(s.pose), None, 190)
