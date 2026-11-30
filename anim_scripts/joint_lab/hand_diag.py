"""Ring A on the 90-degree mitre (s = h); ring B by hand: crease side at the forearm's own mitre (s = -h there),
its back just below A's, all forearm. Variants: B's back at backs (cells), crease reach scale."""
import sys
from fitjoint import *
from mitre import MitreJoint
d=dict(np.load('v22.npz')); A=list(range(294,302)); B=list(range(442,450))
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
F=Fit(j,[A],[],{90:1})
def put(V,ring,target):   # target s for each vertex
    for i in ring:
        F.rings=[np.array([i])]; V[i]=F.place([[target(F.h0[i])-F.s0[i],0]])[i]
    return V
res={}
for back,crease in ((0.55,0.9),(0.55,1.2),(0.7,1.2)):
    V=put(j.V.copy(),A,lambda h:h)
    hmax=F.h0[B].max(); hmin=F.h0[B].min()
    # straight line from (h=hmax, s=back) to (h=hmin, s=crease)
    V=put(V,B,lambda h:back+(crease-back)*(hmax-h)/(hmax-hmin))
    W=d['W'].copy(); ch=j.chain
    for i in B:
        tot=W[i].sum(); W[i]=0; W[i,j.li]=tot
    N=[302,303,304,305,306,307,308,310]
    s=(V-j.J)@j.n_cut
    print('back %.2f crease %.2f: min gaps A-B %.2f, B-N %.2f'%(back,crease,(s[B]-s[A]).min(),(s[N]-s[B]).min()))
    G=Fit(j,[A],[],{90:1})
    out=[]
    for deg in (45,90,120,145):
        m,b=j.score(V,W,deg,G.samples); out.append('%d: err %.3f bur %.0f%% bump %.2f'%(deg,m-j.bury_weight*b,100*b,j.bump(V,W,deg,G.samples)))
    print('   ',' | '.join(out),flush=True)
    np.savez('hand_%.2f_%.2f.npz'%(back,crease),V=V,W=W)
