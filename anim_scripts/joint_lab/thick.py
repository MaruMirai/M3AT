import sys
sys.argv=['x','fan','dq']
src=open('fit_skin.py').read(); src=src[:src.index("x={'fan'")]; exec(src)
from skinmodes import pose_dq
def section_width(P, Tt, origin, along, across, plane_n):
    """Width of the mesh along `across`, in the plane through origin with normal `along`, near the bend plane."""
    d=(P-origin)@along; pts=[]
    for t in Tt:
        dd=d[t]
        for a,b in ((0,1),(1,2),(2,0)):
            if (dd[a]>0)!=(dd[b]>0):
                p=P[t[a]]+dd[a]/(dd[a]-dd[b])*(P[t[b]]-P[t[a]])
                if abs((p-origin)@plane_n)<0.15: pts.append(p)
    if not pts: return np.nan
    c=(np.array(pts)-origin)@across; return c.max()-c.min()
fd=np.load('skinfit_fan_dq.npz'); f2=np.load('fanrest_0.npz')
cases=[('fan, dual quat',fd['V'],fd['W'],fd['T'],lambda V,W,g: pose_dq(j,V,W,g)),
       ('fan2, linear',f2['Vb'],f2['W'],f2['T'],lambda V,W,g: j.pose(V,W,g)),
       ('v2body2, linear',V0,W0,d['T'],lambda V,W,g: j.pose(V,W,g))]
for lab,V,W,Tt,pose in cases:
    near=Tt[np.linalg.norm(V[Tt].mean(1)-j.J,axis=1)<3.0]
    sr=(V[near].mean(1)-j.J)@j.n_cut
    upT=near[sr<-0.2]; loT=near[sr>0.2]     # each side's own faces (by their place at rest)
    out=[]
    for deg in (0,90,145):
        P=pose(V,W,deg); R=rotmat(j.axis,deg)
        dl=R@j.dl; il=R@j.inner
        row=[]
        for s in (-1.2,-0.8,0.8,1.2):
            if s<0: org=j.J+s*j.du*-1 if False else j.J-(-s)*j.du; al=j.du; ac=j.inner
            else: org=j.J+s*dl; al=dl; ac=il
            row.append(section_width(P,upT if s<0 else loT,org,al,ac,j.axis))
        out.append(row)
    rest=np.array(out[0])
    print('%-16s'%lab,' | '.join('%d: %s'%(deg,' '.join('%3.0f%%'%(100*w/r) for w,r in zip(row,rest))) for deg,row in zip((90,145),out[1:])), '  (width in the bend plane at 1.2, 0.8 up the upper arm; 0.8, 1.2 down the forearm, against rest)')
