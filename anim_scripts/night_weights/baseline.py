"""Measures a set of weights over every pose group: per region, its isolated poses (volume change, buried, turned,
stretch) and its full game poses (buried, turned); the shown game poses overall."""
import numpy as np, sys, json
from nw import *
def report(b, W, meter, label, V0=None, quiet=False):
    names = b.names; P = b.skin(W, V=V0); vol0 = volume(b.V if V0 is None else V0, b.T)
    res = {}
    for r in REGIONS:
        iso = [i for i, n in enumerate(names) if n.startswith('iso:%s:' % r)]
        full = [i for i, n in enumerate(names) if n.startswith('%s:' % r)]
        if not iso: continue
        dv = np.array([100 * (volume(P[i], b.T) / vol0 - 1) for i in iso])
        mi = [meter.measure(W, P[i], i, [r], V0)[r] for i in iso]
        mf = [meter.measure(W, P[i], i, [r], V0)[r] for i in full]
        res[r] = dict(vol_mean=float(dv.mean()), vol_worst=float(dv.min()),  bur_iso=float(np.mean([m[0] for m in mi])),
                      bur_iso_worst=float(np.max([m[0] for m in mi])), turned_iso=int(sum(m[1] for m in mi)),
                      stretch=float(np.mean([m[2] for m in mi])), bur_full=float(np.mean([m[0] for m in mf])),
                      turned_full=int(sum(m[1] for m in mf)))
        if not quiet:
            x = res[r]
            print('%-9s vol mean %+6.2f%% worst %+6.2f%% | buried iso %5.1f%% (worst %4.1f%%) full %5.1f%% | turned iso %3d full %3d | stretch %.3f' % (
                r, x['vol_mean'], x['vol_worst'], 100 * x['bur_iso'], 100 * x['bur_iso_worst'], 100 * x['bur_full'], x['turned_iso'], x['turned_full'], x['stretch']))
    return res
if __name__ == '__main__':
    b = Body(S + '/base.npz', S + '/K_base.npz'); m = Meter(b)
    W = b.W0 if len(sys.argv) < 2 else np.load(sys.argv[1])['W']
    res = report(b, W, m, 'base')
    if len(sys.argv) > 2: json.dump(res, open(sys.argv[2], 'w'), indent=1)
