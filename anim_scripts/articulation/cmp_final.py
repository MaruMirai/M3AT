"""The battery: linear with task 1's weights | fitted, with all the helper and push bones | the same with the collar bone lift | flesh target.
  python cmp_final.py <fit npz name> <picture prefix>"""
import sys
from push import *
from rhythm import lift
b = Body(); n, R, rb = battery(b); X = np.load(DATA + '/flesh_train.npz')['X'][:35]; m = Meter(b.V, b.T)
f = np.load(DATA + '/%s.npz' % sys.argv[1]); push = Push(list(f['push']))
for k in push.names: push.theta[k] = f['th_' + k]
rig = Rig(b, (h_twist, h_spine, h_ends, push), True); p = rig.pose(R, rb); assert rig.names == list(f['names']); A = lbs(b.V, f['W'], *p.arrays(rig.names))
R2, _ = lift(b, R, rb); p2 = rig.pose(R2, rb); B = lbs(b.V, f['W'], *p2.arrays(rig.names))
dn = [x for x, d in zip(b.bones, b.deform) if d]; p0 = Pose(b, R, rb); L = lbs(b.V, b.W[:, [b.bi[x] for x in dn]], *p0.arrays(dn))
VAR = [('linear, task 1 weights', L), ('fitted weights, helper and push bones', A), ('flesh target', X)]
ARM = [VAR[0], VAR[1], ('... and the collar bone lift', B), VAR[2]]
for part, want, V in (('arm', ('arm',), ARM), ('hip', ('hip', 'both'), VAR), ('trunk', ('trunk', 'waist', 'neck'), VAR), ('wrist', ('wrist', 'ankle', 'knee'), VAR)):
    rows = [(x, kind_of(x), i) for i, x in enumerate(n) if kind_of(x) in want and x != 'rest']
    sheet('%s_%s.png' % (sys.argv[2], part), rows, [(l, Y, b.T) for l, Y in V], centre_of(p0), lambda k, i: 'volume %+.2f%%' % m.vol(V[k][1][i]), 230)
