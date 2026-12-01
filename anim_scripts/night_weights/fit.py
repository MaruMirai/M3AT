"""Fits one region's cuts (build.py) against the game's poses: for each of the region's poses (its joints alone as the
clips bend them, and the whole clip frames), the share of its surface buried in the body, faces turned over, the body's
volume change (the isolated poses) and edge stretch. Nelder-Mead from the given start.
  python3 fit.py <region> <params.json in> <params.json out> [iters] [shapes]"""
import numpy as np, sys, json, time
from build import *
REG = {'spine': (['spine.001', 'spine.002', 'spine.003'], ['spine', 'breast', 'hip', 'shoulder', 'neck']),
       'neck': (['spine.004', 'spine.005', 'spine.006'], ['neck', 'shoulder', 'spine', 'breast']),
       'shoulder': (['shoulder', 'upper_arm'], ['shoulder', 'breast', 'spine', 'neck', 'elbow']),
       'hip': (['hip'], ['hip', 'spine', 'knee']),
       'wrist': (['wrist'], ['wrist', 'fingers', 'elbow']),
       'fingers': (['fingers', 'fingers2', 'thumb', 'thumb2'], ['fingers', 'wrist']),
       'ankle': (['ankle', 'toe'], ['ankle', 'knee']),
       'hiph': (['hip', 'hip_h'], ['hip', 'spine', 'knee']),
       'shoulderh': (['shoulder', 'upper_arm', 'arm_h'], ['shoulder', 'breast', 'spine', 'neck', 'elbow'])}
POSEREG = {'breast': 'shoulder'}
import os
KIND = os.environ.get('NW_KIND', 'base')   # base: the rig as it is (plus thumbs); half: with the half-turn helpers
class Cost:
    def __init__(self, b, B, region, shapes=('',)):
        self.b, self.B = b, B; self.keys, self.zones = REG[region]
        self.m = Meter(b, 4.0); self.region = region
        n = b.names
        pr = region.rstrip('h') if region.endswith('h') and region != 'hip' else region
        self.iso = [i for i, x in enumerate(n) if x.startswith('iso:%s:' % pr)]
        self.full = [i for i, x in enumerate(n) if x.startswith('%s:' % pr)]
        self.shapes = [(s, b.V + (b.keys[s] if s else 0)) for s in shapes]
        self.vol0 = {s: volume(V0, b.T) for s, V0 in self.shapes}
    def __call__(self, P, detail=False):
        W = self.B.weights(P); tot = 0; parts = np.zeros(4); n = 0
        for s, V0 in self.shapes:
            X = self.b.skin(W, poses=self.iso + self.full, V=V0)
            for k, p in enumerate(self.iso + self.full):
                res = self.m.measure(W, X[k], p, self.zones, V0)
                j = k if k < len(self.iso) else k - len(self.iso)
                wt = 0.5 if j < 12 else 1.0          # the 12 hardest frames count half, the typical ones whole
                dv = 100 * (volume(X[k], self.b.T) / self.vol0[s] - 1) if k < len(self.iso) else 0.0
                for zi, z in enumerate(self.zones):
                    if z not in res: continue
                    bur, tur, st = res[z]; zw = wt * (1.0 if zi == 0 else 0.5)   # the region's own zone whole, its neighbours half
                    vol = 0.03 * abs(dv) * (zi == 0)
                    parts += zw * np.array([bur, 0.01 * tur, vol, 0.3 * st]); n += zw
        parts /= n
        return (parts.sum(), parts) if detail else parts.sum()
HARM = {'shoulder', 'upper_arm', 'fingers', 'thumb', 'hip'}
def bounds(k):
    """Lower and upper bounds of a cut's parameters (c0 c1 [c2] logw0 w1 [w2])."""
    if k.startswith('spine'):
        return [-1.0, -0.8, np.log(0.2), -0.7], [1.0, 0.8, np.log(3.0), 0.7]
    if k in ('hip_h', 'arm_h'):
        return [0.0, -0.6, -0.6], [1.0, 0.6, 0.6]
    if k in HARM:
        return [0.05, -0.3, -0.3, np.log(0.05), -0.7, -0.7], [0.95, 0.3, 0.3, np.log(1.0), 0.7, 0.7]
    return [-0.8, -0.5, -0.5, np.log(0.1), -0.7, -0.7], [0.8, 0.5, 0.5, np.log(2.0), 0.7, 0.7]
def penalty(P, keys):
    pen = 0.0
    for k in keys:
        lo, hi = bounds(k); x = np.array(P[k])
        pen += 10 * (np.clip(np.array(lo) - x, 0, None) ** 2 + np.clip(x - np.array(hi), 0, None) ** 2).sum()
    return pen
def pack(P, keys): return np.concatenate([P[k] for k in keys])
def unpack(P, keys, x):
    Q = {k: list(v) for k, v in P.items()}; i = 0
    for k in keys: Q[k] = list(x[i:i + len(P[k])]); i += len(P[k])
    return Q
def nelder_mead(f, x0, step, iters=300, log=None):
    n = len(x0); X = [x0] + [x0 + np.eye(n)[i] * step[i] for i in range(n)]; F = [f(x) for x in X]
    for it in range(iters):
        o = np.argsort(F); X = [X[i] for i in o]; F = [F[i] for i in o]
        if log and it % 20 == 0: log(it, F[0])
        c = np.mean(X[:-1], 0); xr = c + (c - X[-1]); fr = f(xr)
        if fr < F[0]:
            xe = c + 2 * (c - X[-1]); fe = f(xe)
            X[-1], F[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < F[-2]: X[-1], F[-1] = xr, fr
        else:
            xc = c + 0.5 * (X[-1] - c); fc = f(xc)
            if fc < F[-1]: X[-1], F[-1] = xc, fc
            else:
                for i in range(1, n + 1): X[i] = X[0] + 0.5 * (X[i] - X[0]); F[i] = f(X[i])
        if np.std(F) < 1e-5: break
    o = np.argmin(F); return X[o], F[o]
if __name__ == '__main__':
    region, pin, pout = sys.argv[1:4]; iters = int(sys.argv[4]) if len(sys.argv) > 4 else 200
    shapes = sys.argv[5].split(',') if len(sys.argv) > 5 else ['']
    shapes = ['' if s == 'Basis' else s for s in shapes]
    b = Body(S + '/%s.npz' % KIND, S + '/K_%s.npz' % KIND); B = Builder(b)
    P = {k: list(v) for k, v in START.items()}
    if pin != 'start': P.update({k: list(v) for k, v in json.load(open(pin)).items()})
    C = Cost(b, B, region, shapes); keys = C.keys
    t = time.time(); c0, p0 = C(P, True); print(region, 'start %.4f' % c0, p0.round(4), '(%.1fs an eval)' % (time.time() - t), flush=True)
    step = np.concatenate([[0.12 if j < 3 else 0.3 for j in range(len(P[k]))] if len(P[k]) == 6 else
                           ([0.25, 0.25, 0.3, 0.3] if len(P[k]) == 4 else [0.25, 0.2, 0.2]) for k in keys])
    f = lambda x: C(unpack(P, keys, x)) + penalty(unpack(P, keys, x), keys)
    x = pack(P, keys)
    for rs in range(3):
        x, fx = nelder_mead(f, x, step * (0.6 ** rs), iters, lambda it, v: print('  round %d it %d %.4f' % (rs, it, v), flush=True))
    Q = unpack(P, keys, x); c1, p1 = C(Q, True)
    print(region, 'fit %.4f' % c1, p1.round(4), {k: np.round(Q[k], 3).tolist() for k in keys}, flush=True)
    json.dump(Q, open(pout, 'w'), indent=1)
