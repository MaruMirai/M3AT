"""Weights for the points a hem cuts on the body's edges, so ordinary skinning keeps them on the skin (outside Blender).

A hem point lies on a body edge, part way between its ends. The skin there stays on the line between the two ends'
posed places (pinned_hems.py); no one set of weights follows that in every pose, but some come much nearer than the two
ends' weights blended. Compared here:
  blended  the two ends' weights by the point's share (what loop_cut.py and the exporter give it)
  cut-off  the end outside the garment's (Maru's idea)
  kept     the end inside the garment's
  bone     the one bone that follows best (the limb's own, between two joints)
  fitted   the mix of the bones round it that follows the skin best over the training poses and the body shapes (SHAPES): least squares, no weight
           under 0, adding up to 1, what is off along the skin's normal (sinking in, standing off) counted NORMAL times
           what slides along it, and sinking in counted SINK times standing off; the two sides fitted as one, mirrored
  pinned   the posed ends blended, which needs the shader (pinned_hems.py)

  python3 hem_weights.py <train.npz> <test.npz> <folder with .places.npz> <out folder> [garment ...]

train and test are qa_dump.py --every's of pose_set.py's two halves, which share no clip. Scores are from test alone:
each hem point's height over the skin it lies on, along that skin's own normal (so a fold of the body elsewhere doesn't
count), under 0 sunk in. Writes <out>/<garment>.hemw.npz (the fitted weights) and
<garment>.scores.json."""
import json, os, sys
import numpy as np
from qa_lib import *
from pinned_hems import Placed

NORMAL = 3.0     # squared, below: how much more being off along the normal counts than sliding
SINK = 3.0
ROUNDS = 6       # fits, each weighting the poses by whether the last sank in them
LEAST = 0.02     # a weight under this is dropped and the rest fitted again
# The body shapes fitted together. Tried: the basic one and Fat, Hulk, Thin, Female and Male (each over a third of the
# poses). Nothing showed less skin in them that way, and some more, in the shapes as on the basic body (hem_check.py).
SHAPES = (None,)
SHAPE_STEP = 3   # each shape but the first over every this many poses
METHODS = ('blended', 'cut-off', 'kept', 'bone', 'fitted', 'pinned')


def simplex(Y):
    """Each row of Y moved to the nearest weights (none under 0, adding up to 1)."""
    U = -np.sort(-Y, axis=1)
    C = np.cumsum(U, 1) - 1
    k = np.arange(1, Y.shape[1] + 1)
    rho = (U - C / k > 0).sum(1)
    return np.maximum(Y - (C[np.arange(len(Y)), rho - 1] / rho)[:, None], 0)


def solve(G, h, w, steps=1500):
    """Weights making w G w - 2 h w least (accelerated projected gradient)."""
    L = max(np.linalg.eigvalsh(G)[-1], 1e-9)
    y, t = w.copy(), 1.0
    for _ in range(steps):
        n = simplex((y - (G @ y - h) / L)[None])[0]
        t2 = (1 + np.sqrt(1 + 4 * t * t)) / 2
        y = n + (t - 1) / t2 * (n - w)
        if np.abs(n - w).max() < 1e-8:
            w = n
            break
        w, t = n, t2
    return w


class Hem(Placed):
    """A garment with its hem points' skinning chosen: method sets its weights (or, for pinned, the correction)."""

    def __init__(self, path, body):
        Placed.__init__(self, path, body)
        self.body = body
        self.offset = float(np.load(path)['offset'])
        d = np.load(path)
        self.ease, self.extra = d['ease'], d['extra']
        self.blended = self.W.copy()
        self.method = 'blended'
        self.keys = {}
        whole = {int(i[0]) for i, h in zip(self.idx, self.hem) if not h}
        self.kept_end = np.full(len(self.P), -1)   # which of its ends is in the garment (-1: both or neither)
        for p in np.nonzero(self.hem)[0]:
            ends = [c for c in range(3) if self.s[p, c] > 1e-9]
            inside = [c for c in ends if int(self.idx[p, c]) in whole]
            if len(ends) == 2 and len(inside) == 1:
                self.kept_end[p] = inside[0]
        faces = {}
        for k, t in enumerate(body.T):
            for a, b in ((0, 1), (1, 2), (2, 0)):
                faces.setdefault(frozenset((int(t[a]), int(t[b]))), []).append(k)
        self.faces = [faces.get(frozenset(int(self.idx[p, c]) for c in range(3) if self.s[p, c] > 1e-9), [])
                      if self.hem[p] else [] for p in range(len(self.P))]

    def ends(self, method):
        W = self.blended.copy()
        for p in np.nonzero(self.kept_end >= 0)[0]:
            c = self.kept_end[p]
            other = next(k for k in range(3) if k != c and self.s[p, k] > 1e-9)
            W[p] = self.body.W[self.idx[p, c if method == 'kept' else other]]
        return W

    def shape(self, key=None, amount=1.0):
        """The points, and the places pinning poses, in a body shape (the key on the body, the offset along its normals)."""
        b = self.body
        V = b.V + amount * b.keys[key] if key else b.V
        N = vertex_normals(V, b.T)
        X = V[self.idx] + N[self.idx] * (self.offset * self.ease)[:, None, None]
        P = np.einsum('pc,pcx->px', self.s, X)
        P += unit(np.einsum('pc,pcx->px', self.s, N[self.idx])) * self.extra[:, None]
        return P, X

    def posed(self, K, key=None, amount=1.0):
        P, X = self.shape(key, amount)
        Q = skin(P, self.W, K)
        if self.method == 'pinned':
            C = np.einsum('pc,pcb,pcx->pbx', self.s, self.body.W[self.idx], X - P[:, None, :])
            Q = Q + np.einsum('bij,pbj->pi', K[:, :3, :3], C)
        return Q


def skins(g, body, key=None):
    """For each pose, each hem point's place on the posed skin and the skin's normal there: two [poses, hem points, 3]."""
    hp = np.nonzero(g.hem)[0]
    V = body.V + body.keys[key] if key else body.V
    on, nrm = [], []
    for K in body.K:
        Q = skin(V, body.W, K)
        f = face_normals(Q, body.T, False)
        on.append(np.einsum('pc,pcx->px', g.s[hp], Q[g.idx[hp]]))
        nrm.append(unit(np.array([f[g.faces[p]].sum(0) for p in hp])))
    return np.array(on), np.array(nrm)


def candidates(g, body, p, near):
    """The bones that may move hem point p: those of the vertices within two edges of its ends. (With one, the points
    over the elbow's crease weren't offered the upper arm: no vertex beside them is on it.)"""
    vs = {int(g.idx[p, c]) for c in range(3) if g.s[p, c] > 1e-9}
    for _ in range(2):
        vs |= {x for v in vs for x in near[v]}
    return np.nonzero((body.W[list(vs)] > 1e-3).any(0))[0]


def mirrored(body):
    """Each bone's twin on the other side."""
    flip = lambda n: n[:-2] + {'.L': '.R', '.R': '.L'}[n[-2:]] if n[-2:] in ('.L', '.R') else n
    return np.array([body.bi[flip(n)] for n in body.deform])


def fit(g, body, report=None):
    """The fitted weights and the best single bone for each hem point, from body's poses: (fitted, bone), all points."""
    hp = np.nonzero(g.hem)[0]
    sets = []   # (the poses' matrices, the points at rest, where they should be, the skin's normals), a shape each
    every = body.K
    for key in SHAPES:
        body.K = every if key is None else every[::SHAPE_STEP]
        _, nrm = skins(g, body, key)
        P, X = g.shape(key)
        want = np.array([np.einsum('pc,pcx->px', g.s[hp], np.stack([skin(X[hp, c], body.W[g.idx[hp, c]], K) for c in range(3)], 1))
                         for K in body.K])
        sets.append((body.K, P, want, nrm))
    body.K = every
    near = {i: set() for i in range(len(body.V))}
    for t in body.T:
        for a in t:
            near[int(a)] |= {int(x) for x in t}
    flip = mirrored(body)
    twin = np.argmin(np.linalg.norm(g.P[hp][:, None] * [-1, 1, 1] - g.P[hp][None], axis=2), 1)
    good = np.linalg.norm(g.P[hp] * [-1, 1, 1] - g.P[hp][twin], axis=1) < 5e-3
    fitted, single = g.blended.copy(), g.blended.copy()
    done = set()
    for n, p in enumerate(hp):
        if n in done:
            continue
        pair = [(n, False)] + ([(int(twin[n]), True)] if good[n] and twin[n] != n else [])
        cand = candidates(g, body, p, near)
        if len(pair) == 1 and good[n]:   # on the middle: its own twin
            cand = np.unique(np.concatenate([cand, flip[cand]]))
        A, b, N = [], [], []
        for m, other in pair:
            bones = flip[cand] if other else cand
            for K, P, want, nrm in sets:
                A.append(np.einsum('kbij,j->kib', K[:, bones, :3, :], np.append(P[hp[m]], 1.0)))   # [poses, 3, bones]
                b.append(want[:, m])
                N.append(nrm[:, m])
        A, b, N = np.concatenate(A), np.concatenate(b), np.concatenate(N)

        # Solved about the point's own rest, so the large shared translation doesn't drown the differences.
        cost = [(((A[:, :, k] - b) ** 2).sum(1) + (NORMAL ** 2 * np.where(((A[:, :, k] - b) * N).sum(1) < 0, SINK, 1) - 1)
                 * ((A[:, :, k] - b) * N).sum(1) ** 2).mean() for k in range(len(cand))]
        one = int(np.argmin(cost))
        best = np.full(len(cand), 1.0 / len(cand))
        best = best * 0.5
        best[one] += 0.5
        Ac = A - b[:, :, None]          # (weights add up to 1, so the aim can be taken out of every column)
        Acn = np.einsum('kib,ki->kb', Ac, N)
        base = np.einsum('kib,kic->bc', Ac, Ac)
        use = np.ones(len(cand), bool)
        for rnd in range(ROUNDS + 2):
            gap = Acn[:, use] @ best[use]
            e = NORMAL ** 2 * np.where(gap < 0, SINK, 1.0) - 1
            G = (base + np.einsum('k,kb,kc->bc', e, Acn, Acn))[np.ix_(use, use)] / len(A)
            w = solve(G, np.zeros(use.sum()), best[use])
            if len(pair) == 1 and good[n]:
                full = np.zeros(len(cand))
                full[use] = w
                where = {int(x): k for k, x in enumerate(cand)}
                full = (full + full[[where[int(flip[x])] for x in cand]]) / 2
                w = full[use]
            best = np.zeros(len(cand))
            best[use] = w
            if rnd == ROUNDS:
                use &= best >= LEAST
                best = best * use
                best /= best.sum()
        for m, other in pair:
            bones = flip[cand] if other else cand
            fitted[hp[m]] = 0
            np.add.at(fitted[hp[m]], bones, best)
            single[hp[m]] = 0
            single[hp[m]][bones[one]] = 1
            done.add(m)
    return fitted, single


def score(g, body, on, nrm, key=None):
    """Each pose and hem point: the height over the skin along its normal, and how far from where it should be."""
    hp = np.nonzero(g.hem)[0]
    P, X = g.shape(key)
    up, off = [], []
    for k, K in enumerate(body.K):
        Q = g.posed(K, key)[hp]
        up.append(((Q - on[k]) * nrm[k]).sum(1))
        want = np.einsum('pc,pcx->px', g.s[hp], np.stack([skin(X[hp, c], body.W[g.idx[hp, c]], K) for c in range(3)], 1))
        off.append(np.linalg.norm(Q - want, axis=1))
    return np.array(up), np.array(off)


if __name__ == '__main__':
    train, test = Body(sys.argv[1]), Body(sys.argv[2])
    folder, out = sys.argv[3:5]
    os.makedirs(out, exist_ok=True)
    names = sys.argv[5:] or sorted(f[:-len('.places.npz')] for f in os.listdir(folder) if f.endswith('.places.npz'))
    print('trained on %d poses, scored on %d others (the bends are in both)' % (len(train.names), len(test.names)))
    results = {}
    for n in names:
        path = os.path.join(folder, n + '.places.npz')
        g = Hem(path, train)
        if not g.hem.any():
            print('%-19s no hem points cut on an edge (its hems are all on body vertices)' % n)
            continue
        fitted, single = fit(g, train)
        np.savez(os.path.join(out, n + '.hemw.npz'), fitted=fitted, single=single, deform=np.array(train.deform))
        t = Hem(path, test)
        on, nrm = skins(t, test)
        fresh = np.array([not x.startswith('bend:') and x != 'rest' for x in test.names])
        sets = {'blended': t.blended, 'cut-off': t.ends('cut-off'), 'kept': t.ends('kept'), 'bone': single,
                'fitted': fitted, 'pinned': t.blended}
        results[n] = {'hem points': int(t.hem.sum()), 'bones most': int((fitted > 1e-6).sum(1).max())}
        line = '%-19s %3d' % (n, t.hem.sum())
        for m in METHODS:
            t.W, t.method = sets[m], m
            up, off = score(t, test, on, nrm)
            u, o = up[fresh], off[fresh]
            r = {'worst': float(u.min()), 'p1': float(np.percentile(u, 1)), 'sunk': float((u < 0).mean()),
                 'drift': float(o.mean()), 'drift95': float(np.percentile(o, 95)), 'drift_most': float(o.max()),
                 'bends_worst': float(up[~fresh].min())}
            results[n][m] = r
            line += ' | %s %5.2f %4.1f%% %.2f' % (m, r['worst'], 100 * r['sunk'], r['drift'])
        print(line, flush=True)
        json.dump(results[n], open(os.path.join(out, n + '.scores.json'), 'w'), indent=1)
