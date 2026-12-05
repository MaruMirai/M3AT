import sys, itertools; sys.path.insert(0,'/tmp/claude-1000/-home-t-Programs-rimworld-M3AT/d67cb6a9-1f86-4650-ab39-1761c49ee9a4/scratchpad/knee')
from klib import *
AW={30:0.15,45:0.15,60:0.15,90:0.25,120:0.2,145:0.1}
AI=[list(angs).index(a) for a in AW]; Ksub=K[AI]
def cost(W, detail=False):
    Wn=W/np.maximum(W.sum(1,keepdims=True),1e-9); Vh=np.c_[Vw,np.ones(len(Vw))]
    X=np.einsum('vb,abij,vj->avi',Wn,Ksub,Vh); c=0; out={}
    for k,(a,wa) in enumerate(AW.items()):
        b=np.radians(a); m=(PS>=-np.radians(30))&(PS<=b+np.radians(30))
        r=rays(to2(X[k]),PS[m]); d=r-ideal(b)[m]; c+=wa*np.mean(d**2); out[a]=(np.sqrt(np.mean(d**2)),d.min(),d.max())
    return (c,out) if detail else c
if __name__=='__main__':
    VS=[int(x) for x in sys.argv[1].split(',')]; BN=['thigh.L','knee_half.L','shin.L']; bi=[B(n) for n in BN]
    G=[(a/10,b/10,(10-a-b)/10) for a in range(11) for b in range(11-a)]
    W=W0.copy(); c0,o0=cost(W0,True); print('now',round(c0,5),{a:tuple(round(x,2) for x in o) for a,o in o0.items()})
    best=c0
    for it in range(4):
        for v in VS:
            keep=W[v].copy(); bc=best; bw=keep
            for g in G:
                W[v]=0; W[v,bi]=g; c=cost(W)
                if c<bc-1e-9: bc,bw=c,W[v].copy()
            W[v]=bw; best=bc
        print('pass',it,round(best,5),flush=True)
    c1,o1=cost(W,True); print('fit',round(c1,5),{a:tuple(round(x,2) for x in o) for a,o in o1.items()})
    for v in VS: print(v,V0[v].round(2),'thigh/half/shin',W[v,bi].round(2))
    np.save(S+'/fit_'+sys.argv[2]+'.npy',W)
