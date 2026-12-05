"""The chibi and the realistic body in the same hard poses and clip frames, each on its own joints.
  python pose_sheet.py <out prefix>"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'articulation'))
from sheet import *
import copy
D = os.path.join(ROOT, 'Models/unused', os.environ.get('REALISTIC_DATA', 'realistic_6heads_data'))
def bodies():
    b = Body(os.path.join(D, 'base.npz')); r = np.load(os.path.join(D, 'realistic.npz')); hd = np.load(os.path.join(D, 'head.npz'))
    s = copy.copy(b); s.V = r['P']; names = [str(n) for n in r['bones']]
    s.head = {n: r['heads'][names.index(n)] for n in b.bones}; s.tail = {n: r['tails'][names.index(n)] for n in b.bones}
    return b, s, hd, r
RB = {'elbow_half': ('elbow_crease', 'upper_arm', 'forearm', 'hand'), 'knee_half': ('knee_crease', 'thigh', 'shin', 'foot')}
class RPose(Pose):
    """As Pose, with the crease push worked out from this body's own limb length and girth (gain scales the crease's depth)."""
    girth = {'elbow_half': 1.0, 'knee_half': 1.0}
    def rig_helpers(self):
        b = self.b
        for sd in 'LR':
            for h0, r, g, cap in (('elbow_half', 0.8339, b.push[0], b.push[1]), ('knee_half', 1.4915, b.push[2], b.push[3])):
                c0, p0, j0, e0 = RB[h0]; h, c, par, ch, e = (x + '.' + sd for x in (h0, c0, p0, j0, e0))
                self.half(h, par, ch); L = np.linalg.norm(b.head[e] - b.head[ch]); L2 = 4 * L * L
                _, d = self.bend(ch, L, par)
                push = g * r * self.girth[h0] * np.minimum(1 / np.sqrt(np.maximum(1 - d * d / L2, 0.0025)) - 1, cap)
                z = b.M[b.bi[c]][:3, 2]
                self.add(c, self.q[h], par, push=np.einsum('pij,j->pi', qmat(self.q[h]), z) * push[:, None])
def skin(b, p, hd=None, HV=None):
    n = [x for x in b.bones if x in p.q]   # (not the reference points, which carry no skin)
    q, t = p.arrays(n); X = lbs(b.V, b.W[:, [b.bi[x] for x in n]], q, t)
    if hd is None: return X
    W = np.zeros((len(HV), len(n)))
    for k, g in enumerate(hd['groups']): W[:, n.index(str(g))] = hd['W'][:, k]
    W /= W.sum(1, keepdims=True); return np.concatenate([X, lbs(HV, W, q, t)], 1)
SCALE = float(np.load(os.path.join(D, 'realistic.npz'))['scale'])
GIRTH = {'elbow_half': 1.08 * SCALE, 'knee_half': 0.80 * SCALE}   # the crease's depth against the chibi's, as build_key.py's girths there
if __name__ == '__main__':
    b, s, hd, r = bodies(); out = os.path.abspath(sys.argv[1]); T = np.concatenate([b.T, hd['T'] + len(b.V)])
    RPose.girth = {'elbow_half': 1.0, 'knee_half': 1.0}
    names, R, rb = battery(b); pa = RPose(b, R, rb); XA = skin(b, pa, hd, hd['V'])
    RPose.girth = GIRTH; ps = RPose(s, R, rb); XS = skin(s, ps, hd, r['HV'] + hd['key_ShrinkHead'])
    S2 = {'arm': ('upper_arm.L', 12, [(-0.2, 1, -0.25), (-0.3, -1, -0.3)]), 'hip': ('thigh.L', 15, [(-1, 0.25, -0.1), (-0.5, -1, 0.1)]),
          'trunk': ('spine.002', 17, [(-1, 0.1, 0), (0.1, 1, 0)]), 'knee': ('shin.L', 12, [(-1, 0.2, 0), (-0.4, -1, 0)]), 'elbow': ('forearm.L', 7, [(0, 1, 0), (0, 0.2, -1)]),
          'both': ('thigh.L', 17, [(-1, 0.25, -0.1), (0, 1, -0.2)])}
    VIEW.update(S2)
    # elbows bend about the rig's own crease direction, 45, 90 and 135
    base = list(rb); fore = b.head['hand.L'] - b.head['forearm.L']; z = b.M[b.bi['elbow_crease.L']][:3, 2]; ax = np.cross(fore, z); ax /= np.linalg.norm(ax)
    def R1(bone, M):
        o = np.repeat(np.eye(3)[None], len(base), 0)
        for i, n in enumerate(base):
            k = n
            while k:
                if k == bone: o[i] = M; break
                k = b.bones[b.parent[b.bi[k]]] if b.parent[b.bi[k]] >= 0 else None
        return o
    up = b.head['forearm.L'] - b.head['upper_arm.L']
    # the way that brings the hand toward the crease (front of the elbow is the crease bone's z or its opposite)
    crease = b.V[b.W[:, b.bi['elbow_crease.L']] > 0.5].mean(0) - b.head['forearm.L']
    sign = 1 if np.dot(axm(ax, 30) @ fore - fore, crease) > 0 else -1
    EL = np.array([R1('forearm.L', axm(ax, sign * d)) for d in (45, 90, 135)]); KN = np.array([R1('shin.L', axm(np.eye(3)[0], d)) for d in (45, 90, 135)])
    def two(Rx):
        RPose.girth = {'elbow_half': 1.0, 'knee_half': 1.0}; A = RPose(b, Rx, base); XA_ = skin(b, A, hd, hd['V'])
        RPose.girth = GIRTH; B = RPose(s, Rx, base); return A, B, XA_, skin(s, B, hd, r['HV'] + hd['key_ShrinkHead'])
    def draw(file, rows, A, B, XA, XS):
        # each body framed about its own joint
        shift = lambda p, X, kind: X
        cols = []
        for lab, p, X in (('chibi', A, XA), ('realistic', B, XS)):
            Y = X.copy()
            for _, kind, i in rows: Y[i] = X[i] - p.x[VIEW[kind][0]][i]
            cols.append((lab, Y, T))
        sheet(file, rows, cols, lambda k, i: np.zeros(3), None, 300)
    A, B, Xa, Xs = two(EL); draw(out + '_elbow.png', [('elbow %d' % d, 'elbow', i) for i, d in enumerate((45, 90, 135))], A, B, Xa, Xs)
    A, B, Xa, Xs = two(KN); draw(out + '_knee.png', [('knee %d' % d, 'knee', i) for i, d in enumerate((45, 90, 135))], A, B, Xa, Xs)
    pick = lambda *w: [(names[i], kind_of2(names[i]), i) for i in range(len(names)) if names[i].startswith(w)]
    def kind_of2(n): return n.split()[0] if n.split()[0] in S2 else 'trunk' if n.startswith('waist') else 'arm'
    draw(out + '_arm.png', pick('arm'), pa, ps, XA, XS); draw(out + '_hip.png', pick('hip', 'both'), pa, ps, XA, XS)
    draw(out + '_trunk.png', pick('trunk', 'waist'), pa, ps, XA, XS)
