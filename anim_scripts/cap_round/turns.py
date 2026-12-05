import numpy as np, sys
for f in ('p.npy','pc.npy'):
  d=np.load(f,allow_pickle=True).item()
  for ang in (0,-50,-60):
    P=d['P'][ang]
    for name,(a,b),c in [('front',(0,2),(2.3,18.0)),('frontR',(0,2),(-2.3,18.0))]:
      c=np.array(c); sgn=1 if c[0]>0 else -1
      sel=[i for i in range(len(P)) if sgn*P[i,0]>1.0 and 16.5<P[i,2]<19.4]
      seen=[]
      for t in np.linspace(100,-30,261):
        u=np.array([sgn*np.cos(np.radians(t)),np.sin(np.radians(t))])
        i=max(sel,key=lambda i:(P[i,[a,b]]-c)@u)
        if not seen or seen[-1]!=i: seen.append(i)
      pts=[P[i,[a,b]] for i in seen]; s=[]
      for k in range(1,len(pts)-1):
        e1=pts[k]-pts[k-1]; e2=pts[k+1]-pts[k]; s.append((seen[k], round(np.degrees(np.arccos(np.clip(e1@e2/np.linalg.norm(e1)/np.linalg.norm(e2),-1,1))))))
      print(f,ang,name,s)
