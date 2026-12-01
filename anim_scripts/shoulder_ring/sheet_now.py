from common import *
import sheet as S
b=body(); n,R,rb=poses(b); p=Pose(b,R,rb)
dn=[x for x,d in zip(b.bones,b.deform) if d]; q,t=p.arrays(dn)
W=b.W[:,[b.bi[x] for x in dn]]; X=lbs(b.V,W,q,t)
S.VIEW['sh']=('upper_arm.L',6.0,[(-0.35,1,-0.15),(-0.5,-1,-0.25)])
rows=[(n[i],'sh',i) for i in (0,1,3,4,6,8,9)]
S.sheet(os.path.join(PREV,'now.png'),rows,[('now',X,b.T)],S.centre_of(p),None,330)
