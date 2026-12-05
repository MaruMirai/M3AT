from variants import *
b = dump(BLV, 'v2.npz'); names, R, bones = poses(b); fore = b.head['hand.L'] - b.head['forearm.L']; fore /= np.linalg.norm(fore); hinge = -np.array([0.38, -0.21, 0.90]); hinge -= (hinge @ fore) * fore; hinge /= np.linalg.norm(hinge)
fi = [bones.index(n) for n in bones if n.startswith(('forearm.L', 'hand.L', 'thumb.L'))]; P = []
for d in (90, 110, 125, 140): r = R[0].copy(); r[fi] = axm(hinge, d); P.append(r)
X0, K1, kn = pose_all.run(BLV, np.array(P), bones)
A = np.load(FD + '/all_v2.npz'); cn = [str(x) for x in A['clips']]; fr = ['work_axe:0', 'die~5:32', 'melee_jab_rifle:8', 'work_research:11', 'cower:17']
ids = [np.where((A['clip'] == cn.index(f.split(':')[0])) & (A['frame'] == int(f.split(':')[1])))[0][0] for f in fr]
K = np.concatenate([K1, A['K'][ids]]); ki = {n: i for i, n in enumerate(kn)}; assert list(A['bones']) == kn
vs = []; v0 = Var(b); cols = [('now', np.concatenate([X0, A['X'][ids]]), b.T)]
for tf, tu, cap in ((.5, .5, 1.5), (.5, .5, .6), (.6, .4, .8), (.6, .4, .6)): v = make(b, '1u', tf, tu, None, cap); vs.append(v); cols.append(('%.1f %.1f cap %.1f' % (tf, tu, cap), v.pose(K, kn), v.T))
E = np.einsum('pij,j->pi', K[:, ki['forearm.L']], np.append(b.head['forearm.L'], 1)); r = arm(b, 'L', *(K[:, ki[n], :, :3].astype(float) for n in ('blade.L', 'upper_arm.L', 'forearm.L', 'hand.L')))
def frame(i):   # x across the bend (its hinge), z out from the crease: so views along x see the bend side on
    up, fo = r['arm_roll'][i] @ r['u'], K[i, ki['forearm.L'], :, :3] @ r['a']; h = np.cross(up, fo); h /= np.linalg.norm(h); z = fo - up; z /= np.linalg.norm(z); return np.stack([h, np.cross(z, h), z], 1)
def armonly(v): return v.T[(v.V[v.T][:, :, 0].min(1) > 2.35)]
cols = [(n, X, armonly(q)) for (n, X, T), q in zip(cols, [v0] + vs)]
shots('caps.png', [(l, [(X[i], T, E[i] , frame(i)) for _, X, T in cols]) for i, l in enumerate(['elbow 90', '110', '125', '140'] + fr)], [c[0] for c in cols], [(-1, 0, 0), (1, 0, 0), (-.3, 0, -1)], 5, 150)
