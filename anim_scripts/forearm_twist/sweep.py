"""Ring places and the crease push's most, over clip frames by how far the elbow is bent: folded edges and turned faces
round the elbow (the left arm), and the arm's thinnest slices."""
from variants import *
from scan import measures
from measure import slices, tube, FR
b = dump(BLV, 'v2.npz'); A = np.load(FD + '/all_v2.npz'); K = A['K']; kn = list(A['bones']); ki = {n: i for i, n in enumerate(kn)}; g = lambda n, K: K[:, ki[n], :, :3].astype(float)
r = arm(b, 'L', g('blade.L', K), g('upper_arm.L', K), g('forearm.L', K), g('hand.L', K)); bend = np.degrees(np.arccos(np.clip(np.einsum('pi,pi->p', r['arm_roll'] @ r['a'], g('forearm.L', K) @ r['a']), -1, 1)))
rng = np.random.default_rng(1); bins = ((60, 90), (90, 110), (110, 130), (130, 180)); ids = np.concatenate([rng.choice(np.where((bend >= lo) & (bend < hi))[0], min(400, ((bend >= lo) & (bend < hi)).sum()), False) for lo, hi in bins]); Kk = K[ids]; bd = bend[ids]
print('frames bent', [(lo, hi, int(((bend >= lo) & (bend < hi)).sum())) for lo, hi in bins])
def score(lab, v, X):
    c = type('B', (), dict(V=v.V, T=v.T, E=np.array(sorted({tuple(sorted((t[i], t[i - 1]))) for t in v.T for i in range(3)})), head=b.head))
    el = np.linalg.norm(v.V - b.head['forearm.L'], axis=1) < 2.1; keep = el[v.T].any(1); c.T = v.T[keep]; c.E = np.array(sorted({tuple(sorted((t[i], t[i - 1]))) for t in c.T for i in range(3)}))
    used = np.unique(c.T); new = -np.ones(len(v.V), int); new[used] = np.arange(len(used)); c.V = v.V[used]; c.T = new[c.T]; c.E = new[c.E]
    (fold, L, sp, ar), E, pairs = measures(c, X[:, used]); s = ' '.join('%5.2f %5.2f |' % (fold[(bd >= lo) & (bd < hi)].sum(1).mean(), np.sort(L[(bd >= lo) & (bd < hi)], 1)[:, -3:].mean()) for lo, hi in bins)
    print('%-34s folds, stretch by bend: %s' % (lab, s))
v = Var(b); score('now', v, np.einsum('vb,pbij,vj->pvi', b.W, Kk[:, [ki[n] for n in b.bones]].astype(float), np.c_[b.V, np.ones(len(b.V))], optimize=True))
for tf, tu in ((.5, .5), (.6, .4), (.65, .35)):
    for cap in (1.5, 1.0, .8, .6, .45):
        v = make(b, '1u', tf, tu, None, cap); score('forearm %.2f upper %.2f cap %.2f' % (tf, tu, cap), v, v.pose(Kk, kn))
