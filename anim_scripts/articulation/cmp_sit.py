"""Cross-legged clips: task 1's weights | the fits named | the flesh target.  python cmp_sit.py <out.png> <fit> ..."""
import sys
from push import *
VIEW['sitv'] = ('spine', 9.5, [(-1, 0.3, -0.1), (0.2, 1, -0.3)]); VIEW['sitb'] = ('spine', 9.5, [(-0.7, -0.8, -0.1), (0.9, -0.5, -0.1)])
b = Body('nwfix.npz'); nc, Rc, rbc, Xc = load('test', b); k = [nc.index(x) for x in ('work_play@5', 'work_visit@32', 'work_meditate@24')]
dn = [x for x, d in zip(b.bones, b.deform) if d]; p0 = Pose(b, Rc[k], rbc); V = [('task 1 weights', lbs(b.V, b.W[:, [b.bi[x] for x in dn]], *p0.arrays(dn)), b.T)]
for name in sys.argv[2:]:
    f = np.load(DATA + '/%s.npz' % name); push = Push(list(f['push']))
    for n in push.names: push.theta[n] = f['th_' + n]
    rig = Rig(b, (h_twist, h_spine, h_ends, push), True); p = rig.pose(Rc[k], rbc); V.append((name, lbs(b.V, f['W'], *p.arrays(rig.names)), b.T))
V.append(('flesh target', Xc[k], b.T))
sheet(sys.argv[1], [(nc[i], kind, j) for j, i in enumerate(k) for kind in ('sitv', 'sitb')], V, centre_of(p0), None, 250)
