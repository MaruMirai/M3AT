"""Runs the pass over every frame and compares: python3 run.py <rest.json> <clips.npz> <out.npz>"""
import sys, time, collections, numpy as np
from limits import *
rest = load_rest(sys.argv[1]); D = np.load(sys.argv[2]); gb = [str(b) for b in D['bones']]; cn = [str(n) for n in D['names']]
rig = Rig(rest, gb); t = time.time(); R2, sw = limit(rig, D['R'], D['clip']); print('pass %.1f s' % (time.time() - t))
np.savez_compressed(sys.argv[3], R=R2.astype(np.float32), clip=D['clip'], frame=D['frame'], names=D['names'], bones=D['bones'])
m0, m1 = measure(rig, D['R']), measure(rig, R2); P0, P1 = rig.heads(D['R']), rig.heads(R2)
same = np.r_[False, D['clip'][1:] == D['clip'][:-1]]   # frame follows the one before in the same clip
for s in 'LR':
    hd = rig.bi['hand.' + s]; fa = rig.bi['forearm.' + s]
    for lab, m in (('before', m0), ('after', m1)):
        x = m[s]; bent = x['elbow'] > MIN_BEND
        print(s, '%-6s past: collar(>40) %5d  roll %5d  bend %4d | collar max %3.0f, |roll-centre| p99 %3.0f, bend p99 %3.0f' % (lab, (x['collar'] > 40).sum(),
              (bent & (np.abs(wrap(x['roll'] - ROLL_CENTRE)) > ROLL_MAX + 1)).sum(), (x['bend'] > BEND_MAX + 1).sum(), x['collar'].max(), np.percentile(np.abs(wrap(x['roll'][bent] - ROLL_CENTRE)), 99), np.percentile(x['bend'], 99)))
    wr = np.linalg.norm(P1[:, hd] - P0[:, hd], axis=1); el = np.linalg.norm(P1[:, fa] - P0[:, fa], axis=1)
    j0 = np.linalg.norm(np.diff(P0[:, fa], axis=0), axis=1)[same[1:]]; j1 = np.linalg.norm(np.diff(P1[:, fa], axis=0), axis=1)[same[1:]]
    print(s, 'wrist moved over 0.05 / 0.5 units: %d / %d frames, max %.2f;' % ((wr > 0.05).sum(), (wr > 0.5).sum(), wr.max()), 'by clip:', collections.Counter(cn[c] for c in D['clip'][wr > 0.5]).most_common(10))
    print(end='')
    print(' elbow moved p50/p99/max %.2f %.2f %.2f; elbow step a frame p99 %.2f -> %.2f, max %.2f -> %.2f; swivel |p99| %.0f' % (
        *np.percentile(el, [50, 99, 100]), np.percentile(j0, 99), np.percentile(j1, 99), j0.max(), j1.max(), np.percentile(np.abs(sw[s]), 99)))
    big = np.argsort(-(j1 - np.r_[j0]))[:6]; idx = np.where(same[1:])[0][big] + 1
    print('   biggest new elbow jumps:', ', '.join('%s %d (%.2f vs %.2f)' % (cn[D['clip'][i]], D['frame'][i], np.linalg.norm(P1[i, fa] - P1[i - 1, fa]), np.linalg.norm(P0[i, fa] - P0[i - 1, fa])) for i in idx))
