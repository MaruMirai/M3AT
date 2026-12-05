"""A built file on a ring with no driven bones (the lab knows none) against blade.py, over the demo poses and width.py's.
  python3 check_limit.py <A|B> <file.blend>"""
import sys; v, f = sys.argv[1:]; sys.argv = sys.argv[:1]
from blade import *
from width import run, both
D = np.load(os.path.join(SD, 'demo_poses.npz')); R, bones = D['R'], list(D['bones']); b = Body(os.path.join(RD, 'ring70.npz'))
n2, R2 = both(b, bones); Ra = np.concatenate([R, R2]); N = list(D['names']) + n2
for on in (0, 1):
    e = np.linalg.norm(run(f, Ra, bones, on=on) - skin(b, pose(b, Ra, bones, v if on else 'plain', own=False)[0]), axis=2).max(1)
    print(v, 'lift', on, len(N), 'poses, worst vertex %.5f' % e.max(), [(str(n), round(float(x), 3)) for n, x in zip(N, e) if x > 1e-3])
