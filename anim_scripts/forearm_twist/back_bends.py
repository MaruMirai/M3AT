"""Clips that bend the elbow far off its hinge (over 80 degrees round, bent over 30): how far, the arm's own roll and the
elbow's on the shoulder; and how many frame steps would jump for each angle the turn starts fading back from."""
from armroll import *
b = dump(BLV, 'v2.npz'); A = np.load(FD + '/all_v2.npz'); K = A['K']; kn = list(A['bones']); ci = A['clip']; cn = [str(x) for x in A['clips']]; same = ci[1:] == ci[:-1]; g = lambda n: K[:, kn.index(n), :, :3].astype(float)
for s, sg in (('L', 1), ('R', -1)):
    r = arm(b, s, g('blade.' + s), g('upper_arm.' + s), g('forearm.' + s), g('hand.' + s)); az, v = r['az'] * sg, r['v'] * sg; m = (np.abs(az) > 80) & (r['bend'] > 30); c = {}
    for i in np.where(m)[0]: c.setdefault(cn[ci[i]], []).append(i)
    for n, ii in sorted(c.items(), key=lambda q: -len(q[1]))[:16]: print(s, '%-38s %3d frames, bend %3.0f, off %4.0f, arm roll %4.0f, elbow on shoulder now %4.0f, turned all the way %4.0f' % (n, len(ii), *(np.median(x[ii]) for x in (r['bend'], az, v, (r['phi'] * sg + v), az + v))))
    for full in (90, 120, 140, 150, 160, 170):
        o = dict(SET, full=float(full)); q = arm(b, s, g('blade.' + s), g('upper_arm.' + s), g('forearm.' + s), g('hand.' + s), o); st = np.abs(np.diff(q['phi'])) * same
        inp = np.degrees(np.arccos(np.clip((np.einsum('pij,pij->p', g('forearm.' + s)[1:], g('forearm.' + s)[:-1]) - 1) / 2, -1, 1))); rest = np.abs(((v + q['phi'] * sg) + 180) % 360 - 180)
        print('   fading from %d: steps of the turn over 40: %d (forearm itself turning under 25: %d)' % (full, (st > 40).sum(), ((st > 40) & (inp < 25)).sum()))
