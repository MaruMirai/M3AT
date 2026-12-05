"""Measures the posed variants (pose_variants.py), both arms:
- twist: the upper arm's roll between the shoulder ring's bone (arm_ring_roll) and the elbow end's (arm_roll), degrees;
- slices: area of slices across the upper arm's tube (the faces among the shoulder ring, middle ring and ring A) at
  shares of the posed upper arm bone, against the same variant at rest; the least per frame;
- corners: along each of the eight lines from the armhole through the two rings to ring A, the turn at the shoulder
  ring's and the middle ring's vertex (degrees), so a shoulder rounded over more rings has smaller corners.
  python3 measure.py <name> ...   (the first is the baseline the frame groups are chosen by)"""
import numpy as np, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '../forearm_twist'))
ROOT = os.path.abspath(os.path.join(HERE, '../..')); D = os.path.join(ROOT, 'Models/unused/upper_rings_data')
RL = {'hole': list(range(220, 228)), 'sh': list(range(417, 425)), 'mid': list(range(465, 473)), 'A': list(range(288, 296))}
FR = (.25, .35, .45, .55, .65, .75, .85)
def slices(X, F, p0, p1, fr):
    """Area [P, len(fr)] of slices across p0 -> p1 [P, 3] at the shares fr, through the faces F (from forearm_twist)."""
    ax = p1 - p0; L = np.linalg.norm(ax, axis=1); ax = ax / L[:, None]; tri = X[:, F] - p0[:, None, None]; s = np.einsum('pfvi,pi->pfv', tri, ax); out = []
    for f in fr:
        d = s - (f * L)[:, None, None]; tot = np.zeros((len(X), 3))
        for i, j, k in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):
            for sg in (1, -1):
                m = (sg * d[..., i] > 0) & (sg * d[..., j] <= 0) & (sg * d[..., k] <= 0)
                w = lambda o: tri[..., i, :] + (tri[..., o, :] - tri[..., i, :]) * (d[..., i] / np.where(d[..., i] == d[..., o], 1, d[..., i] - d[..., o]))[..., None]
                tot += sg * np.where(m[..., None], np.cross(w(j), w(k)), 0).sum(1)
        out.append(0.5 * np.einsum('pi,pi->p', tot, ax))
    return np.abs(np.array(out)).T
def quat(Q):
    """Unit quaternions (x, y, z, w) [P, 4] of turns Q [P, 3, 3] (Shepperd's method)."""
    t = np.trace(Q, axis1=1, axis2=2); d = np.stack([Q[:, 0, 0], Q[:, 1, 1], Q[:, 2, 2], t], 1); k = d.argmax(1); q = np.zeros((len(Q), 4))
    for c in range(4):
        m = k == c; M = Q[m]
        if not m.any(): continue
        if c == 3:
            r = np.sqrt(1 + t[m]) * 2; q[m] = np.stack([(M[:, 2, 1] - M[:, 1, 2]) / r, (M[:, 0, 2] - M[:, 2, 0]) / r, (M[:, 1, 0] - M[:, 0, 1]) / r, r / 4], 1)
        else:
            i, j, l = c, (c + 1) % 3, (c + 2) % 3; r = np.sqrt(1 + M[:, i, i] - M[:, j, j] - M[:, l, l]) * 2; v = np.zeros((m.sum(), 4))
            v[:, i] = r / 4; v[:, j] = (M[:, j, i] + M[:, i, j]) / r; v[:, l] = (M[:, l, i] + M[:, i, l]) / r; v[:, 3] = (M[:, l, j] - M[:, j, l]) / r; q[m] = v
    return q
def twist(Ra, Rb, ax):
    """Roll (degrees) of Ra against Rb [P, 3, 3] about the axes ax [P, 3] (the twist of a swing-twist split)."""
    q = quat(Ra @ np.transpose(Rb, (0, 2, 1))); t = np.degrees(2 * np.arctan2(np.einsum('pi,pi->p', q[:, :3], ax), q[:, 3]))
    return (t + 180) % 360 - 180
def side_rings(V, s):
    if s == 'L': return RL
    mir = lambda i: int(np.linalg.norm(V - V[i] * [-1, 1, 1], axis=1).argmin())
    return {k: [mir(i) for i in r] for k, r in RL.items()}
def lines(V, R):
    """Each shoulder ring vertex's line: the armhole vertex, it, the middle ring vertex and ring A vertex nearest in
    angle round the tube (rest)."""
    c0, c1 = V[R['sh']].mean(0), V[R['A']].mean(0); ax = (c1 - c0) / np.linalg.norm(c1 - c0); u = np.cross(ax, [0, 1.0, 0]); u /= np.linalg.norm(u); w = np.cross(ax, u)
    ang = lambda i: np.arctan2((V[i] - c0) @ w, (V[i] - c0) @ u)
    near = lambda t, ring: ring[int(np.argmin([abs((ang(j) - t + np.pi) % (2 * np.pi) - np.pi) for j in ring]))]
    return [(near(ang(v), R['hole']), v, near(ang(v), R['mid']), near(ang(v), R['A'])) for v in R['sh']]
def corners(X, ln):
    out = []
    for a, b, c, d in ln:
        for p, q, r in ((a, b, c), (b, c, d)):
            u = X[:, q] - X[:, p]; v = X[:, r] - X[:, q]
            out.append(np.degrees(np.arccos(np.clip(np.einsum('pi,pi->p', u, v) / np.linalg.norm(u, axis=1) / np.linalg.norm(v, axis=1), -1, 1))))
    return np.array(out).T.reshape(len(X), len(ln), 2)   # [P, line, (at shoulder ring, at middle ring)]
def run(name):
    P = np.load(os.path.join(D, 'posed_%s.npz' % name)); B = np.load(os.path.join(D, name + '.npz')); V, T = B['V'], B['T']
    X, K, kn = P['X'].astype(float), P['K'].astype(float), list(P['bones']); ki = {n: i for i, n in enumerate(kn)}; bi = {n: i for i, n in enumerate(B['bones'])}
    res = {}
    for s in 'LR':
        R = side_rings(V, s); st = set(R['sh'] + R['mid'] + R['A']); F = T[np.array([set(t) <= st and not set(t) <= set(R['A']) and not set(t) <= set(R['sh']) for t in T])]
        h, e = B['M'][bi['upper_arm.' + s]][:3, 3], B['M'][bi['forearm.' + s]][:3, 3]
        at = lambda n, p: np.einsum('pij,j->pi', K[:, ki[n]], np.append(p, 1)); p0, p1 = at('upper_arm.' + s, h), at('upper_arm.' + s, e)
        ax = (p1 - p0) / np.linalg.norm(p1 - p0, axis=1)[:, None]
        tw = twist(K[:, ki['arm_roll.' + s], :, :3], K[:, ki['arm_ring_roll.' + s], :, :3], ax) * (1 if s == 'L' else -1)
        r0 = slices(V[None], F, h[None], e[None], FR); sl = 100 * slices(X, F, p0, p1, FR) / r0
        ln = lines(V, R); co = corners(X, ln); ax0 = (e - h) / np.linalg.norm(e - h); sw = ax0[None] - np.einsum('pi,pi->p', ax0[None].repeat(len(ax), 0), ax)[:, None] * ax
        off = X[:, [l[1] for l in ln]] - p0[:, None]; off -= np.einsum('pli,pi->pl', off, ax)[..., None] * ax[:, None]; side = np.einsum('pli,pi->pl', off, sw)
        o, c = side.argmax(1), side.argmin(1); I = np.arange(len(X))   # the arm swung away from its rest line: rest's side is the outside
        res[s] = dict(tw=tw, sl=sl, co=co, outer=co[I, o], crease=co[I, c], swing=np.degrees(np.arccos(np.clip(ax @ ax0, -1, 1))))
    return res
if __name__ == '__main__':
    names = sys.argv[1:]; P = np.load(os.path.join(D, 'posed_%s.npz' % names[0])); nd = int(P['ndemo']); pn = list(P['names'])
    rs = {n: run(n) for n in names}; base = rs[names[0]]
    for s in 'LR':
        tw = np.abs(base[s]['tw'][nd:]); print('\n== %s arm: %d clip frames; upper arm twist over 60: %d, over 90: %d, over 120: %d' % (s, len(tw), (tw > 60).sum(), (tw > 90).sum(), (tw > 120).sum()))
        for n in names:
            r = rs[n][s]; sl = r['sl'][nd:]; mn = sl.min(1); hard = np.abs(base[s]['tw'][nd:]) > 90
            print('%-10s least slice: median %3.0f p10 %3.0f p1 %3.0f worst %3.0f | twist>90: median %3.0f p10 %3.0f | twist>90 by share %s' % (
                n, np.median(mn), np.percentile(mn, 10), np.percentile(mn, 1), mn.min(), np.median(mn[hard]), np.percentile(mn[hard], 10), np.round(np.median(sl[hard], 0)).astype(int)))
        print('  corners on the outside of the bend / in the crease: at the shoulder ring, at the middle ring (degrees; their sum is the whole turn along that line)')
        print('  %-30s' % 'pose' + ''.join('%-22s' % n for n in names))
        for i in (range(nd) if s == 'L' else []):
            print('  %-30s' % pn[i][:30] + ''.join('%3.0f+%3.0f | %3.0f+%3.0f    ' % (*rs[n][s]['outer'][i], *rs[n][s]['crease'][i]) for n in names))
        for lo, hi in ((30, 60), (60, 90), (90, 180)):
            m = (base[s]['swing'][nd:] >= lo) & (base[s]['swing'][nd:] < hi)
            print('  clips, arm swung %3d-%3d from rest (%4d): medians ' % (lo, hi, m.sum()) + ''.join('%3.0f+%3.0f | %3.0f+%3.0f    ' % (*np.median(rs[n][s]['outer'][nd:][m], 0), *np.median(rs[n][s]['crease'][nd:][m], 0)) for n in names))
    np.savez(os.path.join(D, 'measures.npz'), **{'%s_%s_%s' % (n, s, k): v for n in names for s in 'LR' for k, v in rs[n][s].items()})
