"""Compares the mechanisms: python hold_try.py [sheet]"""
from hold import *
import sheet as SH, sys
D1 = [.5, .4, .45, .55, .7, .75, .7, .55]
def base(L, fill):
    """One ring; fill(W, extra, ring) sets its weights."""
    V, T, W, r = lay(L.b, D1); W = W.copy(); W[r] = 0; ex = {}; fill(W, ex, r, len(V)); return V, T, W, ex, r
def put(ex, name, n, vs, x):
    if name not in ex: ex[name] = np.zeros(n)
    ex[name][vs] = x
def variants(L):
    b = L.b; S_, A_ = b.bi[SH_], b.bi[AX]; out = {}
    out['old fan'] = (b.V, b.T, b.W, {}, [438, 437, 433, 434, 411, 415, 436, 437], None)
    def mix(x):
        def f(W, ex, r, n): W[r, S_] = 1 - x; W[r, A_] = x
        return f
    out['70% shoulder'] = base(L, mix(.3)) + (None,)
    V, T, W, r = lay(b, D1); d = np.load(os.path.join(SD, 'ring.npz')); W = W.copy(); W[r] = 0; W[np.ix_(r, [b.bi[str(x)] for x in d['bones']])] = d['W']
    out['fitted (1st)'] = (V, T, W, {}, r, None)
    def one(W, ex, r, n): put(ex, 'h', n, r, 1.0)
    out['half turn'] = base(L, one) + (lambda h: h.add('h', h.swing(.5)),)
    # each ring corner pushed out along the bend, as scaling the mitre by 1/cos(b/2) would (one bone a corner: the ideal)
    def corners(tf, most, gain=1.0):
        def mk(h):
            t = tf(h.ang); q = h.swing(t); rest = np.radians(h.ang * (1 - t)); k = np.minimum(1 / np.maximum(np.cos(rest), .05) - 1, most) * gain
            sd = np.einsum('pji,pj->pi', qmat(slerp(np.array([1., 0, 0, 0]), h.sw, t)), h.side * 0 + np.einsum('pij,pj->pi', qmat(slerp(np.array([1., 0, 0, 0]), h.sw, t)), h.side))
            for i in range(8):
                o = lay(b, D1)[0][FAN[i]] - h.J; h.add('c%d' % i, q, push=sd * ((sd @ o) * k)[:, None])
        return mk
    def eight(W, ex, r, n):
        for i in range(8): put(ex, 'c%d' % i, n, [r[i]], 1.0)
    out['half turn + stretch'] = base(L, eight) + (corners(lambda a: np.full_like(a, .5), 0.8),)
    late = lambda a: .3 + .25 * ramp(a, 50, 110)
    out['follows late'] = base(L, one) + (lambda h: h.add('h', h.swing(late(h.ang))),)
    out['follows late + stretch'] = base(L, eight) + (corners(late, 0.8),)
    for lab, d2, how in (('2nd ring 1.2, arm', 1.2, 'arm'), ('2nd ring 1.6, arm', 1.6, 'arm'), ('2nd ring 1.2, half roll', 1.2, 'roll'), ('cap swing .3, 2nd 1.2 half roll', 1.2, 'both')):
        V, T, W, r1, r2 = lay2(b, D1, [d2 - .2, d2 - .3, d2 - .25, d2 - .1, d2 + .1, d2 + .15, d2 + .1, d2 - .1]); W = W.copy(); W[r1 + r2] = 0; ex = {}; n = len(V)
        if how == 'both': put(ex, 'h', n, r1, 1.0)
        else: W[r1, S_] = .7; W[r1, A_] = .3
        if how == 'arm': W[r2, A_] = 1; mk = None
        else:
            put(ex, 'a', n, r2, 1.0)
            mk = (lambda h: (h.add('a', h.swing(1.0, .5)), h.add('h', h.swing(.3))))
        out[lab] = (V, T, W, ex, r1, mk)
    return out
if __name__ == '__main__':
    L = Lab(); b = L.b; show = ['down', 'forward 30', 'forward 60', 'forward 90', 'forward 120', 'across', 'across low', 'side 90', 'side 140', 'back 40'] + L.names[13:]
    print('least width, % of rest; then cap drift at forward 30/60/90/across; buried % at forward 60/90/across; volume % there')
    print(' ' * 33 + ' '.join(x.replace('forward', 'f').replace('hung, swung', 'hs')[:9].rjust(9) for x in show)); v = []
    for lab, (V, T, W, ex, r, mk) in variants(L).items():
        p, h = L.pose(mk); X = L.skin(V, W, ex, p); w = L.widths(X, T, r, p); f = 100 * np.nanmin(w / w[0], 1); c = L.cap(X, V, r, p); m = SH.Meter(V, T)
        ii = [L.names.index(x) for x in ('forward 60', 'forward 90', 'across')]
        print('%-32s ' % lab + ' '.join('%9.0f' % f[L.names.index(x)] for x in show) + ' | cap ' + ' '.join('%.2f' % c[L.names.index(x)] for x in ('forward 30', 'forward 60', 'forward 90', 'across'))
              + ' | bur ' + ' '.join('%4.1f' % m.buried(X[i], h.J) for i in ii) + ' | vol ' + ' '.join('%+.2f' % m.vol(X[i]) for i in ii), flush=True)
        v.append((lab, X, T))
    if 'sheet' in sys.argv:
        SH.VIEW['sh'] = ('upper_arm.L', 5.4, [(-0.35, 1, -0.15), (-0.5, -1, -0.25)]); SH.VIEW['side'] = ('upper_arm.L', 5.4, [(-1, 0.35, -0.1), (0, 0.35, -1)])
        pick = [x for x in v if x[0] in ('70% shoulder', 'fitted (1st)', 'half turn', 'half turn + stretch', 'follows late + stretch', '2nd ring 1.2, arm', '2nd ring 1.2, half roll', 'cap swing .3, 2nd 1.2 half roll')]
        for k in ('sh', 'side'):
            SH.sheet(os.path.join(PREV, 'hold_%s.png' % k), [(x, k, L.names.index(x)) for x in ('down', 'forward 60', 'forward 90', 'forward 120', 'across', 'side 140', 'hung, swung 90')], pick, SH.centre_of(p), None, 150)
