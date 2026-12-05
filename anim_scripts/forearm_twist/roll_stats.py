"""How the clips turn the wrist and the elbow: the hand's roll and bend on the forearm, and the forearm's own roll on
the upper arm (about the forearm's line), with how far each steps between frames. Degrees; the right arm is mirrored
onto the left. Reads Models/unused/shoulder_lift_data/clips.npz (every clip frame's world turns)."""
import numpy as np, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '../articulation')); from lab import *
D = np.load(os.path.join(ROOT, 'Models/unused/shoulder_lift_data/clips.npz')); R = D['R'].astype(float); bn = list(D['bones']); ci = D['clip']; names = D['names']
b = Body(os.path.join(ROOT, 'Models/unused/shoulder_rhythm_data/v2.npz')); same = ci[1:] == ci[:-1]
def signed(q, ax):
    t = twist(q, ax)[1]; return np.degrees(2 * np.arctan2((t[:, 1:] * ax).sum(1), t[:, 0])), angle(twist(q, ax)[0])
def q_of(a, c): return matq(np.einsum('pji,pjk->pik', R[:, bn.index(a)], R[:, bn.index(c)]))
pc = lambda x: ' '.join('%6.0f' % v for v in np.percentile(x, [0, 1, 5, 25, 50, 75, 95, 99, 100]))
print('percentiles 0 1 5 25 50 75 95 99 100')
for s, sg in (('L', 1), ('R', -1)):
    fore = b.head['hand.' + s] - b.head['forearm.' + s]; fore /= np.linalg.norm(fore)
    r, w = signed(q_of('forearm.' + s, 'hand.' + s), fore); r = r * sg
    fr, fw = signed(q_of('upper_arm.' + s, 'forearm.' + s), fore); fr = fr * sg
    print(s, 'hand roll on forearm ', pc(r)); print(s, 'hand bend (swing)     ', pc(w))
    print(s, 'forearm roll (its line)', pc(fr)); print(s, 'hand+forearm roll     ', pc(r + fr))
    st = np.abs(np.diff(r)) * same; print(s, 'frames with roll over 90/120/150:', [(int((abs(r) > k).sum())) for k in (90, 120, 150, 170)], 'steps over 90 (wraps):', int((st > 90).sum()))
    for i in np.where(st > 90)[0][:12]: print('    wrap', names[ci[i]], D['frame'][i], round(r[i]), '->', round(r[i + 1]))
    cm = [(np.abs(r[ci == k]).max(), names[k]) for k in range(len(names))]; print('   worst clips', [(str(n), int(v)) for v, n in sorted(cm, reverse=True)[:14]])
    np.save('/tmp/claude-1000/-home-t-Programs-rimworld-M3AT/df5ff067-9ab2-475d-972c-d08d0f60b968/scratchpad/roll_%s.npy' % s, np.stack([r, w, fr, fw], 1))
