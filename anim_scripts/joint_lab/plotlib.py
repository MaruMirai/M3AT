import numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from jointlab import *
def section(P,T,J,nrm):
    """Segments where the plane through J with normal nrm cuts the mesh."""
    d=(P-J)@nrm; segs=[]
    for t in T:
        dd=d[t]; pts=[]
        for a,b in ((0,1),(1,2),(2,0)):
            if (dd[a]>0)!=(dd[b]>0):
                f=dd[a]/(dd[a]-dd[b]); pts.append(P[t[a]]+f*(P[t[b]]-P[t[a]]))
        if len(pts)==2: segs.append(pts)
    return np.array(segs)
def draw(ax,j,V,W,deg,title,col='C3',ideal=True,rings=None):
    e1=-j.du; e2=j.inner   # e1 points up the upper bone; e2 into the crease
    if ideal:
        I=j.ideal(deg); m=np.abs((I-j.J)@j.axis)<0.06
        ax.scatter((I[m]-j.J)@e2,(I[m]-j.J)@e1,s=1,c='0.6')
    P=j.pose(V,W,deg)
    for s in section(P,j.T,j.J,j.axis):
        ax.plot((s[:,None,:]-j.J)@e2 if False else ((s-j.J)@e2),((s-j.J)@e1),c=col,lw=1.5)
    if rings is not None:
        Pr=P[rings]; m=np.abs((Pr-j.J)@j.axis)<0.9
        ax.scatter((Pr[m]-j.J)@e2,(Pr[m]-j.J)@e1,s=10,c='k',zorder=5)
    ax.plot([0],[0],'k+'); ax.set_aspect('equal'); ax.set_title(title,fontsize=9)
    z=j.zone; ax.set_xlim(-z,z); ax.set_ylim(-z,z)
