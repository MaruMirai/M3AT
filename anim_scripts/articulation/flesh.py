"""A flesh target: the body as solid elastic flesh (a lattice of small cubes, each split into tetrahedra) fixed to its
bones along their cores and posed, so bends keep their volume and spread through the flesh. Gives the shape the weights
lab never had to aim for (the elbow's had the mitre). Local-global solve (projective dynamics' ARAP and volume terms):
each tetrahedron wants to be its rest shape turned (weight 1) and to keep its volume (VOL); bone nodes are pulled to
where their bone takes them (PIN). There is no contact: flesh pressed into other flesh passes into it.
  python flesh.py <out.npz> [cell]      (poses: the battery)"""
import os
for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS'): os.environ.setdefault(k, '1')   # one thread a pose, poses side by side
import sys, time, multiprocessing as mp
from sheet import *
import scipy.sparse as sp
from scipy.sparse.linalg import splu
VOL, PIN = 3.0, 60.0
# bone -> (start, end, radius): the part of the bone's length (0-1) and the distance round it fixed to it, cells
CORE = {'spine': (0.0, 0.8, 0.7), 'spine.001': (0.25, 0.75, 0.45), 'spine.002': (0.2, 0.8, 0.8), 'spine.003': (0.1, 0.75, 0.75),
        'spine.004': (0.25, 0.75, 0.25), 'spine.005': (0.25, 0.75, 0.25), 'spine.006': (0.0, 0.2, 0.9), 'shoulder': (0.1, 0.8, 0.22),
        'upper_arm': (0.12, 0.85, 0.22), 'forearm': (0.15, 0.85, 0.22), 'hand': (0.15, 0.9, 0.2), 'hand.001': (0.1, 0.9, 0.2), 'hand.002': (0.1, 0.8, 0.2),
        'thumb': (0.1, 0.9, 0.15), 'thumb.001': (0.1, 0.9, 0.15), 'thigh': (0.08, 0.88, 0.42), 'shin': (0.12, 0.88, 0.35), 'foot': (0.05, 0.9, 0.3), 'toe': (0.1, 0.8, 0.25)}
def core_of(n):
    p = n.split('.')
    if n.startswith('spine'): return CORE.get(n)
    return CORE.get('.'.join([p[0]] + p[2:]))

class Flesh:
    def __init__(self, b, cell=0.3):
        from nw import winding32
        self.b = b; V, T = b.V, b.T; h = cell; lo = V.min(0) - h * 0.75
        n = np.ceil((V.max(0) - lo) / h).astype(int) + 1
        # symmetric about x = 0, so both sides come out alike
        nx = int(np.ceil(np.abs(V[:, 0]).max() / h)) + 1; lo[0] = -nx * h; n[0] = 2 * nx
        g = np.stack(np.meshgrid(*[np.arange(k) for k in n], indexing='ij'), -1).reshape(-1, 3)
        c = lo + (g + 0.5) * h
        inside = winding32(V, T, c) > 0.5; cells = g[inside]; self.h = h; self.lo = lo
        off = np.array([[0,0,0],[1,0,0],[0,1,0],[1,1,0],[0,0,1],[1,0,1],[0,1,1],[1,1,1]])
        corner = (cells[:, None] + off[None]).reshape(-1, 3); key = corner[:, 0] * 1000003 + corner[:, 1] * 1009 + corner[:, 2]
        _, first, inv = np.unique(key, return_index=True, return_inverse=True)
        self.X = lo + corner[first] * h; hexes = inv.reshape(-1, 8)
        # six tetrahedra round each cube's long diagonal
        k6 = np.array([[0,1,3,7],[0,3,2,7],[0,2,6,7],[0,6,4,7],[0,4,5,7],[0,5,1,7]])
        self.tet = hexes[:, k6].reshape(-1, 4)
        Dm = np.stack([self.X[self.tet[:, i]] - self.X[self.tet[:, 0]] for i in (1, 2, 3)], -1)
        flip = np.linalg.det(Dm) < 0; self.tet[flip] = self.tet[flip][:, [0, 2, 1, 3]]
        Dm = np.stack([self.X[self.tet[:, i]] - self.X[self.tet[:, 0]] for i in (1, 2, 3)], -1)
        self.Bm = np.linalg.inv(Dm); self.vol = np.abs(np.linalg.det(Dm)) / 6
        # each body vertex rides its nearest cube (trilinear, past the cube's edge too)
        cc = lo + (cells + 0.5) * h
        near = np.array([np.argmin(((cc - v) ** 2).sum(1)) for v in V]); f = (V - (lo + cells[near] * h)) / h
        wt = np.stack([np.prod(np.where(off[k] == 1, f, 1 - f), 1) for k in range(8)], 1)
        self.emb = sp.csr_matrix((wt.ravel(), (np.repeat(np.arange(len(V)), 8), hexes[near].ravel())), shape=(len(V), len(self.X)))
        self.reach = np.abs(f - 0.5).max() * h
        # F = G x: three rows a tetrahedron
        m = len(self.tet); N = len(self.X); rows, cols, vals = [], [], []
        for a in range(3):
            for i in range(3):
                rows += [3 * np.arange(m) + a, 3 * np.arange(m) + a]; cols += [self.tet[:, i + 1], self.tet[:, 0]]
                vals += [self.Bm[:, i, a], -self.Bm[:, i, a]]
        self.G = sp.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(3 * m, N))
        self.pin = []   # (nodes, bone)
        for nme in b.bones:
            c = core_of(nme) if not is_helper(nme) else None
            if not c: continue
            s0, s1, r = c; A, B = b.head[nme], b.tail[nme]; d = B - A
            u = np.clip(((self.X - A) @ d) / (d @ d), s0, s1); dist = np.linalg.norm(self.X - A - u[:, None] * d, axis=1)
            ids = np.where(dist < max(r, h * 0.75))[0]
            if len(ids): self.pin.append((nme, ids, dist[ids]))
        own = {}
        for nme, ids, dist in self.pin:   # a node near two bones goes with the nearer
            for i, x in zip(ids, dist):
                if i not in own or x < own[i][1]: own[i] = (nme, x)
        self.pn = np.array(sorted(own)); self.pb = [own[i][0] for i in self.pn]
        w = np.repeat(self.vol, 3); self.w = w
        pw = np.full(len(self.pn), PIN * h); self.pw = pw; P = sp.csr_matrix((pw, (self.pn, self.pn)), shape=(N, N))
        self.LU = splu((self.G.T @ sp.diags(w * (1 + VOL)) @ self.G + P).tocsc())
        print('flesh: cell', h, len(cells), 'cubes', N, 'nodes', m, 'tets', len(self.pn), 'pinned; surface at most %.2f from its cube\'s middle; volume %.1f (body %.1f)' % (self.reach, self.vol.sum(), volume(V, T)), flush=True)
    def solve(self, pose, i, x=None, its=80):
        b = self.b; tgt = np.zeros((len(self.pn), 3))
        for nme in set(self.pb):
            k = [j for j, t in enumerate(self.pb) if t == nme]; q = qmat(pose.q[nme][i])
            tgt[k] = pose.x[nme][i] + (self.X[self.pn[k]] - b.head[nme]) @ q.T
        rhs0 = np.zeros_like(self.X); rhs0[self.pn] = self.pw[:, None] * tgt
        x = self.X.copy() if x is None else x
        for it in range(its):
            F = (self.G @ x).reshape(-1, 3, 3).transpose(0, 2, 1)           # F[:, i, a] = dx_i/dX_a
            U, s, Vt = np.linalg.svd(F); det = np.linalg.det(U) * np.linalg.det(Vt); U[det < 0, :, 2] *= -1; s[det < 0, 2] *= -1
            R = U @ Vt
            # nearest stretches whose product is 1 (a few Newton steps on s + d with product 1)
            d = np.zeros_like(s)
            for _ in range(6):
                p = s + d; c = p.prod(1) - 1; gr = np.stack([p[:, 1]*p[:, 2], p[:, 0]*p[:, 2], p[:, 0]*p[:, 1]], 1)
                d = ((gr * d).sum(1) - c)[:, None] / np.maximum((gr * gr).sum(1), 1e-6)[:, None] * gr
            Sv = (U * (s + d).clip(0.05, 5)[:, None, :]) @ Vt
            B = (R + VOL * Sv).transpose(0, 2, 1).reshape(-1, 3)
            xn = self.LU.solve(rhs0 + self.G.T @ (self.w[:, None] * B))
            mv = np.abs(xn - x).max(); x = xn
            if mv < 5e-4: break
        return x, it + 1, mv

def stepped(b, R, rbones, steps):
    """The pose reached in steps (each parent-relative turn from rest), for a start the solve can follow."""
    par = {n: (b.bones[b.parent[b.bi[n]]] if b.parent[b.bi[n]] >= 0 else None) for n in rbones}; ix = {n: k for k, n in enumerate(rbones)}
    out = []
    for s in range(1, steps + 1):
        W = {}
        for n in sorted(rbones, key=lambda n: b.bi[n]):
            k = ix[n]; p = par[n]; rel = R[k] if p is None else R[ix[p]].T @ R[k]
            q = qmat(slerp(np.array([1.0, 0, 0, 0]), matq(rel), s / steps)); W[n] = q if p is None else W[p] @ q
        out.append(np.array([W[n] for n in rbones]))
    return np.array(out)

def one(i):
    b, fl, names, R, rb, steps = JOB; t = time.time(); sw = Pose(b, stepped(b, R[i], rb, steps), rb); x = None
    for s in range(steps): x, it, mv = fl.solve(sw, s, x, 25 if s < steps - 1 else 150)
    X = fl.emb @ x; print('%-30s %3d its, moving %.4f, %4.1f s, volume %+.2f%%' % (names[i], it, mv, time.time() - t, 100 * (volume(X, b.T) / volume(b.V, b.T) - 1)), flush=True)
    return X

def targets(b, fl, names, R, rb, steps=6, procs=11):
    global JOB
    JOB = (b, fl, names, R, rb, steps)   # the workers are forked, so they have it
    with mp.get_context('fork').Pool(procs) as pool: return np.array(pool.map(one, range(len(names)), chunksize=1))

if __name__ == '__main__':
    b = Body(); fl = Flesh(b, float(sys.argv[2]) if len(sys.argv) > 2 else 0.3)
    n, R, rb = battery(b); X = targets(b, fl, n, R, rb)
    np.savez(sys.argv[1], X=X, names=n)
