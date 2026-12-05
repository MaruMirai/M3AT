"""How wide the shoulder stands, and which part of the ring does it: how far out (x) the shoulder's skin (anything within
1.6 of the joint's height) reaches, per pose, less the old fan's. Left arm, basic body, no blade.  python shoulder_width.py"""
from hold2 import *
L = Lab(); b = L.b; vs = variants(L); J = b.head[AX]; show = ['rest', 'down', 'forward 30', 'forward 60', 'forward 90', 'back 40']
rows = [(k, vs[k]) for k in ('old fan', 'fitted (1st)', '70% shoulder')]
for lab, a in (('hold2', {}), ('hold2, out 0', dict(outr=0.)), ('hold2, no push at all', dict(outr=0., inn=0.)), ('hold2, t0 .45', dict(t0=.45)), ('hold2, t0 .6 (t1 .6)', dict(t0=.6)), ('hold2, t0 .6, out 0', dict(t0=.6, outr=0.))):
    rows.append((lab, design(L, **dict(dict(t1=.6, roll=.5), **a))))
base = None; print('%-24s ' % 'how far out, less the fan' + ' '.join(x.rjust(10) for x in show))
for lab, (V, T, W, e, r, mk) in rows:
    p, h = L.pose(mk); X = L.skin(V, W, e, p); used = np.unique(T); m = used[(np.linalg.norm(V[used] - J, axis=1) < 2.0) & (V[used][:, 0] > 1.5)]
    w = np.array([X[L.names.index(n)][m] [np.abs(X[L.names.index(n)][m][:, 2] - J[2]) < 1.6][:, 0].max() for n in show])
    if base is None: base = w; print('%-24s ' % 'old fan, x itself' + ' '.join('%10.2f' % x for x in w))
    else: print('%-24s ' % lab + ' '.join('%+10.2f' % x for x in w - base))
