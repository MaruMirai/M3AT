import sys
sys.argv=['x','fan','dq']
src=open('fit_skin.py').read()
src=src[:src.index("x={'fan'")]
exec(src)
from skinmodes import pose_dq
base=[-0.19,-0.11,0.20,0.39,0.43,0.44]
mid=(base[1]+base[2])/2
r_back=h0[AM].max()        # the arm's radius at the back, from the hinge
print('back radius from the hinge %.2f'%r_back)
for gap in (0.31,0.5,0.7,0.9,1.1):
    x=list(base); x[1]=mid-gap/2; x[2]=mid+gap/2
    V,W=build(x); out=[]
    for deg in (90,120,145):
        P=pose_dq(j,V,W,deg); I=j.ideal(deg)
        S=np.einsum('ij,ijk->ik',bary,P[Tn[ti]]); Tp=P[Tn[ti]]; Nn=np.cross(Tp[:,1]-Tp[:,0],Tp[:,2]-Tp[:,0]); Nn/=np.linalg.norm(Nn,axis=1)[:,None]+1e-12
        k=(np.linalg.norm(S-j.J,axis=1)<j.zone)&j.in_limb(S); S=S[k]; Nn=Nn[k]
        e=0.5*(nearest(S,I).mean()+nearest(I,S).mean()); b=(winding(P,T,S+0.01*Nn)>0.75).mean()
        # the elbow point: furthest the surface reaches out along the bend's outer bisector, near the joint
        bis=-(rotmat(j.axis,deg/2)@j.inner); rad=(S-j.J)@bis
        lat=np.linalg.norm((S-j.J)-np.outer(rad,bis)-np.outer((S-j.J)@j.axis,j.axis),axis=1)
        reach=rad[(lat<0.25)].max()
        out.append('%d: err %.3f bur %.0f%% vol %+.2f%% point %.0f%%'%(deg,e,100*b,100*(volume(P,T)/volume(V0,T)-1),100*reach/r_back))
    print('gap %.2f |'%gap,' | '.join(out),flush=True)
