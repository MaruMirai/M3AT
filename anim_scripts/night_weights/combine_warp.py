"""The night weights: the cleaned auto weights (clean.py) warped joint by joint with every region's fitted warp
(warpfit.py), written with the frozen rings to keep.
  python3 combine_warp.py <clean.npz> <warp params dir> <out.npz> [regions to leave out]"""
import numpy as np, sys, json, os
from warp import *
b = Body(S + '/base.npz', S + '/K_base.npz'); B = Builder(b); W0 = np.load(sys.argv[1])['W']
skip = sys.argv[4].split(',') if len(sys.argv) > 4 else []
P = {}
for r in JOINTS:
    f = os.path.join(sys.argv[2], r + '.json')
    if r in skip or not os.path.exists(f): print('no warp for', r); continue
    P.update(json.load(open(f)))
W = Warper(b, B, W0).weights(P); W[W < 1e-3] = 0; W /= W.sum(1, keepdims=True)
np.savez(sys.argv[3], W=W, names=np.array(b.deform), keep=np.where(B.frozen)[0], P=json.dumps(P))
print('written', sys.argv[3], {k: np.round(v, 2).tolist() for k, v in P.items()})
