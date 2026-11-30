src=open('crease_half.py').read(); exec(src[:src.index("best=None")])
c=np.load('crease_best.npz'); V=c['V']; W=c['W']; r=float(c['r']); a0=j.axis.copy(); cap=1.0
print('swing plane turned about the forearm; buried share / faces turned over: plain linear -> helper bones')
for off in (-48,-18,0,18,48):
    j.axis=rotmat(j.dl,off)@a0; out=[]
    for deg in (60,90,120):
        res=[]
        for P in (j.pose(V,W,deg),pose_half(V,W,deg,1.0,r,cap)):
            S=np.einsum('ij,ijk->ik',bary,P[Tn[ti]]); q=P[Tn[ti]]; N=np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]); N/=np.linalg.norm(N,axis=1)[:,None]+1e-12
            m=(np.linalg.norm(S-j.J,axis=1)<j.zone)&j.in_limb(S)
            res.append('%2.0f%%/%d vol %+.2f'%(100*(winding(P,T,S[m]+.01*N[m])>.75).mean(),flips(V,W,P,deg),100*(volume(P,T)/volume(V,T)-1)))
        out.append('%d: %s -> %s'%(deg,*res))
    print('%+3d | '%off+' | '.join(out))
