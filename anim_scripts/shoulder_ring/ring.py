"""Lays a full ring between the armhole (26-33) and the elbow ring (295-302) in place of the fan (10 vertices meeting
the armhole at 26 and 28), and scores it against flesh.npz. One ring vertex an armhole vertex, at a distance (cells)
along the straight line to the elbow ring's vertex, put back on the old surface. Left side only here (the poses move
the left arm); build_ring.py does both. `share`: armhole vertices whose ring vertex is welded onto them."""
from common import *
from scipy.spatial import cKDTree
from scipy.optimize import nnls

def closest_on_tris(p, A, B, C):
    """Nearest point to p on each triangle (Ericson), [n, 3], and its barycentrics."""
    ab, ac, ap = B - A, C - A, p - A
    d1, d2 = (ab * ap).sum(1), (ac * ap).sum(1); bp = p - B; d3, d4 = (ab * bp).sum(1), (ac * bp).sum(1)
    cp = p - C; d5, d6 = (ab * cp).sum(1), (ac * cp).sum(1)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    den = va + vb + vc; den = np.where(np.abs(den) < 1e-12, 1e-12, den)
    w = np.stack([va, vb, vc], 1) / den[:, None]
    def put(m, a):
        w[m] = a[m]
    z = np.zeros(len(A)); o = np.ones(len(A))
    with np.errstate(all='ignore'):
        e = (d4 - d3) / ((d4 - d3) + (d5 - d6)); put((va <= 0) & (d4 - d3 >= 0) & (d5 - d6 >= 0), np.stack([z, 1 - e, e], 1))
        e = d2 / (d2 - d6); put((vb <= 0) & (d2 >= 0) & (d6 <= 0), np.stack([1 - e, z, e], 1))
        e = d1 / (d1 - d3); put((vc <= 0) & (d1 >= 0) & (d3 <= 0), np.stack([1 - e, e, z], 1))
    put((d6 >= 0) & (d5 <= d6), np.stack([z, z, o], 1)); put((d3 >= 0) & (d4 <= d3), np.stack([z, o, z], 1)); put((d1 <= 0) & (d2 <= 0), np.stack([o, z, z], 1))
    return w[:, :1] * A + w[:, 1:2] * B + w[:, 2:] * C, w

def band(b):
    s = set(ARMHOLE) | set(FAN) | set(ELBOW)
    m = np.array([set(t.tolist()) <= s and (bool(set(t.tolist()) & set(FAN)) or (bool(set(t.tolist()) & set(ARMHOLE)) and bool(set(t.tolist()) & set(ELBOW)))) for t in b.T])
    return m

def lay(b, dist, share=()):
    """dist: eight distances (armhole order). -> V, T, W with the ring in the first of the fan's numbers (the rest unused)."""
    m = band(b); BT = b.T[m]; A, B, C = b.V[BT[:, 0]], b.V[BT[:, 1]], b.V[BT[:, 2]]
    V, W = b.V.copy(), b.W.copy(); ring = []
    for k, (a, e) in enumerate(zip(ARMHOLE, ELBOW_OF)):
        if a in share: ring.append(a); continue
        d = V[e] - V[a]; p = V[a] + d / np.linalg.norm(d) * dist[k]
        q, w = closest_on_tris(p, A, B, C); j = np.argmin(((q - p) ** 2).sum(1)); i = FAN[k]
        # the fan's own numbers are written over, so read the old body, never V or W
        ring.append(i); V[i] = q[j]; W[i] = w[j] @ b.W[BT[j]]
    T = []
    for k in range(8):
        k1 = (k + 1) % 8
        for lo, hi in ((ARMHOLE, ring), (ring, ELBOW_OF)):
            a0, a1, h1, h0 = lo[k], lo[k1], hi[k1], hi[k]
            # the shorter diagonal
            tr = [(a0, a1, h1), (a0, h1, h0)] if np.linalg.norm(V[a0] - V[h1]) <= np.linalg.norm(V[a1] - V[h0]) else [(a0, a1, h0), (a1, h1, h0)]
            T += [t for t in tr if len(set(t)) == 3]
    T = np.array(T); cen = (b.V[ARMHOLE].mean(0) + b.V[ELBOW].mean(0)) / 2
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    if ((V[T].mean(1) - cen) * n).sum() < 0: T = T[:, [0, 2, 1]]
    return V, np.concatenate([b.T[~m], T]), W, ring
ELBOW_OF = [295, 296, 297, 298, 299, 300, 301, 302]

class Score:
    """Distance from a layout, posed, to the flesh over a dense sample of the old surface round the joint, both ways
    of cheating closed: the target is the same surface for every layout."""
    def __init__(self, b, per=60, r=2.6):
        from nw import tri_samples
        self.b = b; d = np.load(os.path.join(SD, 'flesh.npz')); self.fX, self.N, self.tet = d['X'], d['N'], d['tet']
        self.names, R, self.rb = poses(b); assert list(d['names']) == self.names
        self.pose = Pose(b, R, self.rb); self.dn = [x for x, dd in zip(b.bones, b.deform) if dd]; self.col = [b.bi[x] for x in self.dn]
        self.q, self.t = self.pose.arrays(self.dn); self.J = b.head['upper_arm.L']
        ti, ba = tri_samples(b.V, b.T, per); P = np.einsum('ij,ijk->ik', ba, b.V[b.T[ti]])
        k = (np.linalg.norm(P - self.J, axis=1) < r) & (P[:, 0] > 1.2); self.S = P[k]; self.target = self.flesh(self.S)
    def flesh(self, P):
        """Where the flesh takes rest places (linear over the nearest tetrahedron, past its sides too)."""
        c = self.fX[self.tet].mean(1); _, near = cKDTree(c).query(P, k=12)
        D = self.fX[self.tet]; out = np.zeros((len(self.N), len(P), 3))
        for j, p in enumerate(P):
            best = None
            for t in near[j]:
                M = np.stack([D[t][i] - D[t][0] for i in (1, 2, 3)], 1); w = np.linalg.solve(M, p - D[t][0]); w = np.append(1 - w.sum(), w)
                if best is None or w.min() > best[0]: best = (w.min(), t, w)
            out[:, j] = np.einsum('i,pik->pk', best[2], self.N[:, self.tet[best[1]]])
        return out
    def posed(self, V, W):
        W = W[:, self.col]; W = W / W.sum(1, keepdims=True); return lbs(V, W, self.q, self.t)
    def near(self, V, T):
        """Each sample's place on a layout's rest surface (triangle, barycentrics)."""
        Z = T[(np.linalg.norm(V[T].mean(1) - self.J, axis=1) < 4.5)]; A, B, C = (V[Z[:, i]] for i in range(3)); out = []
        for p in self.S:
            q, w = closest_on_tris(p, A, B, C); j = np.argmin(((q - p) ** 2).sum(1)); out.append((Z[j], w[j]))
        return np.array([o[0] for o in out]), np.array([o[1] for o in out])
    def score(self, V, T, W, at=None):
        zt, zw = at or self.near(V, T); X = self.posed(V, W)
        return np.linalg.norm(np.einsum('sc,psck->psk', zw, X[:, zt]) - self.target, axis=2).mean(1)   # a pose
    def fit(self, V, T, W, verts, bones, at=None, keep=0.15, rounds=1):
        """Weights of verts over bones (non-negative, summing to 1) fitted together to the samples' targets; keep pulls
        to the weights they had, in cells of error a unit of weight."""
        zt, zw = at or self.near(V, T); W = W.copy(); W /= W.sum(1, keepdims=True); bi = [self.b.bi[x] for x in bones]; di = [self.dn.index(x) for x in bones]
        M = qmat(self.q[:, di]); pos = np.einsum('pbij,vj->pvbi', M, V[verts]) + self.t[:, None, di]   # p v b 3
        free = {v: n for n, v in enumerate(verts)}
        W2 = W.copy(); W2[verts] = 0; W2n = W2[:, self.col]
        X0 = np.einsum('pbij,vj->pvbi', qmat(self.q), V) + self.t[:, None]; X0 = np.einsum('pvbi,vb->pvi', X0, W2n)
        rhs = self.target - np.einsum('sc,psck->psk', zw, X0[:, zt])
        nP, nS = rhs.shape[:2]; A = np.zeros((nP, nS, 3, len(verts), len(bones)))
        for c in range(3):
            for v, n in free.items():
                m = np.where(zt[:, c] == v)[0]
                if len(m): A[:, :, :, n][:, m] += (zw[m, c][None, :, None, None] * pos[:, n].transpose(0, 2, 1)[:, None])
        use = np.abs(A).sum((0, 2, 3, 4)) > 0; A = A[:, use].reshape(-1, len(verts) * len(bones)); r = rhs[:, use].reshape(-1)
        sc = 1 / np.sqrt(len(r)); rows, rr = [A * sc], [r * sc]
        e = np.zeros((len(verts), len(verts) * len(bones)))
        for n in range(len(verts)): e[n, n * len(bones):(n + 1) * len(bones)] = 1
        rows.append(e * 100); rr.append(np.full(len(verts), 100.0))
        rows.append(np.eye(A.shape[1]) * keep * 0.1); rr.append(W[np.ix_(verts, bi)].ravel() * keep * 0.1)
        x, _ = nnls(np.concatenate(rows), np.concatenate(rr), maxiter=20000); x = x.reshape(len(verts), -1); x[x < 0.01] = 0; x /= x.sum(1, keepdims=True)
        W[verts] = 0; W[np.ix_(verts, bi)] = x; return W
