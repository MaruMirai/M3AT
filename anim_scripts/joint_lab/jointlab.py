"""Joint lab: how a body's elbow or knee holds its shape bent, under linear blend skinning (as the game skins).
The ideal bent limb: the upper piece rigid, the lower piece rigid, and the hinge's own cross-section swept round the
hinge axis between them (a rounded elbow point / kneecap, a crease inside)."""
import numpy as np

def rotmat(axis, deg):
    a = np.asarray(axis, float); a = a / np.linalg.norm(a); t = np.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K

def winding(V, T, Q, chunk=4000):
    """Generalised winding number of closed mesh (V, T) at points Q (about 1 inside, 0 outside)."""
    A = V[T[:, 0]]; B = V[T[:, 1]]; C = V[T[:, 2]]
    out = np.empty(len(Q))
    for i in range(0, len(Q), chunk):
        q = Q[i:i + chunk, None, :]
        a = A[None] - q; b = B[None] - q; c = C[None] - q
        la = np.linalg.norm(a, axis=2); lb = np.linalg.norm(b, axis=2); lc = np.linalg.norm(c, axis=2)
        det = np.einsum('ijk,ijk->ij', a, np.cross(b, c))
        den = la * lb * lc + np.einsum('ijk,ijk->ij', a, b) * lc + np.einsum('ijk,ijk->ij', b, c) * la + np.einsum('ijk,ijk->ij', c, a) * lb
        out[i:i + chunk] = np.arctan2(det, den).sum(1) / (2 * np.pi)
    return out

def tri_samples(V, T, per_area=60.0, rng=None):
    """Points spread over the triangles (about per_area per square cell), with each one's triangle and barycentrics."""
    rng = rng or np.random.default_rng(1)
    A = V[T[:, 0]]; B = V[T[:, 1]]; C = V[T[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(B - A, C - A), axis=1)
    n = np.maximum(1, np.round(area * per_area)).astype(int)
    ti = np.repeat(np.arange(len(T)), n)
    r1 = rng.random(len(ti)); r2 = rng.random(len(ti)); s = np.sqrt(r1)
    bary = np.stack([1 - s, s * (1 - r2), s * r2], 1)
    return ti, bary

def nearest(P, Q, chunk=2000):
    d = np.empty(len(P))
    for i in range(0, len(P), chunk):
        d[i:i + chunk] = np.sqrt(((P[i:i + chunk, None, :] - Q[None]) ** 2).sum(2).min(1))
    return d

def volume(V, T):
    return abs(np.einsum('ij,ij->i', V[T[:, 0]], np.cross(V[T[:, 1]], V[T[:, 2]])).sum()) / 6


class Joint:
    def __init__(self, data, upper, lower, child, axis, bend_dir, zone, capsule):
        """axis: the hinge axis (any sign); bend_dir: the way the lower bone's end swings (sets the sign).
        zone: radius about the joint the comparison is made in; capsule: how far from the limb's bones the pieces reach."""
        self.V = data['V'].copy(); self.T = data['T']; self.W0 = data['W'].copy(); self.names = list(data['names'])
        self.E = data['E']
        H = data['heads']; Tl = data['tails']; par = data['parent']
        ui = self.names.index(upper); li = self.names.index(lower)
        self.J = H[li].copy()
        self.du = (H[li] - H[ui]); self.du /= np.linalg.norm(self.du)          # along the upper bone, towards the joint
        self.dl = (Tl[li] - H[li]); self.dl /= np.linalg.norm(self.dl)         # along the lower bone, away from it
        a = np.asarray(axis, float); a = a - (a @ self.dl) * self.dl; a /= np.linalg.norm(a)
        if np.cross(a, self.dl) @ np.asarray(bend_dir) < 0: a = -a                # positive turn swings the lower end bend_dir
        self.axis = a
        # the lower chain: the lower bone and everything under it
        chain = {li}
        for _ in range(10):
            chain |= {i for i, p in enumerate(par) if p in chain}
        self.chain = sorted(chain); self.ui = ui; self.li = li
        self.n_cut = self.du + self.dl; self.n_cut /= np.linalg.norm(self.n_cut)  # the rest cut between upper and lower
        self.inner = np.cross(self.axis, self.n_cut)                               # towards the crease
        self.inner /= np.linalg.norm(self.inner)
        self.zone = zone
        self.ubase = H[ui]; self.ltip = Tl[li]
        self.capsule = capsule
        self.ideals = {}
        self.ideal_density = 400.0

    def wl(self, W):
        tot = W.sum(1); tot[tot == 0] = 1
        return W[:, self.chain].sum(1) / tot

    def pose(self, V, W, deg):
        R = rotmat(self.axis, deg); w = self.wl(W)[:, None]
        return V + w * ((V - self.J) @ R.T + self.J - V)

    def in_limb(self, Q):
        """Near the limb's two bones (so the cut half-spaces don't take in the other leg or the torso)."""
        def seg(a, b):
            ab = b - a; t = np.clip(((Q - a) @ ab) / (ab @ ab), 0, 1)
            return np.linalg.norm(Q - (a + t[:, None] * ab), axis=1)
        return np.minimum(seg(self.ubase, self.J), seg(self.J, self.ltip)) < self.capsule

    def ideal(self, deg, slab=0.12, steps=None, per_area=None):
        per_area = per_area or self.ideal_density
        key = (deg, slab)
        if key in self.ideals: return self.ideals[key]
        V0 = self.V; T = self.T; J = self.J
        steps = steps or max(4, int(deg / 4))
        near = np.linalg.norm(V0[T].mean(1) - J, axis=1) < self.zone + 1.0
        ti, bary = tri_samples(V0, T[near], per_area)
        S = np.einsum('ij,ijk->ik', bary, V0[T[near][ti]])
        S = S[self.in_limb(S)]
        s = (S - J) @ self.n_cut
        R = rotmat(self.axis, deg)
        phis = np.linspace(0, deg, steps + 1)[1:-1]
        pieces = [('u', S[s < 0], None), ('l', (S[s >= 0] - J) @ R.T + J, deg)]
        for ph in phis:
            Rp = rotmat(self.axis, ph); m = np.abs(s) < slab
            pieces.append(('w', (S[m] - J) @ Rp.T + J, ph))
        def inside(Q, kind, ph):
            """Inside piece (kind, ph) of the ideal: rotate Q back to rest, then test."""
            if kind == 'u': Qr = Q
            else: Qr = (Q - J) @ rotmat(self.axis, ph)    # R^-1 = R^T, so (Q-J) @ R gives R^T (Q-J)
            Qr = Qr + 0 * J if kind == 'u' else Qr + J
            sr = (Qr - J) @ self.n_cut
            if kind == 'u': ok = sr < -0.005
            elif kind == 'l': ok = sr > 0.005
            else: ok = np.abs(sr) < slab - 0.005
            ok &= self.in_limb(Qr)
            res = np.zeros(len(Q), bool)
            if ok.any(): res[ok] = winding(V0, T, Qr[ok]) > 0.5
            return res
        keep = []
        for k, (kind, P, ph) in enumerate(pieces):
            if not len(P): continue
            m = np.ones(len(P), bool)
            for k2, (kind2, _, ph2) in enumerate(pieces):
                if k2 == k or not m.any(): continue
                if kind == 'w' and kind2 == 'w' and abs(ph - ph2) < 1e-9: continue
                idx = np.where(m)[0]
                m[idx[inside(P[idx], kind2, ph2 if kind2 != 'u' else None)]] = False
            keep.append(P[m])
        I = np.concatenate(keep)
        I = I[np.linalg.norm(I - J, axis=1) < self.zone]
        self.ideals[key] = I
        return I

    def score(self, V, W, deg, samples=None):
        """Mean two-way distance (cells) between the posed surface and the ideal in the zone; also the worst tenth."""
        I = self.ideal(deg)
        P = self.pose(V, W, deg)
        if samples is None:
            near = np.linalg.norm(V[self.T].mean(1) - self.J, axis=1) < self.zone + 1.0
            Tn = self.T[near]; ti, bary = tri_samples(V, Tn, 150.0)
        else:
            Tn, ti, bary = samples
        S = np.einsum('ij,ijk->ik', bary, P[Tn[ti]])
        S = S[(np.linalg.norm(S - self.J, axis=1) < self.zone) & self.in_limb(S)]
        d1 = nearest(S, I); d2 = nearest(I, S)
        return 0.5 * (d1.mean() + d2.mean()), np.percentile(np.concatenate([d1, d2]), 90)
