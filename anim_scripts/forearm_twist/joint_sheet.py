"""Clip frames of posed bodies framed on a joint: python3 joint_sheet.py <out.png> <bone, e.g. forearm> <scale> <dump,all[,label]>... -- <clip:frame[:L|R]> ...
The views go round the joint: from the front, its own side and the back (the arm's own frame with 'own' after the scale)."""
from common import *
a = sys.argv[1:]; k = a.index('--'); out, bone, scale = a[0], a[1], float(a[2]); fs = a[3:k]; frames = a[k + 1:]; size = 200
B, X, Ks = [], [], []
for f in fs:
    q = f.split(','); d = np.load(os.path.join(FD, q[1])); B.append((Body(os.path.join(FD, q[0])), d, q[2] if len(q) > 2 else q[0]))
A = B[0][1]; cn = [str(x) for x in A['clips']]; kn = list(A['bones']); rows = []
D = [(b, d['X'], lab) for b, d, lab in B]; K0, ci, fr = A['K'], A['clip'], A['frame']
for s in frames:
    p = s.split(':'); sd = p[2] if len(p) > 2 else 'L'; i = np.where((ci == cn.index(p[0])) & (fr == int(p[1])))[0][0]; nm = bone if bone in kn else bone + '.' + sd
    c = K0[i, kn.index(nm)] @ np.append(B[0][0].head[nm], 1); ch = K0[i, kn.index('spine.002'), :, :3]; sg = 1 if sd == 'L' else -1
    R = ch @ np.diag([sg, 1, 1.0]); rows.append((s, [(x[i], b.T, c, R) for b, x, _ in D]))
shots(out, rows, [l for _, _, l in D], [(-.25, 1, -.15), (-1, .1, -.1), (-.4, -1, -.2), (.1, .3, -1)], scale, size)
