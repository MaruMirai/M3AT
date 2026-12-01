"""The night weights: the cleaned auto weights (clean.py) everywhere but the hands, which take build.py's fitted cuts
(wrist, fingers, thumb: they beat the auto weights by the fit's measures; elsewhere the auto weights did as well or
better). The hand's part starts past the elbow's frozen rings (its wrist ring is the forearm's next one), so the two
meet where nothing is shared.
  python3 hybrid.py <clean.npz> <out.npz> <params.json> ..."""
import numpy as np, sys, json
from build import *
b = Body(S + '/base.npz', S + '/K_base.npz'); B = Builder(b)
Wc = np.load(sys.argv[1])['W']
P = {k: list(v) for k, v in START.items()}
for f in sys.argv[3:]:
    Q = json.load(open(f))
    for k in ('wrist', 'fingers', 'fingers2', 'thumb', 'thumb2'):
        if k in Q and f.split('/')[-1].split('.')[0] in ('wrist', 'fingers', 'P'): P[k] = Q[k]
Wb = B.weights(P)
hand = (b.V[:, 0] > 0) & (B.s_elbow > 1.0); hand = hand | hand[B.mi]
W = np.where(hand[:, None], Wb, Wc)
np.savez(sys.argv[2], W=W, names=np.array(b.deform), keep=np.where(B.frozen)[0], P=json.dumps(P))
print('hand vertices from the fitted cuts:', int(hand.sum()), {k: np.round(P[k], 3).tolist() for k in ('wrist', 'fingers', 'thumb')})
