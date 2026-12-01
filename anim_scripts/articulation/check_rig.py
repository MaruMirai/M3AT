"""Checks the lab's posing against Blender's own (night_weights_data/K_half.npz, every deforming bone in 342 poses)."""
from lab import *
b = Body(); names, R, rb = clip_poses(); p = Pose(b, R, rb)
k = np.load(os.path.join(NW, 'K_half.npz')); dn = list(k['deform'])
q, t = p.arrays(dn); e = np.abs(qmat(q) - k['K'][:, :, :3, :3]).max((0, 2, 3)); et = np.abs(t - k['K'][:, :, :3, 3]).max((0, 2))
for n, a, c in zip(dn, e, et):
    if a > 1e-4 or c > 1e-3: print(n, a, c)
W = b.W[:, [b.bi[n] for n in dn]]
print('worst turn', e.max(), 'move', et.max()); X = lbs(b.V, W, q[:3], t[:3]); print('skin vs Blender', np.abs(X - k['check']).max())
