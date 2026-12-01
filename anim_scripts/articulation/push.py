"""Fitted push bones (after Mukai 2015, 'Building helper bone rigs from examples', and Maru's driven crease bones).
A push bone turns with a half-turn helper at its joint and slides by a fitted function of the joint's turn: for each axis
nine numbers times the entries of (the child's turn on its parent, in the child's rest axes, less the identity). So it is
still at rest, can't jump (a quaternion's sign can), and is simple enough for a Blender driver.
Weights and slides are fitted in turn: the weights as fit.py does, then the slides by least squares, as the posed places
are linear in them. Targets buried inside the posed target body (it has no contact) count BURIED_SHARE as much."""
from fit import *
BURIED_SHARE = 0.1
# name: (carrier, parent, child, seed place on the left (x, y, z), radius of vertices that may use it)
PUSH = {'push_glute': ('hip_half', 'spine', 'thigh', (1.5, 1.9, 11.4), 2.6), 'push_groin': ('hip_half', 'spine', 'thigh', (1.5, -1.5, 12.0), 2.2),
        'push_hip': ('hip_half', 'spine', 'thigh', (3.0, 0.2, 12.2), 2.4),
        'push_delt': ('arm_half', 'shoulder', 'upper_arm', (2.9, 0.4, 19.0), 1.9), 'push_pit': ('arm_half', 'shoulder', 'upper_arm', (2.4, 0.2, 17.6), 1.9)}
TRUNK = {'push_belly': ('half_spine.001', 'spine', 'spine.001', (0, -1.8, 13.7), 2.8), 'push_back': ('half_spine.001', 'spine', 'spine.001', (0, 1.8, 13.7), 2.8)}

def feats(p, par, ch, s):
    """[P, 9]: the child's turn on its parent less the identity, in the (left) child's rest axes; the right mirrored."""
    b = p.b; R = np.einsum('pji,pjk->pik', qmat(p.q[par]), qmat(p.q[ch]))
    if s == 'R': R = Mx @ R @ Mx; ch = other(ch)
    B = b.M[b.bi[ch]][:3, :3]; return (B.T @ R @ B - np.eye(3)).reshape(-1, 9)
class Push:
    """All the push bones' slides, theta[name] [9, 3], in the carrier's (left) rest axes = the world's."""
    def __init__(self, names=None): self.names = names or list(PUSH) + list(TRUNK); self.theta = {n: np.zeros((9, 3)) for n in self.names}
    def sides(self, n): return [('', 'L')] if n in TRUNK else [('.L', 'L'), ('.R', 'R')]
    def spec(self, n): return TRUNK.get(n) or PUSH[n]
    def bones(self, n, e, s):
        c, par, ch, seed, rad = self.spec(n)
        if n in TRUNK: return c, par, ch, np.array(seed)
        return c + e, (par if par == 'spine' else par + e), ch + e, np.array(seed) * ([1, 1, 1] if s == 'L' else [-1, 1, 1])
    def __call__(self, p):
        out = []
        for n in self.names:
            for e, s in self.sides(n):
                c, par, ch, seed = self.bones(n, e, s); d = feats(p, par, ch, s) @ self.theta[n]
                if s == 'R': d = d * [-1, 1, 1]
                # its rest head is its seed (moved with the flesh in a shape), carried by its carrier
                if hasattr(p.b, 'key'): seed = seed + anchored(p.b.V0, p.b.key, seed)
                p.add(n + e, p.q[c], c, seed, np.einsum('pij,pj->pi', qmat(p.q[c]), d)); out.append(n + e)
        return out

def vert_normals(XX, T):
    out = np.zeros_like(XX); fn = tri_normals(XX, T)
    for k in range(3):
        for p in range(len(XX)): np.add.at(out[p], T[:, k], fn[p])
    return out / (np.linalg.norm(out, axis=-1, keepdims=True) + 1e-12)
def buried_mask(b, XX):
    """[P, V] how much each target vertex counts: less where it is inside the target's own body."""
    from nw import winding32
    out = np.ones(XX.shape[:2])
    for i, P in enumerate(XX):
        N = np.zeros_like(P); fn = tri_normals(P, b.T)
        for k in range(3): np.add.at(N, b.T[:, k], fn)
        N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12
        out[i, winding32(P, b.T, P + 0.03 * N) > 0.6] = BURIED_SHARE
    return out

def fit_push(b, R, rb, X, mi, extra=(), rounds=8, ridge=0.02, most=5, reg=0.03, names=None, smooth=0.0, quiet=False, nk=1.0, free=None):
    """(W, names, push): weights and slides fitted in turn. nk (one, or one a vertex): how much more a distance along the target's normal (the
    surface sunk in or standing out) counts than one along its surface (a vertex slid over it). free: the vertices fitted. smooth: pulls each vertex's weights to its neighbours' mean."""
    push = Push(names); rig = Rig(b, tuple(extra) + (push,), True)
    Rm, Xm = mirrored(R, X, rb, mi); RR = np.concatenate([R, Rm]); XX = np.concatenate([X, Xm]); C = buried_mask(b, XX); P = len(XX); N = vert_normals(XX, b.T)
    G = np.eye(3) + (np.broadcast_to(nk, len(b.V))[None, :, None, None] - 1) * np.einsum('pvi,pvj->pvij', N, N)   # [P, V, 3, 3]
    p = rig.pose(RR, rb); bn = list(rig.names); pn = [n + e for n in push.names for e, _ in push.sides(n)]
    W0 = np.zeros((len(b.V), len(bn)))
    for k, x in enumerate(bn):
        if x in b.bi and b.deform[b.bi[x]]: W0[:, k] = b.W[:, b.bi[x]]
    ok = allowed(b, bn, b.W) | (W0 > 0.02)
    seedw = np.zeros((len(b.V), len(bn)))
    for n in push.names:
        for e, s in push.sides(n):
            _, _, _, seed = push.bones(n, e, s); r = push.spec(n)[4]; d = np.linalg.norm(b.V - seed, axis=1); k = bn.index(n + e)
            ok[:, k] = d < r; seedw[:, k] = np.where(d < r, 0.5 * (1 - d / r), 0)
    todo = [i for i in range(len(b.V)) if b.V[i, 0] > -1e-4 and i not in KEEP and (free is None or free[i])]; cols = [bn.index(other(x)) if other(x) in bn else bn.index(x) for x in bn]
    nb = [[] for _ in b.V]
    for i, j in b.E: nb[i].append(j); nb[j].append(i)
    W = W0 * (1 - seedw.sum(1, keepdims=True).clip(0, 0.7)) + seedw * np.minimum(1, 0.7 / np.maximum(seedw.sum(1, keepdims=True), 1e-9)); W[list(KEEP)] = W0[list(KEEP)]
    W /= W.sum(1, keepdims=True); err = []
    for rnd in range(rounds):
        # the slides, weights held: each push bone's part of every vertex is its weight times its carrier's turn times the slide
        q, t = p.arrays(bn); base = p
        for n in push.names: push.theta[n][:] = 0
        p = rig.pose(RR, rb); q, t = p.arrays(bn); X0 = lbs(b.V, W, q, t); res = XX - X0
        blocks, sizes = [], []
        use = [i for i in range(len(b.V)) if i not in KEEP and (free is None or free[i])]
        for n in push.names:
            A = 0
            for e, s in push.sides(n):
                c, par, ch, seed = push.bones(n, e, s); F = feats(p, par, ch, s); Q = qmat(p.q[c]) * (np.array([-1, 1, 1]) if s == 'R' else 1)
                w = W[use, bn.index(n + e)]
                A = A + np.einsum('pf,pij,v->pvifj', F, Q, w)
            blocks.append(np.einsum('pvij,pvjfk->pvifk', G[:, use], A).reshape(P * len(use) * 3, 27))
        A = np.concatenate(blocks, 1); cw = np.sqrt(np.repeat(C[:, use].reshape(-1), 3))
        H = (A * cw[:, None]).T @ (A * cw[:, None]); g = (A * cw[:, None]).T @ (np.einsum('pvij,pvj->pvi', G[:, use], res[:, use]).reshape(-1) * cw)
        th = np.linalg.solve(H + reg * P * np.eye(len(H)), g)
        for k, n in enumerate(push.names): push.theta[n] = th[27 * k:27 * k + 27].reshape(9, 3)
        p = rig.pose(RR, rb); q, t = p.arrays(bn); M = qmat(q)
        # the weights, slides held
        Wn = W.copy(); near = np.array([W[nb[i]].mean(0) for i in range(len(b.V))])
        for i in todo:
            c = np.where(ok[i])[0]; cwi = np.sqrt(np.repeat(C[:, i], 3))
            Y = np.einsum('pij,pjb->pib', G[:, i], (np.einsum('pbij,j->pbi', M[:, c], b.V[i]) + t[:, c]).transpose(0, 2, 1)).reshape(3 * P, -1) * cwi[:, None]
            y = np.einsum('pij,pj->pi', G[:, i], XX[:, i]).reshape(-1) * cwi
            for step in range(2):
                lam, sm = ridge * np.sqrt(P), smooth * np.sqrt(P)
                A = np.concatenate([Y, lam * np.eye(len(c)), sm * np.eye(len(c)), 1e3 * np.ones((1, len(c)))])
                w, _ = nnls(A, np.concatenate([y, lam * W0[i, c], sm * near[i, c], [1e3]]), maxiter=3000); w = w / w.sum()
                if step == 0 and (w > 0.01).sum() > most: k = np.argsort(-w)[:most]; Y, c = Y[:, k], c[k]
                else: break
            w[w < 0.01] = 0; Wn[i] = 0; Wn[i, c] = w / w.sum()
        for i in todo:
            j = mi[i]
            if j == i: Wn[i] = (Wn[i] + Wn[i, cols]) / 2
            else: Wn[j] = Wn[i, cols]
        W = Wn; d = np.linalg.norm(lbs(b.V, W, q, t) - XX, axis=2); err.append((d * C).sum() / C.sum())
    if not quiet: print('   rounds', np.round(err, 4), 'largest slide at train poses', {n: round(float(np.abs(feats(p, *push.bones(n, *push.sides(n)[0])[1:3], 'L') @ push.theta[n]).max()), 2) for n in push.names})
    return W, bn, push
