"""The collar bone following a raised arm (shoulder rhythm), the hand left where the clip put it.
lift(R): each shoulder bone is turned up about its own head by GAIN x how far the upper arm points above START (degrees
above level, against the chest), at most MOST; then the upper arm and forearm are re-aimed (two bones, the elbow kept in
its own plane, every turn the shortest, so rolls stay) so the wrist ends where it was, and the hand keeps its turn."""
from sheet import *
GAIN, START, MOST = 0.3, -20.0, 30.0
def unit(v): return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
def between(a, c):
    """The shortest turn taking unit a to unit c [P, 3] -> [P, 4]."""
    q = np.concatenate([1 + (a * c).sum(-1, keepdims=True), np.cross(a, c)], -1); bad = np.linalg.norm(q, axis=-1) < 1e-5
    q[bad] = [0, 1, 0, 0]; return q / np.linalg.norm(q, axis=-1, keepdims=True)
def lift(b, R, rb, gain=GAIN, start=START, most=MOST):
    p = Pose(b, R, rb); R = R.copy(); ix = {n: k for k, n in enumerate(rb)}; info = {}
    for s in 'LR':
        sh, up, fo, ha = (n + '.' + s for n in ('shoulder', 'upper_arm', 'forearm', 'hand')); sg = 1 if s == 'L' else -1
        chest = qmat(p.q['spine.003']); arm = unit(b.head[fo] - b.head[up])
        d = np.einsum('pji,pj->pi', chest, np.einsum('pij,j->pi', qmat(p.q[up]), arm))
        el = np.degrees(np.arcsin(np.clip(d[:, 2], -1, 1)))
        a = np.minimum(gain * np.maximum(el - start, 0), most)
        fwd = chest[:, :, 1]   # the chest's own y, the axis the collar bone lifts about
        T = np.array([axm(f, -sg * x) for f, x in zip(fwd, a)])
        S0, E0, W0 = p.x[up], p.x[fo], p.x[ha]; C = p.x[sh]
        S1 = C + np.einsum('pij,pj->pi', T, S0 - C)
        L1, L2 = np.linalg.norm(E0 - S0, axis=1), np.linalg.norm(W0 - E0, axis=1)
        D = W0 - S1; dist = np.linalg.norm(D, axis=1); reach = np.clip(dist, np.abs(L1 - L2) + 1e-3, L1 + L2 - 1e-3); dir_ = unit(D)
        ca = np.clip((L1**2 + reach**2 - L2**2) / (2 * L1 * reach), -1, 1)
        pole = E0 - S1; pole = unit(pole - (pole * dir_).sum(1, keepdims=True) * dir_)
        E1 = S1 + dir_ * (L1 * ca)[:, None] + pole * (L1 * np.sqrt(1 - ca**2))[:, None]; W1 = S1 + dir_ * reach[:, None]
        qu = qmat(between(unit(E0 - S0), unit(E1 - S1))); qf = qmat(between(unit(W0 - E0), unit(W1 - E1)))
        k = a > 1e-6
        R[k, ix[sh]] = (T @ R[:, ix[sh]])[k]; R[k, ix[up]] = (qu @ R[:, ix[up]])[k]; R[k, ix[fo]] = (qf @ R[:, ix[fo]])[k]
        info[s] = dict(lift=a, miss=np.linalg.norm(W1 - W0, axis=1) * k, elbow=np.linalg.norm(E1 - E0, axis=1) * k)
    q2 = Pose(b, R, rb)
    for s in 'LR': info[s]['check'] = np.linalg.norm(q2.x['hand.' + s] - p.x['hand.' + s], axis=1)
    return R, info
if __name__ == '__main__':
    b = Body()
    for label, (n, R, rb) in (('battery', battery(b)), ('clips', clip_poses())):
        R2, inf = lift(b, R, rb)
        for s in 'LR':
            i = inf[s]; print(label, s, 'lifted in %d of %d poses, up to %.1f degrees; the wrist moves at most %.4f (over 0.05 in %d poses), elbow up to %.2f'
                              % ((i['lift'] > 0.01).sum(), len(n), i['lift'].max(), i['check'].max(), (i['check'] > 0.05).sum(), i['elbow'].max()))
    n, R, rb = battery(b); dn = [x for x, d in zip(b.bones, b.deform) if d]; W = b.W[:, [b.bi[x] for x in dn]]; out = []
    p0 = None
    for RR in (R, lift(b, R, rb)[0], lift(b, R, rb, 0.45, -20, 45)[0]):
        p = Pose(b, RR, rb); p0 = p0 or p; out.append(lbs(b.V, W, *p.arrays(dn)))
    rows = [(x, 'arm', i) for i, x in enumerate(n) if x.startswith('arm') and x not in ('arm down', 'arm back 45', 'arm roll 90')]
    m = Meter(b.V, b.T)
    sheet('3_collarbone_only.png', rows, [('collar bone as the clips have it', out[0], b.T), ('lifts 0.3 of the arm\'s rise (hand unmoved)', out[1], b.T), ('0.45, up to 45 degrees', out[2], b.T)],
          centre_of(p0), lambda k, i: 'volume %+.2f%%' % m.vol(out[k][i]), 230)
