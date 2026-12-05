"""The hard limit in hard poses, one arm, B (and the last version of it): raises to past straight up, forward and between.
  python3 over_sheet.py"""
from sweep import *
import sheet as S
bones = clips()[4]; b = Body(os.path.join(RD, 'ring70.npz')); a = unit(b.head['forearm.L'] - b.head['upper_arm.L'])
kids = [i for i, n in enumerate(bones) if n.split('.')[0] in ('upper_arm', 'forearm', 'hand', 'thumb') and n.split('.')[1] == 'L']; N, R = [], []
def add(n, d):
    d = unit(np.array(d, float)); c = np.cross(a, d); T = axm(c, np.degrees(np.arctan2(np.linalg.norm(c), a @ d))); r = np.repeat(np.eye(3)[None], len(bones), 0); r[kids] = T; N.append(n); R.append(r)
r_ = np.radians
for e in (120, 150, 180, 200): add('side %d%s' % (e, ' (in over the head)' if e > 180 else ''), [np.sin(r_(e)), 0, -np.cos(r_(e))])
for e in (120, 150, 170): add('forward %d' % e, [0, -np.sin(r_(e)), -np.cos(r_(e))])
add('diagonal 150', [.7 * np.sin(r_(150)), -.714 * np.sin(r_(150)), -np.cos(r_(150))])
R = np.array(R); V = [(n, run(f, R, bones), b.T) for n, f in (('last time: hold2 B', 'v2body_shoulder_rhythm_hold2_B.blend'), ('now: hold3 A', 'v2body_shoulder_rhythm_hold3_A.blend'), ('now: hold3 B', 'v2body_shoulder_rhythm_hold3_B.blend'))]
iA, iB = pose(b, R, bones, 'A', own=False)[1]['L'], pose(b, R, bones, 'B', own=False)[1]['L']
S.VIEW['o'] = ('shoulder.L', 9.0, [(0, 1, 0), (-1, 0.1, 0)])
S.sheet(os.path.join(OUTP, 'limit.png'), [(N[i], 'o', i) for i in range(len(N))], V, lambda k, i: np.array([1.8, 0, 19.0]),
        lambda k, i: '' if k == 0 else 'real joint angle %.0f, joint rises %.2f' % ((iA, iB)[k - 1]['gh'][i], (iA, iB)[k - 1]['joint'][i][2] - b.head['upper_arm.L'][2]), 270)
