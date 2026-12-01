"""Checks each shape key of the v2 body against the older v2 body (Models/unused/v2body.blend, its keys mended before the
elbow work): every vertex's move against the old surface's at the nearest point, as it is and with its x turned round."""
import sys
from fit import *
def on_surface(V, T, D, P):
    """D (per vertex) at the point of the surface nearest each of P."""
    A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]; out = np.zeros((len(P), 3)); dist = np.zeros(len(P))
    for k, p in enumerate(P):
        # candidate triangles by centre, then the nearest point by clamping barycentrics on a fine set of samples
        c = np.argsort(np.linalg.norm((A + B + C) / 3 - p, axis=1))[:40]; best = (9e9, None)
        for i in c:
            a, b_, c_ = A[i], B[i], C[i]; ab, ac, ap = b_ - a, c_ - a, p - a
            G = np.array([[ab @ ab, ab @ ac], [ab @ ac, ac @ ac]]); u = np.linalg.solve(G + 1e-12 * np.eye(2), [ab @ ap, ac @ ap])
            cand = [u] if u.min() >= 0 and u.sum() <= 1 else []
            for (o, e) in ((0, 1), (1, 2), (2, 0)):
                q0, q1 = (a, b_, c_)[o], (a, b_, c_)[e]; t = np.clip(((p - q0) @ (q1 - q0)) / max((q1 - q0) @ (q1 - q0), 1e-12), 0, 1)
                w = np.zeros(3); w[o] = 1 - t; w[e] = t; cand.append(w[1:])
            for u in cand:
                q = a + u[0] * ab + u[1] * ac; d = np.linalg.norm(q - p)
                if d < best[0]: best = (d, (1 - u[0] - u[1]) * D[T[i, 0]] + u[0] * D[T[i, 1]] + u[1] * D[T[i, 2]])
        dist[k], out[k] = best
    return out, dist
if __name__ == '__main__':
    b, o = Body('v2.npz'), Body('v2old.npz'); res = {}
    for k, D in b.keys.items():
        if k not in o.keys: print(k, 'is not in the old file'); continue
        ref, dist = on_surface(o.V, o.T, o.keys[k], b.V); e = np.linalg.norm(D - ref, axis=1); ef = np.linalg.norm(D * [-1, 1, 1] - ref, axis=1)
        off = np.where((e > 0.12) & (ef < e * 0.6))[0]; other_ = np.where((e > 0.12) & ~(ef < e * 0.6))[0]
        res[k] = off; print('%-12s off the old by more than 0.12: %3d, of them put right by turning x round: %3d (%d in the rings); mean error as is %.3f, turned %.3f at those; the rest %s; nearest surface at most %.2f away at them' % (
            k, len(off) + len(other_), len(off), sum(int(i) in KEEP for i in off), e[off].mean() if len(off) else 0, ef[off].mean() if len(off) else 0, [(int(i), round(float(e[i]), 2)) for i in other_][:10], dist[off].max() if len(off) else 0))
    np.savez(DATA + '/key_flips.npz', **res)
