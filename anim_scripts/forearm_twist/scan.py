"""Looks over every clip frame of a posed body for faults, by region: faces squashed or stretched against rest, faces
turned over (against the turn of their neighbourhood), and spikes (a vertex far from the middle of its neighbours).
python3 scan.py <dump.npz> <all.npz> [top, 12]"""
from common import *
def regions(b):
    J = [('wrist', 'hand'), ('elbow', 'forearm'), ('shoulder', 'upper_arm'), ('hip', 'thigh'), ('knee', 'shin'), ('ankle', 'foot')]
    P = [(n, b.head[j + '.' + s]) for n, j in J for s in 'LR'] + [('fingers', b.head['hand.%s.001' % s]) for s in 'LR'] + [('waist', b.head['spine.001']), ('chest', b.head['spine.003']), ('neck', b.head['spine.005']), ('pelvis', b.head['spine'])]
    d = np.array([np.linalg.norm(b.V - p, axis=1) for _, p in P]); return np.array([n for n, _ in P])[d.argmin(0)]
def measures(b, X, chunk=2000):
    T, E = b.T, b.E; a0 = np.linalg.norm(tri_normals(b.V, T), axis=1); l0 = np.linalg.norm(b.V[E[:, 0]] - b.V[E[:, 1]], axis=1); nb = np.zeros((len(b.V),) * 2)
    for i, j in E: nb[i, j] = nb[j, i] = 1
    nb /= nb.sum(1, keepdims=True); D0 = b.V - nb @ b.V; d0 = np.linalg.norm(D0, axis=1); lm = nb @ np.array([l0[(E == i).any(1)].mean() for i in range(len(b.V))]); ad = {}
    for k, t in enumerate(T):
        for i in range(3): ad.setdefault(tuple(sorted((t[i], t[i - 1]))), []).append(k)
    pairs = np.array([p for p in ad.values() if len(p) == 2]); out = []
    n0 = tri_normals(b.V, T); n0 /= np.linalg.norm(n0, axis=1, keepdims=True); c0 = (n0[pairs[:, 0]] * n0[pairs[:, 1]]).sum(1)
    for s in range(0, len(X), chunk):
        x = X[s:s + chunk].astype(float); N = tri_normals(x, T); A = np.linalg.norm(N, axis=2); N = N / (A[..., None] + 1e-9); c = (N[:, pairs[:, 0]] * N[:, pairs[:, 1]]).sum(2)
        fold = np.where(c0 > 0, np.clip(-0.5 - c, 0, 1), 0)   # an edge folded past 120 degrees that was open at rest
        L = np.linalg.norm(x[:, E[:, 0]] - x[:, E[:, 1]], axis=2) / l0; spike = np.linalg.norm(x - np.einsum('ij,pjk->pik', nb, x), axis=2) - d0
        out.append((fold, L, spike / lm, A / a0))
    return [np.concatenate(o) for o in zip(*out)], E, pairs
if __name__ == '__main__':
    b = Body(os.path.abspath(sys.argv[1])); A = np.load(sys.argv[2]); ci, fr, cn = A['clip'], A['frame'], [str(x) for x in A['clips']]; top = int((sys.argv[3:] or [12])[0]); reg = regions(b)
    ids = np.arange(0, len(ci), 2); (fold, L, sp, ar), E, pairs = measures(b, A['X'][ids]); fe = reg[b.T[pairs[:, 0], 0]]; re_ = reg[E[:, 0]]
    for r in ['wrist', 'fingers', 'elbow', 'shoulder', 'neck', 'chest', 'waist', 'pelvis', 'hip', 'knee', 'ankle']:
        f, s, l = fold[:, fe == r].sum(1), np.sort(sp[:, reg == r], 1)[:, -3:].mean(1), np.sort(L[:, re_ == r], 1)[:, -3:].mean(1); score = f + 2 * np.clip(s - .5, 0, 9) + np.clip(l - 1.8, 0, 9)
        best = {}
        for k in np.argsort(-score):
            n = cn[ci[ids[k]]]
            if n not in best: best[n] = k
            if len(best) >= top: break
        print('%-8s folded edges mean %.3f p99 %.2f | spikes mean %.2f p99 %.2f | stretch mean %.2f p99 %.2f' % (r, f.mean(), np.percentile(f, 99), s.mean(), np.percentile(s, 99), l.mean(), np.percentile(l, 99)))
        print('      worst:', ', '.join('%s:%d (%.1f)' % (n, fr[ids[k]], score[k]) for n, k in best.items()))
