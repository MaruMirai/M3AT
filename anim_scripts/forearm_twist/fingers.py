"""The fingers' three rings (a mitten): weights as they are, cleaned, and on half-turn helpers at the two finger joints.
python3 fingers.py [score|sheet]"""
from variants import *
KNUCKLE, MID, TIP = list(range(317, 325)), list(range(325, 333)), [333, 334, 337, 338, 339, 340, 341, 342, 343]
FH = ['knuckle_half', 'finger_half']
def pose(b, W, names, K, kn):
    """b's skin posed by the bones named (the file's own, and FH worked out here)."""
    K = K.astype(float); ki = {n: i for i, n in enumerate(kn)}; A = []
    for n in names:
        if n in FH:
            p, c = (('hand.L', 'hand.L.001'), ('hand.L.001', 'hand.L.002'))[FH.index(n)]; q = qmat(slerp(matq(K[:, ki[p], :, :3]), matq(K[:, ki[c], :, :3]), .5)); h = b.head[c]
            A.append(np.concatenate([q, (np.einsum('pij,j->pi', K[:, ki[p]], np.append(h, 1)) - q @ h)[..., None]], -1))
        else: A.append(K[:, ki[n]])
    return np.einsum('vb,pbij,vj->pvi', W, np.stack(A, 1), np.c_[b.V, np.ones(len(b.V))], optimize=True)
def variants(b):
    names = list(b.bones) + FH; W0 = np.c_[b.W, np.zeros((len(b.V), 2))]; j = names.index; out = {'now': W0}
    def mk(kn, mid):
        W = W0.copy()
        for vs, w in ((KNUCKLE, kn), (MID, mid), (TIP, {'hand.L.002': 1})):
            W[vs] = 0
            for n, x in w.items(): W[np.ix_(vs, [j(n)])] = x
        for v in list(range(309, 317)) + [435, 436, 437]:   # the palm, short of the fingers' joints: none of them
            x = W[v, [j('hand.L.001'), j('hand.L.002')]].sum(); W[v, [j('hand.L.001'), j('hand.L.002')]] = 0; W[v, j('hand.L')] += x
        return W
    out['clean, half and half'] = mk({'hand.L': .5, 'hand.L.001': .5}, {'hand.L.001': .5, 'hand.L.002': .5})
    out['half-turn helpers'] = mk({'knuckle_half': 1}, {'finger_half': 1})
    return names, out
if __name__ == '__main__':
    b = Body(os.path.join(FD, 'built.npz')); A = np.load(FD + '/all_arm.npz'); kn = list(A['bones']); ci, fr, cn = A['clip'], A['frame'], [str(x) for x in A['clips']]; names, V = variants(b); ki = {n: i for i, n in enumerate(kn)}
    if 'score' in sys.argv:
        from scan import measures
        ids = np.arange(0, len(ci), 5); K = A['K'][ids]; an = angle(matq(np.einsum('pji,pjk->pik', K[:, ki['hand.L'], :, :3].astype(float), K[:, ki['hand.L.002'], :, :3].astype(float)))); on = set(range(309, 344)) | {435, 436, 437}; keep = np.array([set(t) <= on for t in b.T]); T = b.T[keep]; used = np.unique(T); new = -np.ones(len(b.V), int); new[used] = np.arange(len(used))
        c = type('B', (), dict(V=b.V[used], T=new[T], E=np.array(sorted({tuple(sorted((new[t[i]], new[t[i - 1]]))) for t in T for i in range(3)})), head=b.head)); print('frames', len(ids), 'curled over 60 (tip against hand):', int((an > 60).sum()))
        for lab, W in V.items():
            (fold, L, sp, ar), E, pairs = measures(c, pose(b, W, names, K, kn)[:, used]); m = an > 60; f = fold.sum(1); s = np.sort(L, 1)
            print('%-24s folds: all %.3f, curled %.3f, p99 %.2f | stretch %.2f | shortest edge %.2f | smallest face area %.2f (curled means)' % (lab, f.mean(), f[m].mean(), np.percentile(f, 99), s[m][:, -3:].mean(), s[m][:, :3].mean(), np.sort(ar[m], 1)[:, :5].mean()))
    else:
        want = ['melee_slash_1h:5', 'drafted_rifle:12', 'aim_pistol:3', 'work_hammer:5', 'work_axe:20', 'work_play:44', 'sleep~3:95', 'walk:3', 'eat_stand:10', 'work_pickaxe:0', 'drafted_MeleeWeapon_LongSword:10']
        ids = [np.where((ci == cn.index(w.split(':')[0])) & (fr == int(w.split(':')[1])))[0][0] for w in want if w.split(':')[0] in cn]
        print([(w, [int(angle(matq(A['K'][i, ki[p], :, :3].astype(float).T @ A['K'][i, ki[q], :, :3].astype(float)))) for p, q in (('hand.L', 'hand.L.001'), ('hand.L.001', 'hand.L.002'))]) for w, i in zip([w for w in want if w.split(':')[0] in cn], ids)])
        K = A['K'][ids]; hand = b.V[:, 0] > 6.6; T = b.T[hand[b.T].all(1)]; ctr = np.einsum('pij,j->pi', K[:, ki['hand.L']].astype(float), np.append(b.head['hand.L.001'], 1))
        fw = b.head['hand.L.001'] - b.head['hand.L']; fw /= np.linalg.norm(fw); pn = np.cross(fw, b.V[346] - b.V[317]); z = np.array([0, 0, 1.0]); z -= (z @ fw) * fw; z /= np.linalg.norm(z); B0 = np.stack([fw, np.cross(z, fw), z], 1)
        X = {l: pose(b, W, names, K, kn) for l, W in V.items()}
        shots('fingers.png', [(w, [(X[l][i], T, ctr[i], K[i, ki['hand.L'], :, :3].astype(float) @ B0) for l in X]) for i, w in enumerate([w for w in want if w.split(':')[0] in cn])], list(X), [(0, 0, -1), (0, 0, 1), (0, 1, 0), (0, -1, 0)], 3, 150)
