import numpy as np
O=np.load('v2body_genderkeystweaked.npz',allow_pickle=True); co=O['co']; E=O['edges']
nb={i:set() for i in range(len(co))}
for a,b in E: nb[a].add(b); nb[b].add(a)
U=list(range(348,357)); L=list(range(357,366))
def above(r,l):
    d=co[r]-co[l]; d/=np.linalg.norm(d)
    c=[j for j in nb[r] if j not in U and j not in L]
    return max(c,key=lambda j: ((co[j]-co[r])/np.linalg.norm(co[j]-co[r]))@d)
AB=[above(r,l) for r,l in zip(U,L)]
def bulge(X, top, mid, bot, outn):
    a,b=X[top],X[bot]; t=((X[mid]-a)@(b-a))/((b-a)@(b-a)); return (X[mid]-(a+t*(b-a)))@outn
def outward(X,v,centre):
    d=X[v]-centre; d[2]=0; return d/np.linalg.norm(d)
def report(name,X,lower):
    cen=np.array([X[U+L][:,0].mean(),X[U+L][:,1].mean(),0])
    if lower is None:
        r=[bulge(X,a,u,l,outward(X,u,cen)) for a,u,l in zip(AB,U,L)]; print(f'{name:10s} ring   ',np.round(r,3))
    else:
        ru=[bulge(X,a,u,lo,outward(X,u,cen)) for a,u,lo in zip(AB,U,lower)]
        rl=[bulge(X,u,lo,l,outward(X,lo,cen)) for u,lo,l in zip(U,lower,L)]
        print(f'{name:10s} upper  ',np.round(ru,3)); print(f'{name:10s} lower  ',np.round(rl,3))
if __name__=='__main__':
    import sys
    print('above verts',AB)
    report('old',O['key_Basis'],None)
    for f in sys.argv[1:]:
        X=np.load(f,allow_pickle=True)['key_Basis']; report(f[:-4],X,list(range(486,495)))
