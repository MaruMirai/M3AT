import numpy as np
S='/tmp/claude-1000/-home-t-Programs-rimworld-M3AT/d67cb6a9-1f86-4650-ab39-1761c49ee9a4/scratchpad/knee'
w=np.load(S+'/w.npz'); W0=w['W']; V0=w['V']; T=w['T']; bones=list(w['bones'])
D=np.load(S+'/k_now.npz'); K=D['K']; angs=D['angs']; mw=D['mw']
assert list(D['bones'])==bones
Vw=V0@mw[:3,:3].T+mw[:3,3]
def skin(W,V=None):
    V=Vw if V is None else V@mw[:3,:3].T+mw[:3,3]
    Wn=W/np.maximum(W.sum(1,keepdims=True),1e-9); Vh=np.c_[V,np.ones(len(V))]
    return np.einsum('vb,abij,vj->avi',Wn,K,Vh)
B=lambda n: bones.index(n)
hn=list(w['hn']); H=dict(zip(hn,w['hv'])); TL=dict(zip(hn,w['tv']))
piv=H['shin.L']@mw[:3,:3].T+mw[:3,3]
u=TL['thigh.L']-H['thigh.L']; u/=np.linalg.norm(u)
# hinge: the axis the shin turns about, read off K (shin's turn at 90)
R=K[list(angs).index(90),B('shin.L'),:,:3]; ev,evec=np.linalg.eig(R); h=np.real(evec[:,np.argmin(abs(ev-1))]); h-= (h@u)*u; h/=np.linalg.norm(h)
f=np.cross(h,u); f= f if f[1]<0 else -f      # front (-y)
e1,e2=f,u   # 2D: x front, y down; psi from front toward down
# check the shin goes back: its direction at 90 should have -front
sd=R@u
if sd@f>0: pass
LEG=np.where((V0[:,0]>0.25)&(V0[:,2]>1.0)&(V0[:,2]<10.0))[0]; LS=set(LEG.tolist())
TRI=np.array([t for t in T if all(x in LS for x in t)])
def rays(X2, psis):
    """outermost hit of each ray from the pivot (2D, pivot at 0) on the projected triangles' edges"""
    E=np.concatenate([X2[TRI[:,[0,1]]],X2[TRI[:,[1,2]]],X2[TRI[:,[2,0]]]])  # [e,2,2]
    P,Q=E[:,0],E[:,1]; d=np.stack([np.cos(psis),np.sin(psis)],1)  # [r,2]
    s=Q-P
    den=d[:,None,0]*s[None,:,1]-d[:,None,1]*s[None,:,0]
    t=(P[None,:,0]*s[None,:,1]-P[None,:,1]*s[None,:,0])/np.where(abs(den)<1e-12,1e-12,den)
    v=(P[None,:,0]*d[:,None,1]-P[None,:,1]*d[:,None,0])/np.where(abs(den)<1e-12,1e-12,den)
    ok=(abs(den)>1e-12)&(t>0)&(v>=0)&(v<=1)
    return np.where(ok,t,0).max(1)
def to2(X): Y=X-piv; return np.stack([Y@e1,Y@e2],-1)
PS=np.radians(np.arange(-40,200,2.0))
X0=to2(skin(W0)[0]); rho0=rays(X0,PS)
def ideal(b):
    out=np.empty_like(PS)
    for i,p in enumerate(PS):
        if p<=0: out[i]=rho0[i]
        elif p>=b: out[i]=np.interp(p-b,PS,rho0)
        else: out[i]=np.interp(0,PS,rho0)
    return out
def profile(W, ang, V=None):
    a=list(angs).index(ang); X=to2(skin(W,V)[a]); r=rays(X,PS); b=np.radians(ang)
    m=(PS>=-np.radians(30))&(PS<=b+np.radians(30)); return PS[m],r[m],ideal(b)[m]
