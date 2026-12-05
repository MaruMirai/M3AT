"""How wide the shoulder is: each file posed by Blender (pose_frames.py) with both arms alike, so the chest stays put.
The half width is the furthest out any of the surface reaches in a level band round the arm's joint, front view.
  python3 width.py [sheet.png] name=file.blend ...   ("name=file:0" turns the lift off)"""
from blade import *
import subprocess, tempfile, sheet as S
BL = S.BL; U = os.path.join(ROOT, 'Models/unused/'); ME = os.path.dirname(os.path.abspath(__file__))
def run(f, R, bones, *props, on=1):
    i, o = tempfile.mktemp(suffix='.npz'), tempfile.mktemp(suffix='.npz'); np.savez(i, R=R, bones=np.array(bones))
    r = subprocess.run([BL, '-b', f if os.path.isabs(f) else U + f, '--python', os.path.join(ME, 'pose_frames.py'), '--', i, o, str(on), *props], capture_output=True, text=True)
    assert 'DUMPED' in r.stdout, r.stdout[-1500:] + r.stderr[-1500:]; return np.load(o)['X']
X_, Y_, Z_ = np.eye(3)
def both(b, bones):
    """Both arms alike: (names, R)."""
    kids = {s: [i for i, n in enumerate(bones) if n.split('.')[0] in ('upper_arm', 'forearm', 'hand', 'thumb') and n.split('.')[1] == s] for s in 'LR'}
    a = unit(b.head['forearm.L'] - b.head['upper_arm.L'])
    def to(d):
        d = unit(np.asarray(d, float)); c = np.cross(a, d); return axm(c, np.degrees(np.arctan2(np.linalg.norm(c), a @ d))) if np.linalg.norm(c) > 1e-9 else np.eye(3)
    M = np.diag([-1.0, 1, 1]); out, names = [], []
    def add(n, T):
        Rp = np.repeat(np.eye(3)[None], len(bones), 0)
        for i in kids['L']: Rp[i] = T
        for i in kids['R']: Rp[i] = M @ T @ M
        out.append(Rp); names.append(n)
    r = np.radians
    add('rest (60 up)', np.eye(3))
    for e in (0, 10, 20, 30, 45, 75, 90, 120, 150, 170): add('side %d' % e, to([np.sin(r(e)), 0, -np.cos(r(e))]))
    for e in (30, 60, 90, 120): add('forward %d' % e, to([0.1, -np.sin(r(e)), -np.cos(r(e))]))
    add('across 45', to([-np.sin(r(45)), -np.cos(r(45)), -0.1])); add('back 40', to([0.1, np.sin(r(40)), -np.cos(r(40))]))
    return names, np.array(out)
def half(X, T, J, lo=-1.0, hi=0.9, n=9):
    """Per pose: the surface's furthest out (x), the largest over level cuts from lo to hi of the joint's rest height."""
    w = []
    for P in X:
        e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]); A, B_ = P[e[:, 0]], P[e[:, 1]]; best = []
        for z in np.linspace(J[2] + lo, J[2] + hi, n):
            k = (A[:, 2] - z) * (B_[:, 2] - z) < 0; t = (z - A[k, 2]) / (B_[k, 2] - A[k, 2]); p = A[k] + t[:, None] * (B_[k] - A[k])
            best.append(p[:, 0].max() if len(p) else np.nan)
        w.append(best)
    return np.array(w)
if __name__ == '__main__':
    args = sys.argv[1:]; pic = args.pop(0) if args and args[0].endswith('.png') else None
    _, _, _, _, bones = clips(); b = body(); names, R = both(b, bones); J = b.head['upper_arm.L']; res, V = {}, []
    for a in args:
        n, f = a.split('=', 1); f, *off = f.split(':'); X = run(f, R, bones, on=0 if off else 1)
        m = Body(os.path.join(RD, 'v2.npz' if X.shape[1] == 450 else 'ring70.npz' if X.shape[1] == 446 else f.replace('.blend', '.npz'))); res[n] = half(X, m.T, J); V.append((n, X, m.T))
    print('half width (units) by height above the arm joint; the joint is %.2f out' % J[0]); hs = np.linspace(-1.0, 0.9, 9)
    print('%-14s' % 'pose' + ''.join('%-26s' % n[:25] for n in res) + ' (at +0.4 / 0 / -0.5)')
    for i, p in enumerate(names):
        print('%-14s' % p + ''.join('%5.2f /%5.2f /%5.2f         ' % tuple(res[n][i][[6, 4, 2]]) for n in res))
    if pic:
        S.VIEW['w'] = ('shoulder.L', 11.0, [(0, 1, 0), (0, -1, -0.25)]); p = Pose(b, R, bones)
        S.sheet(pic, [(names[i], 'w', i) for i in (0, 1, 3, 4, 5, 7, 8, 10, 13, 15)], V, lambda k, i: np.array([0, 0, 18.0]), None, 260)
