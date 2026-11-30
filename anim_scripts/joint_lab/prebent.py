"""Pre-bent rest test: the elbow modelled bent at REST degrees (v2body2's arm posed there), posed from that rest to
each angle; scored against the mitre ideal of the arm's true straight shape."""
import sys
from jointlab import *
from mitre import MitreJoint
REST=float(sys.argv[1]); FIT=len(sys.argv)>2
d=dict(np.load('v22new.npz')); A=list(range(294,302)); B=list(range(442,450))
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
V0=d['V']; W0=d['W']; T=d['T']
ANG={0:0.15,30:0.15,60:0.25,90:0.25,120:0.15,145:0.05}
near=np.linalg.norm(V0[T].mean(1)-j.J,axis=1)<j.zone+1.5; Tn=T[near]; ti,bary=tri_samples(V0,Tn,150.0)
Vb=j.pose(V0,W0,REST)                       # the bent rest mesh
def posed(W,deg):
    """From the bent rest, by deg-REST about the same hinge, with weights W."""
    return j.pose(Vb,W,deg-REST)
def score(P,deg):
    I=j.ideal(deg)
    S=np.einsum('ij,ijk->ik',bary,P[Tn[ti]]); Tp=P[Tn[ti]]; N=np.cross(Tp[:,1]-Tp[:,0],Tp[:,2]-Tp[:,0]); N/=np.linalg.norm(N,axis=1)[:,None]+1e-12
    k=(np.linalg.norm(S-j.J,axis=1)<j.zone)&j.in_limb(S); S=S[k]; N=N[k]
    e=0.5*(nearest(S,I).mean()+nearest(I,S).mean()); b=(winding(P,T,S+0.01*N)>0.75).mean()
    return e,b
def report(lab,W,base=False):
    out=[]; tot=0
    for deg,fr in ANG.items():
        P=j.pose(V0,W,deg) if base else posed(W,deg)
        e,b=score(P,deg); tot+=fr*(e+b)
        out.append('%d: err %.3f bur %.0f%% vol %+.2f%%'%(deg,e,100*b,100*(volume(P,T)/volume(V0,T)-1)))
    print('%-9s cost %.4f |'%(lab,tot),' | '.join(out),flush=True); return tot
report('straight',W0,base=True)
report('bent%g'%REST,W0)
if FIT:
    free=A+B+[i for i in range(len(V0)) if V0[i,0]>0 and 0<j.wl(W0)[i]<1 and np.linalg.norm(V0[i]-j.J)<2.6 and i not in A+B]
    print('free',free,flush=True)
    wl=j.wl(W0)
    def setw(ws):
        W=W0.copy()
        for i,w in zip(free,ws):
            tot=W[i].sum(); c=W[i,j.chain].sum(); u=tot-c
            if c>0: W[i,j.chain]*=w*tot/c
            else: W[i,j.li]=w*tot
            o=[k for k in range(W.shape[1]) if k not in j.chain]
            if u>0: W[i,o]*=(1-w)*tot/u
            else: W[i,j.ui]=(1-w)*tot
        return W
    def cost(ws):
        W=setw(ws); t=0
        for deg,fr in ANG.items():
            e,b=score(posed(W,deg),deg); t+=fr*(e+b)
        return t
    ws=[wl[i] for i in free]; best=cost(ws); step=[0.2]*len(ws)
    for it in range(8):
        imp=0
        for k in range(len(ws)):
            for sg in (1,-1):
                tr=list(ws); tr[k]=float(np.clip(tr[k]+sg*step[k],0,1)); c=cost(tr)
                if c<best-1e-6: best,ws=c,tr; imp+=1; break
            else: step[k]*=0.6
        print('  iter',it,round(best,4),imp,flush=True)
        if not imp and max(step)<0.02: break
    W=setw(ws); report('bent%g fit'%REST,W)
    print('weights',dict(zip(free,np.round(ws,2))))
    np.savez('prebent_%g.npz'%REST,Vb=Vb,W=W)
