"""Fat, Hulk and Female: the old fan | the fitted ring | 70% shoulder | 50 / 50 (the built files' dumps)."""
from common import *
import sheet as SH
F = [('old fan', 'v2_before.npz'), ('fitted', 'v2_after.npz'), ('70% shoulder', 'v2_after_70shoulder.npz'), ('50 / 50', 'v2_after_50shoulder.npz')]
SH.VIEW['sh'] = ('upper_arm.L', 8.0, [(-0.35, 1, -0.15), (-0.5, -1, -0.25)])
for shape in ('Fat', 'Hulk', 'Female'):
    v = []
    for lab, f in F:
        b = shaped(body(f), shape); n, R, rb = poses(b); p = Pose(b, R, rb); dn = [x for x, d in zip(b.bones, b.deform) if d]; q, t = p.arrays(dn)
        X = lbs(b.V, b.W[:, [b.bi[x] for x in dn]], q, t); v.append((shape + ', ' + lab, X, b.T)); m = SH.Meter(b.V, b.T)
        print(shape, lab, '  '.join('%s vol %+.2f bur %.1f' % (x, m.vol(X[n.index(x)]), m.buried(X[n.index(x)], b.head['upper_arm.L'])) for x in ('down', 'forward 60', 'forward 90', 'across')))
    SH.sheet(os.path.join(PREV, 'weighted_%s.png' % shape), [(x, 'sh', n.index(x)) for x in ('down', 'forward 60', 'forward 90', 'forward 120', 'across', 'side 140')], v, SH.centre_of(p), None, 200)
