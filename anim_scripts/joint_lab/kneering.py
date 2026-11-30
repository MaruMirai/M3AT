"""Cuts a ring into the left knee's band between the joint ring (382-390) and mid-shin (391-399) at fraction F,
then fits the three rings' slide/tilt and the four rings' weights."""
import sys
from fitjoint import *
F_CUT=float(sys.argv[1]); seed=sys.argv[2]
d=dict(np.load('v2.npz'))
V=d['V']; W=d['W']
polys=[]; k=0
for n in d['P']: polys.append(list(d['Pv'][k:k+n])); k+=n
KR=set(range(382,391)); MS=set(range(391,400))
newv={}; NV=[]; NW=[]
def cut(a,b):
    key=(a,b)
    if key not in newv:
        newv[key]=len(V)+len(NV); NV.append(V[a]+F_CUT*(V[b]-V[a])); NW.append(W[a]+F_CUT*(W[b]-W[a]))
    return newv[key]
KRl_=list(range(382,391)); MSl_=list(range(391,400))
out=[p for p in polys if not (set(p)<=KR|MS and set(p)&KR and set(p)&MS)]
for k in range(9):
    k0,k1=KRl_[k],KRl_[(k+1)%9]; m0,m1=MSl_[k],MSl_[(k+1)%9]
    c0=cut(k0,m0); c1=cut(k1,m1)
    out+=[[c1,k1,k0,c0],[m1,c1,c0,m0]]
V2=np.vstack([V,NV]); W2=np.vstack([W,NW])
T2=np.array([(p[0],p[i],p[i+1]) for p in out for i in range(1,len(p)-1)])
d2=dict(d); d2.update(V=V2,W=W2,T=T2)
K=Joint(d2,'thigh.L','shin.L','foot.L',(1,0,0),(0,1,0),zone=2.6,capsule=2.0); K.ideal_density=100.0
# the cut must leave the body closed: same volume as before
print('new verts',len(NV),'vol',volume(V,d['T']),volume(V2,T2),flush=True)
LT=list(range(373,382)); KRl=list(range(382,391)); NR=sorted(newv.values()); MSl=list(range(391,400))
Fz=Fit(K,[LT,KRl,NR],LT+KRl+NR+MSl,{40:0.3,90:0.4,135:0.3},density=40.0)
h=Fz.h0
if seed=='theory':
    p0=[[0.65,0.4],[0.7,0.2],[0.0,-0.3]]
    w0=[0.0]*9+[0.5 if h[i]>0 else 0.2 for i in KRl]+[1.0]*len(NR)+[1.0]*9
else:
    p0=[[0,0],[0,0],[0,0]]; w0=[K.wl(K.W0)[i] for i in LT+KRl+NR+MSl]
c,det=Fz.cost(p0,w0,True); print('seed',seed,round(c,4),{k:round(float(v[0] if isinstance(v,tuple) else v),3) for k,v in det.items()},flush=True)
p,w,c=Fz.run(p0,w0,[(-1.5,1.5),(-0.8,2.0),(-1.0,1.5)],[(-1,1)]*3)
c,det=Fz.cost(p,w,True); print('RESULT',seed,F_CUT,round(c,4),{k:round(float(v[0] if isinstance(v,tuple) else v),3) for k,v in det.items()})
print('rings',p); print('weights',dict(zip(LT+KRl+NR+MSl,np.round(w,2))))
np.savez('kneering_%s.npz'%seed,V=Fz.place(p),W=Fz.weights(w),T=T2,params=np.array(p),w=np.array(w),NR=np.array(NR),newv=np.array([(a,b,i) for (a,b),i in newv.items()]))
