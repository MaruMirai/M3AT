"""Before/after table of the measures by region (markdown), for the basis shape and the shape keys.
  python3 table.py <out.md> <label=weights.npz|base>[@kind] ... [--keys Fat,Hulk,Thin,Female]"""
import numpy as np, sys
from nw import *
from baseline import report
args = sys.argv[2:]; keys = ['']
if '--keys' in args:
    i = args.index('--keys'); keys += args[i + 1].split(','); args = args[:i]
sets = []
for a in args:
    label, f = a.split('=', 1); kind = 'base'
    if '@' in f: f, kind = f.split('@')
    sets.append((label, f, kind))
bodies = {}
rows = []
for key in keys:
    res = {}
    for label, f, kind in sets:
        if kind not in bodies: bodies[kind] = (Body(S + '/%s.npz' % kind, S + '/K_%s.npz' % kind),)
        b = bodies[kind][0]
        if len(bodies[kind]) == 1: bodies[kind] = (b, Meter(b, 15.0))
        m = bodies[kind][1]
        W = b.W0 if f == 'base' else np.load(f)['W']
        if W.shape[1] != len(b.deform):   # weights made on the rig without helpers: put them in this rig's columns
            names = list(np.load(f)['names']); W2 = np.zeros((len(b.V), len(b.deform)))
            for j, n in enumerate(names): W2[:, b.bi[n]] = W[:, j]
            W = W2
        res[label] = report(b, W, m, label, V0=b.V + (b.keys[key] if key else 0), quiet=True)
    rows.append((key or 'Basis', res))
out = ['| shape | region | ' + ' | '.join('%s: body volume, mean (worst) | buried, joint alone / whole clip | faces turned' % l for l, _, _ in sets) + ' |',
       '|' + '---|' * (2 + 3 * len(sets))]
for key, res in rows:
    for r in REGIONS:
        cells = []
        for l, _, _ in sets:
            x = res[l].get(r)
            if not x: cells += ['-'] * 3; continue
            cells += ['%+.2f%% (%+.2f%%)' % (x['vol_mean'], x['vol_worst']),
                      '%.1f%% / %.1f%%' % (100 * x['bur_iso'], 100 * x['bur_full']), '%d' % (x['turned_iso'] + x['turned_full'])]
        out.append('| %s | %s | %s |' % (key, r, ' | '.join(cells)))
open(sys.argv[1], 'w').write('\n'.join(out) + '\n'); print('\n'.join(out))
