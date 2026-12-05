"""Width against thickness: each variant (file, slider settings) posed by Blender, both arms alike.
wide: how much further out the shoulder reaches than on the old body (body units; the widest of the cuts round the
joint, width.half), with the arms low, forward or across. thin: the upper arm's least width in slices 1.0-2.5 from the
joint against rest, %. Judge by renders too: neither sees a notch or a boxy corner.
  python3 sweep.py "name=file.blend[:off][;prop=value...]" ..."""
from blade import *
from width import run, both, half
WP = ('rest (60 up)', 'side 0', 'side 10', 'side 20', 'side 30', 'side 45', 'forward 30', 'forward 60', 'forward 90', 'across 45', 'back 40')
TP = ('side 0', 'side 120', 'side 150', 'side 170', 'forward 60', 'forward 90', 'forward 120', 'across 45')
def hull(P):
    a = np.radians(np.arange(0, 180, 3)); D = P @ np.stack([np.cos(a), np.sin(a)]); return (D.max(0) - D.min(0)).min()
def thin(X, V, T, d, J, R, J0, a):
    """[poses] least slice width, posed (X) against the same slices at rest; J the posed joint, R the arm's turn."""
    u = unit(np.cross(a, [0, 0, 1.0])); w = np.cross(a, u); s = (V - J0) @ a; off = np.linalg.norm((V - J0) - s[:, None] * a, axis=1)
    F = T[(s[T] > 0.3).any(1) & ((s[T] < 4.6) & (s[T] > -0.6) & (off[T] < 1.3)).all(1)]   # the arm's faces out of the cap, so the cuts close (the hips are as far along the arm's line: keep near it)
    def cut(P, j, r):
        Y = (P - j) @ r; h = Y @ a; Q = np.stack([Y @ u, Y @ w], 1); out = []
        for c in np.arange(1.0, 2.51, 0.25):
            p = []
            for x, y in ((0, 1), (1, 2), (2, 0)):
                A, B_ = F[:, x], F[:, y]; k = (h[A] - c) * (h[B_] - c) < 0; t = ((c - h[A[k]]) / (h[B_[k]] - h[A[k]]))[:, None]; p.append(Q[A[k]] * (1 - t) + Q[B_[k]] * t)
            p = np.concatenate(p); out.append(hull(p) if len(p) > 4 else np.nan)
        return np.array(out)
    r0 = cut(V, J0, np.eye(3)); return np.array([np.nanmin(cut(X[i], J[i], R[i]) / r0) for i in range(len(X))])
def measure(spec, names, R, bones, mesh=None):
    f, *pr = spec.split(';'); f, *off = f.split(':'); on = 0 if off else 1
    X = run(f, R, bones, *pr, on=on); m = mesh or Body(os.path.join(RD, 'v2.npz' if X.shape[1] == 450 else 'ring70.npz'))
    ver = 'plain' if not on or 'rhythm' not in f and 'v3' not in f else 'A' if f.endswith('_A.blend') else 'B'
    inf = pose(m, R, bones, ver, own=False)[1]['L']; J = inf['joint'] if ver != 'plain' else np.repeat(m.head['upper_arm.L'][None], len(R), 0)
    a = unit(m.head['forearm.L'] - m.head['upper_arm.L']); T = thin(X, X[0], m.T, None, J, R[:, bones.index('upper_arm.L')], m.head['upper_arm.L'], a)
    near = m.T[(((m.V[m.T] - m.head['upper_arm.L']) @ a) < 2.2).all(1)]   # not the forearm and hand
    return X, m, np.nanmax(half(X, near, m.head['upper_arm.L'], -0.6, 0.8, 8), 1), T
if __name__ == '__main__':
    bones = clips()[4]; names, R = both(body(), bones); iw = [names.index(n) for n in WP]; it = [names.index(n) for n in TP]; base = None
    print('%-22s' % 'wide (less the old)' + ' '.join(n.replace('forward', 'fwd')[:8].rjust(8) for n in WP) + '  | thin %: ' + ' '.join(n.replace('forward', 'fwd')[:8].rjust(8) for n in TP))
    for a in ['old=' + os.path.join(ROOT, 'Models/v2body.blend')] + sys.argv[1:]:
        n, spec = a.split('=', 1); X, m, w, t = measure(spec, names, R, bones)
        if base is None: base = w
        print('%-22s' % n + ' '.join('%+8.2f' % (w[i] - base[i]) for i in iw) + '  |         ' + ' '.join('%8.0f' % (100 * t[i]) for i in it))
