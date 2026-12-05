"""Lower limits with the head in place (it doesn't move in these poses), from the front and behind.
  python3 low_sheet.py <out.png> "name=file.blend[;prop=value...]" ..."""
import sys; args = sys.argv[1:]; sys.argv = sys.argv[:1]
from sweep import *
import sheet as S
out = os.path.abspath(args[0]); Hd = np.load(os.path.join(SD, 'head.npz')); bones = clips()[4]; b = Body(os.path.join(RD, 'ring70.npz')); a = unit(b.head['forearm.L'] - b.head['upper_arm.L'])
kids = [i for i, n in enumerate(bones) if n.split('.')[0] in ('upper_arm', 'forearm', 'hand', 'thumb') and n.split('.')[1] == 'L']; N, R = [], []; r_ = np.radians
def add(n, d):
    d = unit(np.array(d, float)); c = np.cross(a, d); T = axm(c, np.degrees(np.arctan2(np.linalg.norm(c), a @ d))); r = np.repeat(np.eye(3)[None], len(bones), 0); r[kids] = T; N.append(n); R.append(r)
for e in (90, 105, 120, 135, 150, 165, 180): add('side %d' % e, [np.sin(r_(e)), 0, -np.cos(r_(e))])
for e in (120, 150): add('forward %d' % e, [0, -np.sin(r_(e)), -np.cos(r_(e))])
R = np.array(R); V = []
for s in args[1:]:
    n, spec = s.split('=', 1); f, *pr = spec.split(';'); X = run(f, R, bones, *pr)
    V.append((n, np.concatenate([X, np.repeat(Hd['V'][None], len(X), 0)], 1), np.concatenate([b.T, Hd['T'] + X.shape[1]])))
S.VIEW['l'] = ('shoulder.L', 11.0, [(0, 1, 0), (0.2, -1, -0.1)])
S.sheet(out, [(N[i], 'l', i) for i in range(len(N))], V, lambda k, i: np.array([2.0, 0, 20.0]), None, 250)
