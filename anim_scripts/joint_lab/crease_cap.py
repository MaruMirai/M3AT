import sys
src=open('crease_push.py').read(); exec(src[:src.index("if __name__")])
import os
sys.path.insert(0,'/home/t/Programs/rimworld/M3AT/anim_scripts/body_loops')
import zr
from PIL import Image
CONF={'fitted':[-.19,-.11,.20,.39,.43,.44],'firm':[-.05,-.15,.25,.15,.85,.5],'rigid':[0,-.15,.25,0,1,.5]}
def formula(r,deg,cap): return min(r*(1/np.cos(np.radians(deg)/2)-1),cap*r)
def flips(V,W,P,deg):
    # against linear skinning's own turn of each face (its mean forearm share; the crease pair counts as half)
    wl=j.wl(W).copy(); wl[AC]=.5; w=wl[T].mean(1); N0=normals(V); N1=normals(P)
    ex=np.array([rotmat(j.axis,deg*a)@n for a,n in zip(w[zf],N0[zf])]); return ((ex*N1[zf]).sum(1)<0).sum()
built={}
for name,x in CONF.items():
    V,W=build(x); built[name]=(V,W); r=((V[AC]-j.J)@j.inner).mean()
    for mode in ('lbs','dq'):
        print('\n%s %s (push = formula, capped at cap x r %.2f)'%(name,mode,r))
        for deg in (45,90,120,145):
            for cap in ((9,) if deg<120 else (.5,1.0,9)):
                p=formula(r,deg,cap); e,b,v,w=measure(V,W,deg,p,mode); P=pose_push(V,W,deg,p,mode)
                print(' %3d cap %s push %.2f err %.3f bur %2.0f%% vol %+.2f%% turned faces %d | w %s'%(deg,'none' if cap==9 else cap,p,e,100*b,v,flips(V,W,P,deg),' '.join('%3.0f'%(100*a) for a in w)),flush=True)
V,W=built['fitted']; Vf,Wf=built['firm']; r=((V[AC]-j.J)@j.inner).mean(); rf=((Vf[AC]-j.J)@j.inner).mean()
cases=[lambda g:j.pose(V,W,g),lambda g:pose_push(V,W,g,formula(r,g,1),'lbs'),lambda g:pose_push(Vf,Wf,g,formula(rf,g,1),'lbs'),
       lambda g:pose_dq(j,V,W,g),lambda g:pose_push(V,W,g,formula(r,g,1),'dq')]
rows=[]
for deg in (0,45,90,120,145):
  for side in (1,-1):
    row=[]
    for c in cases:
        P=c(deg); Tz=T[(np.linalg.norm(P[T].mean(1)-j.J,axis=1)<3.2)&(V0[T].mean(1)[:,0]>2.6)]
        ax=j.axis*side; y=-j.du; xx=np.cross(y,ax); xx/=np.linalg.norm(xx); y=np.cross(ax,xx); Rm=np.array([xx,y,ax]); cc=Rm@j.J; h=2.2
        E=sorted({tuple(sorted((t[k],t[(k+1)%3]))) for t in Tz for k in range(3)})
        row.append(zr.render(P,Tz,Rm,box=(cc[0]-h,cc[0]+h,cc[1]-h,cc[1]+h),width=230,edges=True,edge_list=E))
    rows.append(zr.row(row))
im=Image.new('RGB',(max(q.width for q in rows),sum(q.height+6 for q in rows)),'white'); yy=0
for q in rows: im.paste(q,(0,yy)); yy+=q.height+6
im.save('crease_push.png'); print('rendered')
