"""A driven crease bone on the two-ring fan: the shared crease pair rigid to a bone that turns by half the bend about
the pivot and moves out along the bend's inner diagonal by `push`. Sweeps push per angle, against the flush formula
r (1/cos(b/2) - 1). Widths are against a FLUSH contact (back of the limb to the nearer of its own inner surface and
the bend's diagonal), not against the straight arm, as a closed elbow has less width near the joint by geometry."""
import sys
sys.argv=['x','fan','lbs']
src=open('fit_skin.py').read(); exec(src[:src.index("x={'fan'")])
from skinmodes import pose_dq
def pose_push(V,W,deg,push,mode):
    P=(pose_dq(j,V,W,deg) if mode=='dq' else j.pose(V,W,deg)).copy()
    Rh=rotmat(j.axis,deg/2); out=Rh@j.inner
    for i in AC: P[i]=Rh@(V[i]-j.J)+j.J+push*out
    return P
def extents(P,Tt,origin,along,across):
    d=(P-origin)@along; pts=[]
    for t in Tt:
        for a,b in ((0,1),(1,2),(2,0)):
            da,db=d[t[a]],d[t[b]]
            if (da>0)!=(db>0): pts.append(P[t[a]]+da/(da-db)*(P[t[b]]-P[t[a]]))
    if not pts: return None
    c=(np.array(pts)-origin)@across
    return -c.min(),c.max()          # back, inner
def widths(V,P,deg):
    """Posed width / flush width at 0.8, 1.2, 1.6 up the upper arm and down the forearm."""
    cen=V[T].mean(1); s=(cen-j.J)@j.n_cut; near=(np.linalg.norm(cen-j.J,axis=1)<3.2)&j.in_limb(cen)
    res=[]
    R=rotmat(j.axis,deg)
    for side in ('u','l'):
        Tt=T[near&((s<0) if side=='u' else (s>0))]
        for dist in (0.8,1.2,1.6):
            if side=='u': o0=o1=j.J-dist*j.du; a0=a1=j.du; c0=c1=j.inner-(j.inner@j.du)*j.du
            else:
                a0=j.dl; a1=R@j.dl; o0=j.J+dist*a0; o1=j.J+dist*a1; c0=j.inner-(j.inner@a0)*a0; c1=R@c0
            c0=c0/np.linalg.norm(c0); c1=c1/np.linalg.norm(c1)
            r=extents(V0,d['T'][(np.linalg.norm(V0[d['T']].mean(1)-j.J,axis=1)<3.2)&j.in_limb(V0[d['T']].mean(1))],o0,a0,c0)
            p=extents(P,Tt,o1,a1,c1)
            flush=r[0]+min(r[1],dist/np.tan(np.radians(deg)/2))
            res.append(np.nan if p is None else (p[0]+p[1])/flush)
    return np.array(res)
def measure(V,W,deg,push,mode):
    P=pose_push(V,W,deg,push,mode); I=j.ideal(deg)
    S=np.einsum('ij,ijk->ik',bary,P[Tn[ti]]); q=P[Tn[ti]]; N=np.cross(q[:,1]-q[:,0],q[:,2]-q[:,0]); N/=np.linalg.norm(N,axis=1)[:,None]+1e-12
    k=(np.linalg.norm(S-j.J,axis=1)<j.zone)&j.in_limb(S)
    e=.5*(nearest(S[k],I).mean()+nearest(I,S[k]).mean()); b=(winding(P,T,S[k]+.01*N[k])>.75).mean()
    return e,b,100*(volume(P,T)/volume(V,T)-1),widths(V,P,deg)
if __name__=='__main__':
    configs={'fitted':[-.19,-.11,.20,.39,.43,.44],'firm':[-.05,-.15,.25,.15,.85,.5],'rigid':[0,-.15,.25,0,1,.5]}
    for name,x in configs.items():
        V,W=build(x); r=-((V[AC]-j.J)@(-j.inner)).mean() if False else ((V[AC]-j.J)@j.inner).mean()
        for mode in ('lbs','dq'):
            print('\n%s %s, r %.2f'%(name,mode,r))
            # no helper at all
            for deg in (45,90,120,145):
                fp=r*(1/np.cos(np.radians(deg)/2)-1)
                P0=pose_dq(j,V,W,deg) if mode=='dq' else j.pose(V,W,deg)
                old=((P0[AC]-j.J)@(rotmat(j.axis,deg/2)@j.inner)).mean()
                best=[]
                for p in sorted(set([old-r]+[round(m*fp,3) for m in (0,.25,.5,.75,1,1.25)])):
                    e,b,v,w=measure(V,W,deg,p,mode); best.append((e+b,p,e,b,v,w))
                base=next(z for z in best if abs(z[1]-(old-r))<1e-9); z=min(best,key=lambda q:q[0]); form=min(best,key=lambda q:abs(q[1]-fp))
                fmt=lambda q:'push %+.2f err %.3f bur %2.0f%% vol %+.2f%% w %s'%(q[1],q[2],100*q[3],q[4],' '.join('%3.0f'%(100*a) for a in q[5]))
                print(' %3d none   %s\n     best   %s\n     formula %s'%(deg,fmt(base),fmt(z),fmt(form)),flush=True)
