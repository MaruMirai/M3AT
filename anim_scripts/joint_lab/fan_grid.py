import sys, itertools, numpy as np
from jointlab import *
from mitre import MitreJoint
o=dict(np.load('v22new.npz'))
res=[]
for dd in ('25','35','50'):
    d=dict(np.load('fan_%s.npz'%dd)); V=d['V']; T=d['T']; fp=np.load('fp_%s.npz'%dd)
    j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
    idx=lambda P: [int(np.argmin(np.linalg.norm(V-p,axis=1))) for p in P]
    Am=idx(o['V'][[295,296,297,298,299,300]]); Ac=idx(o['V'][[294,301]]); Up=idx(fp['UP']); Lo=idx(fp['LO'])
    near=np.linalg.norm(V[T].mean(1)-j.J,axis=1)<j.zone+1.5; Tn=T[near]; ti,bary=tri_samples(V,Tn,100.0)
    def setw(W,ids,w):
        for i in ids:
            tot=W[i].sum(); c=W[i,j.chain].sum(); u=tot-c
            if c>0: W[i,j.chain]*=w*tot/c
            else: W[i,j.li]=w*tot
            ot=[k for k in range(W.shape[1]) if k not in j.chain]
            if u>0: W[i,ot]*=(1-w)*tot/u
            else: W[i,j.ui]=(1-w)*tot
    for wUp,wA,wLo,wC in itertools.product((0,0.15),(0.25,0.4,0.55),(0.85,1.0),(0.3,0.5)):
        W=d['W'].copy(); setw(W,Up,wUp); setw(W,Am,wA); setw(W,Lo,wLo); setw(W,Ac,wC)
        tot=0; parts=[]
        for deg,fr in {0:0.15,30:0.15,60:0.25,90:0.25,120:0.15,145:0.05}.items():
            m,b=j.score(V,W,deg,(Tn,ti,bary)); tot+=fr*m
            parts.append((deg,m-(j.bury_weight*b if deg else 0),b if deg else 0))
        res.append((tot,dd,wUp,wA,wLo,wC,parts)); print('%.4f d%s up%.2f A%.2f lo%.2f c%.2f'%(tot,dd,wUp,wA,wLo,wC),flush=True)
res.sort(key=lambda r:r[0])
print('BEST')
for r in res[:6]: print('%.4f d%s up%.2f A%.2f lo%.2f c%.2f |'%r[:6],' | '.join('%d: %.3f %.0f%%'%(a,e,100*b) for a,e,b in r[6]))
