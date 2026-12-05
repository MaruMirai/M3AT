"""hold2.py's chosen design (F) for build_hold.py: the ring's places, its four weights, the bones' places.  -> hold.npz"""
from hold2 import *
b = body(); L = Lab(b); V, T, W, ex, r, mk = design(L, t1=.6, roll=.5); arm, fr, up = frame(b)
np.savez(os.path.join(SD, 'hold.npz'), P=V[r], Q=np.stack([ex['r%d' % k][r] for k in range(4)], 1), off=np.array([fr, up, -fr, -up]) * RAD, J=b.head[AX])
