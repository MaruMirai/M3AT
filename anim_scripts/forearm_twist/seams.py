# (Written against the first rule, two angles added: it wants armroll.py as it was then, kept as armroll_first.py)
"""Where to put the seam of each roll angle (an angle has to jump by 360 somewhere): how many clip steps cross it, for
rf (the forearm's roll past its line) and rh (the hand's on the forearm), both arms in the left's sense."""
from armroll_first import *
b = dump(BLV, 'v2.npz'); A = np.load(FD + '/all_v2.npz'); K = A['K'].astype(float); kn = list(A['bones']); ci = A['clip']; same = ci[1:] == ci[:-1]; g = lambda n: K[:, kn.index(n), :, :3]; cn = [str(x) for x in A['clips']]
acc = {}
for s, sg in (('L', 1), ('R', -1)):
    r = arm(b, s, g('upper_arm.' + s), g('forearm.' + s), g('hand.' + s))
    for n in ('rf', 'rh'): acc[s, n] = r[n] * sg
for n in ('rf', 'rh'):
    for seam in range(90, 271, 15):
        out = []
        for s in 'LR':
            x = acc[s, n]; y = (x - seam) % 360 + seam - 360; st = (np.abs(np.diff(y)) > 180) & same; out.append('%s %3d crossings, %4d frames within 15' % (s, st.sum(), (np.abs((x - seam + 180) % 360 - 180) < 15).sum()))
        print(n, 'seam %4d:' % seam, ' | '.join(out))
for n in ('rf', 'rh'):
    for s in 'LR':
        x = acc[s, n]; st = np.where((np.abs(np.diff(x)) > 180) & same)[0]; print(n, s, 'at 180:', [(cn[ci[i]], int(A['frame'][i]), int(x[i]), int(x[i + 1])) for i in st][:20])
# all the forearm skin's roll as one angle (its sum can't then be a turn out): where its seam goes
for seam in list(range(60, 271, 15)):
    out = []
    for s in 'LR':
        x = acc[s, 'rf'] + acc[s, 'rh']; y = (x - seam) % 360 + seam - 360; st = (np.abs(np.diff(y)) > 180) & same
        out.append('%s %3d crossings, over 150: %4d frames, over 180: %4d' % (s, st.sum(), (np.abs(y) > 150).sum(), (np.abs(y) > 180).sum()))
    print('whole roll, seam %4d:' % seam, ' | '.join(out))
two = sum(int(((np.abs(np.diff(acc[s, n])) > 180) & same).sum()) for s in 'LR' for n in ('rf', 'rh')); print('the two apart, seam 155: crossings', two)
for s in 'LR':
    x = acc[s, 'rf'] + acc[s, 'rh']; y = (x - 150) % 360 - 210; i = np.where((np.abs(np.diff(y)) > 180) & same)[0]; c = {}
    ang = lambda n: np.degrees(np.arccos(np.clip((np.einsum('pij,pij->p', g(n + s)[i + 1], g(n + s)[i]) - 1) / 2, -1, 1))); mv = np.maximum(np.maximum(ang('forearm.'), ang('hand.')), ang('upper_arm.'))
    print(s, 'seam 150: crossings while no arm bone turns over 25 degrees in the step:', int((mv < 25).sum()), 'of', len(i), [('%s %d' % (cn[ci[k]], A['frame'][k]), int(y[k]), int(y[k + 1]), int(m)) for k, m in zip(i, mv) if m < 25])
