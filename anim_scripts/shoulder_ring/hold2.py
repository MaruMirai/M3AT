"""The half turn and push, refined: the ring turns by a share t of the arm's swing (t0 until A0 degrees, t1 from A1),
takes a share of its roll, and its corners are pushed along the bend, the inner side (the crease) and the outer apart.
Four bones a side carry the push (front, back, top, under, each at that side of the arm); a ring corner blends the two
nearest by its place round the arm. One push per bone: along the bend, by the bone's own place along it.
neck (the area of slices halfway between the shoulder and the arm) is no use: it is taken from the slice's hull, which
fills a notch in, so the notched second ring scored well. Judge necks from the renders.  python hold2.py"""
from hold import *
from hold_try import variants, D1, put
import sheet as SH, sys
def frame(b):
    """Across the arm at rest: forwards (-y) and up, both square to the arm."""
    arm = unit3(b.head['forearm.L'] - b.head[AX]); fr = np.array([0, -1.0, 0]); fr = unit3(fr - fr @ arm * arm); up = np.cross(arm, fr)
    return arm, fr, up * np.sign(up[2])
RAD = 0.72                                                       # the bones' distance from the arm's line: about the ring's radius
def quad(b, V, ring):
    """Each ring corner's weights over the four bones (front, up, back, under)."""
    arm, fr, up = frame(b); J = b.head[AX]; c = V[ring] - J; th = np.degrees(np.arctan2(c @ up, c @ fr)) % 360; out = np.zeros((len(ring), 4))
    for i, a in enumerate(th): k = int(a // 90); f = (a % 90) / 90; out[i, k % 4] += 1 - f; out[i, (k + 1) % 4] += f
    return out
def design(L, t0=.3, t1=.5, A0=40, A1=100, roll=.3, inn=.8, outr=.2, gin=1.0, gout=1.0, d=D1):
    b = L.b; V, T, W, r = lay(b, d); W = W.copy(); W[r] = 0; ex = {}; q4 = quad(b, V, r)
    for k in range(4): put(ex, 'r%d' % k, len(V), r, q4[:, k])
    arm, fr, up = frame(b); at = [fr * RAD, up * RAD, -fr * RAD, -up * RAD]
    def mk(h):
        t = t0 + (t1 - t0) * ramp(h.ang, A0, A1); q = h.swing(t, roll); k = 1 / np.maximum(np.cos(np.radians(h.ang * (1 - t))), .05) - 1
        # the bend's direction carried into the ring's own frame (its swing share turns arm and side together; its roll is taken off)
        a = np.radians(h.rolled(roll)) / 2; sd = np.einsum('pji,pj->pi', qmat(np.concatenate([np.cos(a)[:, None], np.sin(a)[:, None] * arm], 1)), h.side)
        for n, o in enumerate(at):
            s = sd @ o; kk = np.where(s > 0, np.minimum(k * gin, inn), np.minimum(k * gout, outr)); h.add('r%d' % n, q, push=sd * (s * kk)[:, None])
    return V, T, W, ex, r, mk
def neck(L, X, T, ring, p, h):
    arm, fr, up = frame(L.b); out = np.full((len(X), 4), np.nan); s = set(ring) | set(ELBOW_OF) | set(range(450, 458)) | set(ARMHOLE)
    F = np.array([t for t in T.tolist() if set(t) <= s and set(t) & (set(ring) | set(range(450, 458)))]); q = qmat(h.swing(.5, 0))
    for i in range(len(X)):
        Y = (X[i] - p.x[AX][i]) @ q[i]; hh = Y @ arm; Q = np.stack([Y @ fr, Y @ up], 1)
        for j, c in enumerate((.5, .7, .9, 1.1)):
            pts = [Q[t[a]] * (1 - f) + Q[t[e]] * f for t in F for a, e in ((0, 1), (1, 2), (2, 0)) if (hh[t[a]] - c) * (hh[t[e]] - c) < 0 for f in [(hh[t[a]] - c) / (hh[t[a]] - hh[t[e]])]]
            if len(pts) > 7: out[i, j] = hull_area(np.array(pts))
    return out
def hull_area(P):
    from scipy.spatial import ConvexHull
    return ConvexHull(P).volume
def report(L, lab, v):
    V, T, W, ex, r, mk = v; p, h = L.pose(mk); X = L.skin(V, W, ex, p); w = L.widths(X, T, r, p); f = 100 * np.nanmin(w / w[0], 1); c = L.cap(X, V, r, p); m = SH.Meter(V, T)
    nk = neck(L, X, T, r, p, h); nf = 100 * np.nanmin(nk / nk[0], 1); g = lambda x: L.names.index(x)
    print('%-34s ' % lab + ' '.join('%4.0f' % f[g(x)] for x in SHOW) + ' | neck ' + ' '.join('%4.0f' % nf[g(x)] for x in SHOW[:6]) + ' | cap ' + ' '.join('%.2f' % c[g(x)] for x in ('forward 30', 'forward 60', 'forward 90', 'across'))
          + ' | bur ' + ' '.join('%4.1f' % m.buried(X[g(x)], h.J) for x in ('forward 60', 'forward 90', 'across')) + ' | vol ' + ' '.join('%+.2f' % m.vol(X[g(x)]) for x in ('forward 90', 'across')), flush=True)
    return lab, X, T, p
SHOW = ['down', 'forward 60', 'forward 90', 'forward 120', 'across', 'side 140', 'forward 90 roll 60', 'forward 90 roll -60', 'across roll 60', 'hung, swung 90', 'hung, swung, across']
if __name__ == '__main__':
    L = Lab(); print('widths/neck: ' + ', '.join(SHOW)); vs = variants(L); out = []
    for k in ('70% shoulder', 'fitted (1st)', 'follows late + stretch', '2nd ring 1.2, arm'): out.append(report(L, k, vs[k]))
    D = {'A .3 to .5': {}, 'B outer 0': dict(outr=0.), 'C .3 to .6': dict(t1=.6), 'D .3 to .7, from 60': dict(t1=.7, A0=50, A1=120),
         'E .5 all': dict(t0=.5), 'F C, roll .5': dict(t1=.6, roll=.5), 'G C, outer .1 in .5': dict(t1=.6, outr=.1, inn=.5), 'H C, roll 0': dict(t1=.6, roll=0.)}
    for k, a in D.items(): out.append(report(L, k, design(L, **a)))
    SH.VIEW['sh'] = ('upper_arm.L', 5.0, [(-0.35, 1, -0.15), (-0.5, -1, -0.25)]); SH.VIEW['side'] = ('upper_arm.L', 5.0, [(-1, 0.35, -0.1), (0, 0.35, -1)])
    pick = [o for o in out if o[0] in ('70% shoulder', 'fitted (1st)', 'A .3 to .5', 'B outer 0', 'C .3 to .6', 'D .3 to .7, from 60', 'F C, roll .5')]
    for kd in ('sh', 'side'):
        SH.sheet(os.path.join(PREV, 'hold2_%s.png' % kd), [(x, kd, L.names.index(x)) for x in ('down', 'forward 60', 'forward 90', 'forward 120', 'across', 'side 140', 'hung, swung 90', 'across roll 60')], [o[:3] for o in pick], SH.centre_of(out[-1][3]), None, 170)
