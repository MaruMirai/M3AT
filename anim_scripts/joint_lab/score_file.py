import sys, numpy as np
from jointlab import *
from mitre import MitreJoint
for fn in sys.argv[1:]:
    d=dict(np.load(fn)); V=d['V']; W=d['W']; T=d['T']
    j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
    near=np.linalg.norm(V[T].mean(1)-j.J,axis=1)<j.zone+1.5; Tn=T[near]; ti,bary=tri_samples(V,Tn,150.0)
    out=[]; tot=0
    for deg,fr in {0:0.15,30:0.15,60:0.25,90:0.25,120:0.15,145:0.05}.items():
        m,b=j.score(V,W,deg,(Tn,ti,bary)); tot+=fr*m
        out.append('%d: err %.3f bur %.0f%%'%(deg,m-j.bury_weight*b,100*b))
    print('%-14s cost %.4f | %s'%(fn,tot,' | '.join(out)))
