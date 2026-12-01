"""Half-turn helpers (add_halfbones.py) on top of any weights: at each vertex round the hip, a share
H = a(angle round the thigh) * 4 t (1 - t) of its weight moves onto hip_half.X, t being its thigh share; round the
shoulder the same with arm_half.X and the upper arm's share (against the shoulder bone and trunk). a = a0 + a1 cos + a2
sin of the angle round the bone (0 at the front), fitted with fit.py's cost on the half rig.
  NW_KIND=half python3 halfclean.py <weights.npz (made on the base rig)> <out dir> [iters]"""
import numpy as np, sys, json, os
from fit import *
b = Body(S + '/half.npz', S + '/K_half.npz'); B = Builder(b)
src = np.load(sys.argv[1]); names = list(src['names']); W0 = np.zeros((len(b.V), len(b.deform)))
for j, n in enumerate(names): W0[:, b.bi[n]] = src['W'][:, j]
out = sys.argv[2]; os.makedirs(out, exist_ok=True); iters = int(sys.argv[3]) if len(sys.argv) > 3 else 120
def halves(P, W=W0):
    """Both sides' shares worked out from the same weights and moved together (in turn, the middle line's vertices,
    which carry both thighs, came out lopsided); where the two sides' shares add past 1 they are scaled to 1."""
    W = W.copy(); n = len(b.V)
    for hb, lim, th, key in (('hip_half.', 'thigh.', B.theta('thigh.L'), 'hip_h'), ('arm_half.', 'upper_arm.', B.theta('upper_arm.L'), 'arm_h')):
        Hs = {}
        for s in 'LR':
            m = B.mi if s == 'R' else np.arange(n)
            t = W[:, b.bi[lim + s]]
            a = np.clip(P[key][0] + P[key][1] * np.cos(th[m]) + P[key][2] * np.sin(th[m]), 0, 1)
            Hs[s] = a * 4 * t * (1 - t) * (np.abs(b.V[:, 0]) > 0.05) * ~B.frozen   # the knees' low-thigh ring is part thigh: left as tuned
        tot = Hs['L'] + Hs['R']; k = np.where(tot > 1, 1 / np.maximum(tot, 1e-9), 1.0)
        W = (1 - tot * k)[:, None] * W
        for s in 'LR': W[:, b.bi[hb + s]] += Hs[s] * k
    return W
class Half:
    weights = staticmethod(halves)
P = {'hip_h': [0.5, 0, 0], 'arm_h': [0.5, 0, 0]}
for region, key in (('hiph', 'hip_h'), ('shoulderh', 'arm_h')):
    C = Cost(b, Half, region)
    c0, p0 = C(P, True); print(region, 'start', round(c0, 4), p0.round(4), flush=True)
    f = lambda x: C({**P, key: list(x)}) + penalty({key: list(x)}, [key])
    x = np.array(P[key], float)
    for rs in range(2):
        x, fx = nelder_mead(f, x, np.array([0.25, 0.2, 0.2]) * 0.6 ** rs, iters)
    P[key] = list(x); c1, p1 = C(P, True); print(region, 'fit', round(c1, 4), p1.round(4), np.round(x, 3).tolist(), flush=True)
json.dump(P, open(os.path.join(out, 'P.json'), 'w'))
W = halves(P); np.savez(os.path.join(out, 'W.npz'), W=W, names=np.array(b.deform), keep=np.where(B.frozen)[0])
print('written', out)
