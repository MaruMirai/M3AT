"""Before | after (the built file's dump) on the basic body, Fat, Hulk, Female and Thin.  python shapes.py"""
from common import *
import sheet as SH
SH.VIEW['sh'] = ('upper_arm.L', 5.4, [(-0.35, 1, -0.15), (-0.5, -1, -0.25)])
SH.VIEW['shb'] = ('upper_arm.L', 8.5, [(-0.35, 1, -0.15), (-0.5, -1, -0.25)])
A, N = body(), body('v2_after.npz')
def posed(b):
    n, R, rb = poses(b); p = Pose(b, R, rb); dn = [x for x, d in zip(b.bones, b.deform) if d]; q, t = p.arrays(dn)
    return lbs(b.V, b.W[:, [b.bi[x] for x in dn]], q, t), p, n
def squashed(X, T, X0):
    """Faces squashed to under 2% of their rest area (turned-over faces are not counted)."""
    ar = lambda P: np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)
    return int((ar(X) < 0.02 * ar(X0)).sum())
for shape in ('basic', 'Fat', 'Hulk', 'Female', 'Thin'):
    v = []; meters = []
    for lab, b in (('before', A), ('full ring', N)):
        bb = b if shape == 'basic' else shaped(b, shape); X, p, n = posed(bb); v.append((shape + ', ' + lab, X, bb.T)); meters.append((SH.Meter(bb.V, bb.T), bb)); cen = p
    def note(k, i):
        m, bb = meters[k]; X = v[k][1]
        return 'volume %+.2f%%, buried %.1f%%, squashed faces %d' % (m.vol(X[i]), m.buried(X[i], bb.head['upper_arm.L']), squashed(X[i], bb.T, X[0]))
    kind = 'shb' if shape in ('Fat', 'Hulk') else 'sh'
    names = ['down', 'forward 60', 'forward 90', 'forward 120', 'across', 'side 90', 'side 140', 'back 40']
    SH.sheet(os.path.join(PREV, 'built_%s.png' % shape), [(x, kind, n.index(x)) for x in names], v, SH.centre_of(cen), note, 210)
    for x in names: print('%-7s %-12s %s | %s' % (shape, x, note(0, n.index(x)), note(1, n.index(x))))
