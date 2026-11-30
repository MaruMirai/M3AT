import sys, numpy as np
sys.path.insert(0,'/home/t/Programs/rimworld/M3AT/anim_scripts/body_loops')
import zr
from PIL import Image
from mitre import MitreJoint
d=dict(np.load('v2.npz'))
cases=[('slide0.45','slide_0.45.npz'),('mid0.05','soft2_0.05_mid.npz'),('mid0.15','soft2_0.15_mid.npz')]
rows=[]
for deg in (45,90,120,145):
  for flip in (1,-1):
    r=[]
    for wire in (False,True):
      for lab,fn in cases:
        f=np.load(fn); T=f['T'] if 'T' in f.files else d['T']
        j=MitreJoint(dict(d,V=f['V'],T=T,W=f['W']),'upper_arm.L','forearm.L','hand.L',(0.383,-0.212,0.899),(0,-1,0),zone=1.6,capsule=1.3,shift=float(f['shift']),slide=float(f['slide']))
        P=j.pose(f['V'],f['W'],deg)
        Tz=T[np.linalg.norm(P[T].mean(1)-j.J,axis=1)<3.0]
        ax=j.axis*flip; y=-j.du; x=np.cross(y,ax); x/=np.linalg.norm(x); y=np.cross(ax,x); R=np.array([x,y,ax])
        c=R@j.J; half=1.9
        E=sorted({tuple(sorted((t[k],t[(k+1)%3]))) for t in Tz for k in range(3)})
        r.append(zr.render(P,Tz,R,box=(c[0]-half,c[0]+half,c[1]-half,c[1]+half),width=200,edges=wire,edge_list=E if wire else None))
    rows.append(zr.row(r))
W=max(x.width for x in rows); H=sum(x.height+6 for x in rows)
im=Image.new('RGB',(W,H),'white'); yy=0
for x in rows: im.paste(x,(0,yy)); yy+=x.height+6
im.save('elbow_soft2_render.png')
