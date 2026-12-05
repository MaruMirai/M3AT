import sys; sys.path.insert(0,'/tmp/claude-1000/-home-t-Programs-rimworld-M3AT/d67cb6a9-1f86-4650-ab39-1761c49ee9a4/scratchpad/knee')
from fitw import *
bi=[B(n) for n in ['thigh.L','knee_half.L','shin.L']]
A=[376,377,378]; Bv=[441,442,443]
def cand(a,b):
    W=W0.copy(); W[A]=0; W[np.ix_(A,bi)]=(1-a,a,0); W[Bv]=0; W[np.ix_(Bv,bi)]=(0,1-b,b); return W
C={'now':W0,'a09_b04':cand(0.9,0.4),'a10_b05':cand(1.0,0.5)}
# faces turned over: normal against its rest normal turned by the shin's share (crudely: against both thigh and shin turn, take max dot)
def turned(W,ang):
    a=list(angs).index(ang); X=skin(W)[a]; T2=TRI
    n0=np.cross(Vw[T2[:,1]]-Vw[T2[:,0]],Vw[T2[:,2]]-Vw[T2[:,0]]); n1=np.cross(X[T2[:,1]]-X[T2[:,0]],X[T2[:,2]]-X[T2[:,0]])
    Rs=K[a,B('shin.L'),:,:3]; Rh=K[a,B('knee_half.L'),:,:3]
    best=np.maximum.reduce([(n1*n0).sum(1),(n1*(n0@Rh.T)).sum(1),(n1*(n0@Rs.T)).sum(1)])
    return int((best<0).sum())
for k,W in C.items():
    c,o=cost(W,True); print(k,round(c,5),' '.join('%d: rms %.2f in %.2f out %.2f'%(a,*x) for a,x in o.items()),'| turned 90/120/145/160:',[turned(W,a) for a in (90,120,145,160)])
    np.save(S+'/W_'+k+'.npy',W)
for k in ['now','a09_b04']:
    for ang in [90,145]:
        p,r,i=profile(C[k],ang); print(k,ang,' '.join('%d:%+.2f'%(round(np.degrees(a)),d) for a,d in zip(p[::3],(r-i)[::3])))
