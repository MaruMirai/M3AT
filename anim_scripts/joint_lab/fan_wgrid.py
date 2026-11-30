import sys, itertools
sys.argv=['x','fan','dq']
src=open('fit_skin.py').read(); src=src[:src.index("x={'fan'")]; exec(src)
from skinmodes import pose_dq
th=open('thick.py').read(); exec(th[th.index('def section_width'):th.index('fd=np.load')])
def widths(V,W,Tt,deg):
    near=Tt[np.linalg.norm(V[Tt].mean(1)-j.J,axis=1)<3.0]; sr=(V[near].mean(1)-j.J)@j.n_cut
    upT=near[sr<-0.2]; loT=near[sr>0.2]; P=pose_dq(j,V,W,deg); R=rotmat(j.axis,deg)
    return [section_width(P,upT,j.J-1.0*j.du,j.du,j.inner,j.axis), section_width(P,loT,j.J+1.2*(R@j.dl),R@j.dl,R@j.inner,j.axis)]
base=[-0.19,-0.11,0.20]
res=[]
for wA,wB,wC in itertools.product((0.0,0.15,0.3,0.4),(0.6,0.75,0.9,1.0),(0.3,0.45,0.6)):
    x=base+[wA,wB,wC]; V,W=build(x)
    r0=widths(V,W,T,0); r=widths(V,W,T,145); r9=widths(V,W,T,90)
    bur=[]; err=[]
    for deg in (90,120,145):
        P=pose_dq(j,V,W,deg); I=j.ideal(deg)
        S=np.einsum('ij,ijk->ik',bary,P[Tn[ti]]); Tp=P[Tn[ti]]; Nn=np.cross(Tp[:,1]-Tp[:,0],Tp[:,2]-Tp[:,0]); Nn/=np.linalg.norm(Nn,axis=1)[:,None]+1e-12
        k=(np.linalg.norm(S-j.J,axis=1)<j.zone)&j.in_limb(S); S=S[k]; Nn=Nn[k]
        err.append(0.5*(nearest(S,I).mean()+nearest(I,S).mean())); bur.append((winding(P,T,S+0.01*Nn)>0.75).mean())
    res.append((wA,wB,wC,r9[0]/r0[0],r9[1]/r0[1],r[0]/r0[0],r[1]/r0[1],*bur,*err))
    print('A %.2f B %.2f crease %.2f | widths 90: up %3.0f%% fore %3.0f%%  145: up %3.0f%% fore %3.0f%% | buried 90/120/145 %2.0f%% %2.0f%% %2.0f%% | err %.3f %.3f %.3f'%(wA,wB,wC,100*r9[0]/r0[0],100*r9[1]/r0[1],100*r[0]/r0[0],100*r[1]/r0[1],100*bur[0],100*bur[1],100*bur[2],*err),flush=True)
np.save('fan_wgrid.npy',np.array(res))
