import time, json, sys
from fitjoint import *
d=np.load('v2.npz')
K=Joint(d,'thigh.L','shin.L','foot.L',(1,0,0),(0,1,0),zone=2.6,capsule=2.0)
LT=list(range(373,382)); KR=list(range(382,391)); MS=list(range(391,400))
mode=sys.argv[1]
K.ideal_density=100.0
F=Fit(K,[LT,KR],LT+KR+MS,{40:0.3,90:0.4,135:0.3},density=40.0)
w0=[K.wl(K.W0)[i] for i in LT+KR+MS]
c,det=F.cost([[0,0],[0,0]],w0,True); print('current',round(c,4),det,flush=True)
if mode=='weights':
    p,w,c=F.run([[0,0],[0,0]],w0,[(0,0),(0,0)],[(0,0),(0,0)])
else:
    p,w,c=F.run([[0,0],[0,0]],w0,[(-1.5,0.8),(-0.8,1.8)],[(-1,1),(-1,1)])
c,det=F.cost(p,w,True); print('RESULT',mode,round(c,4),det); print('rings',p); print('weights',dict(zip(LT+KR+MS,np.round(w,2))))
np.savez('knee_%s.npz'%mode,V=F.place(p),W=F.weights(w),params=np.array(p),w=np.array(w))
