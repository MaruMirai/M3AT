"""Merges each region's fitted cuts (fit.py outputs) into one parameter set and writes its weights.
  python3 combine.py <dir with region .json files> <out params.json> <out weights.npz>"""
import json, sys, os, numpy as np
from build import *
from fit import REG
d, pout, wout = sys.argv[1:4]
P = {k: list(v) for k, v in START.items()}
for r, (keys, _) in REG.items():
    f = os.path.join(d, r + '.json')
    if os.path.exists(f):
        Q = json.load(open(f))
        for k in keys: P[k] = Q[k]
    else: print('no fit for', r, '- start values')
json.dump(P, open(pout, 'w'), indent=1)
kind = sys.argv[4] if len(sys.argv) > 4 else 'base'
b = Body(S + '/%s.npz' % kind, S + '/K_%s.npz' % kind); B = Builder(b); W = B.weights(P)
np.savez(wout, W=W, names=np.array(b.deform), keep=np.where(B.frozen)[0])
print('weights written', wout)
