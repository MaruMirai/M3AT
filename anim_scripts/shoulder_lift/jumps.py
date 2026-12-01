"""Pops: the most the lift changes between neighbouring frames of a clip, beside how far the arm itself turned there.
A smooth rule changes by no more than about its steepest gain times the arm's own turn (what the clip does with the
collar bone itself comes in too)."""
from lift import *
def run(label='now'):
    b = body(); R, ci, fi, names, bones = clips(); R = R.astype(float); out = []
    _, inf = lift(b, R, bones); ix = {n: k for k, n in enumerate(bones)}; same = ci[1:] == ci[:-1]
    for s in 'LR':
        i = inf[s]; d = arm_dir(b, R, bones, s)
        turn = np.degrees(np.arccos(np.clip((d[1:] * d[:-1]).sum(1), -1, 1)))
        ju, jf = np.abs(np.diff(i['up'])), np.abs(np.diff(i['fwd']))
        j = np.hypot(ju, jf) * same; ex = np.where(turn > 0.5, j / np.maximum(turn, 0.5), j / 0.5)
        for k in np.argsort(-j)[:6]: out.append((float(j[k]), float(turn[k]), names[ci[k]], int(fi[k]), s, float(ju[k]), float(jf[k])))
        bad = (j > 3) & (j > 1.0 * turn); print(label, s, 'frame steps where the lift jumps over 3 degrees and further than the arm turns:', int(bad.sum()), sorted(set(names[ci[k]] for k in np.where(bad)[0]))[:12])
    for r in sorted(out, reverse=True)[:8]: print('   lift steps %.1f (up %.1f, fwd %.1f) as the arm turns %.1f: %s@%d %s' % (r[0], r[5], r[6], r[1], r[2], r[3], r[4]))
if __name__ == '__main__': run()
