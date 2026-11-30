"""Fits ring places and weights on v2body2's elbow under a skinning method (lbs, dq, cor), for the fan (B's crease
welded onto A's: one shared crease) or two full rings (each its own crease, free to close together).
  python3 fit_skin.py <fan|two> <lbs|dq|cor>"""
import sys
from jointlab import *
from mitre import MitreJoint
from fitjoint import ray_hit
from skinmodes import pose_dq, pose_cor, cor_centres
LAYOUT, MODE = sys.argv[1], sys.argv[2]
d=dict(np.load('v22new.npz'))
SUP=None
if LAYOUT.startswith('fansup'):
    from support import supported
    SUP=float(LAYOUT[6:] or 1.0); d,_,_=supported(SUP,SUP); LAYOUT='fan'
V0=d['V']; W0=d['W']
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
A=list(range(294,302)); B=list(range(442,450)); AC=[294,301]; BC=[442,449]
AM=[295,296,297,298,299,300]; BM=[443,444,445,446,447,448]
M=V0*[-1,1,1]; twin=lambda i:int(np.argmin(np.linalg.norm(V0-M[i],axis=1)))
T=d['T'].copy()
if LAYOUT=='fan':
    weld={442:294,449:301, twin(442):twin(294), twin(449):twin(301)}
    T=np.array([[weld.get(int(i),int(i)) for i in t] for t in T]); T=T[(T[:,0]!=T[:,1])&(T[:,1]!=T[:,2])&(T[:,0]!=T[:,2])]
s0=(V0-j.J)@j.n_cut; h0=-(V0-j.J)@j.inner
hc=h0[AC].mean(); hb=max(h0[A].max(),h0[B].max())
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
f=lambda i: np.clip((h0[i]-hc)/(hb-hc),0,1)
def build(x):
    V=V0.copy()
    if LAYOUT=='fan':
        sC,sA,sB,wA,wB,wC=x
        for i in AC: V[i]=place(i,sC)
        for i in AM: V[i]=place(i,sC+(sA-sC)*f(i))
        for i,a in zip(BM,AM): V[i]=place(i,sC+(sB-sC)*f(a))
        W=share(share(share(W0.copy(),AM,wA),BM,wB),AC,wC)
    elif LAYOUT=='par':
        # two full rings, parallel (one tilt), g apart everywhere: A's line s = c + tilt*f(h), B's g further down
        c,tilt,g,wA,wB,wAc,wBc=x
        g=float(np.clip(g,0.25,0.6))
        for i in A: V[i]=place(i,c+tilt*f(i))
        for i,a in zip(B,A): V[i]=place(i,c+g+tilt*f(a))
        W=share(share(share(share(W0.copy(),AM,wA),BM,wB),AC,wAc),BC,wBc)
    else:
        sAc,sAb,sBc,sBb,wA,wB,wAc,wBc=x
        for i in A: V[i]=place(i,sAc+(sAb-sAc)*f(i))
        for i,a in zip(B,A): V[i]=place(i,sBc+(sBb-sBc)*f(a))
        W=share(share(share(share(W0.copy(),AM,wA),BM,wB),AC,wAc),BC,wBc)
    return V,W
near=np.linalg.norm(V0[T].mean(1)-j.J,axis=1)<j.zone+1.5; Tn=T[near]; ti,bary=tri_samples(V0,Tn,100.0)
ANG={0:0.15,30:0.15,60:0.25,90:0.25,120:0.15,145:0.05}
def normals(P):
    n=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); return n/(np.linalg.norm(n,axis=1)[:,None]+1e-12)
zf=np.linalg.norm(V0[T].mean(1)-j.J,axis=1)<2.4
def poser(V,W):
    if MODE=='lbs': return lambda g: j.pose(V,W,g)
    if MODE=='dq': return lambda g: pose_dq(j,V,W,g)
    C=cor_centres(V,T,W); return lambda g: pose_cor(j,V,W,g,C)
def evaluate(x,detail=False):
    V,W=build(x); s=(V-j.J)@j.n_cut
    pen=5*np.clip(0.06-(s[BM]-s[AM]),0,None).sum()
    if LAYOUT in ('two','par'): pen+=5*np.clip(0.06-(s[BC]-s[AC]),0,None).sum()
    pose=poser(V,W); N0=normals(V); tot=pen; out=[]
    for deg,fr in ANG.items():
        P=pose(deg); I=j.ideal(deg)
        S=np.einsum('ij,ijk->ik',bary,P[Tn[ti]]); Tp=P[Tn[ti]]; Nn=np.cross(Tp[:,1]-Tp[:,0],Tp[:,2]-Tp[:,0]); Nn/=np.linalg.norm(Nn,axis=1)[:,None]+1e-12
        k=(np.linalg.norm(S-j.J,axis=1)<j.zone)&j.in_limb(S); S=S[k]; Nn=Nn[k]
        e=0.5*(nearest(S,I).mean()+nearest(I,S).mean()); b=(winding(P,T,S+0.01*Nn)>0.75).mean()
        wl=j.wl(W)[T].mean(1); Np=normals(P)
        ex=np.array([rotmat(j.axis,deg*w)@n for w,n in zip(wl[zf],N0[zf])])
        fl=((ex*Np[zf]).sum(1)<0).mean()
        tot+=fr*(e+b+2*fl)
        if detail: out.append('%d: err %.3f bur %.0f%% flip %.0f%% vol %+.2f%%'%(deg,e,100*b,100*fl,100*(volume(P,T)/volume(V0,T)-1)))
    return (tot,out) if detail else tot
x={'fan':[-0.25,-0.26,0.44,0.43,0.42,0.38],'two':[-0.82,0.40,0.80,0.55,0.0,1.0,0.0,1.0],
   'par':[-0.2,0.2,0.4,0.3,0.7,0.3,0.7]}[LAYOUT]   # fan2; v2body2's rings; a loop-body-like pair across the pivot
x=[float(v) for v in x]
nw=3 if LAYOUT=='fan' else 4
if LAYOUT=='par': x=[float(v) for v in x]
c,out=evaluate(x,True); print('%s %s start %.4f |'%(LAYOUT,MODE,c),' | '.join(out),flush=True)
step=[0.1]*len(x); best=c
for it in range(10):
    imp=0
    for k in range(len(x)):
        for sg in (1,-1):
            tr=list(x); tr[k]+=sg*step[k]
            if k>=len(x)-nw: tr[k]=float(np.clip(tr[k],0,1))
            cc=evaluate(tr)
            if cc<best-1e-6: best,x=cc,tr; imp+=1; break
        else: step[k]*=0.6
    print('  iter %d %.4f %d'%(it,best,imp),flush=True)
    if not imp and max(step)<0.01: break
c,out=evaluate(x,True); print('FIT %s %s %.4f |'%(LAYOUT,MODE,c),' | '.join(out))
print('x',np.round(x,2).tolist())
V,W=build(x); np.savez('skinfit_%s_%s.npz'%(LAYOUT if SUP is None else 'fansup%g'%SUP,MODE),V=V,W=W,T=T,x=np.array(x))
# widths beside the joint (each side's own faces), against rest
th=open('thick.py').read(); exec(th[th.index('def section_width'):th.index('fd=np.load')])
pose=poser(V,W)
def widths(deg):
    near=T[np.linalg.norm(V[T].mean(1)-j.J,axis=1)<3.0]; sr=(V[near].mean(1)-j.J)@j.n_cut
    upT=near[sr<-0.2]; loT=near[sr>0.2]; P=pose(deg); R=rotmat(j.axis,deg)
    return np.array([section_width(P,upT,j.J-1.0*j.du,j.du,j.inner,j.axis), section_width(P,loT,j.J+1.2*(R@j.dl),R@j.dl,R@j.inner,j.axis)])
w0=widths(0)
print('WIDTHS',' | '.join('%d: up %.0f%% fore %.0f%%'%(g,*(100*widths(g)/w0)) for g in (90,120,145)))
