"""Cuts a ring into the band of quads (each two triangles) between two rings whose columns pair up (upper[k] with
lower[k]), at fraction f along each column. Returns the new data dict and the new ring's vertex numbers; newv rows are
(upper vertex, lower vertex, new vertex) as apply_fit.py reads them."""
import numpy as np
def cut_ring(d, upper, lower, f):
    V=d['V']; W=d['W']; polys=[]; k=0
    for n in d['P']: polys.append([int(x) for x in d['Pv'][k:k+n]]); k+=n
    U=set(upper); L=set(lower); n=len(upper)
    out=[p for p in polys if not (set(p)<=U|L and set(p)&U and set(p)&L)]
    NV=[]; NW=[]; newv=[]
    for a,b in zip(upper,lower):
        newv.append((a,b,len(V)+len(NV))); NV.append(V[a]+f*(V[b]-V[a])); NW.append(W[a]+f*(W[b]-W[a]))
    c=[r[2] for r in newv]
    # which way the old band's faces run: does some old triangle go upper[0] -> upper[1]?
    band=[p for p in polys if set(p)<=U|L and set(p)&U and set(p)&L]
    fwd=any((p[i],p[(i+1)%len(p)])==(upper[0],upper[1]) for p in band for i in range(len(p)))
    for k in range(n):
        k0,k1=upper[k],upper[(k+1)%n]; m0,m1=lower[k],lower[(k+1)%n]; c0,c1=c[k],c[(k+1)%n]
        if fwd: out+=[[k0,k1,c1,c0],[c0,c1,m1,m0]]
        else: out+=[[c1,k1,k0,c0],[m1,c1,c0,m0]]
    d2=dict(d); d2['V']=np.vstack([V,NV]); d2['W']=np.vstack([W,NW])
    d2['T']=np.array([(p[0],p[i],p[i+1]) for p in out for i in range(1,len(p)-1)])
    d2['P']=np.array([len(p) for p in out]); d2['Pv']=np.concatenate(out)
    return d2, c, np.array(newv)
