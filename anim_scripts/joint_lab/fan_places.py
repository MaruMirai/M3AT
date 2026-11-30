"""Places for build_fan.py on v2body2: the upper fan ring dUp above A and B's middle six dLo below it on the back,
narrowing to nothing at A's crease (each vertex moved by d * its share of the way from crease to back)."""
import sys
from fitjoint import ray_hit
from mitre import MitreJoint
import numpy as np
dUp, dLo, out = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
d=dict(np.load('v22new.npz'))
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
V=d['V']; s=(V-j.J)@j.n_cut; h=-(V-j.J)@j.inner
MID=[295,296,297,298,299,300]; BMID=[443,444,445,446,447,448]; CREASE=[294,301]
hc=h[CREASE].mean(); hb=h[MID].max()
Ts=d['T'][j.in_limb(V[d['T']].mean(1))]
def place(dir_from, s_target):
    axis=j.dl if s_target>=0 else j.du
    base=j.J+s_target*axis
    rad=(V[dir_from]-j.J)-((V[dir_from]-j.J)@j.n_cut)*j.n_cut; rad-=(rad@axis)*axis; rad/=np.linalg.norm(rad)
    return ray_hit(base[None],rad[None],V,Ts)[0]
UP=[place(a, s[a]-dUp*np.clip((h[a]-hc)/(hb-hc),0,1)) for a in MID]
LO=[place(b, s[a]+dLo*np.clip((h[a]-hc)/(hb-hc),0,1)) for a,b in zip(MID,BMID)]
for nm,P in (('UP',UP),('LO',LO)):
    P=np.array(P); print(nm,' '.join('%+.2f/%+.2f'%((p-j.J)@j.n_cut,-(p-j.J)@j.inner) for p in P), 'nan' if np.isnan(P).any() else '')
np.savez(out,UP=np.array(UP),LO=np.array(LO))
