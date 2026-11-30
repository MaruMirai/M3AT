import time, json, sys
from fitjoint import *
d=np.load('v2.npz')
E=Joint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
A=list(range(93,101)); B=list(range(452,460))
mode=sys.argv[1]
F=Fit(E,[A,B],A+B,{45:0.3,90:0.45,120:0.25})
w0=[E.wl(E.W0)[i] for i in A+B]
t=time.time(); c,det=F.cost([[0,0],[0,0]],w0,True); print('current',round(c,4),det,'%.2fs'%(time.time()-t))
if mode=='weights':   # weights only, rings where they are
    p,w,c=F.run([[0,0],[0,0]],w0,[(0,0),(0,0)],[(0,0),(0,0)])
else:
    p,w,c=F.run([[0,0],[0,0]],w0,[(-1,0.6),(-0.3,1.2)],[(-1,1),(-1,1)])
c,det=F.cost(p,w,True); print('RESULT',mode,round(c,4),det); print('rings',p); print('weights',dict(zip(A+B,np.round(w,2))))
np.savez('elbow_%s.npz'%mode,V=F.place(p),W=F.weights(w),params=np.array(p),w=np.array(w))
