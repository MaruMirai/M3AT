from plotlib import *
from mitre import MitreJoint
d=np.load('v2.npz'); A=list(range(93,101)); B=list(range(452,460))
rows=[]
for sh in ('0.00','0.15','0.30'):
    r=np.load('mitre_%s.npz'%sh)
    j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3,shift=float(sh))
    V=r['V']; s=(V-j.J)@j.n_cut
    T=d['T']; N=np.cross(V[T[:,1]]-V[T[:,0]],V[T[:,2]]-V[T[:,0]]); O=d['V']; ON=np.cross(O[T[:,1]]-O[T[:,0]],O[T[:,2]]-O[T[:,0]])
    print(sh,'min gap A->B per column %.3f'%(s[B]-s[A]).min(),' faces flipped',int(((N*ON).sum(1)<0).sum()))
    rows.append((sh,j,V,r['W']))
fig,axs=plt.subplots(4,4,figsize=(16,16))
j0=rows[0][1]
for c,deg in enumerate((0,45,90,120)):
    draw(axs[0,c],MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3),d['V'],d['W'],deg,'now %d'%deg,rings=A+B)
for r,(sh,j,V,W) in enumerate(rows):
    for c,deg in enumerate((0,45,90,120)):
        draw(axs[r+1,c],j,V,W,deg,'pivot moved %s, %d'%(sh,deg),rings=A+B)
plt.tight_layout(); plt.savefig('mitre_compare.png',dpi=60)
