from plotlib import *
from mitre import MitreJoint
d=np.load('v2.npz'); A=list(range(93,101)); B=list(range(452,460))
f=np.load('slide_0.45.npz')
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3,shift=float(f['shift']),slide=float(f['slide']))
j.zone=2.4
fig,axs=plt.subplots(1,4,figsize=(16,4.4))
for c,deg in enumerate((90,120,140,155)):
    draw(axs[c],j,f['V'],f['W'],deg,'slide 0.45, %d'%deg,rings=A+B+list(range(439,449)))
plt.tight_layout(); plt.savefig('hard.png',dpi=60)
# which vertex rings lie on the upper arm between the shoulder ring and ring A
V=f['V']; s=(V-j.J)@j.n_cut; h=-(V-j.J)@j.inner
m=j.in_limb(V)&(s<0)&(s>-3)&(V[:,0]>0)
print(sorted(zip(np.round(s[m],2),np.where(m)[0]))[:40])
