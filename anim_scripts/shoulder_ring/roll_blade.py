"""Where to wrap the ring's share of the roll so that it also holds with the shoulder blade (shoulder_rhythm/blade.py,
versions A and B): every clip frame, both arms (the right mirrored), each against the bone the arm hangs from. For each
wrap and fade start: how fast the share's turn changes against the arm's own, and how much roll the ring is left
without (the twist the skin past it must take).  python roll_blade.py"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'shoulder_rhythm'))
import blade as BL
from blade import *
RC, ci, fi, cn, cb = clips(); R = RC.astype(float); b = Body(os.path.join(BL.RD, 'ring70.npz')); same = (ci[1:] == ci[:-1]) & (fi[1:] == fi[:-1] + 1)
def rolls(p, par):
    out = []
    for s in 'LR':
        rel = qmul(qconj(p.q[par + '.' + s]), p.q['upper_arm.' + s])
        if s == 'R': rel = rel * np.array([1, 1, -1, -1])
        a = unit(b.head['forearm.L'] - b.head['upper_arm.L']); sw, tw = twist(rel, a)
        out.append(((np.degrees(2 * np.arctan2(tw[:, 1:] @ a, tw[:, 0])) + 180) % 360 - 180, angle(sw), angle(qmul(qconj(rel[:-1]), rel[1:]))))
    return out
SETS = {'hold alone': rolls(Pose(b, R, cb), 'shoulder')}
for v in 'AB':
    r = BL.pose(b, R, cb, v); p = r[0] if isinstance(r, tuple) else r; SETS['blade ' + v] = rolls(p, 'shoulder' if v == 'A' else 'blade')
def sm(x, a, c): t = np.clip((x - a) / (c - a), 0, 1); return t * t * (3 - 2 * t)
def share(r, wrap, full): w = np.where(r >= wrap, r - 360, r); return .5 * w * (1 - sm(np.abs(w - wrap + 180), full, 180)), w
if __name__ == '__main__':
    for k, v in SETS.items():
        r = np.concatenate([x[0] for x in v]); h, e = np.histogram(r, np.arange(-180, 181, 20)); print('%-11s roll, frames: ' % k + ' '.join('%d:%d' % (x, y) for x, y in zip(e, h) if x < -100 or x > 40))
    print('a set\'s figures: the share\'s biggest turn (degrees) with the arm turning under 15 / under 40; frames left over 120 of twist past the ring')
    for wrap, full in ((180, 90), (140, 150), (130, 150), (120, 150), (110, 150), (100, 150), (90, 150), (80, 150), (100, 135), (90, 135), (80, 135), (90, 165)):
        t = 'wrap %4d, fade from %3d: ' % (wrap, full)
        for k, v in SETS.items():
            m15 = m40 = left = 0
            for r, a, turn in v:
                s, w = share(r, wrap, full); d = np.abs(np.diff(s)) * same; d15 = d[turn < 15].max(); m15 = max(m15, d15); m40 = max(m40, d[turn < 40].max()); rem = np.abs((r - s + 180) % 360 - 180); left += int((rem > 120).sum())
            t += ' | %s %3.0f / %3.0f, %3d' % (k, m15, m40, left)
        print(t)
