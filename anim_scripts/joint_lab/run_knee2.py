import sys
from fitjoint import *
d=np.load('v2.npz')
K=Joint(d,'thigh.L','shin.L','foot.L',(1,0,0),(0,1,0),zone=2.6,capsule=2.0); K.ideal_density=100.0
LT=list(range(373,382)); KR=list(range(382,391)); MS=list(range(391,400))
F=Fit(K,[LT,KR],LT+KR+MS,{40:0.3,90:0.4,135:0.3},density=40.0)
p0=[[0.65,0.4],[1.06,-0.16]]
h=F.h0
w0=[0.0]*9+[float(np.clip(0.5+0.5*(-h[i])/1.5,0.5,1)) for i in KR]+[1.0]*9
c,det=F.cost(p0,w0,True); print('seed',round(c,4),{k:round(float(v[0] if isinstance(v,tuple) else v),3) for k,v in det.items()},flush=True)
p,w,c=F.run(p0,w0,[(-1.5,1.5),(-0.8,2.2)],[(-1,1),(-1,1)])
c,det=F.cost(p,w,True); print('RESULT seeded',round(c,4),det); print('rings',p); print('weights',dict(zip(LT+KR+MS,np.round(w,2))))
np.savez('knee_seeded.npz',V=F.place(p),W=F.weights(w),params=np.array(p),w=np.array(w))
