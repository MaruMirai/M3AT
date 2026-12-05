"""Ways for the shoulder to hold its thickness with the cap staying on the shoulder (2026-12-01). Measures both:
width: the arm's narrowest width across the posed upper arm (hull of the slice), against the same slice at rest, the
least of the slices 1.0 to 2.5 from the joint. cap: how far the ring's top and outer corners (over 29-33) move in the
shoulder's own frame. Only the left arm. A variant is (V, T, W over bones, helper bones added to the pose)."""
from ring import *
AX = 'upper_arm.L'; SH_ = 'shoulder.L'
def more_poses(b):
    n, R, rb = poses(b); X, Y, Z = np.eye(3); arm = unit3(b.head['forearm.L'] - b.head['upper_arm.L']); k = [rb.index(x) for x in rb if x in KIDS]
    out, names = list(R), list(n)
    def add(name, T):
        r = np.repeat(np.eye(3)[None], len(rb), 0); r[k] = T; out.append(r); names.append(name)
    f90 = R[n.index('forward 90')][rb.index(AX)]; ac = R[n.index('across')][rb.index(AX)]
    for d in (60, -60): add('forward 90 roll %d' % d, f90 @ axm(arm, d))
    add('across roll 60', ac @ axm(arm, 60))
    down = R[n.index('down')][rb.index(AX)]; add('hung, swung 90', axm(X, -90) @ down); add('hung, swung, across', axm(Z, -45) @ axm(X, -90) @ down)
    return names, np.array(out), rb
KIDS = ('upper_arm.L', 'forearm.L', 'hand.L', 'hand.L.001', 'hand.L.002')
def unit3(v): return v / np.linalg.norm(v)

class Helpers:
    """The swing of the upper arm against the shoulder bone (its roll taken off), split up for helper bones."""
    def __init__(self, b, pose):
        self.b, self.p = b, pose; self.arm = unit3(b.head['forearm.L'] - b.head[AX])
        rel = qmul(qconj(pose.q[SH_]), pose.q[AX]); self.sw, self.tw = twist(rel, self.arm)
        self.ang = angle(self.sw)                                # degrees
        d = np.einsum('pij,j->pi', qmat(self.sw), self.arm)      # where the arm points, in the shoulder's rest frame
        perp = d - (d @ self.arm)[:, None] * self.arm; n = np.linalg.norm(perp, axis=1, keepdims=True)
        self.side = np.where(n > 1e-6, perp / np.maximum(n, 1e-9), 0) # the bend's direction across the arm
        self.J = b.head[AX]
        self.roll = np.degrees(2 * np.arctan2(self.tw[:, 1:] @ self.arm, self.tw[:, 0])); self.roll = (self.roll + 180) % 360 - 180
    GAP, WRAP, FULL = (40.0, 170.0), None, 150.0                 # WRAP and FULL: the dropped fades, for roll_try.py only
    def rolled(self, share):
        """A share of the roll in degrees (left arm). It can't be a plain share all the way round, as the roll wraps. So
        it is one from GAP[1] - 360 up to GAP[0], where arms are (raised ones roll to -180 and past it), and crosses
        smoothly from the one end's value to the other's over the gap, which they hardly use. Tried first: fading to
        nothing from 90 to 180 left heavy rolls all in one place (a forward raise of 150 twisted into an X); a wrap at
        130 with a 30 degree fade mended that but popped with the shoulder blade on (work_axe). roll_cross.py."""
        if self.WRAP is not None:
            w = np.where(self.roll >= self.WRAP, self.roll - 360, self.roll)
            return share * w * (1 - ramp(np.abs(w - (self.WRAP - 180)), self.FULL, 180))
        A, B = self.GAP; w = np.where(self.roll >= B, self.roll - 360, self.roll)
        return share * (np.minimum(w, A) + (B - 360 - A) * ramp(w, A, B))
    def swing(self, t, tw=0.0):
        I = np.array([1.0, 0, 0, 0]); a = np.radians(self.rolled(tw)) / 2
        return qmul(self.p.q[SH_], qmul(slerp(I, self.sw, t), np.concatenate([np.cos(a)[:, None], np.sin(a)[:, None] * self.arm], 1)))
    def add(self, name, q, push=None):
        """push [P, 3] is in the bone's own (rest-aligned) frame."""
        w = None if push is None else np.einsum('pij,pj->pi', qmat(q), push)
        self.p.add(name, q, SH_, self.J, w)
def ramp(x, a, c): t = np.clip((x - a) / (c - a), 0, 1); return t * t * (3 - 2 * t)

def lay2(b, d1, d2):
    """Two full rings: at d1 (the cap's) and d2 (the arm's) along the same lines. The second's vertices are new."""
    V, T, W, r1 = lay(b, d1); m = band(b); BT = b.T[m]; A, B, C = (b.V[BT[:, i]] for i in range(3)); r2 = []; V2, W2 = [], []
    for k in range(8):
        d = b.V[ELBOW_OF[k]] - b.V[ARMHOLE[k]]; p = b.V[ARMHOLE[k]] + unit3(d) * d2[k]; q, w = closest_on_tris(p, A, B, C); j = np.argmin(((q - p) ** 2).sum(1))
        r2.append(len(V) + k); V2.append(q[j]); W2.append(w[j] @ b.W[BT[j]])
    V = np.concatenate([V, V2]); W = np.concatenate([W, W2]); s1, e = set(r1), set(ELBOW_OF)
    keep = np.array([not (set(t) <= (s1 | e) and set(t) & s1 and set(t) & e) for t in T.tolist()]); new = []
    for k in range(8):
        j = (k + 1) % 8
        for lo, hi in ((r1, r2), (r2, ELBOW_OF)):
            a0, a1, h1, h0 = lo[k], lo[j], hi[j], hi[k]
            new += [(a0, a1, h1), (a0, h1, h0)] if np.linalg.norm(V[a0] - V[h1]) <= np.linalg.norm(V[a1] - V[h0]) else [(a0, a1, h0), (a1, h1, h0)]
    new = np.array(new); cen = V[r2].mean(0); n = np.cross(V[new[:, 1]] - V[new[:, 0]], V[new[:, 2]] - V[new[:, 0]])
    if ((V[new].mean(1) - cen) * n).sum() < 0: new = new[:, [0, 2, 1]]
    return V, np.concatenate([T[keep], new]), W, r1, r2

def hull_width(P):
    """Least width of 2D points, over 90 directions."""
    a = np.radians(np.arange(0, 180, 2)); D = P @ np.stack([np.cos(a), np.sin(a)]); return (D.max(0) - D.min(0)).min()
class Lab:
    def __init__(self, b=None, P=None):
        self.b = b or body()
        self.names, self.R, self.rb = P or more_poses(self.b)
        self.at = np.arange(1.0, 2.51, 0.25)
    def pose(self, make):
        """make(h) adds its helper bones. -> Pose, Helpers"""
        p = Pose(self.b, self.R, self.rb); h = Helpers(self.b, p); make(h) if make else None; return p, h
    def skin(self, V, W, extra, p):
        """W over b.bones; extra {bone name: [V] weights} for helpers (W already leaves room for them)."""
        dn = [x for x, d in zip(self.b.bones, self.b.deform) if d]; Wa = W[:, [self.b.bi[x] for x in dn]]
        for k, w in (extra or {}).items(): dn = dn + [k]; Wa = np.concatenate([Wa, w[:, None]], 1)
        q, t = p.arrays(dn); return lbs(V, Wa / Wa.sum(1, keepdims=True), q, t)
    def widths(self, X, T, ring, p):
        """[poses, slices]: the slice's least width, in the posed upper arm's frame; faces from the ring to the elbow only."""
        s = set(ring) | set(ELBOW_OF) | set(range(450, 458)) | set(ARMHOLE); F = np.array([t for t in T.tolist() if set(t) <= s and set(t) & (set(ring) | set(range(450, 458)))])
        arm = unit3(self.b.head['forearm.L'] - self.b.head[AX]); u = unit3(np.cross(arm, [0, 0, 1.0])); w = np.cross(arm, u)
        q = qmat(p.q[AX]); out = np.full((len(X), len(self.at)), np.nan)
        for i in range(len(X)):
            Y = (X[i] - p.x[AX][i]) @ q[i]; h = Y @ arm; Q = np.stack([Y @ u, Y @ w], 1)
            for j, c in enumerate(self.at):
                pts = []
                for t in F:
                    for a, e in ((0, 1), (1, 2), (2, 0)):
                        ha, he = h[t[a]] - c, h[t[e]] - c
                        if ha * he < 0: f = ha / (ha - he); pts.append(Q[t[a]] * (1 - f) + Q[t[e]] * f)
                if len(pts) > 5: out[i, j] = hull_width(np.array(pts))
        return out
    def cap(self, X, V, r1, p):
        v = r1[3:8]; q = qmat(p.q[SH_]); Y = np.einsum('pvi,pij->pvj', X[:, v] - p.x[SH_][:, None], q) + self.b.head[SH_]
        return np.linalg.norm(Y - V[v], axis=2).mean(1)
