"""Battery pictures: linear now | fitted weights only | fitted weights with all the helpers | the flesh target.
  python cmp_fit.py <prefix> [npz key for the helpers' fit]"""
import sys
from fit import *
b = Body(); nt, Rt, rb, Xt = load('train', b); n = nt[:35]; R = Rt[:35]; X = Xt[:35]; m = Meter(b.V, b.T)
pre = sys.argv[1]; key = sys.argv[2] if len(sys.argv) > 2 else 'all'
def posed(key, extra, half):
    f = np.load(os.path.join(DATA, 'fit_%s.npz' % key)); rig = Rig(b, extra, half); p = rig.pose(R, rb); assert rig.names == list(f['names'])
    return lbs(b.V, f['W'], *p.arrays(rig.names))
p = Pose(b, R, rb); dn = [x for x, d in zip(b.bones, b.deform) if d]
L = lbs(b.V, b.W[:, [b.bi[x] for x in dn]], *p.arrays(dn))
VAR = [('linear, task 1 weights', L), ('fitted weights, no new helpers', posed('bare', (), False)), ('fitted weights and helper bones', posed(key, (h_twist, h_spine, h_ends), True)), ('flesh target', X)]
for part, want in (('arm', ('arm',)), ('hip', ('hip', 'both')), ('trunk', ('trunk', 'waist', 'neck')), ('wrist', ('wrist', 'ankle'))):
    rows = [(x, kind_of(x), i) for i, x in enumerate(n) if kind_of(x) in want and x != 'rest']
    sheet('%s_%s.png' % (pre, part), rows, [(l, Y, b.T) for l, Y in VAR], centre_of(p), lambda k, i: 'volume %+.2f%%' % m.vol(VAR[k][1][i]), 210)
