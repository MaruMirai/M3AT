"""The lab's posed body for check_hold.py, from the built file's dump (v2_after_hold.npz): the left arm's poses."""
from hold2 import *
b0 = body(); n = body('v2_after_hold.npz'); 
N0, R0, RB = more_poses(b0); d = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/demo_poses.npz')); db = [str(x) for x in d['bones']]
for nm, r in zip(d['names'], d['R']):                             # the rolled raises: the left arm's turns only
    if not str(nm).startswith(('forward', 'side', 'back', 'across')): continue
    q = np.repeat(np.eye(3)[None], len(RB), 0)
    for k in KIDS:
        if k in RB and k in db: q[RB.index(k)] = r[db.index(k)]
    N0 = N0 + ['demo ' + str(nm)]; R0 = np.concatenate([R0, q[None]])
L = Lab(b0, (N0, R0, RB)); V, T, W, ex, r, mk = design(L, t1=.6, roll=.5); p, h = L.pose(mk); X = L.skin(V, W, ex, p)
D = np.linalg.norm(n.V[:, None] - V[None], axis=2); keep = D.argmin(1); bad = D.min(1) > 1e-4
assert (n.V[bad][:, 0] < 0).all() and bad.sum() <= 8, bad.sum()   # the right ring: the lab lays only the left one
X = X[:, keep]; X[:, bad] = np.nan
np.savez(sys.argv[1], R=L.R, X=X, bones=L.rb, names=L.names)
