"""Where the whole roll (armroll's T) of each arm lies, 10 degrees a bin, round the far side: for the seam's place."""
from armroll import *
b = dump(BLV, 'v2.npz'); A = np.load(FD + '/all_v2.npz'); K = A['K']; kn = list(A['bones']); ci = A['clip']; cn = [str(x) for x in A['clips']]; same = ci[1:] == ci[:-1]; g = lambda n: K[:, kn.index(n), :, :3].astype(float)
Ts = {s: arm(b, s, g('blade.' + s), g('upper_arm.' + s), g('forearm.' + s), g('hand.' + s))['T'] * (1 if s == 'L' else -1) % 360 for s in 'LR'}
for lo in range(90, 270, 10):
    print('%3d' % lo, *('%s %4d frames %s' % (s, ((t >= lo) & (t < lo + 10)).sum(), [(n, int(c)) for n, c in sorted(((cn[k], ((t >= lo) & (t < lo + 10) & (ci == k)).sum()) for k in np.unique(ci[(t >= lo) & (t < lo + 10)])), key=lambda q: -q[1])[:3]]) for s, t in Ts.items()), sep=' | ')
for gs in range(120, 240, 5):
    c = []
    for s, t in Ts.items(): y = (t - gs) % 360; c.append(int(((np.abs(np.diff(y)) > 180) & same).sum()))
    print('seam', gs, 'crossings', c)
