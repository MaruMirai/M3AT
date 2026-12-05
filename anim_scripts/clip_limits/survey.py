"""Before numbers: collar, forearm roll, wrist bend over every clip frame.  python3 survey.py <rest.json> <clips.npz>"""
import sys, numpy as np
from limits import *
rest = load_rest(sys.argv[1]); D = np.load(sys.argv[2]); gb = [str(b) for b in D['bones']]; cn = [str(n) for n in D['names']]
rig = Rig(rest, gb); m = measure(rig, D['R'])
for s in 'LR':
    x = m[s]; bent = x['elbow'] > MIN_BEND
    print(s, 'collar p50/p90/p99/max %.0f %.0f %.0f %.0f' % tuple(np.percentile(x['collar'], [50, 90, 99, 100])))
    print(s, 'roll (elbow bent > %d, %d frames) p1/p5/p50/p95/p99 %.0f %.0f %.0f %.0f %.0f' % ((MIN_BEND, bent.sum()) + tuple(np.percentile(x['roll'][bent], [1, 5, 50, 95, 99]))))
    print(s, 'bend p50/p90/p99/max %.0f %.0f %.0f %.0f' % tuple(np.percentile(x['bend'], [50, 90, 99, 100])))
    print(s, 'frames past: collar %d, roll %d, bend %d (of %d)' % ((x['collar'] > COLLAR_MAX).sum(), (bent & (np.abs(x['roll'] - ROLL_CENTRE) > ROLL_MAX)).sum(), (x['bend'] > BEND_MAX).sum(), len(x['roll'])))
for c, f in (('read', 75), ('eat_sit', 15), ('work_crouch', 26), ('work_research_floor', 44), ('idle', 0)):
    i = np.where((D['clip'] == cn.index(c)) & (D['frame'] == f))[0][0]
    print('%-20s' % c, '  '.join('%s collar %3.0f roll %+4.0f bend %3.0f elbow %3.0f' % (s, m[s]['collar'][i], m[s]['roll'][i], m[s]['bend'][i], m[s]['elbow'][i]) for s in 'LR'))
