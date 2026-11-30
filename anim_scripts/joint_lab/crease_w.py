from fitjoint import *
from mitre import MitreJoint
d=dict(np.load('v22.npz')); A=list(range(294,302)); B=list(range(442,450))
h=np.load('hand_0.55_1.20.npz')
d2=dict(d); d2['V']=h['V']; d2['W']=h['W']
j=MitreJoint(d2,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
hh=-(j.V-j.J)@j.inner
free=[i for i in A+B if hh[i]<0.05]      # the crease side (and the middle line) of both rings
F=Fit(j,[],free,{45:0.2,90:0.3,120:0.3,145:0.2})
w0=[j.wl(j.W0)[i] for i in free]
print('free',free)
p,w,c=F.run([],w0,[],[],iters=10)
V=F.place([]); W=F.weights(w)
out=[]
for deg in (45,90,120,145):
    m,b=j.score(V,W,deg,F.samples); P=j.pose(V,W,deg); out.append('%d: err %.3f bur %.0f%% bump %.2f vol %+.2f%%'%(deg,m-j.bury_weight*b,100*b,j.bump(V,W,deg,F.samples),100*(volume(P,j.T)/volume(V,j.T)-1)))
print('FIT',' | '.join(out)); print('weights',dict(zip(free,np.round(w,2))))
np.savez('crease_w.npz',V=V,W=W)
