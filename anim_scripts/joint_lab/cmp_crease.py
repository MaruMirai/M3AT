src=open('crease_half.py').read(); exec(src[:src.index("best=None")])
c=np.load('crease_best.npz'); b=np.load('crease_bpose.npz'); V=c['V']; W=c['W']; r=float(c['r']); rest=b['rest']
L=[i for i in range(len(V)) if V[i,0]>2.6 and i not in (442,449)]
m=[int(np.argmin(np.linalg.norm(rest-V[i],axis=1))) for i in L]
print('rest match %.5f'%max(np.linalg.norm(rest[a]-V[i]) for a,i in zip(m,L)))
tw=[int(np.argmin(np.linalg.norm(rest*[-1,1,1]-p,axis=1))) for p in rest]
for g in (0,45,90,120,145):
    P=pose_half(V,W,g,1.0,r); Q=b['P%d'%g]; D=np.linalg.norm(Q[m]-P[L],axis=1); k=int(np.argmax(D))
    print('%3d Blender against the lab: max %.5f (vertex %d), left/right mirror %.5f'%(g,D[k],L[k],np.abs(Q-Q[tw]*[-1,1,1]).max()))
