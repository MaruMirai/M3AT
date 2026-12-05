"""The lab's posed body for check_built.py, for a ring with no driven bones.
  python lab_posed.py <dump name in shoulder_ring_data> <posed.npz>"""
import sys
from ring import *
b=body(sys.argv[1]); n,R,rb=poses(b); p=Pose(b,R,rb); dn=[x for x,d in zip(b.bones,b.deform) if d]; q,t=p.arrays(dn)
X=lbs(b.V,b.W[:,[b.bi[x] for x in dn]],q,t); np.savez(sys.argv[2],R=R,X=X,bones=rb)
