"""A joint scored against a mitre: the upper and lower pieces each cut at the bend's diagonal and meeting flush there
(the crease side compresses into the joint, nothing passes into the other piece; the outer side's corner is the
upper piece running past the pivot to the diagonal). Posed surface buried inside the posed body (clipping) is
penalised on its own. The pivot can be moved along the bend (shift, cells towards the crease)."""
import numpy as np
from jointlab import *

class MitreJoint(Joint):
    def __init__(self, data, upper, lower, child, axis, bend_dir, zone, capsule, shift=0.0, bury_weight=1.0, slide=0.0):
        super().__init__(data, upper, lower, child, axis, bend_dir, zone, capsule)
        H = data['heads']; Tl = data['tails']
        self.J = self.J + shift * self.inner + slide * self.dl   # slide: down the lower bone
        ui = self.names.index(upper)
        self.du = self.J - H[ui]; self.du /= np.linalg.norm(self.du)
        self.dl = Tl[self.li] - self.J; self.dl /= np.linalg.norm(self.dl)
        a = self.axis - (self.axis @ self.dl) * self.dl; self.axis = a / np.linalg.norm(a)
        self.n_cut = self.du + self.dl; self.n_cut /= np.linalg.norm(self.n_cut)
        self.inner = np.cross(self.axis, self.n_cut); self.inner /= np.linalg.norm(self.inner)
        self.shift = shift; self.slide = slide; self.bury_weight = bury_weight

    def ideal(self, deg, per_area=None):
        key = ('mitre', deg)
        if key in self.ideals: return self.ideals[key]
        V0 = self.V; T = self.T; J = self.J
        near = np.linalg.norm(V0[T].mean(1) - J, axis=1) < self.zone + 1.0
        ti, bary = tri_samples(V0, T[near], per_area or self.ideal_density)
        S = np.einsum('ij,ijk->ik', bary, V0[T[near][ti]])
        S = S[self.in_limb(S)]
        s = (S - J) @ self.n_cut; h = -(S - J) @ self.inner      # h > 0 on the outer side
        t = np.tan(np.radians(deg) / 2)
        up = S[s < h * t]
        lo = S[s > -h * t]
        lo = (lo - J) @ rotmat(self.axis, deg).T + J
        I = np.concatenate([up, lo])
        I = I[np.linalg.norm(I - J, axis=1) < self.zone]
        self.ideals[key] = I
        return I

    def buried(self, P, S):
        """Share of the posed zone's surface samples S that lie inside the posed body P (clipped)."""
        w = winding(P, self.T, S)
        return float((w > 0.75).mean())

    def score(self, V, W, deg, samples=None):
        if deg == 0:
            return super().score(V, W, 0, samples)
        I = self.ideal(deg)
        P = self.pose(V, W, deg)
        Tn, ti, bary = samples
        S = np.einsum('ij,ijk->ik', bary, P[Tn[ti]])
        Tp = P[Tn[ti]]; N = np.cross(Tp[:, 1] - Tp[:, 0], Tp[:, 2] - Tp[:, 0])
        N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12
        keep = (np.linalg.norm(S - self.J, axis=1) < self.zone) & self.in_limb(S)
        S = S[keep]; N = N[keep]
        d1 = nearest(S, I); d2 = nearest(I, S)
        # a point exactly on a triangle is half in, half out to the winding number: test just outside it
        b = self.buried(P, S + 0.01 * N)
        self.last_buried = b
        return 0.5 * (d1.mean() + d2.mean()) + self.bury_weight * b, b

    def bump(self, V, W, deg, samples):
        """How far the outer (back) side's posed surface stands out past the ideal: the 95th percentile, cells."""
        I = self.ideal(deg); P = self.pose(V, W, deg)
        Tn, ti, bary = samples
        S = np.einsum('ij,ijk->ik', bary, P[Tn[ti]])
        R = rotmat(self.axis, deg / 2)
        h = -(S - self.J) @ (R @ self.inner)          # outward along the bend's bisector
        keep = (np.linalg.norm(S - self.J, axis=1) < self.zone) & self.in_limb(S) & (h > 0)
        return float(np.percentile(nearest(S[keep], I), 95))
