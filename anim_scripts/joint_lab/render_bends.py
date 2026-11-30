import sys, numpy as np
sys.path.insert(0,'/home/t/Programs/rimworld/M3AT/anim_scripts/body_loops')
import zr
from PIL import Image
from mitre import MitreJoint
d=np.load('v2.npz')
cases=[('m030',np.load('mitre_0.30.npz'))]+[('slide'+l,np.load('slide_%s.npz'%l)) for l in ('0.30','0.45')]
rows=[]
for deg in (0,45,90):
  for flip in (1,-1):
    r=[]
    for wire in (False,True):
      for lab,f in cases:
        sh=float(f['shift']); sl=float(f['slide']) if 'slide' in f.files else 0.0
        j=MitreJoint(d,'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3,shift=sh,slide=sl)
        P=j.pose(f['V'],f['W'],deg); T=d['T']
        T=T[np.linalg.norm(P[T].mean(1)-j.J,axis=1)<3.0]
        ax=j.axis*flip; y=-j.du; x=np.cross(y,ax); x/=np.linalg.norm(x); y=np.cross(ax,x); R=np.array([x,y,ax])
        c=R@j.J; half=1.9
        E=sorted({tuple(sorted((t[k],t[(k+1)%3]))) for t in T for k in range(3)})
        r.append(zr.render(P,T,R,box=(c[0]-half,c[0]+half,c[1]-half,c[1]+half),width=220,edges=wire,edge_list=E if wire else None))
    rows.append(zr.row(r))
W=max(x.width for x in rows); H=sum(x.height+6 for x in rows)
im=Image.new('RGB',(W,H),'white'); yy=0
for x in rows: im.paste(x,(0,yy)); yy+=x.height+6
im.save('elbow_slide_render.png')
