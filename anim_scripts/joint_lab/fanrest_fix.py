"""Maru's bent-rest fan (2026-11-30 sketch): rings A and B sharing one crease vertex pair (B's crease welded onto A's),
the arm modelled bent at REST degrees (bent cleanly: A on the upper arm, B on the forearm, the crease half and half,
so the crease lies on the bend's diagonal), skinned from there with fitted weights. Fits the crease's place along
the arm (sC), A's and B's backs (sA, sB), and the three weights, scored as prebent.py (0..145 from the true
straight arm)."""
import sys
from jointlab import *
from mitre import MitreJoint
from fitjoint import ray_hit
REST=float(sys.argv[1]); FIX_C=float(sys.argv[2]) if len(sys.argv)>2 else None
d=dict(np.load('v22new.npz')); V0=d['V']; W0=d['W']
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
A=list(range(294,302)); B=list(range(442,450)); CREASE=[294,301]; AM=[295,296,297,298,299,300]; BM=[443,444,445,446,447,448]
M=V0*[-1,1,1]; twin=lambda i:int(np.argmin(np.linalg.norm(V0-M[i],axis=1)))
weld={442:294,449:301, twin(442):twin(294), twin(449):twin(301)}
T=np.array([[weld.get(int(i),int(i)) for i in t] for t in d['T']])
T=T[(T[:,0]!=T[:,1])&(T[:,1]!=T[:,2])&(T[:,0]!=T[:,2])]
s0=(V0-j.J)@j.n_cut; h0=-(V0-j.J)@j.inner
hc=h0[CREASE].mean(); hb=max(h0[A].max(),h0[B].max())
Ts=d['T'][j.in_limb(V0[d['T']].mean(1))]
def place(i,s_t):
    axis=j.dl if s_t>=0 else j.du; base=j.J+s_t*axis
    rad=(V0[i]-j.J)-((V0[i]-j.J)@j.n_cut)*j.n_cut; rad-=(rad@axis)*axis; rad/=np.linalg.norm(rad)
    p=ray_hit(base[None],rad[None],V0,Ts)[0]; return V0[i] if np.isnan(p[0]) else p
def share(W,ids,w):
    for i in ids:
        tot=W[i].sum(); c=W[i,j.chain].sum(); u=tot-c
        if c>0: W[i,j.chain]*=w*tot/c
        else: W[i,j.li]=w*tot
        ot=[k for k in range(W.shape[1]) if k not in j.chain]
        if u>0: W[i,ot]*=(1-w)*tot/u
        else: W[i,j.ui]=(1-w)*tot
    return W
def build(x):
    sC,sA,sB,wA,wB,wC=x
    V=V0.copy()
    f=lambda i: np.clip((h0[i]-hc)/(hb-hc),0,1)
    for i in CREASE: V[i]=place(i,sC)
    for i in AM: V[i]=place(i,sC+(sA-sC)*f(i))
    for i,a in zip(BM,AM): V[i]=place(i,sC+(sB-sC)*f(a))
    # the modelled bend: rigid pieces, the crease half and half
    Wb=share(share(share(W0.copy(),A,0.0),BM,1.0),CREASE,0.5)
    Vb=j.pose(V,Wb,REST)
    W=share(share(share(W0.copy(),AM,wA),BM,wB),CREASE,wC)
    return V,Vb,W
near=np.linalg.norm(V0[T].mean(1)-j.J,axis=1)<j.zone+1.5; Tn=T[near]; ti,bary=tri_samples(V0,Tn,100.0)
ANG={0:0.15,30:0.15,60:0.25,90:0.25,120:0.15,145:0.05}
def normals(P):
    n=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); return n/(np.linalg.norm(n,axis=1)[:,None]+1e-12)
def evaluate(x,detail=False):
    V,Vb,W=build(x)
    s=(V-j.J)@j.n_cut
    pen=5*np.clip(0.06-(s[BM]-s[AM]),0,None).sum()     # B's back below A's
    tot=pen; out=[]
    Nb=normals(Vb); zf=np.linalg.norm(V0[T].mean(1)-j.J,axis=1)<2.4
    for deg,fr in ANG.items():
        P=j.pose(Vb,W,deg-REST); I=j.ideal(deg)
        S=np.einsum('ij,ijk->ik',bary,P[Tn[ti]]); Tp=P[Tn[ti]]; Nn=np.cross(Tp[:,1]-Tp[:,0],Tp[:,2]-Tp[:,0]); Nn/=np.linalg.norm(Nn,axis=1)[:,None]+1e-12
        k=(np.linalg.norm(S-j.J,axis=1)<j.zone)&j.in_limb(S); S=S[k]; Nn=Nn[k]
        e=0.5*(nearest(S,I).mean()+nearest(I,S).mean()); b=(winding(P,T,S+0.01*Nn)>0.75).mean()
        wl=j.wl(W)[T].mean(1); Np=normals(P)
        ex=np.array([rotmat(j.axis,(deg-REST)*w)@n for w,n in zip(wl[zf],Nb[zf])])
        fl=((ex*Np[zf]).sum(1)<0).mean()
        tot+=fr*(e+b+2*fl)
        if detail: out.append('%d: err %.3f bur %.0f%% flip %.0f%%'%(deg,e,100*b,100*fl))
    return (tot,out) if detail else tot
# start: crease a little further down than A's (-0.8), A's back where it is, B's at 0.55; weights as a fan
x=[FIX_C if FIX_C is not None else -0.55,0.40,0.60,0.3,0.85,0.5]
c,out=evaluate(x,True); print('REST %g seed cost %.4f |'%(REST,c),' | '.join(out),flush=True)
step=[0.1,0.1,0.1,0.1,0.1,0.1]; best=c
for it in range(10):
    imp=0
    for k in range(1 if FIX_C is not None else 0, len(x)):
        for sg in (1,-1):
            tr=list(x); tr[k]+=sg*step[k]
            if k>=3: tr[k]=float(np.clip(tr[k],0,1))
            cc=evaluate(tr)
            if cc<best-1e-6: best,x=cc,tr; imp+=1; break
        else: step[k]*=0.6
    print('  iter %d %.4f %d'%(it,best,imp),flush=True)
    if not imp and max(step)<0.01: break
c,out=evaluate(x,True); print('FIT REST %g cost %.4f |'%(REST,c),' | '.join(out))
print('crease s %.2f, A back %.2f, B back %.2f; weights A %.2f B %.2f crease %.2f'%tuple(x))
V,Vb,W=build(x); np.savez('fanrest_%g%s.npz'%(REST,'' if FIX_C is None else '_c%g'%FIX_C),V=V,Vb=Vb,W=W,T=T,x=np.array(x),weld=np.array(list(weld.items())))
