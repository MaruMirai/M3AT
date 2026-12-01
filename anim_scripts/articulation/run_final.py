"""Scored once, after every choice was made: the final frames (clips that test has none of). Also what corrective shapes
would add on top of the chosen rig: each vertex moved, before skinning, by a ridge fit of the joints' turn features."""
from run_fit2_data import *
nf, Rf, rbf, Xf = load('final', b); clip = lambda n: n.split(':')[-1].split('@')[0].split('~')[0]
used = {clip(x) for x in nc}; k = [i for i, x in enumerate(nf) if clip(x) not in used]; print('final frames', len(nf), 'kept', len(k), [nf[i] for i in k])
Rf, Xf = Rf[k], Xf[k]
def rig_of(key):
    if key is None: return Rig(b), b.W[:, [b.bi[x] for x, d in zip(b.bones, b.deform) if d]]
    f = np.load(DATA + '/%s.npz' % key); ex = {'f2_bare': (), 'f2_all': EX, 'f4': EX}[key]
    if key == 'f4':
        push = Push(list(f['push']))
        for n in push.names: push.theta[n] = f['th_' + n]
        ex = ex + (push,)
    return Rig(b, ex, key != 'f2_bare'), f['W']
def fin(X):
    v0 = volume(b.V, b.T); return 'volume off by %.2f%%' % np.abs(100 * (volume(X, b.T) - volume(Xf, b.T)) / v0).mean()
for label, key in (('task 1 weights', None), ('fitted weights only', 'f2_bare'), ('+ twist and halves', 'f2_all'), ('+ push bones (chosen)', 'f4')):
    rig, W = rig_of(key); p = rig.pose(Rf, rbf); q, t = p.arrays(rig.names); X = lbs(b.V, W, q, t); show(label + ', FINAL', scores(b, X, Xf)); print('   ', fin(X))
    if key is None:
        for nme, Y in (('dual quaternion', dqs(b.V, W, q, t)), ('centres', cor(b.V, W, q, t, cor_centres(b.V, b.T, W)))): show('   by ' + nme, scores(b, Y, Xf)); print('   ', fin(Y))

# correctives: the residual taken back to rest through each vertex's blended matrix, fitted to the joints' turns
rig, W = rig_of('f4'); J = [('spine', 'spine.001'), ('spine.001', 'spine.002'), ('spine.002', 'spine.003'), ('spine', 'thigh.L'), ('spine', 'thigh.R'), ('spine.003', 'shoulder.L'), ('spine.003', 'shoulder.R'),
                            ('shoulder.L', 'upper_arm.L'), ('shoulder.R', 'upper_arm.R'), ('forearm.L', 'hand.L'), ('forearm.R', 'hand.R')]
def F(p):
    out = []
    for a, c in J:
        Rr = np.einsum('pji,pjk->pik', qmat(p.q[a]), qmat(p.q[c])); out.append((Rr - np.eye(3)).reshape(-1, 9))
    return np.concatenate(out, 1)
def blended(q): return np.einsum('pbij,vb->pvij', qmat(q), W)
Rm, Xm = mirrored(Rt, Xt, rb, mi); RR, XX = np.concatenate([Rt, Rm]), np.concatenate([Xt, Xm])
p = rig.pose(RR, rb); q, t = p.arrays(rig.names); X0 = lbs(b.V, W, q, t); M = blended(q); res = np.einsum('pvji,pvj->pvi', M, XX - X0)   # M is close to a turn
A = F(p); ok = np.array([i not in KEEP for i in range(len(b.V))])
pf = rig.pose(Rf, rbf); qf, tf = pf.arrays(rig.names); Af, Mf, Xf0 = F(pf), blended(qf), lbs(b.V, W, qf, tf)
pc = rig.pose(Rc, rbc); qc, tc = pc.arrays(rig.names); Ac, Mc, Xc0 = F(pc), blended(qc), lbs(b.V, W, qc, tc)
for lam in (0.3, 3.0, 30.0):
    B = np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ res.reshape(len(A), -1)).reshape(A.shape[1], len(b.V), 3); B[:, ~ok] = 0
    f = lambda A_, M_, X_: X_ + np.einsum('pvij,pvj->pvi', M_, np.einsum('pf,fvi->pvi', A_, B))
    show('+ correctives (ridge %g), train' % lam, scores(b, f(A, M, X0), XX)); show('   test', scores(b, f(Ac, Mc, Xc0), Xc)); show('   final', scores(b, f(Af, Mf, Xf0), Xf))
print('corrective features', A.shape[1], 'x', int(ok.sum()), 'vertices x 3 floats =', A.shape[1] * int(ok.sum()) * 3 * 4 // 1024, 'KB')
