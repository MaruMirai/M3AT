"""How thick the forearm stays over every clip frame: the area of slices across it against rest (percent), for the body
as it is and the variants. The left arm only (its clip frames, the right's being its mirror)."""
from variants import *
def slices(X, F, p0, p1, fr):
    """Area [P, len(fr)] of slices across the line p0 -> p1 [P, 3] at the shares fr, through the tube's faces F."""
    ax = p1 - p0; L = np.linalg.norm(ax, axis=1); ax = ax / L[:, None]; tri = X[:, F] - p0[:, None, None]; s = np.einsum('pfvi,pi->pfv', tri, ax); out = []
    for f in fr:
        d = s - (f * L)[:, None, None]; area = 0
        tot = np.zeros((len(X), 3))
        for i, j, k in ((0, 1, 2), (1, 2, 0), (2, 0, 1)):   # vertex i alone on its side: the cut runs across edges ij and ik
            for sg in (1, -1):
                m = (sg * d[..., i] > 0) & (sg * d[..., j] <= 0) & (sg * d[..., k] <= 0)
                w = lambda o: tri[..., i, :] + (tri[..., o, :] - tri[..., i, :]) * (d[..., i] / np.where(d[..., i] == d[..., o], 1, d[..., i] - d[..., o]))[..., None]
                tot += sg * np.where(m[..., None], np.cross(w(j), w(k)), 0).sum(1)
        out.append(0.5 * np.einsum('pi,pi->p', tot, ax))
    return np.abs(np.array(out)).T
FR = (.35, .5, .65, .8, .92)
def tube(v, A=LOW, B=WRIST, rings=None):
    rings = v.rings if rings is None else rings; st = set(A + B + sum(rings, [])); return v.T[np.array([set(t) <= st and not set(t) <= set(A) and not set(t) <= set(B) for t in v.T])]
if __name__ == '__main__':
    b = dump(BLV, 'v2.npz'); A = np.load(FD + '/all_v2.npz'); K = A['K']; kn = list(A['bones']); ki = {n: i for i, n in enumerate(kn)}; ids = np.arange(0, len(K), 3); K = K[ids]
    at = lambda n, p: np.einsum('pij,j->pi', K[:, ki[n]].astype(float), np.append(p, 1)); p0, p1 = at('forearm.L', b.head['forearm.L']), at('forearm.L', b.head['hand.L'])
    roll = arm(b, 'L', *(K[:, ki[n], :, :3].astype(float) for n in ('blade.L', 'upper_arm.L', 'forearm.L', 'hand.L'))); hard = np.abs(roll['T']) > 90
    tot = roll['T']; sw = np.degrees(np.arccos(np.clip(np.einsum('pi,pi->p', K[:, ki['forearm.L'], :, :3] @ roll['a'], K[:, ki['hand.L'], :, :3] @ roll['a']), -1, 1)))
    print('frames', len(K), 'with over 90 of roll', hard.sum())
    UP = dict(a.split('=') for a in sys.argv[1:] if '=' in a); o = dict(SET, **{k: float(x) for k, x in UP.items()}); roll = arm(b, 'L', *(K[:, ki[n], :, :3].astype(float) for n in ('blade.L', 'upper_arm.L', 'forearm.L', 'hand.L')), o)
    q0, q1 = at('upper_arm.L', b.head['upper_arm.L']), p0; FU = (.35, .45, .55, .65, .75)
    for lab in [a for a in sys.argv[1:] if '=' not in a and a != 'brief'] or ['now', '1', '1u', '2', '2u']:
        if lab == 'now': v = Var(b); X = np.einsum('vb,pbij,vj->pvi', b.W, K[:, [ki[n] for n in b.bones]].astype(float), np.c_[b.V, np.ones(len(b.V))], optimize=True)
        else: v = make(b, lab); X = v.pose(K, kn, o)
        F = tube(v); r0 = slices(v.V[None], F, b.head['forearm.L'][None], b.head['hand.L'][None], FR); r = 100 * slices(X, F, p0, p1, FR) / r0; mn = r.min(1)
        print('%-4s %d triangles; least slice: median %3.0f, worst tenth under %3.0f, worst %3.0f | over 90 of roll: median %3.0f, worst tenth %3.0f | by place %s' % (lab, len(v.T), np.median(mn), np.percentile(mn, 10), mn.min(), np.median(mn[hard]), np.percentile(mn[hard], 10), np.round(np.median(r[hard], 0))))
        r2 = 100 * slices(X, tube(v, UPPER, RINGA, v.urings), q0, q1, FU) / slices(v.V[None], tube(v, UPPER, RINGA, v.urings), b.head['upper_arm.L'][None], b.head['forearm.L'][None], FU); m2 = r2.min(1)
        print('       upper arm: least slice median %3.0f, worst tenth %3.0f, worst %3.0f; with forearm over 90: median %3.0f, worst tenth %3.0f | by place %s' % (np.median(m2), np.percentile(m2, 10), m2.min(), np.median(m2[hard]), np.percentile(m2[hard], 10), np.round(np.median(r2[hard], 0))))
        for lo, hi in () if 'brief' in sys.argv else ((0, 30), (30, 60), (60, 90), (90, 180)):
            m = (sw >= lo) & (sw < hi); print('      wrist bent %3d-%3d: %4d frames, median by place %s; rolled under 45: %s' % (lo, hi, m.sum(), np.round(np.median(r[m], 0)), np.round(np.median(r[m & (np.abs(tot) < 45)], 0))))
