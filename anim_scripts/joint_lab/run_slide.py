import sys
from fitjoint import *
from mitre import MitreJoint
lam=float(sys.argv[1])
d=np.load('v2.npz')
j0=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3,shift=0.3)
# the diagonal of the 0.3 fit's upper ring, in its (s, h): from its crease side to its elbow point
r=np.load('mitre_0.30.npz'); A=list(range(93,101)); B=list(range(452,460))
s=(r['V'][A]-j0.J)@j0.n_cut; h=-(r['V'][A]-j0.J)@j0.inner
ds=s[h.argmax()]-s[h.argmin()]; dh=h.max()-h.min(); n=np.hypot(ds,dh)
shift=0.3-lam*dh/n; slide=lam*ds/n     # towards the back (less shift) and down the forearm
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3,shift=shift,slide=slide)
ANG={30:0.2,45:0.25,60:0.2,90:0.25,120:0.1}
F=Fit(j,[A,B],A+B,ANG); F.columns=[A,B]; F.min_gap=0.08
hh=F.h0; r_out=hh[A+B].max(); r_in=-hh[A+B].min(); sA=F.s0[A].mean(); sB=F.s0[B].mean()
print('lam %.2f: shift %.3f slide %.3f, pivot to back %.2f, to crease %.2f'%(lam,shift,slide,r_out,r_in),flush=True)
def report(lab,V,W):
    out=[]
    for deg in (30,45,60,90,120):
        m,b=j.score(V,W,deg,F.samples)
        out.append('%d: err %.3f bur %.0f%% bump %.2f'%(deg,m-j.bury_weight*b,100*b,j.bump(V,W,deg,F.samples)))
    print('%-6s'%lab,' | '.join(out),flush=True)
# the 0.30 fit as it is, judged about this pivot (its rings were placed for the old one)
report('m030',r['V'],r['W'])
k=(r_out+r_in-0.05)/(r_out+r_in); cA=-sA-r_in+k*r_in
tB=(r_out-r_in+0.05)/(r_out+r_in); cB=r_in-sB+tB*r_in
p,w,c=F.run([[cA,k],[cB,tB]],[0.0]*8+[1.0]*8,[(-1,1),(-0.5,1.5)],[(-1.5,1.5),(-1.5,1.5)],iters=10)
V=F.place(p); W=F.weights(w); report('FIT',V,W)
print('rings',np.round(p,3).tolist()); print('weights',dict(zip(A+B,np.round(w,2))))
np.savez('slide_%.2f.npz'%lam,V=V,W=W,params=np.array(p),w=np.array(w),shift=shift,slide=slide,J=j.J)
