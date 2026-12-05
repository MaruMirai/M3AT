"""Where to wrap the roll, where to start fading and what share to take: the failing poses, then every clip frame's
jumps (left arm, basic body).  python roll_try.py"""
from hold2 import *
b = body(); D = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/demo_poses.npz')); dn, DR, db = [str(x) for x in D['names']], D['R'].astype(float), [str(x) for x in D['bones']]
X_ = np.eye(3)[0]; ex, en = [], []                               # forward 150 rolled on past it, as the blade's parents do
j = dn.index('forward 150'); arm = unit3(b.head['forearm.L'] - b.head[AX])
for extra in (-20, -40, -60):
    r = DR[j].copy()
    for k in KIDS:
        if k in db: r[db.index(k)] = r[db.index(k)] @ axm(arm, extra)
    ex.append(r); en.append('forward 150 roll %d' % extra)
NM = dn + en; L = Lab(b, (NM, np.concatenate([DR, ex]), db)); p0, h0 = L.pose(None)
show = ['side 170', 'forward 90', 'forward 120', 'forward 150'] + en + ['forward 170', 'across 90 (60 past forward)', 'back 60', 'melee_down_butt_heavy@10', 'duck_L@18']
print('rolls:', {n: int(h0.roll[NM.index(n)]) for n in show})
d = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz')); R, ci, fi, cn, cb = d['R'].astype(float), d['clip'], d['frame'], list(d['names']), list(d['bones'])
C = Lab(b, (['x'] * len(R), R, cb)); same = (ci[1:] == ci[:-1]) & (fi[1:] == fi[:-1] + 1); out = []
def jumps(v):
    V, T, W, e, r, mk = v; p, h = C.pose(mk); q, t = p.arrays(['r%d' % k for k in range(4)]); Wr = np.stack([e['r%d' % k][r] for k in range(4)], 1)
    X = lbs(V[r], Wr, q, t); Y = np.einsum('pvi,pij->pvj', X - p.x[SH_][:, None], qmat(p.q[SH_])); J = np.linalg.norm(np.diff(Y, axis=0), axis=2).max(1) * same
    a = angle(qmul(qconj(qmul(qconj(p.q[SH_]), p.q[AX])[:-1]), qmul(qconj(p.q[SH_]), p.q[AX])[1:]))
    return 'ring: most %.2f turning <5, %.2f <15, %.2f <40, %.2f any' % tuple([J[a < x].max() for x in (5, 15, 40)] + [J.max()])
for lab, wrap, full, share in (('as built (180, 90, .5)', 180, 90, .5), ('140, 150, .5', 140, 150, .5), ('130, 150, .5', 130, 150, .5), ('120, 150, .5', 120, 150, .5),
                              ('130, 130, .5', 130, 130, .5), ('130, 165, .5', 130, 165, .5), ('130, 150, .4', 130, 150, .4), ('130, 150, .6', 130, 150, .6), ('crossing 40 to 170', None, 150, .5)):
    Helpers.WRAP, Helpers.FULL = wrap, float(full); v = design(L, t1=.6, roll=share); V, T, W, e, r, mk = v; p, h = L.pose(mk); X = L.skin(V, W, e, p)
    w = L.widths(X, T, r, p); f = 100 * np.nanmin(w / w[0], 1); print('%-24s ' % lab + ' '.join('%4.0f' % f[NM.index(n)] for n in show) + ' | ' + jumps(v), flush=True)
    if lab[:3] in ('as ', '130', 'cro') and '.4' not in lab and '165' not in lab and '130, 130' not in lab: out.append((lab, X, T))
print('columns:', show)
SH.VIEW['arm2'] = ('upper_arm.L', 7.5, [(-0.35, 1, -0.15), (-1, 0.25, 0.1)])
SH.sheet(os.path.join(PREV, 'roll.png'), [(n, 'arm2', NM.index(n)) for n in ('forward 90', 'forward 120', 'forward 150', 'forward 150 roll -20', 'forward 170', 'melee_down_butt_heavy@10', 'duck_L@18')], out, SH.centre_of(p), None, 200)
