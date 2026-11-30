"""The elbow with a half-angle helper bone: ring A on the upper arm, the cut middle ring on a bone turned by half the
bend about the same pivot, ring B on the forearm. Scored as the fits are, and rendered against slide 0.45."""
import sys, numpy as np
sys.path.insert(0,'/home/t/Programs/rimworld/M3AT/anim_scripts/body_loops')
import zr
from PIL import Image
from jointlab import rotmat, volume, tri_samples, winding
from mitre import MitreJoint
from ringcut import cut_ring
from fitjoint import Fit
d0=dict(np.load('v2.npz')); A=list(range(93,101)); B=list(range(452,460))
f=np.load('slide_0.45.npz')
d,C,newv=cut_ring(d0,A,B,0.5)
# start from slide 0.45's rings, the middle ring placed halfway between them on the old surface
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3,shift=float(f['shift']),slide=float(f['slide']))
p=[list(x) for x in f['params']]; pm=[(p[0][0]+p[1][0])/2,(p[0][1]+p[1][1])/2]
F=Fit(j,[A,C,B],A+C+B,{90:1})
FRAC=float(sys.argv[1]) if len(sys.argv)>1 else 0.5
V=F.place([p[0],pm,p[1]])
wl=j.wl(j.W0).copy(); wl[A]=0; wl[B]=1
wh=np.zeros(len(V)); wl[C]=0; wh[C]=1     # the middle ring all on the helper
def pose(V,deg):
    R=rotmat(j.axis,deg); Rh=rotmat(j.axis,deg*FRAC)
    full=(V-j.J)@R.T+j.J; half=(V-j.J)@Rh.T+j.J
    return V*(1-wl-wh)[:,None]+full*wl[:,None]+half*wh[:,None]
T=d['T']
Tn=T[np.linalg.norm(V[T].mean(1)-j.J,axis=1)<j.zone+1.5]; ti,bary=tri_samples(V,Tn,150.0)
def score(V,deg):
    from jointlab import nearest
    P=pose(V,deg); I=j.ideal(deg)
    S=np.einsum('ij,ijk->ik',bary,P[Tn[ti]]); Tp=P[Tn[ti]]; N=np.cross(Tp[:,1]-Tp[:,0],Tp[:,2]-Tp[:,0]); N/=np.linalg.norm(N,axis=1)[:,None]
    k=(np.linalg.norm(S-j.J,axis=1)<j.zone)&j.in_limb(S); S=S[k]; N=N[k]
    return 0.5*(nearest(S,I).mean()+nearest(I,S).mean()), (winding(P,T,S+0.01*N)>0.75).mean(), 100*(volume(P,T)/volume(V,T)-1)
print('helper at %.2f of the bend'%FRAC)
for deg in (45,90,120,145,155):
    e,b,v=score(V,deg); print('  %d: err %.3f buried %.0f%% vol %+.2f%%'%(deg,e,100*b,v))
np.savez('helper_%.2f.npz'%FRAC,V=V,T=T,wl=wl,wh=wh,J=j.J,axis=j.axis,du=j.du,frac=FRAC)
# render: slide 0.45 (as fitted) | helper
rows=[]
for deg in (45,90,120,145):
  for flip in (1,-1):
    r=[]
    for wire in (False,True):
        for lab in ('slide','helper'):
            if lab=='slide':
                jj=MitreJoint(d0,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3,shift=float(f['shift']),slide=float(f['slide']))
                P=jj.pose(f['V'],f['W'],deg); TT=d0['T']
            else: P=pose(V,deg); TT=T
            Tz=TT[np.linalg.norm(P[TT].mean(1)-j.J,axis=1)<3.0]
            ax=j.axis*flip; y=-j.du; x=np.cross(y,ax); x/=np.linalg.norm(x); y=np.cross(ax,x); R=np.array([x,y,ax]); c=R@j.J; h=1.9
            E=sorted({tuple(sorted((t[k],t[(k+1)%3]))) for t in Tz for k in range(3)})
            r.append(zr.render(P,Tz,R,box=(c[0]-h,c[0]+h,c[1]-h,c[1]+h),width=200,edges=wire,edge_list=E if wire else None))
    rows.append(zr.row(r))
W=max(x.width for x in rows); H=sum(x.height+6 for x in rows)
im=Image.new('RGB',(W,H),'white'); yy=0
for x in rows: im.paste(x,(0,yy)); yy+=x.height+6
im.save('helper_render_%.2f.png'%FRAC)
