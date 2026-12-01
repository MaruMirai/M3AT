"""Fits warp.py's parameters for one region's joints from the identity (the weights as they are), with fit.py's cost.
  [NW_KIND=half] python3 warpfit.py <region> <weights.npz> <params.json in|none> <params.json out> [iters]"""
import numpy as np, sys, json
from fit import *
from warp import Warper, JOINTS
region, wfile, pin, pout = sys.argv[1:5]; iters = int(sys.argv[5]) if len(sys.argv) > 5 else 150
b = Body(S + '/%s.npz' % KIND, S + '/K_%s.npz' % KIND); B = Builder(b)
src = np.load(wfile); W0 = np.zeros((len(b.V), len(b.deform)))
for j, n in enumerate(src['names']): W0[:, b.bi[n]] = src['W'][:, j]
w = Warper(b, B, W0); P = json.load(open(pin)) if pin != 'none' else {}
joints = JOINTS[region]; C = Cost(b, w, region)
def unpackw(x):
    Q = dict(P)
    for i, j in enumerate(joints):
        q = list(x[4 * i:4 * i + 4])
        if j.startswith('spine'): q[2] = 0.0
        Q[j] = q
    return Q
def pen(x):
    x = np.asarray(x).reshape(-1, 4); lo = np.array([-3, -2, -2, np.log(0.4)]); hi = np.array([3, 2, 2, np.log(4)])
    return 10 * ((np.clip(lo - x, 0, None) ** 2).sum() + (np.clip(x - hi, 0, None) ** 2).sum())
x = np.concatenate([P.get(j, [0, 0, 0, 0]) for j in joints]).astype(float)
c0, p0 = C(unpackw(x), True); print(region, 'start %.4f' % c0, p0.round(4), flush=True)
f = lambda x: C(unpackw(x)) + pen(x)
step = np.tile([0.6, 0.4, 0.4, 0.3], len(joints))
for rs in range(3):
    x, fx = nelder_mead(f, x, step * 0.6 ** rs, iters, lambda it, v: print('  round %d it %d %.4f' % (rs, it, v), flush=True))
Q = unpackw(x); c1, p1 = C(Q, True)
print(region, 'fit %.4f' % c1, p1.round(4), {j: np.round(Q[j], 3).tolist() for j in joints}, flush=True)
json.dump({j: list(map(float, Q[j])) for j in joints}, open(pout, 'w'), indent=1)
