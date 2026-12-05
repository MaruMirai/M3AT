import sys, numpy as np, collections
from limits import *
rest = load_rest(sys.argv[1]); D = np.load(sys.argv[2]); L = np.load(sys.argv[3]); gb = [str(b) for b in D['bones']]; cn = [str(n) for n in D['names']]
rig = Rig(rest, gb); m0, m1 = measure(rig, D['R']), measure(rig, L['R']); P0, P1 = rig.heads(D['R']), rig.heads(L['R'])
for s in 'LR':
    x = m1[s]; bent = x['elbow'] > MIN_BEND
    col = x['collar'] > COLLAR_MAX + 0.5
    print(s, 'collar still past, by clip:', collections.Counter(cn[c] for c in D['clip'][col]).most_common(12))
    rp = bent & (np.abs(wrap(x['roll'] - ROLL_CENTRE)) > ROLL_MAX + 1)
    print(s, 'roll still past: elbow bend of those p10/p50/p90 %.0f %.0f %.0f; excess p50/p90 %.0f %.0f' % (*np.percentile(x['elbow'][rp], [10, 50, 90]), *np.percentile(np.abs(wrap(x['roll'][rp] - ROLL_CENTRE)) - ROLL_MAX, [50, 90])))
    print(s, '   by clip:', collections.Counter(cn[c] for c in D['clip'][rp]).most_common(14))
    hd = rig.bi['hand.' + s]; wr = np.linalg.norm(P1[:, hd] - P0[:, hd], axis=1); i = np.argsort(-wr)[:5]
    print(s, 'wrist moved most:', ', '.join('%s %d %.2f' % (cn[D['clip'][k]], D['frame'][k], wr[k]) for k in i))
