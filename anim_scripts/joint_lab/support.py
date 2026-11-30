"""Support loops: the arm's faces cut by a plane across the limb dUp up the upper arm and dLo down the forearm (left
side), the new vertices rigid to their own bone; on the fan (B's crease welded onto A's). Returns a data dict with
the cut mesh (V, W, T, and polygons) for fit_skin-style fitting."""
import numpy as np
from mitre import MitreJoint
def cut_polys(V, W, polys, faces, origin, normal):
    """Splits the given polygons by the plane; new vertices on the crossed edges (one per edge, shared)."""
    V=list(V); W=list(W); newv={}; d=lambda i: (V[i]-origin)@normal
    out=[]
    for fi,p in enumerate(polys):
        if fi not in faces: out.append(p); continue
        ds=[d(i) for i in p]
        if all(x>0 for x in ds) or all(x<0 for x in ds): out.append(p); continue
        a_side=[]; b_side=[]; n=len(p)
        for k in range(n):
            i0,i1=p[k],p[(k+1)%n]; d0,d1=ds[k],ds[(k+1)%n]
            (a_side if d0<0 else b_side).append(i0)
            if (d0<0)!=(d1<0):
                key=tuple(sorted((i0,i1)))
                if key not in newv:
                    t=d0/(d0-d1); newv[key]=len(V); V.append(V[i0]+t*(V[i1]-V[i0])); W.append(W[i0]+t*(W[i1]-W[i0]))
                a_side.append(newv[key]); b_side.append(newv[key])
        out+= [q for q in (a_side,b_side) if len(q)>=3]
    return np.array(V), np.array(W), out, sorted(newv.values())
def supported(dUp, dLo, data='v22new.npz'):
    d=dict(np.load(data)); V=d['V']; W=d['W']
    j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
    polys=[]; k=0
    for n in d['P']: polys.append([int(x) for x in d['Pv'][k:k+n]]); k+=n
    M=V*[-1,1,1]; twin=lambda i:int(np.argmin(np.linalg.norm(V-M[i],axis=1)))
    weld={442:294,449:301, twin(442):twin(294), twin(449):twin(301)}
    P2=[]
    for p in polys:
        q=[weld.get(i,i) for i in p]; q=[v for n,v in enumerate(q) if v!=q[n-1]]
        if len(set(q))>=3: P2.append(q)
    arm=lambda p: all(V[i,0]>0.5 for i in p) and j.in_limb(V[p].mean(0)[None])[0]
    faces={fi for fi,p in enumerate(P2) if arm(p)}
    V,W,P2,up=cut_polys(V,W,P2,faces,j.J-dUp*j.du,j.du)
    faces={fi for fi,p in enumerate(P2) if all(V[i,0]>0.5 for i in p) and j.in_limb(V[p].mean(0)[None])[0]}
    V,W,P2,lo=cut_polys(V,W,P2,faces,j.J+dLo*j.dl,j.dl)
    # the supports rigid to their bones
    for ids,w in ((up,0.0),(lo,1.0)):
        for i in ids:
            tot=W[i].sum(); c=W[i,j.chain].sum(); u=tot-c
            if w==0: W[i,j.chain]=0; W[i,j.ui]+= c if u==0 else 0; W[i]*=tot/max(W[i].sum(),1e-9)
            else: W[i]=0; W[i,j.li]=tot
    T=np.array([(p[0],p[i],p[i+1]) for p in P2 for i in range(1,len(p)-1)])
    d2=dict(d); d2.update(V=V,W=W,T=T)
    return d2, up, lo
if __name__=='__main__':
    from jointlab import volume
    d=dict(np.load('v22new.npz'))
    for a,b in ((1.0,1.0),(0.8,0.8)):
        d2,up,lo=supported(a,b)
        print('supports at %.1f / %.1f: %d and %d new vertices, volume %.3f (before %.3f)'%(a,b,len(up),len(lo),volume(d2['V'],d2['T']),volume(d['V'],d['T'])))
