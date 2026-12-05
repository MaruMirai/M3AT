"""The limit on the bend that is seen (the arm against the collar bone), at several limits.
  python3 limit_sheet.py <out.png> <B file with holding bones> [limit ...]"""
import sys; args = sys.argv[1:]; sys.argv = sys.argv[:1]
from sweep import *
import sheet as S
out, f, *lims = args; out = os.path.abspath(out); lims = [float(x) for x in lims] or [110, 120, 130, 140]
bones = clips()[4]; b = Body(os.path.join(RD, 'ring70.npz')); a = unit(b.head['forearm.L'] - b.head['upper_arm.L'])
kids = [i for i, n in enumerate(bones) if n.split('.')[0] in ('upper_arm', 'forearm', 'hand', 'thumb') and n.split('.')[1] == 'L']; N, R = [], []
def add(n, d):
    d = unit(np.array(d, float)); c = np.cross(a, d); T = axm(c, np.degrees(np.arctan2(np.linalg.norm(c), a @ d))); r = np.repeat(np.eye(3)[None], len(bones), 0); r[kids] = T; N.append(n); R.append(r)
r_ = np.radians
for e in (90, 120, 150, 165, 180, 195): add('side %d' % e, [np.sin(r_(e)), 0, -np.cos(r_(e))])
for e in (120, 150, 170): add('forward %d' % e, [0, -np.sin(r_(e)), -np.cos(r_(e))])
R = np.array(R); V, I = [], []
V.append(('last time (hold3 B)', run('v2body_shoulder_rhythm_hold3_B.blend', R, bones), b.T)); I.append(None)
for l in lims:
    V.append(('limit %.0f' % l, run(f, R, bones, 'lift_limit=%g' % l), b.T)); I.append(pose(b, R, bones, 'B', dict(Q, LIMIT=l), own=False)[1]['L'])
print('bend seen (arm against the collar bone) / collar bone up / joint rises'); J0 = b.head['upper_arm.L'][2]
for i, n in enumerate(N): print('%-12s' % n + ' | '.join('%3.0f / %2.0f / %.2f' % (x['seen'][i], x['cu'][i], x['joint'][i][2] - J0) for x in I[1:]))
S.VIEW['o'] = ('shoulder.L', 9.0, [(0, 1, 0), (0.25, -1, -0.1)])
S.sheet(out, [(N[i], 'o', i) for i in range(len(N))], V, lambda k, i: np.array([1.8, 0, 19.2]), lambda k, i: '' if k == 0 else 'bend seen %.0f, collarbone up %.0f' % (I[k]['seen'][i], I[k]['cu'][i]), 240)
