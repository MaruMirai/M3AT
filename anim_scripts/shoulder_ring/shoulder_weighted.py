"""The ring mostly on the shoulder bone, as Maru had the fan (about 0.7 shoulder), so it doesn't fold forward with the
arm. The shares are set, not read off the old surface: there the armpit's would take in the elbow's helper bones.
Pictures beside the fan and the fitted ring, and ring_<name>.npz for build_ring.py.  python shoulder_weighted.py"""
from ring import *
import sheet as SH
b = body(); s = Score(b); B4 = ['upper_arm.L', 'shoulder.L', 'spine.003', 'spine.002']; m = SH.Meter(b.V, b.T)
D = [.5, .4, .45, .55, .7, .75, .7, .55]
DF = [.35, .3, .3, .35, .63, .67, .65, .47]                       # the old fan's own distances over 29-33; the rest, which it lacked, kept near
U = lambda x: [x] * 8
fitw = np.load(os.path.join(SD, 'ring.npz'))['W'][:, 0]
V = {'30': (D, U(.3)), '50': (D, U(.5)), '30near': (DF, U(.3)),
     'top30': (D, [.6, fitw[1], .6, .3, .3, .3, .3, .3])}         # armhole order: 26, armpit 27, 28, back 29, top 30-32, front 33
LAB = {'30': '70% shoulder', '50': '50 / 50', '30near': "70% shoulder, fan's spacing", 'top30': 'top, sides 70% sh., under arm'}
out = [('old fan', b.V, b.T, b.W)]
Vx, Tx, Wx, ring = lay(b, D); out.append(('full ring, fitted', Vx, Tx, s.fit(Vx, Tx, Wx, ring, B4)))
for k, (d, u) in V.items():
    Vx, Tx, Wx, ring = lay(b, d); Wx = Wx.copy(); Wx[ring] = 0
    Wx[ring, b.bi['upper_arm.L']] = u; Wx[ring, b.bi['shoulder.L']] = 1 - np.array(u); out.append((LAB[k], Vx, Tx, Wx))
    np.savez(os.path.join(SD, 'ring_%s.npz' % k), P=Vx[ring], W=Wx[np.ix_(ring, [b.bi[n] for n in B4])], bones=B4, dist=d, nV=len(b.V))
v = []
for l, Vx, Tx, Wx in out:
    X = s.posed(Vx, Wx); v.append((l, X, Tx)); e = s.score(Vx, Tx, Wx); mm = SH.Meter(Vx, Tx)
    f = [i for i, n in enumerate(s.names) if n.startswith(('forward', 'across'))]; o = [i for i, n in enumerate(s.names) if i not in f and n != 'rest']
    print('%-30s flesh fwd %.3f other %.3f | ' % (l, e[f].mean(), e[o].mean()) + '  '.join('%s vol %+.2f bur %.1f' % (n, mm.vol(X[s.names.index(n)]), mm.buried(X[s.names.index(n)], s.J)) for n in ('down', 'forward 60', 'forward 90', 'across', 'side 140')))
SH.VIEW['sh'] = ('upper_arm.L', 5.4, [(-0.35, 1, -0.15), (-0.5, -1, -0.25)])
SH.VIEW['side'] = ('upper_arm.L', 5.4, [(-1, 0.35, -0.1), (0, 0.35, -1)])
for kind in ('sh', 'side'):
    SH.sheet(os.path.join(PREV, 'shoulder_weighted_%s.png' % kind), [(n, kind, s.names.index(n)) for n in ('down', 'forward 30', 'forward 60', 'forward 90', 'forward 120', 'across', 'side 90', 'side 140', 'back 40')], v, SH.centre_of(s.pose), None, 180)
