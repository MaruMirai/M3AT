"""How the body's other keys stack on the realistic body: plain (their chibi moves as they are), and carried: each
vertex's move scaled along and across its bones as the realistic frame scales those bones (the linear part of the
frame's matrices, skinned by the body's own weights, as Frames.cs's FramedMoves skins a garment).
  python stack.py <out prefix>"""
import os, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pose_sheet import *

def frame(b, s):
    """Per bone its 3x3 linear part: along the bone the joints' length ratio, across it the flesh's girth ratio."""
    L = {}; G = {}
    for n in b.bones:
        i = b.bi[n]; A = b.M[i][:3, :3]; A = A / np.linalg.norm(A, axis=0); u = A[:, 1]
        o0, o1 = b.tail[n] - b.head[n], s.tail[n] - s.head[n]
        along = np.linalg.norm(o1) / max(np.linalg.norm(o0), 1e-6)
        w = b.W[:, i]; across = None
        if w.sum() > 2:
            def off(V, h): d = V - h; return d - np.outer(d @ u, u)
            a0, a1 = off(b.V, b.head[n]), off(s.V, s.head[n]); m0, m1 = np.average(a0, 0, w), np.average(a1, 0, w)
            across = np.sqrt((w @ ((a1 - m1) ** 2).sum(1)) / (w @ ((a0 - m0) ** 2).sum(1)))
        G[n] = (along, across)
    for n in b.bones:   # a helper as its limb
        al, ac = G[n]
        if n.startswith('spine.006'): al = ac = 1.0   # the head is only moved
        if is_helper(n): al = np.mean([G[k + n[-2:]][0] for k in (('upper_arm', 'forearm') if n.startswith('elbow') else ('thigh', 'shin'))])
        if n.startswith('pelvis'): al = 1.0
        if ac is None: ac = 1.0
        A = b.M[b.bi[n]][:3, :3]; A = A / np.linalg.norm(A, axis=0); u = A[:, 1]
        L[n] = ac * np.eye(3) + (al - ac) * np.outer(u, u); G[n] = (al, ac)
    return L, G

def carried(b, L, D):
    A = np.einsum('vb,bij->vij', b.W, np.array([L[n] for n in b.bones])); return np.einsum('vij,vj->vi', A, D)

def stacked(b, s, L, mix, how):
    """The realistic body with keys on top, and its joints moved with the flesh round them."""
    o = copy.copy(s); o.V = s.V.copy(); o.head = dict(s.head)
    for k, a in mix:
        D = b.keys[k]
        if how == 'carried' or (how == 'chosen' and k in CARRY): D = carried(b, L, D)
        if how == 'chosen' and k in OWN: D = OWN[k]
        D = D * a
        o.V = o.V + D
        for n in o.head: o.head[n] = o.head[n] + anchored(s.V, D, s.head[n])
    return o
_own = np.load(os.path.join(D, 'realistic_own.npz')); OWN = {k: _own[k] for k in _own.files}
CARRY = ('Thin',)   # through the frame; Fat, Hulk and Pregnant have their own (OWN), the rest are added as they are
MIXES = [('realistic', []), ('Fat', [('Fat', 1)]), ('Hulk', [('Hulk', 1)]), ('Thin', [('Thin', 1)]), ('Male', [('Male', 1)]), ('Female', [('Female', 1)]),
         ('Female + Fat', [('Female', 1), ('Fat', 1)]), ('Male + Hulk', [('Male', 1), ('Hulk', 1)]), ('Pregnant', [('Female', 1), ('Pregnant', 1)]),
         ('Hands_Pig', [('Hands_Pig', 1)]), ('ElongatedFingers', [('ElongatedFingers', 1)]), ('WebbedPhalanges', [('WebbedPhalanges', 1)])]
if __name__ == '__main__':
    out = os.path.abspath(sys.argv[1]); b, s, hd, r = bodies(); L, G = frame(b, s); T = np.concatenate([b.T, hd['T'] + len(b.V)])
    for n in ('spine', 'spine.001', 'spine.002', 'spine.003', 'spine.004', 'shoulder.L', 'upper_arm.L', 'forearm.L', 'hand.L', 'pelvis.L', 'thigh.L', 'shin.L', 'foot.L', 'toe.L'):
        print('%-12s along %.2f across %.2f' % (n, *G[n]))
    VIEW.update({'b': ('', 34.5, [(0, 1, 0), (-1, 0.35, 0)]), 'h': ('', 4.2, [(0, 1, -.2), (0, -.4, -1)])})
    def cols(mix):
        c = b.V + sum((b.keys[k] * a for k, a in mix), np.zeros_like(b.V))
        return [np.concatenate([c, hd['V']])] + [np.concatenate([stacked(b, s, L, mix, h).V, r['HV'] + hd['key_ShrinkHead']]) for h in ('plain', 'carried', 'chosen')]
    body = MIXES[:9]; hands = MIXES[9:]
    for part, rows in ((1, body[:5]), (2, body[5:])):
        X = [cols(m) for _, m in rows]
        sheet(out + '_body_%d.png' % part, [(n, 'b', i) for i, (n, _) in enumerate(rows)], [(l, np.array([x[k] for x in X]), T) for k, l in enumerate(('on the chibi', 'plain stack', 'carried through the frame', 'chosen (own or carried key)'))],
              lambda k, i: np.array([0, 0, 16.2]), None, 330)
    X = [cols(m) for _, m in hands]; mids = [b.head['hand.L']] + [s.head['hand.L']] * 3
    X = [[x[k] - mids[k] - 1.0 * (b.tail['hand.L'] - b.head['hand.L']) for k in range(4)] for x in X]
    sheet(out + '_hands.png', [(n, 'h', i) for i, (n, _) in enumerate(hands)], [(l, np.array([x[k] for x in X]), T) for k, l in enumerate(('on the chibi', 'plain stack', 'carried through the frame', 'chosen (own or carried key)'))],
          lambda k, i: np.zeros(3), None, 330)
