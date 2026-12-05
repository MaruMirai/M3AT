"""The test poses on one or more files, side by side: python3 sheet_poses.py <out.png> <label=file> ..."""
from common import *
VAR = [a.split('=', 1) for a in sys.argv[2:]]; cells = []; names = None
for lab, f in VAR:
    b = dump(f, 'd_' + os.path.basename(f)[:-6] + '.npz'); names, R, bones = poses(b); X, K, kn = pose_all.run(f, R, bones); ki = {n: i for i, n in enumerate(kn)}
    fr = K[:, ki['forearm.L'], :, :3]; mid = 0.5 * (b.head['forearm.L'] + b.head['hand.L']) * 0.6 + 0.4 * b.head['hand.L']
    ctr = np.einsum('pij,j->pi', K[:, ki['forearm.L']], np.append(mid, 1)); cells.append((X, b.T, ctr))
shots(sys.argv[1], [(n, [(X[i], T, c[i], None) for X, T, c in cells]) for i, n in enumerate(names)], [l for l, _ in VAR], [(0, 1, -0.15), (-0.3, -0.5, -1)], 5.0, 220)
