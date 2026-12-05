"""Every body shape on the arm, before and after: the key's moves put on the skin and the joints moved with the flesh
round them as the game does (lab.anchored). python3 shapes.py"""
from variants import *
b0 = dump(BLV, 'v2.npz'); names, R, bones = poses(b0); pick = [names.index(n) for n in ('hand roll -90', 'wrist flex 70', 'elbow 90 hand roll -90', 'forearm roll -70 hand roll -70')]
X, K, kn = pose_all.run(BLV, R[pick], bones); ki = {n: i for i, n in enumerate(kn)}; v = make(b0, '1u')
import copy
keys = ['Fat', 'Hulk', 'Female', 'Thin', 'Male']; rows = []
for key in keys:
    s = shaped(b0, key); par = {n: (b0.bones[b0.parent[b0.bi[n]]] if b0.parent[b0.bi[n]] >= 0 else None) for n in b0.bones}
    # the same turns about the shape's own joints, each bone's place carried by its parent's (the push as the rig gives it)
    K2 = K.astype(float).copy()
    for n in b0.bones:
        p = par[n]; r = K2[:, ki[n], :, :3]; h0, h1 = b0.head[n], s.head[n]; want = np.einsum('pij,j->pi', K[:, ki[n]].astype(float), np.append(h0, 1))
        if p is None: x = np.repeat(h1[None], len(K), 0) + (want - h0)
        else: x = np.einsum('pij,j->pi', K2[:, ki[p]], np.append(h1, 1)) + (want - np.einsum('pij,j->pi', K[:, ki[p]].astype(float), np.append(h0, 1)))
        K2[:, ki[n], :, 3] = x - np.einsum('pij,j->pi', r, h1)
    b2 = copy.copy(b0); b2.V = s.V; b2.head = s.head; v2 = make(b2, '1u'); v2.b = b2; Y = v2.pose(K2, kn); old = np.einsum('vb,pbij,vj->pvi', b0.W, K2[:, [ki[n] for n in b0.bones]], np.c_[s.V, np.ones(len(s.V))], optimize=True)
    ctr = np.einsum('pij,j->pi', K2[:, ki['forearm.L']], np.append(.4 * s.head['forearm.L'] + .6 * s.head['hand.L'], 1))
    for q in (0, 2, 3): rows.append(('%s: %s' % (key, names[pick[q]]), [(old[q], b0.T, ctr[q], None), (Y[q], v2.T, ctr[q], None)]))
shots('shapes.png', rows, ['now', 'new'], [(0, 1, -.15), (-.3, -.5, -1), (-1, -.3, 0)], 6, 150)
