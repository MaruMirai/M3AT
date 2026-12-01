"""Warps a set of weights joint by joint: at each joint, t = a vertex's share on the child's side (the child bone and
everything below it); logit(t') = k (logit(t) - c), with the shift c = c0 + c1 cos + c2 sin of the angle round the child
bone (0 at the front) and the sharpness k = exp(lk). The child side's weights are scaled by t'/t, the rest by
(1 - t')/(1 - t). k = 1, c = 0 leaves the weights as they are, so a fit from there starts at the weights it warps and
keeps their smooth layout (the auto weights', cleaned). Joints from the trunk out; the left side's parameters, the right
side the mirror; the elbows' and knees' frozen rings untouched.
  python3 warp.py <weights.npz> <params.json> <out.npz>"""
import numpy as np, sys, json, re
from build import *
JOINTS = {'spine': ['spine.001', 'spine.002', 'spine.003'], 'neck': ['spine.004', 'spine.006'],
          'shoulder': ['shoulder.L', 'upper_arm.L'], 'hip': ['thigh.L'], 'wrist': ['hand.L'],
          'fingers': ['hand.L.001', 'hand.L.002', 'thumb.L', 'thumb.L.001'], 'ankle': ['foot.L', 'toe.L']}
ORDER = sum(JOINTS.values(), [])
def flip(n): return re.sub(r'\.([LR])(?=$|\.)', lambda m: '.' + {'L': 'R', 'R': 'L'}[m.group(1)], n)
class Warper:
    def __init__(self, b, B, W):
        self.b, self.B = b, B; self.W = W
        par = {}   # each deforming bone's parent among the deforming bones
        d = np.load(S + '/base.npz'); names = list(d['deform']); parents = list(d['parent'])
        self.sub = {}
        kids = {}
        for n, p in zip(names, parents): kids.setdefault(p, []).append(n)
        def subtree(n):
            out = [n]
            for k in kids.get(n, []): out += subtree(k)
            return out
        for j in ORDER:
            for s in (j, flip(j)):
                self.sub[s] = [b.bi[x] for x in subtree(s) if x in b.bi]
        self.th = {j: B.theta(j if not j.startswith('spine') else j, (0, -1, 0) if not j.startswith('toe') else (0, 0, 1)) for j in ORDER}
    def weights(self, P):
        b, B = self.b, self.B; W = self.W.copy()
        for j in ORDER:
            p = P.get(j)
            if p is None or (abs(p[0]) + abs(p[1]) + abs(p[2]) + abs(p[3]) < 1e-9): continue
            for s in ((j,) if j.startswith('spine') else (j, flip(j))):
                th = self.th[j] if s == j else self.th[j][B.mi]
                c = p[0] + p[1] * np.cos(th) + p[2] * np.sin(th)
                k = np.exp(p[3])
                idx = self.sub[s]; t = W[:, idx].sum(1)
                mid = (t > 1e-6) & (t < 1 - 1e-6) & ~B.frozen
                tt = np.clip(t[mid], 1e-6, 1 - 1e-6)
                t2 = 1 / (1 + np.exp(-k * (np.log(tt / (1 - tt)) - c[mid])))
                rest = [i for i in range(W.shape[1]) if i not in idx]
                Wm = W[mid]
                Wm[:, idx] *= (t2 / tt)[:, None]; Wm[:, rest] *= ((1 - t2) / (1 - tt))[:, None]
                W[mid] = Wm
        perm = [b.bi[flip(n)] for n in b.deform]
        return 0.5 * (W + W[B.mi][:, perm])   # the middle line's vertices, warped by both sides in turn, made symmetric
if __name__ == '__main__':
    b = Body(S + '/base.npz', S + '/K_base.npz'); B = Builder(b); W0 = np.load(sys.argv[1])['W']
    P = json.load(open(sys.argv[2])); W = Warper(b, B, W0).weights(P)
    np.savez(sys.argv[3], W=W, names=np.array(b.deform), keep=np.where(B.frozen)[0])
