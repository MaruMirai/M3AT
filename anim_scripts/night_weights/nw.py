"""Night weights lab: the v2 body skinned in numpy as the game and Blender skin it (linear blend), and measures of how
it holds up posed. Data from dump.py (the body) and pose_dump.py (each pose's skinning matrices)."""
import numpy as np, sys
sys.path.insert(0, '/home/t/Programs/rimworld/M3AT/anim_scripts/joint_lab')
from jointlab import winding, tri_samples
S = '/home/t/Programs/rimworld/M3AT/Models/unused/night_weights_data'

class Body:
    def __init__(self, dump, kdump):
        d = np.load(dump); k = np.load(kdump)
        self.V = d['V']; self.T = d['T']; self.E = d['E']; self.groups = list(d['groups'])
        self.deform = list(k['deform']); self.K = k['K']; self.names = list(k['names']); self.check = k['check']
        self.bi = {n: i for i, n in enumerate(self.deform)}
        W = np.zeros((len(self.V), len(self.deform)))
        for j, g in enumerate(self.groups):
            if g in self.bi: W[:, self.bi[g]] = d['W'][:, j]
        self.W0 = W
        self.keys = {n[4:]: d[n] for n in d.files if n.startswith('key_')}
        self.ML = d['ML']; self.dnames = list(d['deform']); self.tails = d['tails']
        self.head = {n: self.ML[i][:3, 3] for i, n in enumerate(self.dnames)}
        self.tail = {n: self.tails[i] for i, n in enumerate(self.dnames)}

    def norm(self, W):
        t = W.sum(1, keepdims=True); t[t == 0] = 1; return W / t

    def skin(self, W, poses=None, V=None):
        """Posed vertices [poses, verts, 3] by linear blend skinning (weights normalised; unweighted stay put)."""
        V = self.V if V is None else V
        K = self.K if poses is None else self.K[poses]
        Wn = self.norm(W); still = 1 - Wn.sum(1)
        Vh = np.concatenate([V, np.ones((len(V), 1))], 1)
        # [p, b, 3, 4] x [v, 4] -> [p, v, b, 3], weighted
        X = np.einsum('pbij,vj->pvbi', K[:, :, :3, :], Vh)
        return np.einsum('pvbi,vb->pvi', X, Wn) + still[None, :, None] * V[None]

def volume(P, T):
    return np.einsum('...ij,...ij->...i', P[..., T[:, 0], :], np.cross(P[..., T[:, 1], :], P[..., T[:, 2], :])).sum(-1) / 6

def normals(P, T):
    n = np.cross(P[..., T[:, 1], :] - P[..., T[:, 0], :], P[..., T[:, 2], :] - P[..., T[:, 0], :])
    return n / (np.linalg.norm(n, axis=-1)[..., None] + 1e-12)

REGIONS = ['shoulder', 'hip', 'spine', 'neck', 'breast', 'wrist', 'fingers', 'ankle', 'elbow', 'knee']

def zones(b):
    """Each region's faces (both sides), by where their middles lie in the rest pose (Blender space, the figure facing -y,
    its left at +x)."""
    C = b.V[b.T].mean(1); x = np.abs(C[:, 0]); Cm = C * np.where(C[:, :1] < 0, [-1, 1, 1], [1, 1, 1])   # mirrored to the left
    near = lambda bone, r: np.linalg.norm(Cm - b.head[bone], axis=1) < r
    z = {}
    z['shoulder'] = near('upper_arm.L', 2.3) & ~near('forearm.L', 1.0)
    z['hip'] = near('thigh.L', 3.0)
    z['spine'] = (x < 2.6) & (C[:, 2] > 12.8) & (C[:, 2] < 18.0)
    z['neck'] = (C[:, 2] > 19.0) & (np.linalg.norm(C - [0, -0.15, 20.2], axis=1) < 1.8)
    z['breast'] = (C[:, 2] > 15.8) & (C[:, 2] < 18.6) & (C[:, 1] < -0.8) & (x < 2.4)
    z['wrist'] = near('hand.L', 1.6) & (Cm[:, 0] < 8.4)
    z['fingers'] = Cm[:, 0] > 8.0
    z['ankle'] = near('foot.L', 1.3) | (C[:, 2] < 1.6)
    z['elbow'] = near('forearm.L', 1.6)
    z['knee'] = near('shin.L', 2.0)
    return z

class Meter:
    """Measures for posed bodies: buried share of each region's surface, faces turned over, volume, edge stretch."""
    def __init__(self, b, per_area=40.0):
        self.b = b; self.z = zones(b); self.T = b.T
        self.ti, self.bary = tri_samples(b.V, b.T, per_area)
        self.n0 = normals(b.V, b.T)
        A = b.V[b.T]; self.area = 0.5 * np.linalg.norm(np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]), axis=1)
        self.vol0 = volume(b.V, b.T)
        # each region's edges (both ends' faces in the region)
        self.edges = {}
        for r, m in self.z.items():
            vs = np.unique(b.T[m]); keep = np.isin(b.E, vs).all(1); self.edges[r] = b.E[keep]

    def measure(self, W, P, pose, regions=None, V0=None):
        """One posed body P (verts x 3) skinned with W in pose index pose: {region: (buried share, turned, stretch)}."""
        b = self.b; T = self.T; V0 = b.V if V0 is None else V0
        q = P[T[self.ti]]; S = np.einsum('ij,ijk->ik', self.bary, q)
        N = normals(P, T); out = {}
        # expected normals: rest normal turned by the face's bones, blended
        Wf = b.norm(W)[T].mean(1)                                    # faces x bones
        Rb = b.K[pose, :, :3, :3]                                     # bones x 3 x 3
        n0 = normals(V0, T)
        ex = np.einsum('fb,bij,fj->fi', Wf, Rb, n0) + (1 - Wf.sum(1))[:, None] * n0
        turned = (ex * N).sum(1) < 0
        for r in (regions or REGIONS):
            m = self.z[r]; sm = m[self.ti]
            if sm.sum() == 0: continue
            w = winding32(P, T, S[sm] + 0.01 * N[self.ti[sm]])
            bur = (w > 0.75).mean()
            e = self.edges[r]; l0 = np.linalg.norm(V0[e[:, 0]] - V0[e[:, 1]], axis=1); l1 = np.linalg.norm(P[e[:, 0]] - P[e[:, 1]], axis=1)
            out[r] = (bur, int(turned[m].sum()), float(np.abs(np.log(l1 / l0)).mean()))
        return out

def winding32(V, T, Q, chunk=2000):
    """winding() in float32 with the coordinates kept apart (numpy sums over a last axis of 3 slowly)."""
    V = V.astype(np.float32); Q = Q.astype(np.float32)
    out = np.empty(len(Q), np.float32)
    for i in range(0, len(Q), chunk):
        q = Q[i:i + chunk]
        a = [V[T[:, 0], k][None] - q[:, k, None] for k in range(3)]
        b = [V[T[:, 1], k][None] - q[:, k, None] for k in range(3)]
        c = [V[T[:, 2], k][None] - q[:, k, None] for k in range(3)]
        la = np.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]); lb = np.sqrt(b[0] * b[0] + b[1] * b[1] + b[2] * b[2])
        lc = np.sqrt(c[0] * c[0] + c[1] * c[1] + c[2] * c[2])
        det = a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])
        ab = a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; bc = b[0] * c[0] + b[1] * c[1] + b[2] * c[2]; ca = c[0] * a[0] + c[1] * a[1] + c[2] * a[2]
        den = la * lb * lc + ab * lc + bc * la + ca * lb
        out[i:i + chunk] = np.arctan2(det, den).sum(1) / (2 * np.pi)
    return out
