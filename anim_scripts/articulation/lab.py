"""Articulation lab: the v2 body posed in numpy by any set of bones (the clips' bones, the rig's helper bones, and more
helpers given as functions) and by any skinning method, so every idea is judged on the same poses.
Blender's world space and units: z up, the figure facing -y, its left at +x. Data: Models/unused/articulation_data/."""
import numpy as np, os
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.path.join(ROOT, 'Models/unused/articulation_data')
NW = os.path.join(ROOT, 'Models/unused/night_weights_data')

# ---- quaternions (w x y z), arrays of [..., 4]
def qmul(a, b):
    aw, ax, ay, az = np.moveaxis(a, -1, 0); bw, bx, by, bz = np.moveaxis(b, -1, 0)
    return np.stack([aw*bw-ax*bx-ay*by-az*bz, aw*bx+ax*bw+ay*bz-az*by, aw*by-ax*bz+ay*bw+az*bx, aw*bz+ax*by-ay*bx+az*bw], -1)
def qconj(q): return q * np.array([1, -1, -1, -1.0])
def qmat(q):
    w, x, y, z = np.moveaxis(q / np.linalg.norm(q, axis=-1, keepdims=True), -1, 0)
    return np.stack([np.stack([1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], -1), np.stack([2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)], -1),
                     np.stack([2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)], -1)], -2)
def matq(R):
    R = np.asarray(R, float); s = R.shape[:-2]; M = R.reshape(-1, 3, 3)
    t = np.trace(M, axis1=1, axis2=2); q = np.empty((len(M), 4))
    c = np.stack([t, M[:, 0, 0], M[:, 1, 1], M[:, 2, 2]], 1).argmax(1)
    for k, m in enumerate(M):   # the biggest part first, so it holds at 180 degrees
        if c[k] == 0:
            r = np.sqrt(1 + t[k]); q[k] = [r/2, (m[2,1]-m[1,2])/(2*r), (m[0,2]-m[2,0])/(2*r), (m[1,0]-m[0,1])/(2*r)]
        else:
            i = c[k] - 1; j = (i+1) % 3; l = (i+2) % 3
            r = np.sqrt(max(1 + m[i,i] - m[j,j] - m[l,l], 1e-12)); q[k, 0] = (m[l,j]-m[j,l])/(2*r)
            q[k, 1+i] = r/2; q[k, 1+j] = (m[j,i]+m[i,j])/(2*r); q[k, 1+l] = (m[l,i]+m[i,l])/(2*r)
    return q.reshape(s + (4,))
def axq(axis, deg):
    a = np.asarray(axis, float); a = a / np.linalg.norm(a); h = np.radians(deg) / 2
    return np.concatenate([[np.cos(h)], np.sin(h) * a])
def axm(axis, deg): return qmat(axq(axis, deg))
def slerp(a, b, t):
    """a and b [..., 4], t a number or an array; the short way round."""
    d = (a * b).sum(-1, keepdims=True); b = np.where(d < 0, -b, b); d = np.abs(d).clip(0, 1)
    th = np.arccos(d); s = np.sin(th); t = np.asarray(t)[..., None] if np.ndim(t) else t
    near = s < 1e-6
    out = np.where(near, a * (1 - t) + b * t, (np.sin((1 - t) * th) * a + np.sin(t * th) * b) / np.where(near, 1, s))
    return out / np.linalg.norm(out, axis=-1, keepdims=True)
def twist(q, axis):
    """(swing, twist) with q = swing * twist, twist about axis (swing-twist). Past 180 the twist is taken the short way."""
    a = np.asarray(axis, float); a = a / np.linalg.norm(a)
    p = (q[..., 1:] * a).sum(-1, keepdims=True) * a
    t = np.concatenate([q[..., :1], p], -1); n = np.linalg.norm(t, axis=-1, keepdims=True)
    t = np.where(n < 1e-9, np.array([1.0, 0, 0, 0]), t / np.maximum(n, 1e-9)); t = np.where(t[..., :1] < 0, -t, t)
    return qmul(q, qconj(t)), t
def angle(q): return np.degrees(2 * np.arctan2(np.linalg.norm(q[..., 1:], axis=-1), np.abs(q[..., 0])))

class Body:
    def __init__(self, file='nw.npz'):
        d = np.load(file if os.path.isabs(file) else os.path.join(DATA, file)); self.d = d
        self.V, self.T, self.TP, self.E = d['V'], d['T'], d['TP'], d['E']
        self.bones = list(d['bones']); self.bi = {n: i for i, n in enumerate(self.bones)}
        self.deform = d['deform']; self.parent = d['parent']; self.M = d['M']; self.W = d['W'] / d['W'].sum(1, keepdims=True)
        self.head = {n: self.M[i][:3, 3] for i, n in enumerate(self.bones)}
        self.tail = {n: d['tail'][i] for i, n in enumerate(self.bones)}
        self.keys = {k[4:]: d[k] for k in d.files if k.startswith('key_')}; self.push = d['push']

def anchored(V, D, p, near=16):
    """How a body key's moves D carry the point p: as export_frames.py's anchor and moved do for the joints."""
    d = np.linalg.norm(V - p, axis=1); i = np.argsort(d)[:near]; w0 = 1 / (d[i] ** 2 + 1e-6); w0 /= w0.sum()
    cs = np.concatenate([V[i], np.ones((len(i), 1))], 1); w = w0
    try:
        x = w0 + cs @ np.linalg.solve(cs.T @ cs, np.append(p, 1.0) - cs.T @ w0)
        if abs(x.sum() - 1) < 1e-6 and np.abs(x).max() < 3: w = x
    except np.linalg.LinAlgError: pass
    return w @ D[i]
def shaped(b, key):
    """The body in a shape key at 1, its joints moved with the flesh round them as the game moves them (skin.txt's db)."""
    import copy
    s = copy.copy(b); D = b.keys[key]; s.V = b.V + D; s.key = D; s.V0 = b.V
    s.head = {n: h + anchored(b.V, D, h) for n, h in b.head.items()}; return s

HELPERS = ('elbow_half', 'elbow_crease', 'elbow_ref', 'knee_half', 'knee_crease', 'knee_ref', 'hip_half', 'arm_half')
def is_helper(n): return n.rsplit('.', 1)[0] in HELPERS

class Pose:
    """One or many poses: q[bone] world turns [P, 4] and x[bone] where the bone's rest head goes [P, 3]."""
    def __init__(self, b, R, rbones):
        self.b = b; P = len(R); self.n = P; self.q, self.x = {}, {}
        rb = {n: i for i, n in enumerate(rbones)}
        for i, n in enumerate(b.bones):
            if is_helper(n): continue
            p = b.bones[b.parent[i]] if b.parent[i] >= 0 else None
            self.q[n] = matq(R[:, rb[n]]) if n in rb else self.q[p]
            self.x[n] = np.repeat(b.head[n][None], P, 0) if p is None else self.at(p, b.head[n])
        self.rig_helpers()
    def at(self, bone, pt):
        """Where the bone takes a rest place."""
        return self.x[bone] + np.einsum('pij,j->pi', qmat(self.q[bone]), pt - self.b.head[bone])
    def add(self, name, q, carrier, head=None, push=None):
        """A helper: turned to q, its head (rest place head) carried by carrier; push: a world move added [P, 3]."""
        if head is not None: self.b.head[name] = np.asarray(head, float)
        self.q[name] = q; self.x[name] = self.at(carrier, self.b.head[name]) + (0 if push is None else push)
    def half(self, name, a, c, t=0.5, head=None):
        self.add(name, slerp(self.q[a], self.q[c], t), a, head)
    def bend(self, joint, length, up):
        """The angle between a limb bone and where its parent would carry it straight (free of its roll), radians."""
        end = {'forearm': 'hand', 'shin': 'foot'}[joint[:-2]] + joint[-2:]
        d = np.linalg.norm(self.at(up, self.b.head[end]) - self.x[end], axis=1)
        return 2 * np.arcsin(np.clip(d / (2 * length), 0, 1)), d
    def rig_helpers(self):
        b = self.b
        for s in 'LR':
            for half, crease, par, ch, r, g, cap in (('elbow_half', 'elbow_crease', 'upper_arm', 'forearm', 0.8339, b.push[0], b.push[1]),
                                                     ('knee_half', 'knee_crease', 'thigh', 'shin', 1.4915, b.push[2], b.push[3])):
                h, c, par, ch = (n + '.' + s for n in (half, crease, par, ch))
                if h not in b.bi: continue
                self.half(h, par, ch)
                L2 = {'elbow_half': 26.2628, 'knee_half': 141.2387}[half]
                _, d = self.bend(ch, np.sqrt(L2) / 2, par)
                p = g * r * np.minimum(1 / np.sqrt(np.maximum(1 - d * d / L2, 0.0025)) - 1, cap)
                z = b.M[b.bi[c]][:3, 2]
                self.add(c, self.q[h], par, push=np.einsum('pij,j->pi', qmat(self.q[h]), z) * p[:, None])
            for h, par, ch in (('hip_half', 'spine', 'thigh'), ('arm_half', 'shoulder', 'upper_arm')):
                if h + '.' + s in b.bi: self.half(h + '.' + s, par if par == 'spine' else par + '.' + s, ch + '.' + s)
    def arrays(self, names):
        """q [P, B, 4] and t [P, B, 3]: vertex -> R v + t."""
        q = np.stack([self.q[n] for n in names], 1); x = np.stack([self.x[n] for n in names], 1)
        h = np.stack([self.b.head[n] for n in names]); return q, x - np.einsum('pbij,bj->pbi', qmat(q), h)

# ---- skinning methods: W [V, B] over names
def lbs(V, W, q, t):
    X = np.einsum('pbij,vj->pvbi', qmat(q), V) + t[:, None]
    return np.einsum('pvbi,vb->pvi', X, W)
def dqs(V, W, q, t):
    """Dual quaternions, each bone's sign by the vertex's heaviest bone (as Blender's Preserve Volume does)."""
    P, B = q.shape[:2]; tq = np.concatenate([np.zeros((P, B, 1)), t], -1); qd = 0.5 * qmul(tq, q)
    piv = W.argmax(1); sg = np.sign(np.einsum('pbi,pvi->pvb', q, q[:, piv])); sg[sg == 0] = 1
    w = sg * W[None]; r = np.einsum('pvb,pbi->pvi', w, q); d = np.einsum('pvb,pbi->pvi', w, qd)
    n = np.linalg.norm(r, axis=-1, keepdims=True); r = r / n; d = d / n
    tr = 2 * qmul(d, qconj(r))[..., 1:]
    return np.einsum('pvij,vj->pvi', qmat(r), V) + tr
def blend_q(W, q):
    piv = W.argmax(1); sg = np.sign(np.einsum('pbi,pvi->pvb', q, q[:, piv])); sg[sg == 0] = 1
    r = np.einsum('pvb,pbi->pvi', sg * W[None], q); return r / np.linalg.norm(r, axis=-1, keepdims=True)
def cor(V, W, q, t, C):
    """Optimised centres of rotation (Le and Hodgins 2016): turned by the blended quaternion about where linear skinning
    puts the vertex's centre C."""
    return lbs(C, W, q, t) + np.einsum('pvij,vj->pvi', qmat(blend_q(W, q)), V - C)
def cor_centres(V, T, W, sigma=0.1, sub=2):
    """Le and Hodgins' centre per vertex, over the triangles split sub times (the body's are big: one sample a triangle
    is too few, as the weights change a lot across one)."""
    VV, WW, TT = V, W, T
    for _ in range(sub):
        n = len(VV); a, bb, c = TT.T
        VV = np.concatenate([VV, (VV[a]+VV[bb])/2, (VV[bb]+VV[c])/2, (VV[c]+VV[a])/2]); WW = np.concatenate([WW, (WW[a]+WW[bb])/2, (WW[bb]+WW[c])/2, (WW[c]+WW[a])/2])
        m = len(TT); ab, bc, ca = n + np.arange(m), n + m + np.arange(m), n + 2*m + np.arange(m)
        TT = np.concatenate([np.stack([a, ab, ca], 1), np.stack([ab, bb, bc], 1), np.stack([ca, bc, c], 1), np.stack([ab, bc, ca], 1)])
    Wt = WW[TT].mean(1); Ct = VV[TT].mean(1)
    A = 0.5 * np.linalg.norm(np.cross(VV[TT[:, 1]] - VV[TT[:, 0]], VV[TT[:, 2]] - VV[TT[:, 0]]), axis=1)
    out = V.copy()
    for i in np.where(W.max(1) < 0.999)[0]:
        nz = np.where(W[i] > 1e-4)[0]; s = np.zeros(len(TT))
        for x in range(len(nz)):
            for y in range(x + 1, len(nz)):
                j, k = nz[x], nz[y]; wj, wk, tj, tk = W[i, j], W[i, k], Wt[:, j], Wt[:, k]
                s += wj * wk * tj * tk * np.exp(-((wj * tk - wk * tj) / sigma) ** 2)
        m = s * A
        if m.sum() > 1e-9: out[i] = (m[:, None] * Ct).sum(0) / m.sum()
    return out

# ---- the battery: hard poses of one joint at a time (left side), named "joint move angle", world turns on the clips' bones
CH = ['spine', 'spine.001', 'spine.002', 'spine.003', 'spine.004', 'spine.005', 'spine.006', 'shoulder.L', 'upper_arm.L', 'forearm.L',
      'hand.L', 'hand.L.001', 'hand.L.002', 'thumb.L', 'thumb.L.001', 'thigh.L', 'shin.L', 'foot.L', 'toe.L']
def battery(b):
    names, Rs = [], []; base = [n for n in b.bones if not is_helper(n)]
    par = {n: (b.bones[b.parent[b.bi[n]]] if b.parent[b.bi[n]] >= 0 else None) for n in base}
    def pose(name, turns):
        R = {}
        for n in base:
            p = R[par[n]] if par[n] else np.eye(3); R[n] = p @ turns.get(n, np.eye(3))
        names.append(name); Rs.append(np.array([R[n] for n in base]))
    X, Y, Z = np.eye(3)
    arm = b.head['forearm.L'] - b.head['upper_arm.L']; arm /= np.linalg.norm(arm)
    fore = b.head['hand.L'] - b.head['forearm.L']; fore /= np.linalg.norm(fore)
    down = np.array([0.12, 0, -1.0]); down /= np.linalg.norm(down)
    def to(d, a=arm):   # the shortest turn taking the arm to d
        d = np.asarray(d, float); d = d / np.linalg.norm(d); c = np.cross(a, d)
        return axm(c, np.degrees(np.arctan2(np.linalg.norm(c), a @ d)))
    pose('rest', {})
    pose('arm down', {'upper_arm.L': to(down)})
    pose('arm side 90', {'upper_arm.L': to([1, 0, 0])})
    pose('arm overhead', {'upper_arm.L': axm(Y, -80) @ to([1, 0, 0])})
    pose('arm forward 90', {'upper_arm.L': axm(X, -90) @ to(down)})
    pose('arm forward 160', {'upper_arm.L': axm(X, -160) @ to(down)})
    pose('arm across', {'upper_arm.L': to([-0.65, -0.75, 0])})
    pose('arm back 45', {'upper_arm.L': axm(X, 45) @ to(down)})
    pose('arm roll 90', {'upper_arm.L': axm(arm, 90)})
    for d in (45, 90, 120): pose('hip forward %d' % d, {'thigh.L': axm(X, -d)})
    pose('hip back 35', {'thigh.L': axm(X, 35)})
    pose('hip side 60', {'thigh.L': axm(Y, -60)})
    pose('hip sit wide', {'thigh.L': axm(Z, 50) @ axm(X, -90)})
    pose('both hips 90', {'thigh.L': axm(X, -90), 'thigh.R': axm(X, -90)})
    for d in (60, 90, 120, 150): pose('wrist roll %d' % d, {'hand.L': axm(fore, d)})
    side = np.cross(fore, Z); side /= np.linalg.norm(side)
    pose('wrist bend 80', {'hand.L': axm(side, 80)}); pose('wrist bend -80', {'hand.L': axm(side, -80)})
    pose('wrist roll 90 bend 60', {'hand.L': axm(fore, 90) @ axm(side, 60)})
    sp = ['spine.001', 'spine.002', 'spine.003']
    pose('trunk forward 60', {n: axm(X, 20) for n in sp}); pose('trunk back 45', {n: axm(X, -15) for n in sp})
    pose('waist forward 60', {'spine.001': axm(X, 60)}); pose('trunk twist 60', {n: axm(Z, 20) for n in sp})
    pose('trunk side 45', {n: axm(Y, 15) for n in sp})
    nk = ['spine.004', 'spine.005', 'spine.006']
    pose('neck turn 70', {n: axm(Z, 23.3) for n in nk}); pose('neck forward 50', {'spine.004': axm(X, 50)}); pose('neck back 50', {'spine.004': axm(X, -50)})
    pose('ankle up 40', {'foot.L': axm(X, -40)}); pose('ankle point 60', {'foot.L': axm(X, 60)})
    for d in (90, 120): pose('knee %d' % d, {'shin.L': axm(X, d)})
    return names, np.array(Rs), base

def clip_poses():
    d = np.load(os.path.join(NW, 'poses.npz')); return list(d['names']), d['R'], list(d['bones'])

def volume(P, T): return np.einsum('...ij,...ij->...i', P[..., T[:, 0], :], np.cross(P[..., T[:, 1], :], P[..., T[:, 2], :])).sum(-1) / 6
def tri_normals(P, T):
    n = np.cross(P[..., T[:, 1], :] - P[..., T[:, 0], :], P[..., T[:, 2], :] - P[..., T[:, 0], :]); return n
