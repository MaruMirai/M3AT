"""Weights fitted to the flesh targets over a given set of bones (with helpers), and what each set reaches on the
training poses and on clip frames it was never fitted to. The elbows' and knees' rings (W_clean.npz's keep) stay as they are.
Each training pose is used as it is and mirrored, so the left half's fit also sees the right side's bones; the right half
is the left's mirror and the middle line's is averaged."""
from sheet import *
from scipy.optimize import nnls
KEEP = set(np.load(os.path.join(NW, 'W_half.npz'))['keep'].tolist())
Mx = np.diag([-1.0, 1, 1])
def other(n): return n.replace('.L', '.R') if '.L' in n else n.replace('.R', '.L')
def mirror_map(V):
    d = np.linalg.norm(V[:, None] * [-1, 1, 1] - V[None], axis=2); m = d.argmin(1); assert d.min(1).max() < 1e-3, d.min(1).max(); return m
def mirrored(R, X, rb, mi):
    ix = [rb.index(other(n)) for n in rb]
    return Mx @ R[:, ix] @ Mx, (X * [-1, 1, 1])[:, mi]
def load(which, b):
    d = np.load(os.path.join(DATA, 'flesh_%s.npz' % which)); return list(d['names']), d['R'], list(d['bones']), d['X']

# ---- helper bones: each a function adding bones to a Pose, and the bones it adds
def h_spine(p):
    """Half turns between the trunk's and neck's bones."""
    for a, c in (('spine', 'spine.001'), ('spine.001', 'spine.002'), ('spine.002', 'spine.003'), ('spine.003', 'spine.004')): p.half('half_' + c, a, c, 0.5, p.b.head[c])
    return ['half_spine.001', 'half_spine.002', 'half_spine.003', 'half_spine.004']
def h_ends(p):
    """Half turns at the wrists and ankles."""
    for s in 'LR':
        p.half('wrist_half.' + s, 'forearm.' + s, 'hand.' + s, 0.5, p.b.head['hand.' + s]); p.half('ankle_half.' + s, 'shin.' + s, 'foot.' + s, 0.5, p.b.head['foot.' + s])
    return [n + '.' + s for n in ('wrist_half', 'ankle_half') for s in 'LR']
def h_twist(p):
    """fore_twist: the forearm with the hand's roll (about the forearm's length). arm_swing: the upper arm without its
    roll. thigh_swing: the thigh without its roll."""
    b = p.b; out = []
    for s in 'LR':
        f, h = 'forearm.' + s, 'hand.' + s
        _, t = twist(qmul(qconj(p.q[f]), p.q[h]), b.head[h] - b.head[f])
        p.add('fore_twist.' + s, qmul(p.q[f], t), f, b.head[f])
        for name, par, ch, end in (('arm_swing', 'shoulder.' + s, 'upper_arm.' + s, 'forearm.' + s), ('thigh_swing', 'spine', 'thigh.' + s, 'shin.' + s)):
            sw, _ = twist(qmul(qconj(p.q[par]), p.q[ch]), b.head[end] - b.head[ch]); p.add(name + '.' + s, qmul(p.q[par], sw), par, b.head[ch])
        out += ['fore_twist.' + s, 'arm_swing.' + s, 'thigh_swing.' + s]
    return out

def h_quarters(p):
    """Quarter and three-quarter turns at the hips and shoulders, beside the halves."""
    out = []
    for s in 'LR':
        for k, f in (('q1', 0.25), ('q3', 0.75)):
            p.half('hip_%s.%s' % (k, s), 'spine', 'thigh.' + s, f, p.b.head['thigh.' + s]); p.half('arm_%s.%s' % (k, s), 'shoulder.' + s, 'upper_arm.' + s, f, p.b.head['upper_arm.' + s])
            out += ['hip_%s.%s' % (k, s), 'arm_%s.%s' % (k, s)]
    return out

class Rig:
    """The bones a fit may use: the clips' deforming bones, the rig's helpers if half, and the extra helpers' functions."""
    def __init__(self, b, extra=(), half=True):
        self.b, self.extra = b, extra
        self.base = [n for n, d in zip(b.bones, b.deform) if d and (half or n.rsplit('.', 1)[0] not in ('hip_half', 'arm_half'))]
    def pose(self, R, rb):
        p = Pose(self.b, R, rb); self.names = list(self.base)
        for f in self.extra: self.names += f(p)
        return p

def allowed(b, names, W, hops=2):
    """Which bones each vertex may take: those weighing within a few edges of it, and the helpers round those bones."""
    n = len(b.V); A = np.zeros((n, n), bool); A[b.E[:, 0], b.E[:, 1]] = A[b.E[:, 1], b.E[:, 0]] = True; A |= np.eye(n, dtype=bool)
    N = A.copy()
    for _ in range(hops - 1): N = (N.astype(int) @ A.astype(int)) > 0
    has = (N.astype(int) @ (W > 0.02).astype(int)) > 0      # over W's bones
    col = {x: has[:, b.bi[x]] for x in b.bones}; out = np.zeros((n, len(names)), bool)
    # a helper is open where its bones all are, or for spine halves where either is
    req = {'hip_half': ('spine', 'thigh'), 'arm_half': ('shoulder', 'upper_arm'), 'wrist_half': ('forearm', 'hand'), 'ankle_half': ('shin', 'foot'),
           'hip_q1': ('spine', 'thigh'), 'hip_q3': ('spine', 'thigh'), 'arm_q1': ('shoulder', 'upper_arm'), 'arm_q3': ('shoulder', 'upper_arm'),
           'fore_twist': ('forearm',), 'arm_swing': ('upper_arm',), 'thigh_swing': ('thigh',)}
    for k, x in enumerate(names):
        root, s = (x.rsplit('.', 1) + [''])[:2]
        if x.startswith('half_'): c = x[5:]; out[:, k] = col[c] & col[b.bones[b.parent[b.bi[c]]]]
        elif root in req:
            m = np.ones(n, bool)
            for q in req[root]: m &= col[q if q == 'spine' else q + '.' + s] if q != 'spine' else (col['spine'] | col['spine.001'])
            out[:, k] = m
        elif root in ('push',): out[:, k] = True
        elif root in ('elbow_half', 'elbow_crease', 'knee_half', 'knee_crease'): out[:, k] = False
        elif x in b.bi: out[:, k] = col[x]
    return out

def fit(rig, R, rb, X, mi, ridge=0.02, most=5, prior=None, free=None):
    """Weights [V, names] for the free vertices (the kept ones as they are)."""
    b = rig.b; Rm, Xm = mirrored(R, X, rb, mi); p = rig.pose(np.concatenate([R, Rm]), rb); XX = np.concatenate([X, Xm]); names = rig.names
    q, t = p.arrays(names); M = qmat(q); W0 = np.zeros((len(b.V), len(names)))
    for k, x in enumerate(names):
        if x in b.bi and b.deform[b.bi[x]]: W0[:, k] = b.W[:, b.bi[x]]
    if prior is None: prior = W0
    ok = allowed(b, names, b.W) | (W0 > 0.02); W = W0.copy(); P = len(XX)
    todo = [i for i in range(len(b.V)) if b.V[i, 0] > -1e-4 and i not in KEEP and (free is None or free[i])]
    for i in todo:
        c = np.where(ok[i])[0]; Y = (np.einsum('pbij,j->pbi', M[:, c], b.V[i]) + t[:, c]).transpose(0, 2, 1).reshape(3 * P, -1); y = XX[:, i].reshape(-1)
        for rnd in range(2):
            lam = ridge * np.sqrt(P); big = 1e3
            A = np.concatenate([Y, lam * np.eye(len(c)), big * np.ones((1, len(c)))]); r = np.concatenate([y, lam * prior[i, c], [big]])
            w, _ = nnls(A, r, maxiter=2000); w = w / w.sum()
            if rnd == 0 and (w > 0.01).sum() > most:
                keep = np.argsort(-w)[:most]; Y, c = Y[:, keep], c[keep]
            else: break
        w[w < 0.01] = 0; W[i] = 0; W[i, c] = w / w.sum()
    cols = [names.index(other(x)) for x in names]
    for i in todo:
        j = mi[i]
        if j == i: W[i] = (W[i] + W[i, cols]) / 2
        else: W[j] = W[i, cols]
    return W, names

REG = {'shoulder': ('upper_arm', 2.6), 'hip': ('thigh', 3.0), 'waist': ('spine.001', 3.2), 'neck': ('spine.004', 1.5), 'wrist': ('hand', 1.3), 'ankle': ('foot', 1.5)}
def regions(b):
    Va = b.V * np.where(b.V[:, :1] < 0, [-1, 1, 1], [1, 1, 1]); free = np.array([i not in KEEP for i in range(len(b.V))]); out = {}
    for r, (bn, rad) in REG.items(): out[r] = free & (np.linalg.norm(Va - b.head[bn if bn.startswith('spine') else bn + '.L'], axis=1) < rad)
    return out
def region_poses(names, r):
    k = {'shoulder': ('arm',), 'hip': ('hip', 'both'), 'waist': ('trunk', 'waist'), 'neck': ('neck',), 'wrist': ('wrist',), 'ankle': ('ankle',)}[r]
    return [i for i, n in enumerate(names) if n.split()[0] in k]
def scores(b, X, Y, names=None):
    """Mean and 95th-percentile distance to the target by region: each on its own poses, or on all without names."""
    out = {}
    for r, m in regions(b).items():
        ps = region_poses(names, r) if names is not None else range(len(X))
        d = np.linalg.norm(X[ps][:, m] - Y[ps][:, m], axis=2); out[r] = (d.mean(), np.percentile(d, 95))
    return out
def show(label, s): print('%-34s' % label + ''.join('  %s %.3f/%.3f' % (r, *v) for r, v in s.items()), flush=True)
