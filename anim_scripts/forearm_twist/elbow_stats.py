"""Which way the elbow bends in the clips against the hinge the v2 elbow is modelled for, and the same for the knee:
the limb's swing direction, seen along the upper bone (degrees round it; 0 = the modelled hinge)."""
from common import *
b = dump(BLV, 'v2.npz'); R, bn, ci, fr, names = clips(); R = R.astype(float)
hinge = {'forearm': -np.array([0.38, -0.21, 0.90]), 'shin': np.array([1.0, 0, 0])}
pc = lambda x: ' '.join('%5.0f' % v for v in np.percentile(x, [1, 5, 25, 50, 75, 95, 99]))
for par, ch, end in (('upper_arm', 'forearm', 'hand'), ('thigh', 'shin', 'foot')):
    for s, sg in (('L', 1), ('R', -1)):
        M = np.diag([sg, 1, 1.0]); a = M @ (b.head[end + '.L'] - b.head[ch + '.L']); a /= np.linalg.norm(a); h = hinge[ch].copy()
        if sg < 0: h = -(M @ h)   # an axis mirrors with its sign turned
        h -= (h @ a) * a; h /= np.linalg.norm(h); f = np.cross(h, a)   # f: where the modelled hinge swings the limb
        q = np.einsum('pji,pjk->pik', R[:, bn.index(par + '.' + s)], R[:, bn.index(ch + '.' + s)]); d = q @ a
        bend = np.degrees(np.arccos(np.clip(d @ a, -1, 1))); az = np.degrees(np.arctan2(d @ h, d @ f)) * sg
        for lo, hi in ((20, 50), (50, 90), (90, 180)):
            m = (bend >= lo) & (bend < hi); print('%-8s %s bend %3d-%3d: %5d frames, off the hinge (pct 1 5 25 50 75 95 99) %s' % (ch, s, lo, hi, m.sum(), pc(az[m])))
        if ch == 'forearm':
            m = bend > 50; bad = {}
            for k in np.unique(ci[m]): mm = m & (ci == k); bad[names[k]] = np.median(np.abs(az[mm]))
            print('   most off:', sorted(((int(v), n) for n, v in bad.items()), reverse=True)[:16]); print('   clips with a median over 30 / 45 / 60:', [sum(v > k for v in bad.values()) for k in (30, 45, 60)], 'of', len(bad))
