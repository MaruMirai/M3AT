"""Frames where the whole arm is wrung more than before: the most twist in any stretch (shoulder ring to upper ring to
elbow to forearm ring to wrist, degrees a unit of length), old rig against new. python3 wrung.py [setting=value ...]"""
from armroll import *
b = dump(BLV, 'v2.npz'); A = np.load(FD + '/all_v2.npz'); K = A['K']; kn = list(A['bones']); ci, fr, cn = A['clip'], A['frame'], [str(x) for x in A['clips']]; g = lambda n: K[:, kn.index(n), :, :3].astype(float)
o = dict(SET, **{a.split('=')[0]: float(a.split('=')[1]) for a in sys.argv[1:]}); tot = {}
for s, sg in (('L', 1), ('R', -1)):
    U, F = g('upper_arm.' + s), g('forearm.' + s); r = arm(b, s, g('blade.' + s), U, F, g('hand.' + s), o); v = r['v'] * sg; w = np.where(v < 170, v, v - 360); ring = .5 * (np.minimum(w, 40) - 230 * smooth(w, 40, 170))
    el = v + (r['phi'] + r['up']) * sg; up = (el - ring + 180) % 360 - 180; lo = r['left'] * sg; new = np.maximum(np.abs(up) / 2.4, np.abs(lo) / 2.5)
    q = arm(b, s, g('blade.' + s), U, F, g('hand.' + s), dict(SET, share=0., up0=0., up1=0., even=0.)); half = .5 * (q['T'] - q['rh']) * sg; half = (half + 90) % 180 - 90
    oup = (v + half - ring + 180) % 360 - 180; olo = q['T'] * sg - half; old = np.maximum(np.abs(oup) / 2.4, np.abs(olo) / 2.5); tot[s] = (old, new)
    print(s, 'twist a unit: old mean %.0f p90 %.0f p99 %.0f, new mean %.0f p90 %.0f p99 %.0f; new over 60 and worse by 15: %d frames, better by 15: %d' % (old.mean(), *np.percentile(old, [90, 99]), new.mean(), *np.percentile(new, [90, 99]), ((new > 60) & (new > old + 15)).sum(), ((old > 60) & (old > new + 15)).sum()))
    m = (new > 50) & (new > old + 12); c = {}
    for i in np.where(m)[0]: c.setdefault(cn[ci[i]], []).append(i)
    for n, ii in sorted(c.items(), key=lambda x: -len(x[1]))[:7]: print('   %-34s %2d frames: bend %4.0f off %4.0f phi %4.0f arm roll %4.0f all roll %4.0f | upper twist %4.0f (old %4.0f) fore twist %4.0f (old %4.0f)' % (n, len(ii), *(np.median(x[ii]) for x in (r['bend'], r['az'] * sg, r['phi'] * sg, v, r['T'] * sg, up, oup, lo, olo))))
    k = np.where((ci == cn.index('toss')) & (fr >= 9) & (fr <= 16))[0]
    if s == 'R':
        for i in k: print('   toss %2d: bend %3.0f off %4.0f phi %4.0f arm roll %4.0f all roll %4.0f | upper %4.0f (old %4.0f) fore %4.0f (old %4.0f)' % (fr[i], r['bend'][i], r['az'][i] * sg, r['phi'][i] * sg, v[i], r['T'][i] * sg, up[i], oup[i], lo[i], olo[i]))
