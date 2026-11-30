import sys, numpy as np
sys.path.insert(0,'/home/t/Programs/rimworld/M3AT/anim_scripts/body_loops')
import zr
from PIL import Image
from mitre import MitreJoint
d=dict(np.load('v22.npz'))
cases=[('now',d['V'],d['W'])]+[(fn,np.load(fn)['V'],np.load(fn)['W']) for fn in sys.argv[2:]]
j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3)
T=d['T']; rows=[]
for deg in (0,45,90,120,145):
  for flip in (1,-1):
    r=[]
    for wire in (False,True):
      for lab,V,W in cases:
        P=j.pose(V,W,deg); Tz=T[np.linalg.norm(P[T].mean(1)-j.J,axis=1)<3.0]
        ax=j.axis*flip; y=-j.du; x=np.cross(y,ax); x/=np.linalg.norm(x); y=np.cross(ax,x); R=np.array([x,y,ax]); c=R@j.J; h=2.0
        E=sorted({tuple(sorted((t[k],t[(k+1)%3]))) for t in Tz for k in range(3)})
        r.append(zr.render(P,Tz,R,box=(c[0]-h,c[0]+h,c[1]-h,c[1]+h),width=200,edges=wire,edge_list=E if wire else None))
    rows.append(zr.row(r))
W_=max(x.width for x in rows); H=sum(x.height+6 for x in rows)
im=Image.new('RGB',(W_,H),'white'); yy=0
for x in rows: im.paste(x,(0,yy)); yy+=x.height+6
im.save(sys.argv[1])
