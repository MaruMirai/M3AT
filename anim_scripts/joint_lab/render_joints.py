import sys, numpy as np
sys.path.insert(0,'/home/t/Programs/rimworld/M3AT/anim_scripts/body_loops')
import zr
from PIL import Image
S='/tmp/claude-1000/-home-t-Programs-rimworld-M3AT/bc1d7b70-2b5d-4af9-a2dc-c1acf3c56cb6/scratchpad/'
files=[('now',S+'wt_v2body_given.npz')]+[(lab,S+f) for lab,f in (a.split('=') for a in sys.argv[2:])]
out=sys.argv[1]
def frame(d,pose,up,mid,lo,flip):
    b=list(d['bones']); J=d[pose+'_J']
    A,B,C=J[b.index(up)],J[b.index(mid)],J[b.index(lo)]
    u=(A-B)/np.linalg.norm(A-B); l=(C-B)/np.linalg.norm(C-B)
    ax=np.cross(u,l); ax/=np.linalg.norm(ax); ax*=flip
    y=u; x=np.cross(y,ax); x/=np.linalg.norm(x); y=np.cross(ax,x)
    return np.array([x,y,ax]), B
rows=[]
POSES=[('elbow','upper_arm.L','forearm.L','hand.L',1.8)] if 'ELBOW' in out else [('elbow','upper_arm.L','forearm.L','hand.L',1.8),('kneel','thigh.L','shin.L','foot.L',3.0),('sit','thigh.L','shin.L','foot.L',3.0)]
for pose,up,mid,lo,half in POSES:
  for flip in (1,-1):
    r=[]
    for wire in (False,True):
      for lab,f in files:
        d=np.load(f); V=d[pose+'_BV']; T=d[pose+'_BT']
        R,B=frame(d,pose,up,mid,lo,flip)
        T=T[np.linalg.norm(V[T].mean(1)-B,axis=1)<half*1.6]
        c=R@B
        E=sorted({tuple(sorted((t[k],t[(k+1)%3]))) for t in T for k in range(3)})
        r.append(zr.render(V,T,R,box=(c[0]-half,c[0]+half,c[1]-half,c[1]+half),width=260,edges=wire,edge_list=E if wire else None))
    rows.append(zr.row(r))
W=max(x.width for x in rows); H=sum(x.height+6 for x in rows)
im=Image.new('RGB',(W,H),'white'); y=0
for x in rows: im.paste(x,(0,y)); y+=x.height+6
im.save(out); print(out, [l for l,_ in files])
