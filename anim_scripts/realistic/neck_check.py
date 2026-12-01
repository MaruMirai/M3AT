"""Whether the closed top of the neck, which should stay inside the head, comes out of it: by ShrinkHead amount, at rest
and with the head bone turned, against the chibi. Prints the vertices outside and how far.  python neck_check.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heads_sheet import *
sys.path.insert(0, os.path.join(ROOT, 'anim_scripts/night_weights'))
from nw import winding32
PLUG = [23, 24, 25, 111, 112, 113, 114, 291, 292, 293, 294]   # the top ring (and the cap's middle)
turns = [('rest', None), ('turned 60', ([0, 0, 1], 60)), ('down 20', ([1, 0, 0], 20)), ('down 35', ([1, 0, 0], 35)), ('up 35', ([1, 0, 0], -35)), ('tilted 25', ([0, 1, 0], 25))]
base = [n for n in b.bones if not is_helper(n)]; R = np.repeat(np.eye(3)[None, None], len(turns), 0).repeat(len(base), 1)
for i, (_, t) in enumerate(turns):
    if t: R[i, base.index('spine.006')] = axm(*t)
def far(P, V, T):   # to the nearest of many points on the head (good enough for a report)
    c = V[T]; pts = np.concatenate([c.mean(1), c.reshape(-1, 3), (c[:, 0] + c[:, 1]) / 2, (c[:, 1] + c[:, 2]) / 2, (c[:, 0] + c[:, 2]) / 2]); return np.linalg.norm(pts - P, axis=1).min()
n = len(b.V)
who = [('chibi', b, hd['V'], ONE, (0, 0.5, 1, 1.1)), ('chibi Hulk', shaped(b, 'Hulk'), hd['V'], ONE, (1,))]
who += [('realistic ' + ' '.join(k for k, _ in m), stacked(b, s, L, m, 'chosen'), r['HV'], GIRTH, (0, 0.5, 0.68, 1, 1.1, 1.22)) for m in ([], [('Fat', 1)], [('Hulk', 1)], [('Female', 1)], [('Thin', 1)])]
for lab, body, HV0, g, amounts in who:
    print('--', lab)
    for sh in amounts:
        X = posed(body, R, base, HV0 + sh * SH, g)
        for i, (t, _) in enumerate(turns):
            w = np.array(winding32(X[i, n:], hd['T'], X[i][PLUG])); bad = [p for p, x in zip(PLUG, w) if abs(x) < 0.5]
            if bad: print('%-14s shrink %.2f %-9s' % (lab, sh, t), [(p, round(float(far(X[i][p], X[i, n:], hd['T'])), 2)) for p in bad if p not in (111, 112, 113, 114)])
