"""Whole clip frames, and the other body shapes (their joints moved as the game moves them), with task 1's weights | the chosen rig | the chosen rig with the collar bone lift."""
from push import *
from rhythm import lift
VIEW['full'] = ('spine.002', 23.0, [(0, 1, -0.15), (-1, 0.5, -0.2)])
VIEW['mid'] = ('spine.001', 13.0, [(-1, 0.3, -0.1), (0.2, 1, -0.2)])
b = Body('nwfix.npz'); import sys
FIT, PRE = (sys.argv[1:] + ['chosen', '5'])[:2]; f = np.load(DATA + '/%s.npz' % FIT); push = Push(list(f['push']))
for k in push.names: push.theta[k] = f['th_' + k]
rig = Rig(b, (h_twist, h_spine, h_ends, push), True); dn = [x for x, d in zip(b.bones, b.deform) if d]
def three(b, R, rb, V):
    rig = Rig(b, (h_twist, h_spine, h_ends, push), True)
    p0 = Pose(b, R, rb); L = lbs(V, b.W[:, [b.bi[x] for x in dn]], *p0.arrays(dn)); p = rig.pose(R, rb); A = lbs(V, f['W'], *p.arrays(rig.names))
    p2 = rig.pose(lift(b, R, rb)[0], rb); return p0, [('task 1 weights', L, b.T), ('fitted, helper and push bones', A, b.T), ('... and the collar bone lift', lbs(V, f['W'], *p2.arrays(rig.names)), b.T)]
n, R, rb = clip_poses(); pick = [n.index(x) for x in ('work_bench_sit@61', 'work_meditate@24', 'work_crouch@10', 'work_play@5', 'work_visit@32', 'work_axe@49', 'melee_down_butt_rifle@7', 'dress_coat@48', 'wave@16', 'pool_climb@21')]
p0, VAR = three(b, R[pick], rb, b.V); m = Meter(b.V, b.T)
sheet(PRE + '_clips.png', [(n[i], 'mid', k) for k, i in enumerate(pick)], VAR, centre_of(p0), lambda k, i: 'volume %+.1f%%' % m.vol(VAR[k][1][i]), 250)
nb, Rb, rbb = battery(b); bp = [nb.index(x) for x in ('arm overhead', 'arm forward 90', 'both hips 90', 'waist forward 60')]
kinds = ['arm', 'arm', 'both', 'waist']
for key in ('Fat', 'Hulk', 'Thin', 'Female'):
    bs = shaped(b, key); V = bs.V; p0, VAR = three(bs, Rb[bp], rbb, V); mk = Meter(V, b.T)
    sheet(PRE + '_shape_%s.png' % key, [('%s: %s' % (key, nb[i]), kinds[k], k) for k, i in enumerate(bp)], VAR, centre_of(p0), lambda k, i: 'volume %+.1f%%' % mk.vol(VAR[k][1][i]), 220)
