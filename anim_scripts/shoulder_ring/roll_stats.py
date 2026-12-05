"""Where the arms' roll goes in the clips (both arms, the right mirrored), to place the wrap where it is least used.
Two ideas: a shifted wrap (the roll counted from centre - 180 to centre + 180), and the roll read against another
reference direction (swing from rest to u0, then u0 to the arm: no roll along those ways).  python roll_stats.py"""
from hold2 import *
b = body(); d = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz')); R, ci, fi, names, bones = d['R'].astype(float), d['clip'], d['frame'], list(d['names']), list(d['bones'])
p = Pose(b, R, bones); same = (ci[1:] == ci[:-1]) & (fi[1:] == fi[:-1] + 1)
def both():
    out = []
    for s in 'LR':
        rel = qmul(qconj(p.q['shoulder.' + s]), p.q['upper_arm.' + s])
        if s == 'R': rel = rel * np.array([1, 1, -1, -1])          # mirrored in x
        out.append(rel)
    return out
arm = unit3(b.head['forearm.L'] - b.head[AX]); RL = both()
def roll_of(rel):
    sw, tw = twist(rel, arm); return (np.degrees(2 * np.arctan2(tw[:, 1:] @ arm, tw[:, 0])) + 180) % 360 - 180, angle(sw)
rr = [roll_of(x) for x in RL]; r = np.concatenate([x[0] for x in rr]); a = np.concatenate([x[1] for x in rr])
h, e = np.histogram(r, np.arange(-180, 181, 20)); print('roll histogram, % of', len(r), 'arm frames:'); print('  '.join('%d:%.2f' % (x, 100 * y / len(r)) for x, y in zip(e, h)))
print('raised (swing over 60) only:'); h2, _ = np.histogram(r[a > 60], e); print('  '.join('%d:%.2f' % (x, 100 * y / (a > 60).sum()) for x, y in zip(e, h2)))
print('centre: % of frames within 30 / 60 of the wrap, and frame-to-frame crossings of it (with how many by arms turning under 40 degrees)')
turn = [angle(qmul(qconj(x[:-1]), x[1:])) for x in RL]
for c in range(-140, 41, 20):
    u = (r - c + 180) % 360 - 180; cr = cs = 0
    for (ro, _), t in zip(rr, turn):
        v = (ro - c + 180) % 360 - 180; j = (np.abs(np.diff(v)) > 180) & same; cr += j.sum(); cs += (j & (t < 40)).sum()
    print('  centre %4d (wrap at %4d): %.2f%% / %.2f%%, crossings %d (%d)' % (c, (c + 360) % 360 - 180, 100 * (np.abs(u) > 150).mean(), 100 * (np.abs(u) > 120).mean(), cr, cs))
