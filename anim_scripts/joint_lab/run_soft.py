"""Refits the slide 0.45 elbow for hard bends with a fold penalty: the mean, over the zone's edges, of how much
sharper each edge's fold is posed than at rest (squared, radians), so a fold spread over more edges costs less."""
import sys
from fitjoint import *
from mitre import MitreJoint
lam=float(sys.argv[1]); mid=len(sys.argv)>2
d=dict(np.load('v2.npz')); A=list(range(93,101)); B=list(range(452,460))
if mid:
    from ringcut import cut_ring
    d,C,newv=cut_ring(d,A,B,0.5)
    print('cut a ring of',len(C),'between A and B; volume',volume(d['V'],d['T']),flush=True)
f=np.load('slide_0.45.npz')
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3,shift=float(f['shift']),slide=float(f['slide']))
ANG={45:0.15,90:0.25,120:0.3,145:0.3}
T=d['T']
edges={}
for fi,t in enumerate(T):
    for k in range(3):
        e=tuple(sorted((t[k],t[(k+1)%3]))); edges.setdefault(e,[]).append(fi)
E=[(e,fs) for e,fs in edges.items() if len(fs)==2 and np.linalg.norm(d['V'][list(e)].mean(0)-j.J)<2.6 and j.in_limb(d['V'][list(e)].mean(0)[None])[0]]
F1=np.array([fs[0] for e,fs in E]); F2=np.array([fs[1] for e,fs in E])
def normals(P):
    N=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); return N/(np.linalg.norm(N,axis=1)[:,None]+1e-12)
ZF=np.where(np.array([np.linalg.norm(d['V'][t].mean(0)-j.J)<2.6 for t in T]) & j.in_limb(d['V'][T].mean(1)))[0]
def flipped(V,W,P,deg):
    """Area share of the zone's faces turned inside out posed: the posed normal against the rest normal turned by
    the face's own share of the bend (its corners' mean lower-bone weight)."""
    N0=normals(V)[ZF]; N1=normals(P)[ZF]; wl=j.wl(W)[T[ZF]].mean(1)
    exp=np.array([rotmat(j.axis,deg*w)@n for w,n in zip(wl,N0)])
    A=np.linalg.norm(np.cross(P[T[ZF,1]]-P[T[ZF,0]],P[T[ZF,2]]-P[T[ZF,0]]),axis=1)
    return float((A*((exp*N1).sum(1)<0)).sum()/A.sum())
FLIP=float(sys.argv[3]) if len(sys.argv)>3 else 2.0
def fold(P):
    N=normals(P); return np.arccos(np.clip((N[F1]*N[F2]).sum(1),-1,1))
class SoftFit(Fit):
    def cost(self,params,wl,detail=False):
        base=super().cost(params,wl,detail)
        V=self.place(params); W=self.weights(wl); r0=fold(V); pen=0
        for deg,fr in self.angles.items():
            P=self.j.pose(V,W,deg)
            pen+=fr*np.mean(np.clip(fold(P)-r0,0,None)**2)
            pen+=fr*FLIP/max(lam,1e-9)*flipped(V,W,P,deg)
        if detail: return base[0]+lam*pen,base[1],pen
        return base+lam*pen
if mid:
    F=SoftFit(j,[A,C,B],A+C+B,ANG); F.columns=[A,C,B]; F.min_gap=0.06
else:
    F=SoftFit(j,[A,B],A+B,ANG); F.columns=[A,B]; F.min_gap=0.08
def report(lab,p,w):
    V=F.place(p); W=F.weights(w); r0=fold(V); out=[]
    for deg in (45,90,120,145,155):
        m,b=j.score(V,W,deg,F.samples); fo=np.clip(fold(j.pose(V,W,deg))-r0,0,None)
        P=j.pose(V,W,deg)
        out.append('%d: err %.3f bur %.0f%% flip %.0f%% fold max %.0f, msq %.3f bump %.2f'%(deg,m-j.bury_weight*b,100*b,100*flipped(V,W,P,deg),np.degrees(fo.max()),np.mean(fo**2),j.bump(V,W,deg,F.samples)))
    print('%-5s'%lab,' | '.join(out),flush=True)
p0=[list(x) for x in f['params']]; w0=list(f['w'])
if mid:
    # the middle ring starts halfway between A and B as they were fitted, weighted halfway
    p0=[p0[0],[(p0[0][0]+p0[1][0])/2,(p0[0][1]+p0[1][1])/2],p0[1]]; w0=w0[:8]+[0.5]*8+w0[8:]
report('start',p0,w0)
bc=[(-1,1),(-0.75,1.5),(-0.5,1.5)] if mid else [(-1,1),(-0.5,1.5)]
p,w,c=F.run(p0,w0,bc,[(-1.5,1.5)]*len(bc),iters=10)
report('FIT',p,w)
print('rings',np.round(p,3).tolist()); print('weights',dict(zip(A+(C if mid else [])+B,np.round(w,2))))
np.savez('soft2_%.2f%s.npz'%(lam,'_mid' if mid else ''),T=d['T'],newv=(newv if mid else np.zeros((0,3),int)),V=F.place(p),W=F.weights(w),params=np.array(p),w=np.array(w),shift=f['shift'],slide=f['slide'],J=j.J)
