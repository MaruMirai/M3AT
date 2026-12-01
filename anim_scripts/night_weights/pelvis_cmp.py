"""Compares weightings on the trunk: turned faces, buried share and whole-body volume over the spine and hip poses and
the nine clips where the pelvis bones leave spine.   python3 pelvis_cmp.py label=file@kind ..."""
import sys, numpy as np
from nw import *
for a in sys.argv[1:]:
    label, f = a.split('='); f, kind = f.split('@'); b = Body(S+'/%s.npz'%kind, S+'/K_%s.npz'%kind); m = Meter(b, 15.0)
    W = b.W0 if f == 'base' else np.load(f)['W']; v0 = volume(b.V, b.T)
    groups = {'spine alone': 'iso:spine:', 'spine clips': 'spine:', 'hip clips': 'hip:'}
    sel = {k: [i for i, n in enumerate(b.names) if n.startswith(p)] for k, p in groups.items()}
    nine = ('eat_sit', 'eat_stand', 'work_research', 'work_bench_sit', 'work_chair', 'work_play', 'work_visit')
    sel['pelvis clips'] = [i for i, n in enumerate(b.names) if not n.startswith('iso') and n.split(':')[-1].split('@')[0].split('~')[0] in nine + ('work_research_floor',)]
    for k, ids in sel.items():
        P = b.skin(W, poses=ids); r = [m.measure(W, P[j], i, ['spine', 'hip']) for j, i in enumerate(ids)]
        print('%-14s %-13s n=%2d vol %+6.2f%% | spine buried %4.1f%% turned %4d | hip buried %4.1f%% turned %4d' % (label, k, len(ids),
            100*np.mean([volume(p, b.T)/v0-1 for p in P]), 100*np.mean([x['spine'][0] for x in r]), sum(x['spine'][1] for x in r),
            100*np.mean([x['hip'][0] for x in r]), sum(x['hip'][1] for x in r)), flush=True)
