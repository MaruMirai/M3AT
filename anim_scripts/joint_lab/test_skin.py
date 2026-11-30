import sys, numpy as np
sys.path.insert(0,'/home/t/Programs/rimworld/M3AT/anim_scripts/body_loops')
import zr
from PIL import Image
from mitre import MitreJoint
from skinmodes import *
files=[('v2body2','v22new.npz'),('fan2','f2.npz')]
res={}
for lab,fn in files:
    d=dict(np.load(fn)); V=d['V']; W=d['W']; T=d['T']
    j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
    C=cor_centres(V,T,W)
    near=np.linalg.norm(V[T].mean(1)-j.J,axis=1)<j.zone+1.5; Tn=T[near]; ti,bary=tri_samples(V,Tn,120.0)
    modes={'linear':lambda g,j=j,V=V,W=W: pose_lbs(j,V,W,g),'dualquat':lambda g,j=j,V=V,W=W: pose_dq(j,V,W,g),'CoR':lambda g,j=j,V=V,W=W,C=C: pose_cor(j,V,W,g,C)}
    for mn,f in modes.items():
        out=[]
        for deg in ():
            P=f(deg); I=j.ideal(deg)
            S=np.einsum('ij,ijk->ik',bary,P[Tn[ti]]); Tp=P[Tn[ti]]; N=np.cross(Tp[:,1]-Tp[:,0],Tp[:,2]-Tp[:,0]); N/=np.linalg.norm(N,axis=1)[:,None]+1e-12
            k=(np.linalg.norm(S-j.J,axis=1)<j.zone)&j.in_limb(S); S=S[k]; N=N[k]
            e=0.5*(nearest(S,I).mean()+nearest(I,S).mean()); b=(winding(P,T,S+0.01*N)>0.75).mean()
            out.append('%d: err %.3f bur %2.0f%% vol %+.2f%%'%(deg,e,100*b,100*(volume(P,T)/volume(V,T)-1)))
        if False: print('%-8s %-9s'%(lab,mn),' | '.join(out),flush=True)
        res[(lab,mn)]=(f,T,j)
# renders: rows 45/90/120/145 x two views; columns: v2body2 linear | v2body2 CoR | fan2 linear | fan2 dualquat | fan2 CoR
cols=[('v2body2','linear'),('v2body2','CoR'),('fan2','linear'),('fan2','dualquat'),('fan2','CoR')]
rows=[]
for deg in (45,90,120,145):
  for flip in (1,-1):
    r=[]
    for key in cols:
        f,T,j=res[key]; P=f(deg); Tz=T[np.linalg.norm(P[T].mean(1)-j.J,axis=1)<3.0]
        ax=j.axis*flip; y=-j.du; x=np.cross(y,ax); x/=np.linalg.norm(x); y=np.cross(ax,x); R=np.array([x,y,ax]); cc=R@j.J; h=2.0
        r.append(zr.render(P,Tz,R,box=(cc[0]-h,cc[0]+h,cc[1]-h,cc[1]+h),width=200,edges=False))
    rows.append(zr.row(r))
W_=max(x.width for x in rows); H=sum(x.height+6 for x in rows)
im=Image.new('RGB',(W_,H),'white'); yy=0
for x in rows: im.paste(x,(0,yy)); yy+=x.height+6
im.save('skinmodes_render.png'); print('rendered')
