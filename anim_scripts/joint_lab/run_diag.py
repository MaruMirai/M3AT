"""v2body2: ring A put on the 90-degree mitre through the pivot (s = h tan(b/2), b = 90: Maru's green line), its
weights kept; ring B (place, tilt, weights) refitted round it."""
import sys
from fitjoint import *
from mitre import MitreJoint
BEND=float(sys.argv[1]) if len(sys.argv)>1 else 90.0
lam=float(sys.argv[2]) if len(sys.argv)>2 else 0.05
d=dict(np.load('v22.npz')); A=list(range(294,302)); B=list(range(442,450))
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
F0=Fit(j,[A],[],{90:1})
t=np.tan(np.radians(BEND)/2)
# per vertex: c = -s0 so it lands at s = t*h
VA=j.V.copy()
for i in A:
    F0.rings=[np.array([i])]
    VA[i]=F0.place([[-F0.s0[i], t]])[i]
sA=(VA[A]-j.J)@j.n_cut; hA=-(VA[A]-j.J)@j.inner
print('ring A now: ', ' '.join('%+.2f/%+.2f'%(a,b) for a,b in zip(sA,hA)))
d2=dict(d); d2['V']=VA
j2=MitreJoint(d2,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
T=d['T']
edges={}
for fi,tt in enumerate(T):
    for k in range(3):
        e=tuple(sorted((tt[k],tt[(k+1)%3]))); edges.setdefault(e,[]).append(fi)
E=[(e,fs) for e,fs in edges.items() if len(fs)==2 and np.linalg.norm(VA[list(e)].mean(0)-j.J)<2.6 and j.in_limb(VA[list(e)].mean(0)[None])[0]]
F1=np.array([fs[0] for e,fs in E]); F2=np.array([fs[1] for e,fs in E])
def normals(P):
    N=np.cross(P[T[:,1]]-P[T[:,0]],P[T[:,2]]-P[T[:,0]]); return N/(np.linalg.norm(N,axis=1)[:,None]+1e-12)
def fold(P):
    N=normals(P); return np.arccos(np.clip((N[F1]*N[F2]).sum(1),-1,1))
class SoftFit(Fit):
    def cost(self,params,wl,detail=False):
        base=super().cost(params,wl,detail)
        V=self.place(params); W=self.weights(wl); r0=fold(V); pen=0
        for deg,fr in self.angles.items():
            pen+=fr*np.mean(np.clip(fold(self.j.pose(V,W,deg))-r0,0,None)**2)
        return base+lam*pen if not detail else (base[0]+lam*pen,base[1])
ANG={45:0.25,90:0.35,120:0.25,145:0.15}
N=[302,303,304,305,306,307,308,310]
F=SoftFit(j2,[B],B,ANG); F.columns=[A,B,N]; F.min_gap=0.12
def report(lab,V,W):
    r0=fold(V); out=[]
    for deg in (45,90,120,145):
        m,b=j2.score(V,W,deg,F.samples); fo=np.clip(fold(j2.pose(V,W,deg))-r0,0,None)
        out.append('%d: err %.3f bur %.0f%% bump %.2f fold %.0f'%(deg,m-j2.bury_weight*b,100*b,j2.bump(V,W,deg,F.samples),np.degrees(fo.max())))
    P=j2.pose(V,W,90); print('%-7s'%lab,' | '.join(out),'| vol90 %+.2f%%'%(100*(volume(P,T)/volume(V,T)-1)),flush=True)
report('v2body2',d['V'],d['W'])
wB=[j.wl(d['W'])[i] for i in B]
# start ring B where it is but pushed clear of A's new back
sB=F.s0[B]; hB=F.h0[B]
need=max(0,(sA.max()+0.1)-sB[np.argmax(hB)])
report('A moved',F.place([[need,0]]),F.weights(wB))
p,w,c=F.run([[need,0]],wB,[(-0.3,1.5)],[(-1.5,1.5)],iters=10)
V=F.place(p); W=F.weights(w); report('FIT',V,W)
print('ringB',np.round(p,3).tolist(),'weights',dict(zip(B,np.round(w,2))))
np.savez('diag2_%g_%g.npz'%(BEND,lam),V=V,W=W)
