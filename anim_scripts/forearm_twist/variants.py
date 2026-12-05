"""The forearm's rings and weights to try, in numpy: the left arm of a dumped body (its 888 triangle mesh), n new rings
cut across the bare tube from the elbow's lower ring to the wrist's, each on the edges along the arm."""
from armroll import *
import copy
LOW = [300, 293, 294, 438, 439, 440, 298, 299]; WRIST = [308, 301, 302, 303, 304, 305, 306, 307]   # in step round the arm
HALF = [294, 297, 298, 299, 438, 439, 440]; CREASE = [293, 300]; BACK = [295, 296]
UPPER = [434, 409, 413, 429, 430, 431, 432, 433]; RINGA = [300, 293, 294, 295, 296, 297, 298, 299]
NEW = ['arm_mid', 'arm_roll', 'elbow_half2', 'elbow_crease2', 'wrist_mid', 'fore_roll1', 'fore_roll2', 'fore_roll3']
def middle(P):
    c0 = P.mean(0); Q = np.roll(P, -1, 0); w = np.linalg.norm(np.cross(P - c0, Q - c0), axis=1); return (w[:, None] * (P + Q + c0)).sum(0) / (3 * w.sum())
def pivot(b, t):
    h, e = b.head['forearm.L'], b.head['hand.L']; a = (e - h) / np.linalg.norm(e - h); off = lambda p: (p - h) - ((p - h) @ a) * a
    return h + t * (e - h) + (1 - t) * (off(middle(b.V[LOW])) - off(middle(b.V[WRIST])))
class Var:
    """ts: where the forearm's new rings go (shares of the way down), us: the upper arm's."""
    def __init__(s, b, ts=(), us=()):
        s.b, s.ts, s.us = b, list(ts), list(us); s.V, s.keys, s.T = b.V, dict(b.keys), [tuple(t) for t in b.T]
        s.names = list(b.bones) + NEW; s.W = np.zeros((len(s.V), len(s.names))); s.W[:, :len(b.bones)] = b.W
        s.rings, s.urings = s.cut(LOW, WRIST, s.ts), s.cut(UPPER, RINGA, s.us); s.T = np.array(s.T)
    def cut(s, A, B, ts):
        if not ts: return []
        n = len(s.V); rings = [list(range(n + 8 * i, n + 8 * i + 8)) for i in range(len(ts))]; lerp = lambda X: np.concatenate([X] + [(1 - t) * X[A] + t * X[B] for t in ts])
        sa, sb = set(A), set(B); old = [t for t in s.T if set(t) <= sa | sb and set(t) - sb and set(t) - sa and not (set(t) <= sa or set(t) <= sb)]
        assert len(old) == 16, len(old); s.T = [t for t in s.T if t not in old]; edges = {tuple(sorted((t[i], t[i - 1]))) for t in old for i in range(3)}
        V0 = s.V; s.V = lerp(s.V); s.keys = {k: lerp(d) for k, d in s.keys.items()}; s.W = lerp(s.W); rows = [A] + rings + [B]; new = []
        t0 = next(t for t in old if t[0] in sa and t[1] in sa or t[1] in sa and t[2] in sa or t[2] in sa and t[0] in sa)
        for j in range(8):
            k = (j + 1) % 8; d = tuple(sorted((A[j], B[k]))) in edges; assert d != (tuple(sorted((A[k], B[j]))) in edges), j
            for r0, r1 in zip(rows, rows[1:]): new += ((r0[j], r1[k], r0[k]), (r0[j], r1[j], r1[k])) if d else ((r0[j], r1[j], r0[k]), (r0[k], r1[j], r1[k]))
        i, j = next((t0[i], t0[(i + 1) % 3]) for i in range(3) if t0[i] in sa and t0[(i + 1) % 3] in sa)   # an edge of A, the way the old faces run
        if not any((t[q], t[(q + 1) % 3]) == (i, j) for t in new for q in range(3)): new = [t[::-1] for t in new]
        assert any((t[q], t[(q + 1) % 3]) == (i, j) for t in new for q in range(3)); s.T += new; return rings
    def set(s, vs, **w):
        for v in np.atleast_1d(vs):
            s.W[v] = 0
            for n, x in w.items(): s.W[v, s.names.index(n.replace('_L', '.L') if n.endswith('_L') else n)] = x
    def pose(s, K, kn, o=SET, shares=None):
        """The posed skin [P, V, 3] from pose_all's K, the new helpers' turns worked out here."""
        b, K = s.b, K.astype(float); ki = {n: i for i, n in enumerate(kn)}; g = lambda n: K[:, ki[n], :, :3]
        at = lambda n, p: np.einsum('pij,j->pi', K[:, ki[n]], np.append(p, 1)); H = b.head; R = arm(b, 'L', g('blade.L'), g('upper_arm.L'), g('forearm.L'), g('hand.L'), o); a = R['a']
        E, Wr = at('forearm.L', H['forearm.L']), at('hand.L', H['hand.L']); P = len(K); out = {}
        def put(n, q, rest, x): out[n] = np.concatenate([q, (x - np.einsum('pij,j->pi', q, rest))[..., None]], -1)
        # the upper arm's ring: t of the way along the twist from the shoulder's ring (half the arm's roll, crossing over
        # from 40 to 170 as build_hold.py's does, where the roll's angle jumps) to the elbow's
        c = H['upper_arm.L']; v = tw(g('blade.L'), g('upper_arm.L'), R['u']); w = np.where(v < 170, v, v - 360); t = s.us[0] if s.us else .5
        more = R['phi'] + R['up']; m = (.5 + .5 * t) * (np.minimum(w, 40) + (-190 - 40) * smooth(w, 40, 170)) + t * more; tq = v + more - m
        put('arm_mid', R['arm_roll'] @ rotv(R['u'], -tq), c, at('upper_arm.L', c)); put('arm_roll', R['arm_roll'], H['upper_arm.L'], at('upper_arm.L', H['upper_arm.L'])); put('elbow_half2', R['elbow_half'], H['forearm.L'], E)
        z = b.M[b.bi['elbow_crease.L']][:3, 2]; L = np.linalg.norm(H['hand.L'] - H['forearm.L']); d = np.linalg.norm(Wr - (E + R['arm_roll'] @ (H['hand.L'] - H['forearm.L'])), axis=1)
        push = b.push[0] * 0.8339 * np.minimum(1 / np.sqrt(np.maximum(1 - d * d / (4 * L * L), 0.0025)) - 1, getattr(s, 'cap', b.push[1]))
        put('elbow_crease2', R['elbow_half'], H['forearm.L'], E + (R['elbow_half'] @ z) * push[:, None]); put('wrist_mid', R['wrist_mid'], H['hand.L'], Wr)
        for i in range(3):
            sh = (shares or s.shares)[i] if i < len(shares or s.shares) else 0
            # where a ring turns about: the tube's middle is off the bone's line by more at the elbow than at the wrist,
            # so on the line the ring swings out and about its own middle it lets the wrist swing; between the two, its
            # middle goes its share of the way the wrist's does
            c = pivot(b, (shares or s.shares)[i]) if i < len(shares or s.shares) else H['forearm.L']
            put('fore_roll%d' % (i + 1), R['fore_swing'] @ rotv(a, sh * R['left']), c, E + R['fore_swing'] @ (c - H['forearm.L']))
        Kb = K[:, [ki[n] for n in b.bones]]; A = np.concatenate([Kb] + [out[n][:, None] for n in NEW], 1); W = s.W / s.W.sum(1, keepdims=True)
        return np.einsum('vb,pbij,vj->pvi', W, A, np.c_[s.V, np.ones(len(s.V))], optimize=True)
def elbow_new(v): v.set(HALF, elbow_half2=1); v.set(CREASE, elbow_crease2=1); v.set(BACK, arm_roll=1)
def make(b, kind, tf=.6, tu=.4, sh=None, cap=.8):
    """'0', '1', '2' forearm rings, and 'u' for one on the upper arm."""
    ts = {'0': (), '1': (tf,), '2': (1 / 3, 2 / 3)}[kind[0]]; v = Var(b, ts, (tu,) if 'u' in kind else ()); v.shares = list(ts) if sh is None else [sh]; v.cap = b.push[1] if cap is None else cap; elbow_new(v)
    for i, r in enumerate(v.rings): v.set(r, **{'fore_roll%d' % (i + 1): 1})
    for r in v.urings: v.set(r, arm_mid=1)
    v.set(WRIST, wrist_mid=1); hand_clean(v); return v
def hand_clean(v, reach=0.55, top=0.6):
    """The hand past the wrist ring: no forearm in it, and the wrist's half turn easing off along the first bit of it."""
    b = v.b; H = b.head['hand.L']; a = b.head['hand.L.001'] - H; a /= np.linalg.norm(a); bad = [v.names.index(n) for n in ('forearm.L', 'fore_twist.L', 'wrist_half.L')]
    h, m = v.names.index('hand.L'), v.names.index('wrist_mid'); ax = axes(b, 'L')[1]
    for i in np.where((v.W[:, bad].sum(1) > 0) & (v.V[:, 0] > 0))[0]:
        if i in WRIST: continue
        x = v.W[i, bad].sum(); v.W[i, bad] = 0; s = (v.V[i] - H) @ ax; k = top * max(0, 1 - s / reach); t = v.W[i, h] + x
        v.W[i, m] = min(k, t); v.W[i, h] = t - v.W[i, m]

def save(v, name):
    """What build_arm.py needs: the tubes to cut, and each changed or new vertex's weights by its place (the left's)."""
    real = {'elbow_half2': 'elbow_half.L', 'elbow_crease2': 'elbow_crease.L', 'wrist_mid': 'wrist_half.L', 'arm_mid': 'arm_mid.L', 'arm_roll': 'arm_roll.L', 'fore_roll1': 'fore_roll.L'}
    ch = [i for i in range(len(v.V)) if i >= len(v.b.V) or np.abs(v.W[i, :len(v.b.bones)] - v.b.W[i]).max() > 1e-6 or v.W[i, len(v.b.bones):].any()]
    W = v.W[ch]; use = np.where(W.max(0) > 1e-5)[0]; b = v.b; u, a, e, k = axes(b, 'L')
    np.savez(os.path.join(FD, name), P=v.V[ch], W=W[:, use], names=np.array([real.get(v.names[j], v.names[j]) for j in use]), low=b.V[LOW], wrist=b.V[WRIST], upper=b.V[UPPER], ringa=b.V[RINGA],
             ts=v.ts, us=v.us, cap=v.cap, pivot=pivot(b, v.ts[0]), e=e, k=k, roll_a=ROLL_A, roll_g=ROLL_G, **{'set_' + n: x for n, x in SET.items()})
    print('saved', name, len(ch), 'vertices', [real.get(v.names[j], v.names[j]) for j in use])
