"""The pass on a few clips only: python3 subset.py <rest.json> <clips.npz> <out.npz> clip ..."""
import sys, numpy as np
from limits import *
rest = load_rest(sys.argv[1]); D = np.load(sys.argv[2]); gb = [str(b) for b in D['bones']]; cn = [str(n) for n in D['names']]
keep = np.isin(D['clip'], [cn.index(c) for c in sys.argv[4:]]); rig = Rig(rest, gb)
R2, sw = limit(rig, D['R'][keep], D['clip'][keep]); R = D['R'].copy(); R[keep] = R2
np.savez_compressed(sys.argv[3], R=R.astype(np.float32), clip=D['clip'], frame=D['frame'], names=D['names'], bones=D['bones'])
m0, m1 = measure(rig, D['R'][keep]), measure(rig, R2)
for s in 'LR': print(s, 'roll past %d -> %d, swivel max %.0f' % ((np.abs(wrap(m0[s]['roll'] - ROLL_CENTRE)) > ROLL_MAX + 1).sum(), (np.abs(wrap(m1[s]['roll'] - ROLL_CENTRE)) > ROLL_MAX + 1).sum(), np.abs(sw[s]).max()))
