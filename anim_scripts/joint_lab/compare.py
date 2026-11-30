import sys
from plotlib import *
d=np.load('v2.npz')
nm=sys.argv[1]; files=sys.argv[2:]
if nm=='elbow':
    j=Joint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3); angs=(0,45,90,120); rings=list(range(93,101))+list(range(452,460))
else:
    j=Joint(d,'thigh.L','shin.L','foot.L',(1,0,0),(0,1,0),zone=2.6,capsule=2.0); angs=(0,40,90,135); rings=list(range(373,400))
rows=[('current',j.V,j.W0)]+[(f,np.load(f)['V'],np.load(f)['W']) for f in files]
fig,axs=plt.subplots(len(rows),len(angs),figsize=(4*len(angs),4*len(rows)))
for r,(lab,V,W) in enumerate(rows):
    for c,deg in enumerate(angs):
        m=j.score(V,W,deg)[0] if deg else 0
        P=j.pose(V,W,deg); dv=100*(volume(P,j.T)/volume(j.V,j.T)-1)
        draw(axs[r,c],j,V,W,deg,'%s %s %d: err %.3f, vol %+.2f%%'%(nm,lab.replace('.npz',''),deg,m,dv),rings=rings)
plt.tight_layout(); plt.savefig('%s_compare.png'%nm,dpi=65)
