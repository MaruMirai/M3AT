from variants import *
b = dump(BLV, 'v2.npz'); names, R, bones = poses(b); X0, K, kn = pose_all.run(BLV, R, bones); ki = {n: i for i, n in enumerate(kn)}
cols = [('now', X0, b.T)] + [('new, %s' % k, (v := make(b, k)).pose(K, kn), v.T) for k in ('0', '1', '2')]
ctr = np.einsum('pij,j->pi', K[:, ki['forearm.L']], np.append(0.25 * b.head['forearm.L'] + 0.75 * b.head['hand.L'], 1))
keep = [i for i, n in enumerate(names) if n != 'rest']
for part in (0, 1):
    kk = keep[part * 9:part * 9 + 9]
    shots('rings_%d.png' % part, [(names[i], [(X[i], T, ctr[i], None) for _, X, T in cols]) for i in kk], [c[0] for c in cols], [(0, 1, -0.15), (-0.3, -0.5, -1)], 5.0, 190)
v = make(b, '2'); print('triangles', len(b.T), len(v.T), 'rest error', np.abs(v.pose(np.tile(np.eye(3, 4), (1, len(kn), 1, 1)), kn)[0] - v.V).max())
