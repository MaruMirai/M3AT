"""A weights file's fit cost (fit.py's) per region, for comparing with the fits' logs.
  [NW_KIND=half] python3 cost_of.py <weights.npz|base> [regions]"""
import sys, numpy as np
from fit import *
b = Body(S + '/%s.npz' % KIND, S + '/K_%s.npz' % KIND); B = Builder(b)
W = b.W0 if sys.argv[1] == 'base' else np.load(sys.argv[1])['W']
class Fixed: weights = staticmethod(lambda P: W)
for r in (sys.argv[2].split(',') if len(sys.argv) > 2 else ['spine', 'neck', 'shoulder', 'hip', 'wrist', 'fingers', 'ankle']):
    C = Cost(b, Fixed, r); c, p = C(None, True); print('%-9s %.4f' % (r, c), p.round(4), flush=True)
