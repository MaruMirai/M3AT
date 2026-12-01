"""Flesh simulation (articulation/flesh.py) of common.py's poses, keeping every node, so any ring laid on the rest
surface can be measured against it, not only the old body's vertices.  python targets.py  -> flesh.npz"""
from common import *
import flesh
import multiprocessing as mp
def one(i):
    sw = Pose(b, flesh.stepped(b, R[i], rb, 6), rb); x = None
    for s in range(6): x, it, mv = fl.solve(sw, s, x, 25 if s < 5 else 150)
    print('%-16s %3d rounds, still moving %.4f' % (names[i], it, mv), flush=True); return x
b = body(); names, R, rb = poses(b); fl = flesh.Flesh(b, 0.3)
with mp.get_context('fork').Pool(10) as pool: N = np.array(pool.map(one, range(len(names)), chunksize=1))
np.savez(os.path.join(SD, 'flesh.npz'), X=fl.X, N=N, tet=fl.tet, names=names)
