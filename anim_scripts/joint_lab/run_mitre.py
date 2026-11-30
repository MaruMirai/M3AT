import sys
from fitjoint import *
from mitre import MitreJoint
shift=float(sys.argv[1])
d=np.load('v2.npz')
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3,shift=shift)
A=list(range(93,101)); B=list(range(452,460))
F=Fit(j,[A,B],A+B,{45:0.3,90:0.45,120:0.25})
F.columns=[A,B]; F.min_gap=0.08
h=F.h0
r_out=h[A+B].max(); r_in=-h[A+B].min(); sA=F.s0[A].mean(); sB=F.s0[B].mean()
print('shift %.2f: pivot to back %.2f, to crease %.2f'%(shift,r_out,r_in),flush=True)
def report(lab,p,w):
    V=F.place(p); W=F.weights(w); out=[]
    for deg in (45,90,120):
        m,b=j.score(V,W,deg,F.samples); P=j.pose(V,W,deg)
        out.append('%d: err %.3f buried %.0f%% vol %+.2f%%'%(deg,m-j.bury_weight*b,100*b,100*(volume(P,j.T)/volume(V,j.T)-1)))
    print('%-9s'%lab,' | '.join(out),'| rest %.3f'%j.score(V,W,0,F.samples)[0],flush=True)
w_now=[j.wl(j.W0)[i] for i in A+B]
report('now',[[0,0],[0,0]],w_now)
rf=np.load('elbow_full.npz'); report('rigidfit',[list(x) for x in rf['params']],list(rf['w']))
k=(r_out+r_in-0.05)/(r_out+r_in); cA=-sA-r_in+k*r_in
tB=(r_out-r_in+0.05)/(r_out+r_in); cB=r_in-sB+tB*r_in
p0=[[cA,k],[cB,tB]]; w0=[0.0]*8+[1.0]*8
report('seed',p0,w0)
p,w,c=F.run(p0,w0,[(-1,1),(-0.5,1.5)],[(-1.5,1.5),(-1.5,1.5)],iters=10)
report('FIT',p,w)
print('rings',np.round(p,3).tolist()); print('weights',dict(zip(A+B,np.round(w,2))))
np.savez('mitre_%.2f.npz'%shift,V=F.place(p),W=F.weights(w),params=np.array(p),w=np.array(w),shift=shift,J=j.J)
