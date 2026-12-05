# (Written against the first rule, two angles added: it wants armroll.py as it was then, kept as armroll_first.py)
"""How much roll the skin of each stretch of the arm takes, elbow turned to its hinge or not, over every clip frame."""
from armroll_first import *
b = dump(BLV, 'v2.npz'); A = np.load(FD + '/all_v2.npz'); K = A['K'].astype(float); kn = list(A['bones']); ci = A['clip']; names = [str(x) for x in A['clips']]; same = ci[1:] == ci[:-1]
pc = lambda x: ' '.join('%5.0f' % v for v in np.percentile(x, [0, 1, 5, 25, 50, 75, 95, 99, 100]))
g = lambda n: K[:, kn.index(n), :, :3]
for s, sg in (('L', 1), ('R', -1)):
    for lab, o in (('not turned', dict(SET, share=0.0)), ('turned', SET)):
        r = arm(b, s, g('upper_arm.' + s), g('forearm.' + s), g('hand.' + s), o); tot = (r['rf'] + r['rh']) * sg
        ua = tw(g('blade.' + s), r['arm_roll'], r['u']) * sg
        print(s, lab); print('   forearm skin, all roll  ', pc(tot), ' over 150: %d, 180: %d frames' % ((abs(tot) > 150).sum(), (abs(tot) > 180).sum())); print('   forearm bone past swing ', pc(r['rf'] * sg)); print('   upper arm skin          ', pc(ua))
        for n, x in (('phi', r['phi']), ('rf', r['rf']), ('rh', r['rh'])):
            st = np.abs((np.diff(x) + 180) % 360 - 180) * same; jump = np.abs(np.diff(x)) * same
            inp = np.maximum(*[np.degrees(np.arccos(np.clip((np.einsum('pij,pij->p', g(c + s)[1:], g(c + s)[:-1]) - 1) / 2, -1, 1))) for c in ('forearm.', 'hand.')])
            m = (jump > 3 * inp) & (jump > 25); print('   %-4s steps over 25 and 3x the bones\' own: %d, wraps %d' % (n, m.sum(), (jump > 180).sum()), [(names[ci[i]], int(A['frame'][i]), int(x[i]), int(x[i + 1])) for i in np.where(m)[0][:4]])
