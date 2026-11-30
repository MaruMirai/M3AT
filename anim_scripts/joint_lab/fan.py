"""Fanned elbow on v2body2 (straight rest, or REST degrees bent): rings A, M (cut halfway) and B, spread round the
back, pinched together on the crease side; one weight per ring (no per-vertex smear). Fits each ring's slide, tilt
and weight against the mitre ideal plus buried surface, over the clips' angles."""
import sys
from jointlab import *
from mitre import MitreJoint
from ringcut import cut_ring
from fitjoint import Fit
REST=float(sys.argv[1]) if len(sys.argv)>1 else 0.0
d0=dict(np.load('v22new.npz')); A=list(range(294,302)); B=list(range(442,450))
d,M,newv=cut_ring(d0,A,B,0.5)
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
j0=MitreJoint(d0,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
T=d['T']; ANG={0:0.15,30:0.15,60:0.25,90:0.25,120:0.15,145:0.05}
F=Fit(j,[A,M,B],[],{90:1})
N=[302,303,304,305,306,307,308,310]; U=[429,430,431,432,433,434,435,436]   # the next rings out
near=np.linalg.norm(d['V'][T].mean(1)-j.J,axis=1)<j.zone+1.5; Tn=T[near]; ti,bary=tri_samples(d['V'],Tn,150.0)
def normals(P):
    n=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); return n/(np.linalg.norm(n,axis=1)[:,None]+1e-12)
def build(x):
    cA,tA,cM,tM,cB,tB,wA,wM,wB=x
    V=F.place([[cA,tA],[cM,tM],[cB,tB]])
    W=d['W'].copy()
    for ring,w in ((A,wA),(M,wM),(B,wB)):
        for i in ring:
            tot=W[i].sum(); W[i]=0; W[i,j.ui]=(1-w)*tot; W[i,j.li]=w*tot
    return V,W
def evaluate(x,detail=False):
    V,W=build(x)
    s=(V-j.J)@j.n_cut; pen=0
    for a,b in ((U,A),(A,M),(M,B),(B,N)):
        pen+=5*np.clip(0.04-(s[b]-s[a]),0,None).sum()     # in order down every column (pinching allowed to 0.04)
    Vr=j.pose(V,W,REST) if REST else V      # the rest mesh (modelled bent when REST)
    N0=normals(V)
    tot=pen; out=[]
    for deg,fr in ANG.items():
        P=j.pose(Vr,W,deg-REST) if REST else j.pose(V,W,deg)
        I=j.ideal(deg)
        S=np.einsum('ij,ijk->ik',bary,P[Tn[ti]]); Tp=P[Tn[ti]]; Nn=np.cross(Tp[:,1]-Tp[:,0],Tp[:,2]-Tp[:,0]); Nn/=np.linalg.norm(Nn,axis=1)[:,None]+1e-12
        k=(np.linalg.norm(S-j.J,axis=1)<j.zone)&j.in_limb(S); S=S[k]; Nn=Nn[k]
        e=0.5*(nearest(S,I).mean()+nearest(I,S).mean()); b=(winding(P,T,S+0.01*Nn)>0.75).mean()
        # faces turned over: posed normal against the rest normal turned by the face's own share of the bend
        wl=j.wl(W)[T].mean(1); Np=normals(P)
        zf=np.linalg.norm(V[T].mean(1)-j.J,axis=1)<2.4
        ex=np.array([rotmat(j.axis,deg*w)@n for w,n in zip(wl[zf],N0[zf])])
        fl=((ex*Np[zf]).sum(1)<0).mean()
        tot+=fr*(e+b+2*fl)
        if detail: out.append('%d: err %.3f bur %.0f%% flip %.0f%% vol %+.2f%%'%(deg,e,100*b,100*fl,100*(volume(P,T)/volume(d['V'],T)-1)))
    return (tot,out) if detail else tot
# seed: a fan. back (h max) spread -0.45 / 0 / +0.45, crease (h min) pinched -0.04 / 0 / +0.04; weights 0 / 0.5 / 1
h=F.h0; s0=F.s0
def line(ring,s_back,s_crease):
    hb=h[ring].max(); hc=h[ring].min(); t=(s_back-s_crease)/(hb-hc); c=s_crease-t*hc-np.mean(s0[ring]); return c,t
x=[*line(A,-0.45,-0.04),*line(M,0.0,0.0),*line(B,0.45,0.04),0.0,0.5,1.0]
c,out=evaluate(x,True); print('fan seed cost %.4f'%c,' | '.join(out),flush=True)
step=[0.1]*6+[0.1]*3
best=c
for it in range(12):
    imp=0
    for k in range(len(x)):
        for sg in (1,-1):
            tr=list(x); tr[k]+=sg*step[k]
            if k>=6: tr[k]=float(np.clip(tr[k],0,1))
            cc=evaluate(tr)
            if cc<best-1e-6: best,x=cc,tr; imp+=1; break
        else: step[k]*=0.6
    print('  iter %d cost %.4f improved %d'%(it,best,imp),flush=True)
    if not imp and max(step)<0.01: break
c,out=evaluate(x,True); print('FIT cost %.4f'%c,' | '.join(out))
V,W=build(x); s=(V-j.J)@j.n_cut; hh=-(V-j.J)@j.inner
for nm,r in (('A',A),('M',M),('B',B)): print('  ring',nm,'back s %+.2f, crease s %+.2f'%(s[r][np.argmax(hh[r])],s[r][np.argmin(hh[r])]))
print('weights A %.2f M %.2f B %.2f'%tuple(x[6:]))
np.savez('fan_%g.npz'%REST,V=V,W=W,T=T,newv=newv,x=np.array(x))
# the reference on the same angles: v2body2 now
