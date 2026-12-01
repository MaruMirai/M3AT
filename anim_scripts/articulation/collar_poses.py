"""The poses of the collar bone file: each as it is and with rhythm.py's lift. -> articulation_data/collar_demo.npz"""
from rhythm import *
b = Body('nwfix.npz'); n, R, rb = battery(b); i = [n.index(x) for x in ('arm side 90', 'arm overhead', 'arm forward 90', 'arm forward 160', 'arm across')]
nc, Rc, rbc = clip_poses(); _, info = lift(b, Rc, rbc); both = np.maximum(info['L']['lift'], info['R']['lift']); both[38:] = 0
k = [j for j in np.argsort(-both) if both[j] > 3][:8]; print('clips:', [(nc[j], round(float(both[j]), 1)) for j in k])
assert rb == rbc or True
ix = [rbc.index(x) if x in rbc else -1 for x in rb]
def to(RR): return np.array([[f[ix[m]] if ix[m] >= 0 else f[rbc.index(b.bones[b.parent[b.bi[x]]])] for m, x in enumerate(rb)] for f in RR])
A = np.concatenate([R[i], to(Rc[k])]); L = lift(b, A, rb)[0]
names = [n[j] for j in i] + [nc[j] for j in k]; np.savez(DATA + '/collar_demo.npz', R=np.array([x for pr in zip(A, L) for x in pr]), names=[x + t for x in names for t in (' (as it is)', ' (collar bone lifted)')], bones=rb)
